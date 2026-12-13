#!/usr/bin/env python3
"""Flex stack-up and bend check for the ring board, plus the stack-up written into the board file.

Construction (rev D): six-layer all-polyimide HDI flex, 1+4+1 laser microvias. The islands and
the strip under the cell carry all six layers; the 0.8 mm hinges between islands carry only the
two-layer flex core (In2/In3) under coverlay, the outer build-ups and In1/In4 stop at the island
edges (gen_pcb.FLEX_LAYERS, rule areas). No FR4: the strip under the cell bends round the whole
finger with parts on it, which rigid material cannot do. Islands stay flat because they are potted
to the shell frame.

Checks, for ring sizes 6 to 13 (US):
  1. Hinge bend. The islands are flat chords, so each hinge takes the whole angle of one island
     pitch. Local radius = hinge length / angle. Pass: radius >= 10 x hinge thickness (IPC-2223
     install-once rule of thumb for double-sided flex) and outer-copper strain under 10 %.
  2. Strip under the cell (all six layers, bent to the ring radius). Pass: radius >= 20 x stack
     thickness (multilayer, install-once).
  3. Layout: no copper on any layer other than In2/In3 inside a hinge, and no vias there.

Usage: python3 checks/flex_check.py [--pcb board] [--apply] [--json out.json]
  --apply writes the stack-up block and the board thickness into the .kicad_pcb.
Exit code 1 if any check fails.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

# (name, kind, thickness mm, material, er, tan d). Finished copper: outer 12 um foil + 8 um plating.
STACK = [
    ("F.Mask", "Top Solder Mask", 0.020, "LPI flex solder mask", 3.5, 0.02),
    ("F.Cu", "copper", 0.020, None, None, None),
    ("dielectric 1", "core", 0.025, "Polyimide, adhesiveless (laser build-up)", 3.4, 0.004),
    ("In1.Cu", "copper", 0.012, None, None, None),
    ("dielectric 2", "prepreg", 0.025, "No-flow bond ply (removed in hinges)", 3.6, 0.02),
    ("In2.Cu", "copper", 0.012, None, None, None),
    ("dielectric 3", "core", 0.025, "Polyimide flex core, adhesiveless", 3.4, 0.004),
    ("In3.Cu", "copper", 0.012, None, None, None),
    ("dielectric 4", "prepreg", 0.025, "No-flow bond ply (removed in hinges)", 3.6, 0.02),
    ("In4.Cu", "copper", 0.012, None, None, None),
    ("dielectric 5", "core", 0.025, "Polyimide, adhesiveless (laser build-up)", 3.4, 0.004),
    ("B.Cu", "copper", 0.020, None, None, None),
    ("B.Mask", "Bottom Solder Mask", 0.020, "LPI flex solder mask", 3.5, 0.02),
]
COVERLAY = 0.0125 + 0.015          # PI film + adhesive, each side of the hinge core
CORE = ("In2.Cu", "dielectric 3", "In3.Cu")
SIZES = {6: 16.5, 7: 17.3, 8: 18.1, 9: 18.9, 10: 19.8, 11: 20.6, 12: 21.4, 13: 22.2}   # US size: inner dia mm
INNER_WALL = 0.35                  # inner shell wall + potting under the board, mm
STRAIN_MAX = 0.10                  # ED copper, install-once (IPC-2223 allows ~16 % RA / 11 % ED)


def thickness(names=None):
    return sum(t for n, _, t, *_ in STACK if names is None or n in names)


def stack_sexpr():
    out = ["\t\t(stackup"]
    for n, kind, t, mat, er, tg in STACK:
        line = f'\t\t\t(layer "{n}" (type "{kind}") (thickness {t:g})'
        if mat:
            line += f' (material "{mat}")'
        if er:
            line += f" (epsilon_r {er:g}) (loss_tangent {tg:g})"
        out.append(line + ")")
    out += ['\t\t\t(copper_finish "ENIG")', "\t\t\t(dielectric_constraints no)", "\t\t)"]
    return "\n".join(out)


def apply(pcb):
    s = pcb.read_text()
    s = re.sub(r"\n\t\t\(stackup\n.*?\n\t\t\)(?=\n)", "", s, flags=re.S)
    s = s.replace("\t(setup\n", "\t(setup\n" + stack_sexpr() + "\n", 1)
    s = re.sub(r"\(general\n\t\t\(thickness [0-9.]+\)", f"(general\n\t\t(thickness {thickness():.3f})", s, 1)
    pcb.write_text(s)


def layout_check(pcb):
    import pcbnew
    import gen_pcb as G
    b = pcbnew.LoadBoard(str(pcb))
    hinges = [(G.ISLANDS[k][1], G.ISLANDS[k + 1][0]) for k in range(len(G.ISLANDS) - 1)]
    hinges.append((G.ISLANDS[-1][1], G.CELL_X[0]))
    flex = {b.GetLayerID(n) for n in G.FLEX_LAYERS}
    bad = []

    def inside(x):
        return any(x0 + 1e-3 < x < x1 - 1e-3 for x0, x1 in hinges)

    for t in b.GetTracks():
        xs = [t.GetStart().x / 1e6, t.GetEnd().x / 1e6]
        if t.GetClass() == "PCB_VIA":
            if inside(xs[0]):
                bad.append(f"via {t.GetNetname()} at x {xs[0]:.2f}")
            continue
        if t.GetLayer() in flex:
            continue
        lo, hi = min(xs), max(xs)
        for x0, x1 in hinges:
            if lo < x1 - 1e-3 and hi > x0 + 1e-3:
                bad.append(f"track {t.GetNetname()} on {b.GetLayerName(t.GetLayer())} crosses hinge {x0:.1f}-{x1:.1f}")
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        for l in z.GetLayerSet().Seq():
            if l in flex:
                continue
            poly = z.GetFilledPolysList(l)
            for k in range(poly.OutlineCount()):
                o = poly.Outline(k)
                xs = [o.CPoint(i).x / 1e6 for i in range(o.PointCount())]
                for x0, x1 in hinges:
                    if min(xs) < x1 - 1e-3 and max(xs) > x0 + 1e-3:
                        bad.append(f"pour {z.GetNetname()} on {b.GetLayerName(l)} crosses hinge {x0:.1f}-{x1:.1f}")
    return bad


def main():
    import gen_pcb as G
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcb", default=str(G.PCB))
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    pcb = Path(a.pcb)
    if a.apply:
        apply(pcb)

    t_full = thickness()
    t_hinge = thickness(CORE) + 2 * COVERLAY
    d_core = thickness(CORE) / 2                  # neutral axis mid-core to outer copper face
    pitch = G.ISLAND_L + G.HINGE_L
    rows, ok = [], True
    for size, dia in SIZES.items():
        R = dia / 2 + INNER_WALL + t_full / 2        # board mid-plane radius
        ang = pitch / R                                # rad per island pitch, all of it in the hinge
        r_h = G.HINGE_L / ang
        strain = d_core / r_h
        r_cell = R
        row = dict(size=size, board_radius_mm=round(R, 2), hinge_angle_deg=round(math.degrees(ang), 1),
                   hinge_radius_mm=round(r_h, 2), hinge_ratio=round(r_h / t_hinge, 1),
                   hinge_strain_pct=round(100 * strain, 2), cell_ratio=round(r_cell / t_full, 1))
        row["ok"] = row["hinge_ratio"] >= 10 and strain < STRAIN_MAX and row["cell_ratio"] >= 20
        ok &= row["ok"]
        rows.append(row)
    bad = layout_check(pcb) if pcb.exists() else ["board file missing"]
    ok &= not bad

    print(f"Stack-up: {t_full*1000:.0f} um over islands and under the cell, {t_hinge*1000:.0f} um in hinges "
          f"(core {thickness(CORE)*1000:.0f} um + coverlay)")
    for n, kind, t, mat, *_ in STACK:
        print(f"  {n:13s} {t*1000:5.1f} um  {mat or ''}")
    print("size  R board  hinge angle  hinge R  R/t hinge  strain  R/t cell  verdict")
    for r in rows:
        print(f"{r['size']:4d}  {r['board_radius_mm']:6.2f}  {r['hinge_angle_deg']:8.1f} deg  {r['hinge_radius_mm']:6.2f}"
              f"  {r['hinge_ratio']:8.1f}  {r['hinge_strain_pct']:5.2f} %  {r['cell_ratio']:7.1f}  "
              f"{'PASS' if r['ok'] else 'FAIL'}")
    print(f"hinge copper outside In2/In3 or vias in hinges: {len(bad)}")
    for x in bad[:20]:
        print("  ", x)
    print("FLEX CHECK", "PASS" if ok else "FAIL")
    if a.json:
        Path(a.json).write_text(json.dumps(dict(stack=STACK, t_full_mm=t_full, t_hinge_mm=t_hinge, sizes=rows,
                                                layout_violations=bad, ok=ok), indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
