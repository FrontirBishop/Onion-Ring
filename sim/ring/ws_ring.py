"""Simulated Onion Ring that a browser can connect to, for the web app.

Behaves like the ring firmware's Bluetooth side (firmware/ring/src/ble.c) and
speaks protocol v1 (docs/ble-protocol.md) through the reference implementation
protocol/onion_proto.py. Heart rate comes from the firmware's own C estimator
(firmware/lib/ring_hr.c through ringlib) running on synthetic PPG and motion
with a known ground truth, so what the app shows is what the ring would send.

Transport: GATT operations as JSON over a WebSocket. app/web/js/sim-bluetooth.js
wraps this as navigator.bluetooth, so the app's real Web Bluetooth code runs
unchanged against it.

  client -> ring  {"id": n, "op": "read"|"write"|"subscribe", "char": NAME, "data": HEX}
  ring -> client  {"id": n, "ok": true, "data": HEX}   or   {"id": n, "ok": false, "error": TEXT}
                  {"op": "notify", "char": NAME, "data": HEX}
  NAME is one of ctrl, live, sync, status, hrs (standard heart rate), bas (battery).
  {"op": "debug"} returns the ring's internal state, for tests.

    pip install websockets
    python3 -m sim.ring.ws_ring [--port 8765] [--speed 1]

--speed runs the ring's clock faster than real time (tests use 10).
"""
import argparse
import asyncio
import json
import math
import time

import numpy as np

from protocol import onion_proto as op
from sim.ring.synth import RingConfig, generate

CAPS = op.STREAM_PPG | op.STREAM_ACCEL | op.STREAM_BEATS     # same as the firmware's GET_INFO


def _segment(hr, motion, seconds, seed):
    rec = generate(RingConfig(duration_s=seconds, hr_bpm=hr, motion=motion, seed=seed))
    return rec


def build_beats(seed=1):
    """Run the firmware HR estimator over a scripted session: rest, walk, rest.

    Returns a list of (t_s, hr_bpm, quality, moving, true_hr) every 2 s."""
    from firmware.lib import ringlib
    plan = [(64, "rest", 120), (96, "walking", 120), (70, "rest", 120)]
    out, t0 = [], 0.0
    for k, (hr, motion, dur) in enumerate(plan):
        rec = _segment(hr, motion, dur, seed + k)
        t, est, q, mv = ringlib.estimate_hr(rec.ppg, rec.accel)
        for tc, h, qq, m in zip(t, est, q, mv):
            out.append((t0 + tc, float(h), float(qq), bool(m), rec.true_hr(tc - 4, tc + 4)))
        t0 += dur
    return out, t0


