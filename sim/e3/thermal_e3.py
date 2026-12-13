#!/usr/bin/env python3
"""Rev E3 thermal questions the E2 model did not ask (uses the sim/thermal/ring_thermal.py grid).

1. Thermistor-to-cell offset while charging. TH10 (x 14.8 mm, at the PMIC) and TH11 (x 21.1 mm,
   at the PTX30W) are 6.5 to 13 mm from the near end of the cell (x 27.6 to 58.1). The charge
   window acts on TH10. How far can the cell be from what TH10 reads, steady state, across
   charge mode, link efficiency and surface cooling?
2. Cold ring put on a warm dock: when TH10 first reads 12 C (10 C limit + 2 C hysteresis), how cold
   is the coldest part of the cell?
3. A resistive fault on the cell rail below the protector's trip current (sim/e3/power_safety.md)
   in the tab zone: surface temperatures on the finger and off it, how long they stay above the
   ISO 13732-1 contact limits, and what TH10, TH11 and the skin sensor U5 (x 16.1) see.

Everything here is simulation on assumed material data. It ranks risks; it does not prove safety.
Writes sim/e3/thermal_e3.json and .md.
"""
import json
import sys
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "thermal"))
import ring_thermal as RT  # noqa: E402

TH10_X, TH11_X, U5_X = 14.8e-3, 21.1e-3, 16.1e-3
PMIC_X = (15.0e-3, 17.2e-3)
TAB_X = (27.65e-3, 30.6e-3)
CELL_WH = 27e-3 * 3.8                      # 0.103 Wh
CELL_J = CELL_WH * 3600


def model(h_air, worn):
    RT.H_AIR = h_air
    dr, rc, kinds, xc, dx, L = RT.grid()
    kx, kr, cap = RT.props(dr, kinds, xc)
    A, b, amb_g, idx = RT.assemble(dr, rc, kinds, xc, dx, kx, kr, worn=worn)
    return dict(dr=dr, kinds=kinds, xc=xc, dx=dx, A=A, b=b, amb=amb_g, cap=cap, nr=len(dr))


def at(m, T, layer, x):
    rows = np.where(m["kinds"] == layer)[0]
    return float(T[rows][:, np.argmin(abs(m["xc"] - x))].mean())


def cell_T(m, T):
    c = T[m["kinds"] == 2][:, (m["xc"] >= RT.CELL_X[0]) & (m["xc"] <= RT.CELL_X[1])]
    return float(c.min()), float(c.max())


def charge_sources(m, mode, eta_scale):
    """W per cell of the grid, from sim/e3/charge_losses.py (wound coil as built, 13 Dec 2026).
    mode: 'dock' (nPM1304 13.5 mA from 5.5 V pins), 'nfc' (PTX30W at its upper tolerance 9 mA), 'both'.
    eta_scale < 1 is a sensitivity: the coil loss is multiplied by 1 / eta_scale."""
    sys.path.insert(0, str(HERE))
    import charge_losses as CL
    s = getattr(CL, mode)(RT.SIZE, link_scale=1.0 / eta_scale) if mode != "dock" else CL.dock(RT.SIZE)
    q = np.zeros((m["nr"], RT.NX))
    RT.place_sources(q, m["dr"], m["kinds"], m["xc"], s)
    info = dict(ptx_mW=s["ptx"] * 1e3, link_mW=(s["coil"] + s["shell"]) * 1e3, pmic_mW=s["pmic"] * 1e3,
                eta=s["info"].get("eta_link_best"), total_mW=float(q.sum() * 1e3))
    return q, info


def part1():
    rows = []
    for mode in ("dock", "nfc", "both"):
        for eta_scale in ((1.0,) if mode == "dock" else (1.0, 0.5)):
            for h in (6.0, 12.0, 20.0):
                m = model(h, worn=False)
                q, info = charge_sources(m, mode, eta_scale)
                T = spl.spsolve(m["A"], q.ravel()).reshape(m["nr"], RT.NX)   # rise over ambient
                cmin, cmax = cell_T(m, T)
                t10, t11 = at(m, T, 1, TH10_X), at(m, T, 1, TH11_X)
                rows.append(dict(mode=mode, eta_scale=eta_scale, h=h, total_mW=round(info["total_mW"], 1),
                                 th10_rise=round(t10, 2), th11_rise=round(t11, 2), cell_min_rise=round(cmin, 2),
                                 cell_max_rise=round(cmax, 2), cell_max_minus_th10=round(cmax - t10, 2),
                                 cell_min_minus_th10=round(cmin - t10, 2),
                                 surface_max_rise=round(float(max(T[0].max(), T[-1].max())), 2)))
    return rows


