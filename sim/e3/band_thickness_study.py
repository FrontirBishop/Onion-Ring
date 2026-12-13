#!/usr/bin/env python3
"""Study only (no design change): what sets the band thickness, and what removing the motor changes.

Same Monte Carlo and the same fit rule as mech_stack.py (radial >= 0, arc >= 0, side gaps >= 0.05).
The band thickness is swept in 0.01 mm steps; "minimum" = thinnest band where at least 97 % of builds
fit with 0 to 8 % cell swelling (the 3.2 mm decision gave 97.4 %), and also where 99.9 % fit.
Without the motor the arc only has to hold the board (58.9) or the cell end, plus the 0.5 closing gap.
Run: python3 sim/e3/band_thickness_study.py
"""
import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SIZES = {6: 16.5, 7: 17.3, 8: 18.1, 9: 18.9, 10: 19.8, 11: 20.6, 12: 21.4, 13: 22.2}
CELLS = {"27 mAh": dict(L=30.5, T=1.60), "19 mAh": dict(L=25.27, T=1.50)}
N = 200000


def sample(cell, motor, seed=7):
    rng = np.random.default_rng(seed)
    u = lambda lo, hi: rng.uniform(lo, hi, N)
    c = CELLS[cell]
    inner = np.maximum(0.75 + u(0, 0.05), 0.60 + 0.10 + u(-0.03, 0.03))
    board = 0.253 + u(-0.025, 0.025)
    psa = 0.03 + u(-0.01, 0.01) + 0.03 + u(-0.01, 0.01)
    cell_t = (c["T"] + u(-0.05, 0.10)) * (1 + u(0, 0.08))
    wall = 0.30 + u(-0.02, 0.02)
    stack = inner + board + psa + cell_t + wall
    cell_end = 27.6 + u(-0.2, 0.2) + c["L"] + u(-0.5, 0.5)
    board_end = 58.9 + u(-0.1, 0.1)
    if motor:
        need = np.maximum(board_end - 0.9, cell_end + 0.2 + u(-0.1, 0.1)) + 6.0 + u(-0.1, 0.1) + 0.5
    else:
        need = np.maximum(board_end, cell_end) + 0.5
    dtol = u(-0.03, 0.03)
    return stack, need, inner + board / 2, dtol


def main():
    out = []
    for name, cell, motor in (("As designed (27 mAh, motor)", "27 mAh", True), ("No motor, 27 mAh", "27 mAh", False),
                              ("No motor, 19 mAh", "19 mAh", False), ("Motor, 19 mAh", "19 mAh", True)):
        stack, need, roff, dtol = sample(cell, motor)
        t97 = math.ceil(float(np.percentile(stack, 97)) * 100) / 100
        t999 = math.ceil(float(np.percentile(stack, 99.9)) * 100) / 100
        arc = {s: round(100 * float(((2 * math.pi * ((d + dtol) / 2 + roff)) >= need).mean()), 1) for s, d in SIZES.items()}
        smallest = min((s for s, p in arc.items() if p >= 99.9), default=None)
        out.append(dict(case=name, stack_median_mm=round(float(np.median(stack)), 3), min_band_97_mm=t97, min_band_999_mm=t999,
                        arc_need_median_mm=round(float(np.median(need)), 2), arc_fit_pct_by_size=arc, smallest_size=smallest))
    (HERE / "band_thickness_study.json").write_text(json.dumps(out, indent=1))
    md = ["# Band thickness study (no design change)", "", "Run: `python3 sim/e3/band_thickness_study.py`. Tolerances are the assumed ones of mech_stack.py.", "",
          "Nominal radial stack, 27 mAh: sensor/resin layer 0.75, board 0.253, adhesive 0.06, cell 1.60, shell wall 0.30 = 2.963 mm.",
          "The motor (2.0 mm thick) sits beside the board end in the arc, not under or over the cell, so it is not in this sum.", "",
          "| Case | Stack median mm | Thinnest band, 97 % fit with swelling | Thinnest band, 99.9 % | Arc needed mm | Smallest ring size (99.9 % arc fit) |", "|---|---|---|---|---|---|"]
    for r in out:
        md.append(f"| {r['case']} | {r['stack_median_mm']} | {r['min_band_97_mm']} | {r['min_band_999_mm']} | {r['arc_need_median_mm']} | {r['smallest_size']} |")
    md += ["", "Arc fit % by size: " + "; ".join(f"{r['case']}: {r['arc_fit_pct_by_size']}" for r in out)]
    (HERE / "band_thickness_study.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
