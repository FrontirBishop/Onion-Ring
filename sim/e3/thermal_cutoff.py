#!/usr/bin/env python3
"""Rev E3 ECO-4: the temperature cut-off at the cell tab (U15 S-5844A55DB + Q12 CSD13380F3).

Part A, electrical tolerances (datasheet limits only, no simulation):
  voltage drop and loss in Q12, gate drive over cell voltage, the tripped state, supply filter,
  standby drain, effect on what the protector and the charger see.
Part B, thermal (grid of sim/thermal/ring_thermal.py, same assumptions as thermal_e3.py part 3):
  a resistive fault below the protector trip, at six places round the ring, with and without
  the cut-off. The cut-off opens when the board at the tab (x 28.4 mm) reaches the trip
  temperature and closes again 10 C lower, so a fault that stays makes it cycle. The part exists
  with 50, 55 and 60 C trip points in the same package; each is run at its highest trip (+2.5 C).

Simulation on assumed material data: it ranks risk and shows what the cut-off can and cannot do.
It does not prove safety. Writes sim/e3/thermal_cutoff.json and .md.

    /usr/bin/python3.12 sim/e3/thermal_cutoff.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "thermal"))
sys.path.insert(0, str(HERE))
import ring_thermal as RT  # noqa: E402
from thermal_e3 import CELL_J, at, cell_T, model  # noqa: E402

# ---- Part A: datasheet numbers ----------------------------------------------------------------
Q12 = dict(rds_typ={4.5: 0.063, 2.5: 0.073, 1.8: 0.096}, rds_max={4.5: 0.076, 2.5: 0.092, 1.8: 0.135},
           vth=(0.55, 0.85, 1.30), vgs_max=8.0, bvdss=12.0, idss_nA=50, igss_nA=25, vsd=(0.71, 1.0),
           tc_rds_60C=1.15, tc_vth_mV_per_K=-3.0)        # TI SLPS593A; temperature factors read from Fig 5-6, 5-8
VARIANTS = {"50": "S-5844A50DB", "55": "S-5844A55DB", "60": "S-5844A60DB"}   # same package and pinout, TDET +-2.5 C
FITTED = "55"
U15 = dict(tol=2.5, hyst=10.0, vdd=(1.65, 5.5), idd_uA=(0.18, 0.5), vdetl=(0.5, 0.5e-3),
           ileak_uA=0.1)                                 # ABLIC S-5844A rev 2.7, table 10
R17, R18, C54 = 1.0e6, 10e3, 100e-9
I_LOADS = {"sleep 0.05 mA": 0.05e-3, "PMIC limit 100 mA": 0.100, "motor run 80 + system 20 mA": 0.100,
           "motor start 150 + system 13 mA": 0.163, "peak 250 mA (PI case)": 0.250, "protector max trip 452 mA": 0.452}


def part_a():
    rows = []
    for name, i in I_LOADS.items():
        lo = i * Q12["rds_typ"][4.5]
        hi = i * Q12["rds_max"][2.5] * Q12["tc_rds_60C"]            # cell at 2.6 V, 60 C
        rows.append(dict(load=name, mA=round(i * 1e3, 2), drop_typ_mV=round(lo * 1e3, 2), drop_max_mV=round(hi * 1e3, 2),
                         loss_max_mW=round(i * hi * 1e3, 3)))
    gate = []
    for vcell in (4.35, 3.7, 3.0, 2.5):
        vgs = vcell - (U15["ileak_uA"] * 1e-6 + Q12["igss_nA"] * 1e-9) * R17
        gate.append(dict(cell_V=vcell, vgs_min_V=round(vgs, 3), over_vth_max_V=round(vgs - Q12["vth"][2], 2)))
    i_trip = 4.35 / R17
    v_low = U15["vdetl"][0] * i_trip / U15["vdetl"][1]              # output is resistive well below 0.5 mA
    vth_hot = Q12["vth"][0] + Q12["tc_vth_mV_per_K"] * 1e-3 * (85 - 25)
    tripped = dict(pullup_uA=round(i_trip * 1e6, 2), gate_low_mV=round(v_low * 1e3, 1), vth_min_85C_V=round(vth_hot, 2),
                   margin_V=round(vth_hot - v_low, 2))
    filt = dict(tau_ms=round(R18 * C54 * 1e3, 2), drop_mV=round(U15["idd_uA"][1] * 1e-6 * R18 * 1e3, 1),
                motor_step_mV=round(0.150 * 1.5 * 1e3))              # 150 mA into an aged 1.5 ohm cell
    year_mAh = U15["idd_uA"][1] * 1e-6 * 8760 * 1e3
    standby = dict(uA_typ=U15["idd_uA"][0], uA_max=U15["idd_uA"][1], mAh_per_year_max=round(year_mAh, 1),
                   share_of_27mAh_pct=round(year_mAh / 27 * 100, 1))
    return dict(drop=rows, gate=gate, tripped=tripped, filter=filt, standby=standby)


# ---- Part B: thermal --------------------------------------------------------------------------
U15_X = 28.4e-3
PLACES = [("cell tab zone", (27.65e-3, 30.6e-3)), ("charger and protector island", (19.0e-3, 22.0e-3)),
          ("PMIC island", (15.0e-3, 17.2e-3)), ("SoC island", (1.0e-3, 4.0e-3)),
          ("board under the middle of the cell", (42.0e-3, 45.0e-3)), ("motor end", (56.0e-3, 58.9e-3))]
POWERS = (0.3, 0.5, 1.0, 1.5)
T_END = 3 * 3600.0


def run(worn, amb, place, p, trip):
    """trip=None: no cut-off. Returns peaks and exposure. The fault draws p while the cut-off is closed and
    ends when the cell's energy is spent."""
    m = model(12.0, worn=worn)
    C = (m["cap"] * (m["dr"][:, None] * m["dx"] * RT.W)).ravel()
    q0 = np.zeros((m["nr"], RT.NX))
    RT.place(q0, m["dr"], m["kinds"], m["xc"], 1, None, 5e-3)
    T = spl.spsolve(m["A"], q0.ravel() + m["b"] + m["amb"] * amb)
    qf = q0.copy()
    RT.place(qf, m["dr"], m["kinds"], m["xc"], 1, place, p)
    dt = 0.5
    lu = spl.splu((sp.diags(C / dt) + m["A"]).tocsc())
    closed, energy, t, first, trips, on_s = True, CELL_J, 0.0, None, 0, 0.0
    pk_in = pk_cell = pk_u15 = -1e9
    over = {43: 0.0, 48: 0.0, 51: 0.0}
    tail = 0.0
    while t < T_END and tail < 300.0:
        feeding = closed and energy > 0
        T = lu.solve(C / dt * T + (qf if feeding else q0).ravel() + m["b"] + m["amb"] * amb)
        t += dt
        if feeding:
            energy -= p * dt
            on_s += dt
        if energy <= 0:
            tail += dt
        Tm = T.reshape(m["nr"], RT.NX)
        tu = at(m, Tm, 1, U15_X)
        if trip is not None:
            if closed and tu >= trip:
                closed, trips = False, trips + 1
                first = first if first is not None else t
            elif not closed and tu <= trip - U15["hyst"]:
                closed = True
        tin = float(Tm[0].max()) if worn else float(max(Tm[0].max(), Tm[-1].max()))
        pk_in, pk_cell, pk_u15 = max(pk_in, tin), max(pk_cell, cell_T(m, Tm)[1]), max(pk_u15, tu)
        for lim in over:
            if tin > lim:
                over[lim] += dt
    return dict(surface_peak_C=round(pk_in, 1), cell_peak_C=round(pk_cell, 1), tab_peak_C=round(pk_u15, 1),
                first_trip_s=first, trips=trips, fault_on_s=round(on_s), ended_s=round(t - tail),
                cell_emptied=energy <= 0, s_over_43=round(over[43]), s_over_48=round(over[48]), s_over_51=round(over[51]))


