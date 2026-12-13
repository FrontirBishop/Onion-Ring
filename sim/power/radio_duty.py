"""Radio duty cycle of the ring firmware, measured in BabbleSim, turned into charge.

The end-to-end firmware run (firmware/bsim/run_e2e.sh) leaves the 2.4 GHz
phy's dump of every transmission and reception window per device in
$BSIM_OUT_PATH/results/<sim id>/d_2G4_<device>.{Tx,Rx}.csv. The ring is device
0. Those windows come from the real Zephyr Bluetooth controller running the
real ring firmware, so connection-event counts, packet lengths, listen windows
and retransmissions are what the firmware actually does, not guesses.

The ring's log splits the run into phases:
    advertising     boot until "connected"
    streaming       "stream bits" until "sync:"   (phone connected, live HR)
    sync            the minute-record transfer
    dfu             "update started" until "update image verified"

For each phase this script reports radio events per second and on-air time per
event, then charge with nRF54LM20 currents. Charge per event is what the power
model needs: it scales events to a day's use.

    python3 sim/power/radio_duty.py [RESULTS_DIR] [RING_LOG]

Defaults: the newest onion_e2e_* results directory and /tmp/onion_bsim.ring.run.log.
"""
import csv
import glob
import json
import os
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent

# nRF54LM20B product page / datasheet figures (battery side is handled by the power model's
# rail() conversion, these are SoC supply currents).
I_TX_0DBM_MA = 5.0       # DS, TX at 0 dBm
I_RX_MA = 3.3            # DS, RX at 1 Mbps (2 Mbps assumed equal)
T_RAMP_US = 40.0         # assumption: radio ramp-up per TX or RX window (nRF54 default ramp)
I_RAMP_MA = 3.0          # assumption: current during ramp
T_CPU_US = 150.0         # assumption: CPU + controller work per radio event, 128 MHz
I_CPU_MA = 2.5           # assumption, same as the power model's cpu_active_ma
EVENT_GAP_US = 3000      # windows closer than this belong to one radio event


def _rows(path):
    with open(path, newline="") as f:
        yield from csv.DictReader(f)


def windows(results, dev=0):
    """[(start_us, end_us, 'tx'|'rx', payload_bytes)] for one device."""
    out = []
    for r in _rows(os.path.join(results, f"d_2G4_{dev:02d}.Tx.csv")):
        out.append((int(r["start_time"]), int(r["end_time"]), "tx", int(r["packet_size"])))
    for r in _rows(os.path.join(results, f"d_2G4_{dev:02d}.Rx.csv")):
        s = int(r["start_time"])
        if r["status"] == "1" and int(r["payload_end"]) > 0:      # packet received
            e = int(r["payload_end"])
            n = int(r["packet_size"])
        else:                                                    # listened, nothing synced
            ab = int(r["abort_time"])
            e = min(ab, s + 200) if ab < 2 ** 63 else s + 200
            n = 0
        out.append((s, e, "rx", n))
    return sorted(out)


def phases(ring_log):
    """Phase boundaries in microseconds from the ring's log."""
    t = {}
    pat = re.compile(r"@(\d+):(\d+):(\d+)\.(\d+)\s.*?(connected|stream bits|sync: |update started|"
                     r"update image verified)")
    for line in open(ring_log, errors="replace"):
        m = pat.search(line)
        if m and m.group(5) not in t:
            h, mi, s, us = (int(x) for x in m.groups()[:4])
            t[m.group(5)] = ((h * 60 + mi) * 60 + s) * 1_000_000 + us
    return {
        "advertising": (0, t["connected"]),
        "streaming": (t["stream bits"] + 1_000_000, t["sync: "] - 1_000_000),
        "sync": (t["sync: "] - 1_000_000, t["update started"]),
        "dfu": (t["update started"], t["update image verified"]),
    }


