#!/usr/bin/env python3
"""Rev E3 NFC charging coil: what can actually be built, and how it couples (FastHenry, 13.56 MHz).

Why a new coil: the routed board only brings COIL_A / COIL_B to the two L11 pads at (24.8, 4.75) and
(25.5, 4.75). The two full circumferential turns the E2 models assumed are not in the artwork, the
strip does not close on itself, and the hinges have no free lanes for two more tracks. The radial
stack has 37 um spare at size 9, so a separate flex coil plus 0.1 mm ferrite does not fit either.

Two buildable choices are evaluated, both hand-wound enamelled copper wire soldered to the L11 pads,
no ferrite, with the titanium side lips in the model (the E2 model had the outer wall only):
  side_wire  N turns of 0.10 mm wire in the 0.2 mm gap between the board/cell edge and one lip.
             Result: dead. The lip is a closed titanium ring 0.1 mm away and shields the winding.
  lane_wire  N turns of 0.15 mm wire laid on the finger side of the board, in the resin, along the
             free lane at board y 4.3 to 4.8 (1.0 mm off the band centre; it passes between the LEDs
             and the photodiodes and clear of the electrodes), 0.25 mm under the board.
centre_flex is the E2 assumption (two flex turns at mid width), kept for comparison.

Also fixes an E2 input-deck error: FastHenry takes the first line as a title, so the
".units mm" line was ignored. Here the deck starts with a title and impedances are read as they are.

Dock: one post winding, 4 turns of 0.5 mm wire, radius 7.8 mm, 2 mm pitch (6 mm tall), so it faces
the ring winding whichever way up the ring is put on the post.

Outputs per size and coil: L, R, Q, coupling k to the dock winding, the parallel capacitance that
resonates at 13.56 MHz and at 14.2 MHz (Renesas: tune the listener high when coupling is strong),
best-case link efficiency, and the coil current for 3.5 V RMS across the winding.
Simulation only; Renesas' own flow needs a VNA measurement of the real winding in the real shell.
"""
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FH = "/opt/FastHenry2/bin/fasthenry"
F = 13.56e6
SIG_CU = 5.8e4                      # S/mm
SIG_TI5 = 1 / 1.7e-6 / 1e3          # grade 5 titanium, 1.7 uOhm m
NTH = 48
SIZES = {9: 18.9, 10: 19.8, 11: 20.6, 12: 21.4, 13: 22.2}
BAND_W, LIP_T, SHELL_T, BAND_T = 8.0, 0.30, 0.30, 3.2   # 3.2 mm band chosen 12 Dec 2026 (was 3.0)


class Deck:
    def __init__(self):
        self.lines = ["* onion ring E3 coil study", ".units mm", ".default sigma=%g" % SIG_CU]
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


def loop(d, r, z, w, h, nw, nh, gap_deg=4.0, start_deg=0.0, sigma=None, closed=False):
    if closed:
        nodes = [d.node(r * math.cos(2 * math.pi * i / NTH), r * math.sin(2 * math.pi * i / NTH), z) for i in range(NTH)]
        for i in range(NTH):
            d.seg(nodes[i], nodes[(i + 1) % NTH], w, h, nw, nh, sigma, wx=(0, 0, 1))
        return None
    a0 = math.radians(start_deg + gap_deg / 2)
    a1 = math.radians(start_deg + 360 - gap_deg / 2)
    nodes = [d.node(r * math.cos(a), r * math.sin(a), z) for a in np.linspace(a0, a1, NTH)]
    for p, q in zip(nodes, nodes[1:]):
        d.seg(p, q, w, h, nw, nh, sigma, wx=(0, 0, 1))
    return nodes[0], nodes[-1]


def series(d, loops, w):
    for (a, b), (c, _) in zip(loops, loops[1:]):
        d.seg(b, c, w, w)
    return loops[0][0], loops[-1][1]


def build(ring_id, coil, turns):
    d = Deck()
    r_in = ring_id / 2
    # dock post winding: 4 turns, 2 mm pitch
    dock = series(d, [loop(d, 7.8, (k - 1.5) * 2.0, 0.5, 0.5, 3, 3, gap_deg=6, start_deg=180) for k in range(4)], 0.5)
    if coil == "centre_flex":         # the E2 assumption, for comparison: 2 flex turns at mid width
        rc = r_in + 0.75
        ring = series(d, [loop(d, rc + 0.05 * i, 0.0, 0.6, 0.018, 5, 1, gap_deg=5) for i in range(turns)], 0.3)
    elif coil == "lane_wire":         # 0.15 mm wire, turns side by side across the lane, finger side of the board
        rc = r_in + 0.60
        ring = series(d, [loop(d, rc, 1.0 + 0.2 * (i - (turns - 1) / 2), 0.15, 0.15, 2, 2, gap_deg=5) for i in range(turns)], 0.15)
    else:                             # wire in the side gap, turns stacked outward from the board radius
        z = BAND_W / 2 - LIP_T - 0.10
        rc = r_in + 0.95
        ring = series(d, [loop(d, rc + 0.13 * i, z, 0.10, 0.10, 2, 2, gap_deg=5) for i in range(turns)], 0.1)
    # shell: outer wall as 8 closed hoops, each lip as 3 closed annular hoops
    rs = r_in + BAND_T - SHELL_T / 2
    for z in np.linspace(-3.5, 3.5, 8):
        loop(d, rs, z, 1.0, SHELL_T, 1, 3, sigma=SIG_TI5, closed=True)
    for zl in (-(BAND_W - LIP_T) / 2, (BAND_W - LIP_T) / 2):
        for k in range(3):
            rr = r_in + 0.45 + 0.9 * k
            nodes = [d.node(rr * math.cos(2 * math.pi * i / NTH), rr * math.sin(2 * math.pi * i / NTH), zl) for i in range(NTH)]
            for i in range(NTH):
                c = 2 * math.pi * (i + 0.5) / NTH
                d.seg(nodes[i], nodes[(i + 1) % NTH], 0.9, LIP_T, 3, 1, SIG_TI5, wx=(math.cos(c), math.sin(c), 0))
    d.lines += [f".external {dock[0]} {dock[1]}", f".external {ring[0]} {ring[1]}",
                f".freq fmin={F:g} fmax={F:g} ndec=1", ".end"]
    return "\n".join(d.lines) + "\n"