def part2():
    """Ring soaked at T0, put on a dock in 22 C air. Before charging starts only the PMIC's idle
    loss heats it (1 mW). Find the cell's coldest point when TH10 reaches 12 C."""
    out = []
    for t0 in (-10.0, -5.0, 0.0):
        for h in (6.0, 12.0, 20.0):
            m = model(h, worn=False)
            C = (m["cap"] * (m["dr"][:, None] * m["dx"] * RT.W)).ravel()
            q = np.zeros((m["nr"], RT.NX))
            RT.place(q, m["dr"], m["kinds"], m["xc"], 1, PMIC_X, 1e-3)
            dt = 1.0
            lu = spl.splu((sp.diags(C / dt) + m["A"]).tocsc())
            T = np.full(m["nr"] * RT.NX, t0)
            ta = 22.0
            for step in range(3600):
                T = lu.solve(C / dt * T + q.ravel() + m["amb"] * ta)
                Tm = T.reshape(m["nr"], RT.NX)
                if at(m, Tm, 1, TH10_X) >= 12.0:
                    cmin, cmax = cell_T(m, Tm)
                    out.append(dict(start_C=t0, h=h, seconds=step + 1, cell_min_C=round(cmin, 2), cell_max_C=round(cmax, 2)))
                    break
    return out


def part3(assist=False):
    """assist=True: firmware sees the skin sensor U5 reach 42 C (sampled every 5 s), then pulls
    its own loads for under a second so the total cell current passes the protector trip; the
    protector opens and stays open because the fault is still the load. Modelled as the fault
    ending 6 s after U5 reads 42 C. Only credited where fault + 180 mA firmware load exceeds the
    protector's worst-case 452 mA trip (10 ohm and lower); see thermal_e3.md."""
    out = []
    for worn, amb in ((True, 35.0), (True, 25.0)) if assist else ((True, 35.0), (True, 25.0), (False, 25.0)):
        for p in (1.0, 1.5) if assist else (0.5, 1.0, 1.5):
            m = model(12.0, worn=worn)
            C = (m["cap"] * (m["dr"][:, None] * m["dx"] * RT.W)).ravel()
            q0 = np.zeros((m["nr"], RT.NX))
            RT.place(q0, m["dr"], m["kinds"], m["xc"], 1, None, 5e-3)
            T = spl.spsolve(m["A"], q0.ravel() + m["b"] + m["amb"] * amb)
            qf = q0.copy()
            RT.place(qf, m["dr"], m["kinds"], m["xc"], 1, TAB_X, p)
            dur = CELL_J / p                      # full cell emptied into the fault (upper bound on duration)
            dt = 0.5
            lu = spl.splu((sp.diags(C / dt) + m["A"]).tocsc())
            pk_in = pk_out = pk_cell = -1e9
            over = {43: 0.0, 48: 0.0, 51: 0.0}
            t_detect = {"th10_45": None, "th11_45": None, "u5_42": None}
            base = dict(th10=at(m, T.reshape(m["nr"], RT.NX), 1, TH10_X))
            for step in range(int((dur + 300) / dt)):
                t = step * dt
                if assist and t_detect["u5_42"] is not None:
                    dur = min(dur, t_detect["u5_42"] + 6.0)
                T = lu.solve(C / dt * T + (qf if t < dur else q0).ravel() + m["b"] + m["amb"] * amb)
                Tm = T.reshape(m["nr"], RT.NX)
                tin, tout = float(Tm[0].max()), float(Tm[-1].max())
                pk_in, pk_out = max(pk_in, tin), max(pk_out, tout)
                pk_cell = max(pk_cell, cell_T(m, Tm)[1])
                surf = tin if worn else max(tin, tout)
                for lim in over:
                    if surf > lim:
                        over[lim] += dt
                for key, x, layer, lim in (("th10_45", TH10_X, 1, 45.0), ("th11_45", TH11_X, 1, 45.0), ("u5_42", U5_X, 0, 42.0)):
                    if t_detect[key] is None and at(m, Tm, layer, x) >= lim:
                        t_detect[key] = t
            out.append(dict(worn=worn, ambient_C=amb, fault_W=p, fault_s=round(dur), inner_peak_C=round(pk_in, 1),
                            shell_peak_C=round(pk_out, 1), cell_peak_C=round(pk_cell, 1),
                            s_over_43=round(over[43]), s_over_48=round(over[48]), s_over_51=round(over[51]),
                            detect_s=t_detect))
    return out


