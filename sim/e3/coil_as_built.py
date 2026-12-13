#!/usr/bin/env python3
"""Rev E3 charging coil as it will be wound: the real wire path of hardware/ring/coil_lane.py, with the
copper of the board and the foil of the cell next to it (FastHenry, simulation only).

coil_design.py used an ideal circular winding and left out the board copper. Here:
  path    the 3 turns follow coil_lane.PATH (edge lane at island 1 and round U5, the rest at y 4.6)
  board   the board planes as one open copper sheet (two 18 um layers), 7 mm wide, 58.9 mm long,
          0.2 mm from the wire, meshed so that eddy currents can circulate
  cell    the pouch cell as one aluminium sheet (0.08 mm, both pouch walls) on the shell side
Both sheets are open strips (not closed turns); they cannot short the coil but they lower L and Q.
Assumptions, not vendor data: sheet thicknesses, distances, a coarse 0.35 mm mesh.

    /usr/bin/python3.12 sim/e3/coil_as_built.py
Writes coil_as_built.json / .md with L, Q, k and the tuning capacitor per size.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "hardware" / "ring"))
import coil_design as D  # noqa: E402
import coil_lane as LANE  # noqa: E402

SIG_AL = 3.5e4
F_TUNE = 14.0e6           # Renesas: tune the listener above 13.56 MHz when coupling is strong
C_FIXED = (8.0, 20.0)     # pF, PTX30W RF input plus tracks and pads: assumed range, to be measured
E24 = [270, 300, 330, 360, 390, 430, 470, 510, 560, 620, 680]


def sheet(d, r, x0, x1, r_ref, z0, z1, t, sigma, pitch_z=0.35, pitch_x=1.2):
    nz = int(round((z1 - z0) / pitch_z))
    zs = [z0 + (k + 0.5) * (z1 - z0) / nz for k in range(nz)]
    nx = max(2, int(round((x1 - x0) / pitch_x)))
    th = [(x0 + j * (x1 - x0) / nx) / r_ref for j in range(nx + 1)]
    nodes = [[d.node(r * math.cos(a), r * math.sin(a), z) for a in th] for z in zs]
    wz = (z1 - z0) / nz
    wa = r * (th[1] - th[0])
    for k in range(nz):
        for j in range(nx):
            d.seg(nodes[k][j], nodes[k][j + 1], wz, t, 1, 1, sigma, wx=(0, 0, 1))
    for k in range(nz - 1):
        for j in range(nx + 1):
            d.seg(nodes[k][j], nodes[k + 1][j], wa, t, 1, 1, sigma, wx=(-math.sin(th[j]), math.cos(th[j]), 0))


def build(ring_id, path=True, board=True, cell=True, r_dock=7.8):
    d = D.Deck()
    r_in = ring_id / 2
    r_ref = r_in + 0.875                      # board mid-plane: board x maps to angle x / r_ref
    r_wire = r_in + 0.65                      # wire centre: on the board's finger face
    dock = D.series(d, [D.loop(d, r_dock, (k - 1.5) * 2.0, 0.5, 0.5, 3, 3, gap_deg=6, start_deg=180) for k in range(4)], 0.5)
    x_s = LANE.PATH[0][0]
    th_s = x_s / r_ref
    th_end = LANE.BOARD_X[1] / r_ref
    loops = []
    for i in range(LANE.TURNS):
        nodes = []
        for a in np.linspace(th_s + 0.03, th_s + 2 * math.pi - 0.03, 110):
            aa = a % (2 * math.pi)
            if not path:
                y = 4.6
            elif aa > th_end:
                y = LANE.y_of_x(LANE.BOARD_X[1])              # in the gap the wire keeps the y of the board end
            else:
                y = LANE.y_of_x(min(aa * r_ref, LANE.BOARD_X[1]))
            z = y - 3.5 + LANE.WIRE * (i - (LANE.TURNS - 1) / 2)
            nodes.append(d.node(r_wire * math.cos(a), r_wire * math.sin(a), z))
        for p, q in zip(nodes, nodes[1:]):
            d.seg(p, q, LANE.WIRE, LANE.WIRE, 2, 2)
        loops.append((nodes[0], nodes[-1]))
    ring = D.series(d, loops, LANE.WIRE)
    rs = r_in + D.BAND_T - D.SHELL_T / 2
    for z in np.linspace(-3.5, 3.5, 8):
        D.loop(d, rs, z, 1.0, D.SHELL_T, 1, 3, sigma=D.SIG_TI5, closed=True)
    for zl in (-(D.BAND_W - D.LIP_T) / 2, (D.BAND_W - D.LIP_T) / 2):
        for k in range(3):
            rr = r_in + 0.45 + 0.9 * k
            nodes = [d.node(rr * math.cos(2 * math.pi * i / D.NTH), rr * math.sin(2 * math.pi * i / D.NTH), zl) for i in range(D.NTH)]
            for i in range(D.NTH):
                c = 2 * math.pi * (i + 0.5) / D.NTH
                d.seg(nodes[i], nodes[(i + 1) % D.NTH], 0.9, D.LIP_T, 3, 1, D.SIG_TI5, wx=(math.cos(c), math.sin(c), 0))
    if board:
        sheet(d, r_ref, 0.0, 58.9, r_ref, -3.5, 3.5, 0.036, D.SIG_CU)
    if cell:
        sheet(d, r_ref + 0.125 + 0.85, 27.74, 58.2, r_ref, -3.5, 3.5, 0.08, SIG_AL, pitch_z=0.5, pitch_x=1.5)
    d.lines += [f".external {dock[0]} {dock[1]}", f".external {ring[0]} {ring[1]}", f".freq fmin={D.F:g} fmax={D.F:g} ndec=1", ".end"]
    return "\n".join(d.lines) + "\n"


def tune(L_nH):
    c_tot = 1e12 / ((2 * math.pi * F_TUNE) ** 2 * L_nH * 1e-9)
    c22 = min(E24, key=lambda c: abs(c + sum(C_FIXED) / 2 - c_tot))
    f = [1 / (2 * math.pi * math.sqrt(L_nH * 1e-9 * (c22 * (1 + s * 0.02) + cf) * 1e-12)) / 1e6 for s, cf in ((1, C_FIXED[1]), (-1, C_FIXED[0]))]
    return c_tot, c22, f


def main():
    cases = [(10, dict(path=False, board=False, cell=False), "ideal circle, no board (coil_design.py)"),
             (10, dict(path=True, board=False, cell=False), "real path, no board"),
             (10, dict(path=True, board=True, cell=False), "real path + board copper"),
             (10, dict(path=True, board=True, cell=True), "real path + board + cell"),
             (11, dict(path=True, board=True, cell=True), "real path + board + cell"),
             (12, dict(path=True, board=True, cell=True), "real path + board + cell"),
             (13, dict(path=True, board=True, cell=True), "real path + board + cell"),
             (13, dict(path=True, board=True, cell=True, r_dock=8.9), "real path + board + cell, 8.9 mm dock post")]
    rows = []
    if len(sys.argv) > 2 and sys.argv[1] == "--add":          # run only the given sizes, keep the stored rows
        want = {int(a) for a in sys.argv[2:]}
        rows = [r for r in json.loads((HERE / "coil_as_built.json").read_text())
                if not (r["size"] in want and r["model"] == "real path + board + cell")]
        cases = [c for c in cases if c[0] in want and c[2] == "real path + board + cell"]
    elif len(sys.argv) > 1:
        cases = cases[:int(sys.argv[1])]
    for size, kw, name in cases:
        m = D.metrics(D.run(build(D.SIZES[size], **kw)))
        c_tot, c22, f = tune(m["L_nH"])
        m.update(size=size, model=name, C_total_14MHz_pF=c_tot, C22_pF=c22, f_res_MHz=f)
        rows.append(m)
        print(f"size {size} {name:44s} L {m['L_nH']:5.0f} nH  R {m['R_ohm']:.3f}  Q {m['Q']:4.1f}  k {m['k']:.3f}  eta {m['eta_max']:.0%}  "
              f"C22 {c22} pF -> {f[0]:.2f} to {f[1]:.2f} MHz", flush=True)
    rank = ["ideal circle, no board (coil_design.py)", "real path, no board", "real path + board copper",
            "real path + board + cell", "real path + board + cell, 8.9 mm dock post"]
    rows.sort(key=lambda r: (rank.index(r["model"]) if r["model"] in rank else 9, r["size"]))
    (HERE / "coil_as_built.json").write_text(json.dumps(rows, indent=1))
    md = ["# Rev E3 charging coil as wound (FastHenry, simulation only)", "",
          "Run: `/usr/bin/python3.12 sim/e3/coil_as_built.py`. Wire path from `hardware/ring/coil_lane.py`; board copper and cell foil as open sheets "
          "(assumed thickness and distance, coarse mesh). 3.2 mm band, grade 5 shell with lips.", "",
          "| Size | Model | L nH | R ohm | Q | k | Best link eff. | Coil mA at 3.5 V RMS | Total C for 14.0 MHz pF | C22 fitted pF | Resonance with C22 +-2 % and 8 to 20 pF of chip and track MHz |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['size']} | {r['model']} | {r['L_nH']:.0f} | {r['R_ohm']:.3f} | {r['Q']:.1f} | {r['k']:.3f} | {r['eta_max']:.0%} | {r['I_at_3V5_mA']:.0f} | "
                  f"{r['C_total_14MHz_pF']:.0f} | {r['C22_pF']} | {r['f_res_MHz'][0]:.2f} to {r['f_res_MHz'][1]:.2f} |")
    (HERE / "coil_as_built.md").write_text("\n".join(md) + "\n")


if __name__ == "__main__":
    main()