def run(deck):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "ring.inp"
        p.write_text(deck)
        subprocess.run([FH, "-s", "ludecomp", str(p)], cwd=td, capture_output=True, text=True, timeout=3600)
        zc = (Path(td) / "Zc.mat").read_text()
    nums = re.findall(r"([-+0-9.eE]+)\s*([-+]\s*[0-9.eE]+)j", zc)
    return np.array([complex(float(a), float(b.replace(" ", ""))) for a, b in nums[-4:]]).reshape(2, 2)


def metrics(z):
    w = 2 * math.pi * F
    L1, L2, M = z[0, 0].imag / w, z[1, 1].imag / w, z[0, 1].imag / w
    k = abs(M) / math.sqrt(L1 * L2)
    q1, q2 = z[0, 0].imag / z[0, 0].real, z[1, 1].imag / z[1, 1].real
    x = k * k * q1 * q2
    i35 = 3.5 / (w * L2)
    return dict(L_dock_nH=L1 * 1e9, Q_dock=q1, L_nH=L2 * 1e9, R_ohm=z[1, 1].real, Q=q2, k=k,
                C_1356_pF=1e12 / (w * w * L2), C_1420_pF=1e12 / ((2 * math.pi * 14.2e6) ** 2 * L2),
                eta_max=x / (1 + math.sqrt(1 + x)) ** 2, I_at_3V5_mA=i35 * 1e3, coil_loss_at_3V5_mW=i35 ** 2 * z[1, 1].real * 1e3)


def selfcheck():
    """Single 10 mm radius loop of 0.5 mm wire in free space: L = mu0 R (ln(8R/a) - 2) = 37.9 nH."""
    d = Deck()
    a, b = loop(d, 10.0, 0, 0.5, 0.5, 3, 3, gap_deg=1)
    c, e = loop(d, 30.0, 50.0, 0.5, 0.5, 1, 1, gap_deg=1)
    d.lines += [f".external {a} {b}", f".external {c} {e}", f".freq fmin={F:g} fmax={F:g} ndec=1", ".end"]
    z = run("\n".join(d.lines) + "\n")
    L = z[0, 0].imag / (2 * math.pi * F) * 1e9
    ref = 4e-7 * math.pi * 0.01 * (math.log(8 * 10 / 0.25) - 2) * 1e9
    return L, ref


def main():
    L, ref = selfcheck()
    print(f"self-check: 10 mm loop L = {L:.1f} nH (formula, round wire of equal half-width: {ref:.1f} nH)", flush=True)
    rows = []
    for size, dia in SIZES.items():
        for coil, turns in (("centre_flex", 2), ("side_wire", 3), ("lane_wire", 2), ("lane_wire", 3)):
            m = metrics(run(build(dia, coil, turns)))
            m.update(size=size, coil=coil, turns=turns)
            rows.append(m)
            print(f"size {size:2d} {coil:11s} N={turns}  L {m['L_nH']:5.0f} nH  R {m['R_ohm']:.3f}  Q {m['Q']:4.1f}  k {m['k']:.3f}  "
                  f"C {m['C_1356_pF']:4.0f} pF  eta {m['eta_max']:.0%}  I {m['I_at_3V5_mA']:.0f} mA", flush=True)
    (HERE / "coil_design.json").write_text(json.dumps(dict(selfcheck_nH=[L, ref], rows=rows), indent=1))
    md = ["# Rev E3 charging coil study (FastHenry, simulation only)", "",
          "Run: `python3 sim/e3/coil_design.py`. Grade 5 titanium shell with both side lips, no ferrite, dock winding 4 turns "
          "at 7.8 mm radius and 2 mm pitch.", f"Solver self-check: 10 mm loop {L:.1f} nH against {ref:.1f} nH from the closed formula.", "",
          "| Size | Coil | Turns | L nH | R ohm | Q | k | C for 13.56 MHz pF | C for 14.2 MHz pF | Best link eff. | Coil mA at 3.5 V RMS | Coil loss mW |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['size']} | {r['coil'].replace('_', ' ')} | {r['turns']} | {r['L_nH']:.0f} | {r['R_ohm']:.3f} | {r['Q']:.1f} | {r['k']:.3f} | "
                  f"{r['C_1356_pF']:.0f} | {r['C_1420_pF']:.0f} | {r['eta_max']:.0%} | {r['I_at_3V5_mA']:.0f} | {r['coil_loss_at_3V5_mW']:.1f} |")
    (HERE / "coil_design.md").write_text("\n".join(md) + "\n")


if __name__ == "__main__":
    sys.exit(main())