def history(now_epoch, hours=24, seed=2):
    """A day of minute records, shaped like a real day: sleep, a workout, a quiet evening."""
    rng = np.random.default_rng(seed)
    start = (now_epoch // 60 - hours * 60) * 60
    recs = []
    for i in range(hours * 60):
        e = start + 60 * i
        lt = time.localtime(e)
        h = lt.tm_hour + lt.tm_min / 60
        asleep = h < 6.5 or h >= 23.5
        workout = 18.0 <= h < 18.75
        base = 54 if asleep else 72
        hr = base + 6 * math.sin(2 * math.pi * (h - 15) / 24) + rng.normal(0, 2.5)
        if workout:
            hr = 128 + 12 * math.sin(math.pi * (h - 18) / 0.75) + rng.normal(0, 4)
        steps = 0 if asleep else int(max(0, rng.normal(140 if workout else 12, 20)))
        rmssd = int(np.clip((62 if asleep else 38) + rng.normal(0, 8) - (25 if workout else 0), 8, 200))
        skin = 34.6 if asleep else 33.1 + 0.3 * math.sin(2 * math.pi * h / 24)
        recs.append(op.MinuteRecord(epoch=int(e), hr_bpm=int(round(hr)), rmssd_ms=rmssd,
                                    spo2=int(np.clip(round(rng.normal(97, 1)), 90, 100)) if asleep else 0,
                                    skin_temp_c=round(skin + rng.normal(0, 0.1), 2), steps=steps,
                                    worn=True, asleep=asleep, moving=workout or steps > 60))
    return recs


class Ring:
    def __init__(self, speed=1.0):
        self.speed = speed
        self.t_start = time.monotonic()
        self.epoch_offset_ms = 0            # Unix ms minus ring uptime ms, set by SET_TIME
        self.time_set = False
        self.profile = 1
        self.health = 0                     # GET_INFO health byte (bit set = part not answering)
        self.battery = 82
        self.halo = (0, 0, 0)
        self.halo_until = 0.0
        self.stream_bits = 0
        self.stream_until = 0.0
        self.subs = set()
        self.live_seq = self.sync_seq = 0
        self.store = []
        self.acked_to = 0
        self.beats, self.loop_s = build_beats()
        self.sent_beats = []                # (hr sent, true hr) for tests
        self.clients = set()

    def uptime(self):
        return (time.monotonic() - self.t_start) * self.speed

    def now_ms(self):
        return int(self.uptime() * 1000 + self.epoch_offset_ms)

    def status(self):
        pending = sum(1 for r in self.store if r.epoch > self.acked_to)
        flags = 1 | (8 if self.stream_bits else 0)
        return bytes([self.battery, flags, self.profile, 0]) + pending.to_bytes(4, "little")

    # ---- control point, mirrors ctrl_write() in ble.c ----
    def control(self, b: bytes):
        """Validate with the firmware's own parser (ring_cmd_parse in ring_proto.c), then act."""
        import ctypes
        from firmware.lib import ringlib
        cmd = ctypes.create_string_buffer(64)
        st = ringlib.lib().ring_cmd_parse(bytes(b), len(b), cmd)
        opcode = b[0] if b else 0
        if st != 0:
            return op.response(opcode, st)
        if opcode == op.OP_GET_INFO:   # health byte: firmware ring/src/sensors_hw.c bits
            return op.response(opcode, 0, bytes([op.PROTOCOL_VERSION]) + CAPS.to_bytes(4, "little") + bytes([self.health]))
        if opcode == op.OP_SET_TIME:
            epoch = int.from_bytes(b[1:5], "little")
            self.epoch_offset_ms = epoch * 1000 - int(self.uptime() * 1000)
            if not self.time_set:
                self.store = history(epoch)
            self.time_set = True
        elif opcode == op.OP_STREAM:
            bits, dur = b[1], int.from_bytes(b[2:4], "little")
            self.stream_bits = bits if dur else 0
            self.stream_until = self.uptime() + dur
        elif opcode == op.OP_SYNC:
            asyncio.get_running_loop().create_task(self.sync(int.from_bytes(b[1:5], "little")))
        elif opcode == op.OP_SYNC_ACK:
            self.acked_to = int.from_bytes(b[1:5], "little")
            self.store = [r for r in self.store if r.epoch > self.acked_to]
        elif opcode == op.OP_SET_PROFILE:
            self.profile = b[1]
        elif opcode == op.OP_HALO:
            self.halo = (b[2], b[3], b[4])
            self.halo_until = self.uptime() + int.from_bytes(b[5:7], "little") / 1000
        return op.response(opcode, 0)

    async def notify(self, char, data: bytes):
        if char not in self.subs and char not in ("hrs",):
            return
        msg = json.dumps({"op": "notify", "char": char, "data": data.hex()})
        for ws in list(self.clients):
            try:
                await ws.send(msg)
            except Exception:
                self.clients.discard(ws)

    async def sync(self, from_epoch):
        recs = [r for r in self.store if r.epoch >= from_epoch]
        per = (op.MAX_PAYLOAD - 1) // op.MinuteRecord.SIZE
        crc, sent = 0xFFFF, 0
        for i in range(0, len(recs), per):
            chunk = recs[i:i + per]
            payload = op.minute_payload(chunk)
            crc = op.crc16_ccitt(payload[1:], crc)
            sent += len(chunk)
            await self.notify("sync", op.frame(op.T_MINUTE, self.sync_seq, self.now_ms(), payload))
            self.sync_seq += 1
            await asyncio.sleep(0.002)
        await self.notify("sync", op.frame(op.T_END, self.sync_seq, self.now_ms(), op.end_payload(sent, crc)))
        self.sync_seq += 1

    async def run(self):
        """Emit a beat estimate every 2 s of ring time, like sample_work_fn() in main.c."""
        k = 0
        while True:
            t_b, hr, q, moving, true_hr = self.beats[k % len(self.beats)]
            lap = (k // len(self.beats)) * self.loop_s
            due = t_b + lap
            await asyncio.sleep(max(0.0, (due - self.uptime()) / self.speed))
            k += 1
            bpm = int(hr + 0.5)
            await self.notify("hrs", bytes([0x06, bpm]))      # standard HRS: flags, uint8 bpm
            if self.stream_bits and self.uptime() > self.stream_until:
                self.stream_bits = 0
            if self.stream_bits & op.STREAM_BEATS and "live" in self.subs:
                t_ms = int((due - 4.0) * 1000 + self.epoch_offset_ms)
                f = op.frame(op.T_BEAT, self.live_seq, t_ms,
                             op.beat_payload(bpm, int(60000 / hr), int(q * 100)))
                self.live_seq += 1
                self.sent_beats.append((bpm, true_hr, moving))
                await self.notify("live", f)

    def debug(self):
        return {"profile": self.profile, "halo": self.halo, "halo_on": self.uptime() < self.halo_until,
                "stream_bits": self.stream_bits, "time_set": self.time_set, "stored": len(self.store),
                "acked_to": self.acked_to, "now_ms": self.now_ms(), "sent_beats": self.sent_beats[-60:]}

    async def handle(self, ws):
        self.clients.add(ws)
        try:
            async for raw in ws:
                m = json.loads(raw)
                rid, kind, char = m.get("id"), m.get("op"), m.get("char")
                reply = {"id": rid, "ok": True}
                if kind == "debug":
                    reply["data"] = self.debug()
                elif kind == "subscribe":
                    (self.subs.add if m.get("on", True) else self.subs.discard)(char)
                elif kind == "read" and char == "status":
                    reply["data"] = self.status().hex()
                elif kind == "read" and char == "bas":
                    reply["data"] = bytes([self.battery]).hex()
                elif kind == "write" and char == "ctrl":
                    resp = self.control(bytes.fromhex(m.get("data", "")))
                    await ws.send(json.dumps(reply))
                    if "ctrl" in self.subs:      # response arrives as an indication
                        await self.notify("ctrl", resp)
                    continue
                else:
                    reply = {"id": rid, "ok": False, "error": f"unsupported {kind} on {char}"}
                await ws.send(json.dumps(reply))
        finally:
            self.clients.discard(ws)


async def main_async(port, speed):
    import websockets
    ring = Ring(speed)
    async with websockets.serve(ring.handle, "127.0.0.1", port):
        print(f"simulated Onion Ring on ws://127.0.0.1:{port} (speed x{speed})", flush=True)
        await ring.run()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--speed", type=float, default=1.0)
    a = ap.parse_args()
    asyncio.run(main_async(a.port, a.speed))


if __name__ == "__main__":
    main()
