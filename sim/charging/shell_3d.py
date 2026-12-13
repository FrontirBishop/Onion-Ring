#!/usr/bin/env python3
"""SUPERSEDED 13 Dec 2026: models the old two-turn printed coil, which rev E3 does not have. The wound
coil L11 is simulated in sim/e3/coil_as_built.py (removed from tools/run_all_checks.sh). Kept for history.

3D check of the NFC charging link inside the titanium shell (FastHenry, 13.56 MHz).

Why not FDTD (openEMS): at 13.56 MHz the wavelength is 22 m and the ring is 25 mm across, so the
problem is magneto-quasi-static. An FDTD run would need ~1e8 time steps per period at 0.1 mm
cells. FastHenry solves the same Maxwell equations in the quasi-static limit (PEEC with skin and
proximity effect through filament meshes) and handles full 3D geometry, which the axisymmetric
model in coax_coupling.py cannot: the slot in the shell and the turn crossover are not
axisymmetric.

Geometry (same numbers as coax_coupling.py):
  - Dock post coil: 4 turns, radius 7.8 mm, 1 mm pitch, 0.5 x 0.5 mm copper.
  - Ring coil: 2 turns, one on each of two flex layers 50 um apart, at ring inner radius + 0.75 mm,
    0.6 mm wide, 18 um copper, with a radial via joining the turns.
  - Titanium shell (grade 2, 0.42 uOhm m): 0.30 mm thick, 8 mm wide, inner radius = ring inner
    radius + 2.7 mm. Meshed as a sheet of filaments, 72 around x 9 across, 3 filaments through
    the thickness (skin depth 0.18 mm). Variants: no shell, closed shell, shell with a 1 mm
    resin-filled slot across its width.
Outputs per ring size and shell: ring coil inductance, coupling k, ring coil Q, best-case link
efficiency eta = x / (1 + sqrt(1 + x))^2 with x = k^2 Q1 Q2, and the power lost in the shell per
mA^2 of ring current (feeds sim/thermal).

Usage: python3 sim/charging/shell_3d.py   (needs /opt/FastHenry2/bin/fasthenry)
Writes sim/charging/shell_3d_results.json and .md.
"""
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FH = "/opt/FastHenry2/bin/fasthenry"
F = 13.56e6
SIG_CU = 5.8e4          # S/mm
SIG_TI = 1 / 4.2e-7 / 1e3
NTH = 72
SIZES = {6: 16.5, 9: 18.9, 13: 22.2}


class Deck:
    def __init__(self):
        self.lines = [".units mm", ".default sigma=%g" % SIG_CU]
        self.n = 0

    def node(self, x, y, z):
        self.n += 1
        self.lines.append(f"N{self.n} x={x:.5f} y={y:.5f} z={z:.5f}")
        return f"N{self.n}"

    def seg(self, a, b, w, h, nw=1, nh=1, sigma=None, wx=None):
        self.n += 1
        s = f"E{self.n} {a} {b} w={w:g} h={h:g} nwinc={nw} nhinc={nh}"
        if sigma:
            s += f" sigma={sigma:g}"
        if wx is not None:
            s += " wx=%g wy=%g wz=%g" % wx
        self.lines.append(s)


def loop(d, r, z, w, h, nw, nh, gap_deg=4.0, start_deg=0.0, n=NTH, sigma=None):
    """Open circular turn from start+gap/2 to start+360-gap/2; returns (first node, last node)."""
    a0 = math.radians(start_deg + gap_deg / 2)
    a1 = math.radians(start_deg + 360 - gap_deg / 2)
    nodes = [d.node(r * math.cos(a), r * math.sin(a), z) for a in np.linspace(a0, a1, n)]
    for p, q in zip(nodes, nodes[1:]):
        d.seg(p, q, w, h, nw, nh, sigma, wx=(0, 0, 1))   # width along z: strip faces the axis
    return nodes[0], nodes[-1]