def events(ws):
    """Group windows into radio events."""
    ev, cur = [], []
    for w in ws:
        if cur and w[0] - cur[-1][1] > EVENT_GAP_US:
            ev.append(cur)
            cur = []
        cur.append(w)
    if cur:
        ev.append(cur)
    return ev


def charge_uc(ev):
    """Charge of one radio event in microcoulombs (uA x s)."""
    tx = sum(e - s for s, e, k, _ in ev if k == "tx")
    rx = sum(e - s for s, e, k, _ in ev if k == "rx")
    n_win = len(ev)
    return (tx * I_TX_0DBM_MA + rx * I_RX_MA + n_win * T_RAMP_US * I_RAMP_MA
            + T_CPU_US * I_CPU_MA) / 1000.0


def analyse(results, ring_log):
    ws = windows(results)
    out = {}
    for name, (t0, t1) in phases(ring_log).items():
        sel = [w for w in ws if t0 <= w[0] < t1]
        ev = events(sel)
        dur = (t1 - t0) / 1e6
        if not ev or dur <= 0:
            continue
        tx = sum(e - s for s, e, k, _ in sel if k == "tx")
        rx = sum(e - s for s, e, k, _ in sel if k == "rx")
        rx_bytes = sum(n for _, _, k, n in sel if k == "rx")
        tx_bytes = sum(n for _, _, k, n in sel if k == "tx")
        q = sum(charge_uc(e) for e in ev)
        out[name] = dict(
            seconds=round(dur, 3), events=len(ev), events_per_s=round(len(ev) / dur, 2),
            tx_us_per_event=round(tx / len(ev), 1), rx_us_per_event=round(rx / len(ev), 1),
            tx_bytes=tx_bytes, rx_bytes=rx_bytes,
            uc_per_event=round(q / len(ev), 3), avg_ua=round(q / dur, 1),
        )
    # Bulk transfer cost per payload byte, from the DFU phase (ring receiving). The sync
    # direction is the mirror image: the ring transmits the long packets.
    d = out.get("dfu")
    if d:
        dfu_ws = [w for w in ws if phases(ring_log)["dfu"][0] <= w[0] < phases(ring_log)["dfu"][1]]
        long_rx = sum(e - s for s, e, k, n in dfu_ws if k == "rx" and n > 50)
        out["bulk"] = dict(us_per_byte=round(long_rx / max(1, d["rx_bytes"]), 3),
                           throughput_kBps=round(d["rx_bytes"] / d["seconds"] / 1000, 2))
    return out


def main():
    results = sys.argv[1] if len(sys.argv) > 1 else max(
        glob.glob(os.path.join(os.environ.get("BSIM_OUT_PATH", "/home/user/zephyrproject/tools/bsim"),
                               "results", "onion_e2e_*")), key=os.path.getmtime)
    ring_log = sys.argv[2] if len(sys.argv) > 2 else "/tmp/onion_bsim.ring.run.log"
    out = analyse(results, ring_log)
    print(f"BabbleSim results: {results}")
    print(f"{'phase':12} {'s':>7} {'events':>7} {'ev/s':>6} {'TX us/ev':>9} {'RX us/ev':>9} "
          f"{'uC/ev':>7} {'avg uA':>8}")
    for k, v in out.items():
        if k == "bulk":
            continue
        print(f"{k:12} {v['seconds']:7.1f} {v['events']:7d} {v['events_per_s']:6.2f} "
              f"{v['tx_us_per_event']:9.1f} {v['rx_us_per_event']:9.1f} {v['uc_per_event']:7.3f} "
              f"{v['avg_ua']:8.1f}")
    if "bulk" in out:
        b = out["bulk"]
        print(f"bulk transfer: {b['us_per_byte']} us on air per payload byte, "
              f"{b['throughput_kBps']} kB/s application throughput")
    (HERE / "radio_duty.json").write_text(json.dumps(out, indent=1) + "\n")
    print(f"wrote {HERE / 'radio_duty.json'}")


if __name__ == "__main__":
    main()