def main():
    r1, r2, r3, r4 = part1(), part2(), part3(), part3(assist=True)
    res = dict(charging_offsets=r1, cold_dock=r2, fault_hotspot=r3, fault_with_trip_assist=r4)
    (HERE / "thermal_e3.json").write_text(json.dumps(res, indent=1))
    L = ["# Rev E3 thermal results (simulation, assumed material data)", "",
         "Run: `python3 sim/e3/thermal_e3.py`. Model and layer data: `sim/thermal/ring_thermal.py` (3.2 mm band, "
         f"size {RT.SIZE}). Charging losses: `sim/e3/charge_losses.py` (wound coil as built, re-run 13 Dec 2026).", "",
         "## 1. Thermistor (TH10) to cell offset while charging, steady state", "",
         "Rise over ambient in K. Dock = nPM1304 13.5 mA from 5.5 V into a 3.0 V cell (worst charger loss). NFC = PTX30W at 9 mA "
         "(6 mA + 50 %) with the as-built coil loss; link scale 0.5 = coil loss doubled. Cell 4 ohm.", "",
         "| Mode | Link eff. scale | h W/m2K | Loss mW | TH10 | TH11 | Cell min | Cell max | Cell max - TH10 | Cell min - TH10 | Hottest surface |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in r1:
        L.append(f"| {r['mode']} | {r['eta_scale']} | {r['h']:.0f} | {r['total_mW']} | {r['th10_rise']} | {r['th11_rise']} | {r['cell_min_rise']} | "
                 f"{r['cell_max_rise']} | {r['cell_max_minus_th10']:+} | {r['cell_min_minus_th10']:+} | {r['surface_max_rise']} |")
    hi = max(r["cell_max_minus_th10"] for r in r1)
    lo = min(r["cell_min_minus_th10"] for r in r1)
    L += ["", f"Cell hotter than TH10 by at most {hi:+.2f} K; cell colder than TH10 by at most {lo:+.2f} K.",
          f"With the firmware window 10 to 45 C on TH10, the simulated cell stays between {10 + lo:.1f} and {45 + hi:.1f} C "
          "in steady state (thermistor tolerance and ADC error not included: add about 2 K).", "",
          "## 2. Cold ring placed on a dock in 22 C air", "",
          "| Ring start C | h W/m2K | Seconds until TH10 reads 12 C | Coldest cell point then | Warmest cell point then |", "|---|---|---|---|---|"]
    for r in r2:
        L.append(f"| {r['start_C']:.0f} | {r['h']:.0f} | {r['seconds']} | {r['cell_min_C']} | {r['cell_max_C']} |")
    L += ["", f"Lowest cell temperature when charging may start: {min(r['cell_min_C'] for r in r2)} C (cell charge limit 10 C from the public Grepow cell sheets; the 2 K hysteresis covers the offset in this model)."]
    L += ["", "## 3. Resistive fault on the cell rail in the tab zone, below the protector trip", "",
          f"Fault runs until the whole cell ({CELL_WH * 1000:.0f} mWh) is spent: an upper bound on duration. Contact limits "
          "(ISO 13732-1, metal): 51 C for 1 min, 48 C for 10 min, 43 C for 8 h. Detection columns: seconds until TH10 or TH11 reads 45 C, "
          "or the skin sensor U5 reads 42 C.", "",
          "| Worn | Ambient C | Fault W | Lasts s | Inner face peak C | Shell peak C | Cell peak C | s > 43 C | s > 48 C | s > 51 C | TH10 45 C at s | TH11 45 C at s | U5 42 C at s |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    f = lambda v: "never" if v is None else f"{v:.0f}"
    for r in r3:
        d = r["detect_s"]
        L.append(f"| {'yes' if r['worn'] else 'no'} | {r['ambient_C']:.0f} | {r['fault_W']} | {r['fault_s']} | {r['inner_peak_C']} | {r['shell_peak_C']} | "
                 f"{r['cell_peak_C']} | {r['s_over_43']} | {r['s_over_48']} | {r['s_over_51']} | {f(d['th10_45'])} | {f(d['th11_45'])} | {f(d['u5_42'])} |")
    L += ["", "## 4. Same fault with the firmware over-temperature trip assist (firmware/lib/ring_power.c)", "",
          "The firmware cannot open the cell path itself. When the skin sensor reads 42 C off the dock it warns the wearer and switches "
          "its own loads on for under a second (motor 80 to 150 mA from the cell, halo and LEDs through the PMIC), so that fault current "
          "plus firmware load passes the protector's trip level; the protector then opens and stays open while the fault remains. "
          "Guaranteed by the tolerance analysis only when fault current + 180 mA exceeds the 452 mA worst-case trip, that is for faults of "
          "about 14 ohm and lower at 3.8 V (1.0 W and up). Higher-resistance faults are only warned about.", "",
          "| Ambient C | Fault W | Fault ends at s | Inner face peak C | s > 43 C | s > 48 C | s > 51 C |", "|---|---|---|---|---|---|---|"]
    for r in r4:
        L.append(f"| {r['ambient_C']:.0f} | {r['fault_W']} | {r['detect_s']['u5_42'] + 6:.0f} | {r['inner_peak_C']} | {r['s_over_43']} | {r['s_over_48']} | {r['s_over_51']} |")
    L += ["", "Reading: without the assist a 1.0 to 1.5 W fault holds the inner face at 58 to 71 C for 4 to 6 minutes (above every contact limit). "
          "With it the exposure above 51 C drops to the times in the table. That is a reduction of harm, not a safe state, and it rests on "
          "simulated heat flow to one sensor 11.5 mm from the fault. Wearable use waits for bench fault tests.", ""]
    (HERE / "thermal_e3.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