def build(ring_id, shell):
    d = Deck()
    r_in = ring_id / 2
    # dock post coil, 4 turns in series
    ends = []
    for k in range(4):
        z = (k - 1.5) * 1.0
        ends.append(loop(d, 7.8, z, 0.5, 0.5, 3, 3, gap_deg=6, start_deg=180))
    for (a, b), (c, _) in zip(ends, ends[1:]):
        d.seg(b, c, 0.5, 0.5)
    pol = (ends[0][0], ends[-1][1])
    # ring coil: two turns 50 um apart radially, joined by a via at the gap
    rc = r_in + 0.75
    t1 = loop(d, rc, 0.0, 0.6, 0.018, 5, 1, gap_deg=5)
    t2 = loop(d, rc + 0.05, 0.0, 0.6, 0.018, 5, 1, gap_deg=5)
    d.seg(t1[1], t2[0], 0.3, 0.3)                       # via, crossing the gap
    lst = (t1[0], t2[1])
    # shell
    if shell != "none":
        rs = r_in + 2.7 + 0.15
        zs = np.linspace(-3.5, 3.5, 8)                  # 8 node rows -> 1 mm strips across 8 mm
        grid = [[d.node(rs * math.cos(2 * math.pi * i / NTH), rs * math.sin(2 * math.pi * i / NTH), z)
                 for z in zs] for i in range(NTH)]
        arc = 2 * math.pi * rs / NTH
        for i in range(NTH):
            j = (i + 1) % NTH
            for k in range(len(zs)):
                if shell == "slotted" and i == NTH - 1:
                    continue                            # slot between the last and first column
                d.seg(grid[i][k], grid[j][k], 1.0, 0.30, 1, 3, SIG_TI, wx=(0, 0, 1))
            for k in range(len(zs) - 1):
                c = 2 * math.pi * (i + 0.5) / NTH
                d.seg(grid[i][k], grid[i][k + 1], arc, 0.30, 1, 3, SIG_TI,
                      wx=(-math.sin(c), math.cos(c), 0))
    d.lines += [f".external {pol[0]} {pol[1]}", f".external {lst[0]} {lst[1]}",
                f".freq fmin={F:g} fmax={F:g} ndec=1", ".end"]
    return "\n".join(d.lines) + "\n"


def run(deck):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "ring.inp"
        p.write_text(deck)
        out = subprocess.run([FH, "-s", "ludecomp", str(p)], cwd=td, capture_output=True, text=True, timeout=3600)
        zc = (Path(td) / "Zc.mat").read_text()
    nums = re.findall(r"([-+0-9.eE]+)\s*([-+]\s*[0-9.eE]+)j", zc)
    # With ".units mm" FastHenry reports the reactance scaled by 1000 (checked against a single loop
    # solved in metres, same resistance, 1000x reactance); the resistance is in ohms.
    z = np.array([complex(float(a), float(b.replace(" ", "")) / 1000) for a, b in nums[-4:]]).reshape(2, 2)
    return z, out.stdout


def metrics(z):
    w = 2 * math.pi * F
    L1, L2 = z[0, 0].imag / w, z[1, 1].imag / w
    M = z[0, 1].imag / w
    k = M / math.sqrt(L1 * L2)
    q1, q2 = z[0, 0].imag / z[0, 0].real, z[1, 1].imag / z[1, 1].real
    x = k * k * q1 * q2
    eta = x / (1 + math.sqrt(1 + x)) ** 2
    return dict(L_ring_nH=L2 * 1e9, k=k, Q_ring=q2, Q_dock=q1, eta_max=eta, R_ring_ohm=z[1, 1].real)


def main():
    rows = []
    for size, dia in SIZES.items():
        base = None
        for shell in ("none", "closed", "slotted"):
            z, _ = run(build(dia, shell))
            m = metrics(z)
            if shell == "none":
                base = m
            # shell loss seen by the ring coil alone: extra series resistance vs no shell (per A^2)
            m["shell_loss_mW_per_mA2"] = (m["R_ring_ohm"] - base["R_ring_ohm"]) * 1e-6 * 1e3
            m.update(size=size, shell=shell)
            rows.append(m)
            print(f"size {size:2d} {shell:8s} L {m['L_ring_nH']:6.0f} nH  k {m['k']:.3f}  Q {m['Q_ring']:5.1f}  "
                  f"eta max {m['eta_max']:.1%}  shell adds {m['R_ring_ohm'] - base['R_ring_ohm']:.3f} ohm", flush=True)
    (HERE / "shell_3d_results.json").write_text(json.dumps(rows, indent=1))
    md = ["| Size | Shell | L ring (nH) | k | Q ring | Best link efficiency |", "|---|---|---|---|---|---|"]
    md += [f"| {r['size']} | {r['shell']} | {r['L_ring_nH']:.0f} | {r['k']:.3f} | {r['Q_ring']:.1f} | {r['eta_max']:.1%} |"
           for r in rows]
    (HERE / "shell_3d_results.md").write_text("\n".join(md) + "\n")


if __name__ == "__main__":
    main()
