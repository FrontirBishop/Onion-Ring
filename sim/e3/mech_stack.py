#!/usr/bin/env python3
"""Rev E3 tolerance stack for the one board that will be fabricated (64.0 x 7.0 mm strip).

The nominal CAD check (mech/ring_cad.py) passes sizes 9 to 13 with the 27 mAh cell, with 83 um of
arc and 37 um of radial room at size 9. This asks what is left once parts vary. Monte Carlo over:

  arc (around the ring, at the board's mid radius)
    board length to the motor notch 58.9 +-0.10 (flex outline), cell start 27.6 +-0.20 (placement on
    the tab lands), cell length 30.5 +0.5/-0.5 (maker's drawing not available: assumed),
    motor 6.0 +-0.10, motor placed 0.2 +-0.1 clear of the cell end, closing gap needed 0.5,
    shell inner diameter +-0.03.
  radial (through the band)
    finger side: the MAX30208 (0.75 +0.05) sits flush in a window, every other part (0.60 max) gets
    0.10 +-0.03 of resin cover, so the layer is the larger of the two; board 0.253 +-0.025,
    adhesive 2 x 0.03 +-0.01, cell 1.60 +0.10/-0.05 fresh, plus swelling 0 to 8 % over life,
    shell wall 0.30 +-0.02.
  width
    board 7.0 +-0.10 and cell 7.0 +0.2/-0.2 inside 8.0 - 2 x 0.30 +-0.03.

None of these tolerances are from the cell or shell maker; they are typical figures and are the
inputs to replace. Output: share of builds that fit, per size, band thickness and cell.
The board outline does not depend on band thickness, so a thicker shell does not need a new board.
"""
import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SIZES = {9: 18.9, 10: 19.8, 11: 20.6, 12: 21.4, 13: 22.2}
CELLS = {"GRP1607030 27 mAh": dict(L=30.5, T=1.60, W=7.0), "GRP1507025 19 mAh": dict(L=25.27, T=1.50, W=7.0)}
N = 200000
rng = np.random.default_rng(7)
u = lambda lo, hi: rng.uniform(lo, hi, N)


def run(size, band_t, cell, swell):
    c = CELLS[cell]
    dia = SIZES[size] + u(-0.03, 0.03)
    inner = np.maximum(0.75 + u(0, 0.05), 0.60 + 0.10 + u(-0.03, 0.03))
    board = 0.253 + u(-0.025, 0.025)
    psa = 0.03 + u(-0.01, 0.01) + 0.03 + u(-0.01, 0.01)
    cell_t = (c["T"] + u(-0.05, 0.10)) * (1 + (u(0, 0.08) if swell else 0))
    wall = 0.30 + u(-0.02, 0.02)
    radial = band_t - (inner + board + psa + cell_t + wall)
    r_mid = dia / 2 + inner + board / 2
    cell_end = 27.6 + u(-0.2, 0.2) + c["L"] + u(-0.5, 0.5)
    motor_start = np.maximum(58.9 + u(-0.1, 0.1) - 0.9, cell_end + 0.2 + u(-0.1, 0.1))   # notch lets it sit 0.9 mm inboard
    need = motor_start + 6.0 + u(-0.1, 0.1) + 0.5
    arc = 2 * math.pi * r_mid - need
    side_board = (8.0 - 0.6 + u(-0.03, 0.03) - (7.0 + u(-0.1, 0.1))) / 2
    side_cell = (8.0 - 0.6 + u(-0.03, 0.03) - (c["W"] + u(-0.2, 0.2))) / 2
    ok = (radial >= 0) & (arc >= 0) & (side_board >= 0.05) & (side_cell >= 0.05)
    return dict(size=size, band_t=band_t, cell=cell, swelling=swell, fit_pct=round(100 * ok.mean(), 1),
                radial_p1_um=round(float(np.percentile(radial, 1)) * 1000), radial_p50_um=round(float(np.median(radial)) * 1000),
                arc_p1_mm=round(float(np.percentile(arc, 1)), 2), side_cell_p1_mm=round(float(np.percentile(side_cell, 1)), 3))


def main():
    rows = [run(s, t, c, sw) for c in CELLS for t in (3.0, 3.2) for sw in (False, True) for s in SIZES]
    (HERE / "mech_stack.json").write_text(json.dumps(rows, indent=1))
    md = ["# Rev E3 tolerance stack (Monte Carlo, assumed tolerances)", "", "Run: `python3 sim/e3/mech_stack.py`. Inputs and their status are in the script header.", "",
          "| Cell | Band mm | Swelling | Size | Builds that fit % | Radial room, 1st pct um | Radial room, median um | Arc room, 1st pct mm | Cell side gap, 1st pct mm |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['cell']} | {r['band_t']} | {'0 to 8 %' if r['swelling'] else 'none'} | {r['size']} | {r['fit_pct']} | {r['radial_p1_um']} | "
                  f"{r['radial_p50_um']} | {r['arc_p1_mm']} | {r['side_cell_p1_mm']} |")
    (HERE / "mech_stack.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