def part_b():
    out = []
    for worn, amb in ((True, 35.0), (False, 25.0)):
        for name, xr in PLACES:
            for p in POWERS:
                r = dict(worn=worn, ambient_C=amb, place=name, fault_W=p, none=run(worn, amb, xr, p, None))
                for v in VARIANTS:                                   # each at its worst (highest) trip temperature
                    r["part_" + v] = run(worn, amb, xr, p, float(v) + U15["tol"])
                out.append(r)
                print(f"{'worn' if worn else 'off '} {name:36s} {p} W  none {r['none']['surface_peak_C']:6.1f}/{r['none']['cell_peak_C']:6.1f} tab {r['none']['tab_peak_C']:5.1f} | "
                      + " | ".join(f"{v}: {r['part_' + v]['surface_peak_C']:5.1f}/{r['part_' + v]['cell_peak_C']:5.1f}" for v in VARIANTS), flush=True)
    return out


def main():
    a = part_a()
    if "--reuse" in sys.argv:                       # rebuild the tables from the stored thermal runs
        b = json.loads((HERE / "thermal_cutoff.json").read_text())["thermal"]
    else:
        b = part_b()
    (HERE / "thermal_cutoff.json").write_text(json.dumps(dict(electrical=a, thermal=b), indent=1))
    f = lambda v: "never" if v is None else f"{v:.0f}"
    L = ["# Rev E3 ECO-4: temperature cut-off at the cell tab", "",
         "Run: `/usr/bin/python3.12 sim/e3/thermal_cutoff.py`. Part A is arithmetic on datasheet limits (TI SLPS593A, ABLIC S-5844A rev 2.7). "
         "Part B is simulation on the grid of `sim/thermal/ring_thermal.py` with assumed material data. Neither is a measurement.", "",
         "## A. Electrical", "",
         "### A1. Drop and loss in Q12 (in series with the cell)", "",
         "Typical = 63 mohm (Vgs 4.5 V, 25 C). Maximum = 92 mohm (Vgs 2.5 V) x 1.15 for 60 C.", "",
         "| Load | mA | Drop typ mV | Drop max mV | Loss max mW |", "|---|---|---|---|---|"]
    for r in a["drop"]:
        L.append(f"| {r['load']} | {r['mA']} | {r['drop_typ_mV']} | {r['drop_max_mV']} | {r['loss_max_mW']} |")
    L += ["", "The protector measures the voltage across Q10 + Q11 only (its VSS pin is on the board side of Q12), so its "
          "trip currents do not move. It sees the cell voltage less the drop above: under-voltage lockout comes at most "
          f"{a['drop'][4]['drop_max_mV']:.0f} mV early during a 250 mA peak, over-voltage at most 1.5 mV late at the 13.5 mA charge current.", "",
          "### A2. Gate drive (Q12 on while U15 is cool)", "",
          "Vgs = cell voltage less the drop of U15's off-state leakage (0.1 uA max) and Q12's gate leakage (25 nA max) in R17 (1 M).", "",
          "| Cell V | Vgs min V | Above the 1.30 V maximum threshold by V |", "|---|---|---|"]
    for g in a["gate"]:
        L.append(f"| {g['cell_V']} | {g['vgs_min_V']} | {g['over_vth_max_V']} |")
    t, fl, sb = a["tripped"], a["filter"], a["standby"]
    L += ["", "Vgs never passes 4.43 V (protector over-voltage level) against a rating of 8 V. Drain to source sees at most the cell "
          "voltage against 12 V.", "",
          "### A3. Tripped state", "",
          f"U15 pulls the gate to the cell '-' through its open-drain output: {t['pullup_uA']} uA in R17, about {t['gate_low_mV']} mV at the gate "
          f"(datasheet: 0.5 V max at 0.5 mA). Q12's lowest threshold at 85 C is about {t['vth_min_85C_V']} V, so the margin is {t['margin_V']} V. "
          "Charge current still flows through the body diode (0.71 V typ, 1.0 V max), so a cell that tripped the cut-off can be charged "
          "back. With the diode in the path the protector reads 0.7 V more than the cell and may stop the charge early; the charger's "
          "own thermistor window (45 C) is below the release temperature in any case.", "",
          "### A4. Supply filter and standby drain", "",
          f"R18 x C54 = {fl['tau_ms']} ms against motor steps of up to about {fl['motor_step_mV']} mV on an aged cell (the datasheet warns that fast supply steps "
          f"can upset the switch). R18 costs {fl['drop_mV']} mV. Standby drain {sb['uA_typ']} uA typ, {sb['uA_max']} uA max, "
          f"that is at most {sb['mAh_per_year_max']} mAh per year on the shelf; in use it is under 1 % of the ring's average current.", "",
          "## B. Thermal: resistive fault below the protector trip, with and without the cut-off", "",
          "Fault = a resistive path on the board that draws the stated power from the cell until the cell is empty (103 mWh). "
          "Surface = inner face on the finger (worn, skin 34 C, air 35 C) or the hotter of both faces (not worn, air 25 C). "
          "U15 exists with 50, 55 and 60 C trip points in the same package (S-5844A50DB / 55DB / 60DB, each +-2.5 C, release 10 C lower); "
          "every column uses the part at its highest trip temperature. Contact limits for metal (ISO 13732-1): 51 C 1 min, 48 C 10 min, 43 C 8 h. "
          "Each cell of the table: surface peak / cell peak in C, then seconds above 51 C.", "",
          "| Worn | Fault at | W | Tab peak C, no cut-off | No cut-off | 60 C part | 55 C part | 50 C part |",
          "|---|---|---|---|---|---|---|---|"]
    c = lambda d: f"{d['surface_peak_C']} / {d['cell_peak_C']}, {d['s_over_51']} s" + ("" if d.get("trips", 1) else " (never opens)")
    for r in b:
        L.append(f"| {'yes' if r['worn'] else 'no'} | {r['place']} | {r['fault_W']} | {r['none']['tab_peak_C']} | {c(r['none'])} | "
                 + " | ".join(c(r["part_" + v]) for v in ("60", "55", "50")) + " |")
    L += ["", "### Summary per part", "",
          "| Part | Cases where it opens (of %d) | Hottest cell point C | Hottest surface, worn C | Hottest surface, not worn C | Longest time above 51 C, worn s |" % len(b),
          "|---|---|---|---|---|---|"]
    def summ(key):
        rs = [r[key] for r in b]
        w = [r[key] for r in b if r["worn"]]; o = [r[key] for r in b if not r["worn"]]
        return (sum(1 for x in rs if x.get("trips", 0)), max(x["cell_peak_C"] for x in rs), max(x["surface_peak_C"] for x in w),
                max(x["surface_peak_C"] for x in o), max(x["s_over_51"] for x in w))
    for label, key in (("none", "none"), ("60 C", "part_60"), ("55 C", "part_55"), ("50 C", "part_50")):
        n, cp, sw, so, t51 = summ(key)
        L.append(f"| {label} | {n if key != 'none' else '-'} | {cp} | {sw} | {so} | {t51} |")
    L += ["", "## Reading", "",
          "- What it does: it holds the tab, and the cell next to it, near the trip temperature. For a fault in the tab zone off the finger the "
          "cell peaks at 54 to 60 C instead of 62 to 115 C. Over all 48 cases the hottest point of the cell drops from 115 C to 92, 87 or 82 C (60, 55, 50 C part).",
          "- What it does not do: the cell is 30 mm long and the sensor is at one end. A fault at the far end (motor end, under the middle of the cell) "
          "still heats that end of the cell to 70 to 92 C off the finger before the tab reaches the trip point.",
          "- On the finger the skin takes the heat away so well that the tab stays cool while the spot at the fault is hot. Only a fault in or next to "
          "the tab zone opens the cut-off there; for the SoC, PMIC and motor end the inner face reaches 58 to 76 C exactly as without it. "
          "For those the firmware alarm on the skin sensor and the trip assist remain the only response, and neither is guaranteed. "
          "The cut-off lowers the risk to the cell; it does not make the ring safe to wear with a board fault. Wearable use waits for bench fault tests.",
          "- Where it opens, the fault lasts longer at a lower temperature (it cycles), so the time above 51 C can go up while the peak goes down.",
          "- More sensors of the same type can share the gate net (open-drain outputs in parallel). Two more, at the middle and the far end of the "
          "cell, would cover the cell's length. That needs two tracks under the cell and is a layout change beyond the tab zone; it was not done.",
          "- The lower the trip point, the more worn cases it covers and the closer it sits to normal operation. Hottest simulated normal state: "
          "42.5 C at the cell while charging in 35 C air (sim/thermal). The 50 C part can open at 47.5 C (5 K above that) and its release point can be "
          f"as low as 37.5 C, close to a ring worn in hot weather. The 55 C part opens at 52.5 C at the earliest and releases at 42.5 C at the lowest. "
          f"Fitted: {VARIANTS[FITTED]} ({FITTED} C). The other two drop in without any board change.",
          "- While a fault stays, the cut-off cycles between its release and trip temperatures until the cell is empty. It limits temperature; it does not latch.",
          "- It cannot stop heat that comes from inside the cell (internal short). It also disconnects the ring whenever the tab is above "
          "its trip point for any reason (a hot car), and reconnects by itself about 10 C lower.",
          "- Not modelled: the 0.4 mm part's own lag to the tab copper (a few seconds), contact resistance of the tab weld, three-dimensional heat flow across the 7 mm width.", ""]
    (HERE / "thermal_cutoff.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[-12:]))


if __name__ == "__main__":
    main()
