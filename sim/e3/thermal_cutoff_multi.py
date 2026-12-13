#!/usr/bin/env python3
"""Proposal study (13 Dec 2026, not built): more S-5844 temperature switches on the ECO-4 gate net.

ECO-4 has one switch (U15) at the cell tab. On a finger the skin cools the tab, so a sub-threshold
fault at the SoC, PMIC or motor end, or under the middle of the cell, heats the inner face to 57-72 C
without the cut-off opening (sim/e3/thermal_cutoff.md). The S-5844 output is open drain and active
low, so more switches can sit on the same gate net TCO_G (wired OR): Q12 opens when any one of them
is hot, and closes when all of them are 10 C below trip.

Placements compared (same grid and fault model as thermal_cutoff.py part B, worn, 35 C ambient):
  E4    tab only (as built in ECO-4)
  ISL   tab + PMIC island (x 16.1) + SoC island (x 2.5): only on existing islands, nothing under the cell
  CELL  tab + under the cell at x 43 and x 56 (the first idea; breaks the "nothing soldered under the
        cell" rule from the bend FEA, so it needs a stiffened or flat spot there)
  ALL   ISL + CELL
  ALL6  ALL + charger and protector island (x 20.5)
each with the 55 C part (worst case 57.5 C) and the 50 C part (52.5 C).
Simulation on assumed material data. Writes sim/e3/thermal_cutoff_multi.json and .md.

    python3 sim/e3/thermal_cutoff_multi.py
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
import thermal_cutoff as TC  # noqa: E402
from thermal_e3 import CELL_J, at, cell_T, model  # noqa: E402

LAYOUTS = {"E4": [28.4e-3], "ISL": [28.4e-3, 16.1e-3, 2.5e-3], "CELL": [28.4e-3, 43.0e-3, 56.0e-3],
           "ALL": [28.4e-3, 16.1e-3, 2.5e-3, 43.0e-3, 56.0e-3],
           "ALL6": [28.4e-3, 16.1e-3, 2.5e-3, 20.5e-3, 43.0e-3, 56.0e-3]}
TRIPS = {"55": 57.5, "50": 52.5}
POWERS = (0.5, 1.0, 1.5)


def run(m, lu, C, T0, q0, place, p, sensors, trip, amb=35.0):
    qf = q0.copy()
    RT.place(qf, m["dr"], m["kinds"], m["xc"], 1, place, p)
    T = T0.copy()
    dt, t, energy, closed, tail = 0.5, 0.0, CELL_J, True, 0.0
    pk_in = pk_cell = -1e9
    over51 = 0.0
    first = None
    while t < TC.T_END and tail < 300.0:
        feeding = closed and energy > 0
        T = lu.solve(C / dt * T + (qf if feeding else q0).ravel() + m["b"] + m["amb"] * amb)
        t += dt
        if feeding:
            energy -= p * dt
        if energy <= 0:
            tail += dt
        Tm = T.reshape(m["nr"], RT.NX)
        ts = [at(m, Tm, 1, x) for x in sensors]
        if closed and max(ts) >= trip:
            closed = False
            first = first if first is not None else t
        elif not closed and max(ts) <= trip - TC.U15["hyst"]:
            closed = True
        tin = float(Tm[0].max())
        pk_in, pk_cell = max(pk_in, tin), max(pk_cell, cell_T(m, Tm)[1])
        if tin > 51:
            over51 += dt
    return dict(inner_peak_C=round(pk_in, 1), cell_peak_C=round(pk_cell, 1), first_trip_s=first, s_over_51=round(over51))


def main():
    m = model(12.0, worn=True)
    C = (m["cap"] * (m["dr"][:, None] * m["dx"] * RT.W)).ravel()
    q0 = np.zeros((m["nr"], RT.NX))
    RT.place(q0, m["dr"], m["kinds"], m["xc"], 1, None, 5e-3)
    T0 = spl.spsolve(m["A"], q0.ravel() + m["b"] + m["amb"] * 35.0)
    lu = spl.splu((sp.diags(C / 0.5) + m["A"]).tocsc())
    rows = []
    for name, xr in TC.PLACES:
        for p in POWERS:
            r = dict(place=name, fault_W=p)
            for lay, xs in LAYOUTS.items():
                for tn, trip in TRIPS.items():
                    r[f"{lay}_{tn}"] = run(m, lu, C, T0, q0, xr, p, xs, trip)
            rows.append(r)
            print(f"{name:36s} {p} W  " + "  ".join(f"{k} {v['inner_peak_C']}" for k, v in r.items() if isinstance(v, dict)), flush=True)
    worst = {k: max(r[k]["inner_peak_C"] for r in rows) for k in rows[0] if isinstance(rows[0][k], dict)}
    (HERE / "thermal_cutoff_multi.json").write_text(json.dumps(dict(rows=rows, worst_inner_peak_C=worst), indent=1))
    L = ["# Proposal study: more temperature switches on the ECO-4 gate net (simulation, not built)", "",
         "Run: `python3 sim/e3/thermal_cutoff_multi.py`. Worn, 35 C ambient, size " + str(RT.SIZE) + ", 3.2 mm band. "
         "Peak inner-face temperature in C (time above 51 C in s). Layouts: E4 = tab only (built); ISL = tab + PMIC island "
         "x 16.1 + SoC island x 2.5 (nothing under the cell); CELL = tab + x 43 + x 56 under the cell; ALL = both; ALL6 = ALL + charger island x 20.5. "
         "Trip at the worst tolerance: 55 C part 57.5 C, 50 C part 52.5 C.", "",
         "| Fault place | W | " + " | ".join(k.replace("_", " ") for k in worst) + " |",
         "|---|---|" + "---|" * len(worst)]
    for r in rows:
        L.append(f"| {r['place']} | {r['fault_W']} | " + " | ".join(
            f"{r[k]['inner_peak_C']} ({r[k]['s_over_51']} s)" for k in worst) + " |")
    L += ["", "Worst inner-face peak over all fault places and powers: " + ", ".join(f"{k.replace('_', ' ')} {v} C" for k, v in worst.items()), ""]
    (HERE / "thermal_cutoff_multi.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[-2:]))


if __name__ == "__main__":
    main()
