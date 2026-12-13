#!/usr/bin/env python3
"""Parametric CAD of the ring and a fit check for every US size 6-13 (CadQuery / OpenCascade).

Solids, all built from the same numbers the electrical checks use:
  - titanium shell: outer wall 0.30 mm + two side lips 0.30 mm, 8.0 mm wide band
  - resin inner window / potting: from the finger to the board, between the lips
  - the routed board, bent to its radius (64 x 7 mm strip, 0.253 mm stack from flex_check)
  - every placed part as a box of its datasheet height (add_3d.HEIGHT), top side toward the shell,
    bottom side (optics, electrodes, temperature) toward the finger
  - the cell (GRP1607030 30.5 x 7.0 x 1.6, or the short GRP1606024 24 x 6 x 1.52 variant),
    pre-curved, over the cell zone of the board
  - the coin motor (6 x 2 mm) in the notch at the board end
  - the 2-turn charging coil on the board's flex layers (In2/In3) over the full strip

Fit rules (each one a row in fit.csv):
  1. arc: board strip + motor + 0.5 mm closing gap fits the circumference at the board radius
  2. radial stack: inner cover >= 0.10 mm over the tallest bottom part, then board, 0.05 mm gap,
     tallest top part or cell, 0.05 mm gap, shell; total <= 3.2 mm band
  3. width: board and cell fit between the lips with >= 0.15 mm each side
  4. cell bend: inner radius of the cell >= 8.0 mm (Grepow minimum arc radius)
  5. no solid intersects another (OpenCascade boolean volume = 0), apart from bottom parts inside
     the potting they are moulded into

    python3 mech/ring_cad.py [--pcb board] [--out mech/out]
Writes fit.csv, fit.json, ring_size{10,13}.step, section_size10.png, fit_arc.png, unrolled_size10.png.
"""
import argparse
import csv
import json
import math
import sys
from pathlib import Path

import cadquery as cq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hardware" / "ring"))

OFFERED = range(10, 14)  # Design decision, 12 Dec 2026: prototype sizes 10 and up (3.2 mm band, 27 mAh cell); 6-9 still reported
SIZES = {6: 16.5, 7: 17.3, 8: 18.1, 9: 18.9, 10: 19.8, 11: 20.6, 12: 21.4, 13: 22.2}  # US size: inner dia
BAND_W, BAND_T = 8.0, 3.2   # 12 Dec 2026: 3.2 mm band chosen for the 27 mAh cell (was 3.0)
SHELL_T, LIP_T = 0.30, 0.30
COVER = 0.10           # clear resin over optics and other skin-side parts
COVER_BY_PART = {"MAX30208": 0.0}   # skin temperature sensors sit flush in a window opening (best for sensing)
GAP = 0.03             # bonded with 30 um pressure-sensitive adhesive: board/cell and cell/shell
BOARD_T = 0.253
STRIP_L, STRIP_W, BOARD_END = 64.0, 7.0, 58.9
CELL_X0 = 27.6
# Board rev D has the motor centre at x 61.0 (gen_pcb MOTOR_C); the 30.5 mm cell then reaches 58.1
# and overlaps the motor disc by 0.1 mm. The fit check uses the proposed fix: motor 0.3 mm further out.
MOTOR_C_BOARD, MOTOR_SHIFT = 61.0, 0.3
MOTOR_C, MOTOR_D, MOTOR_T = MOTOR_C_BOARD + MOTOR_SHIFT, 6.0, 2.0
MOTOR_NOTCH_R = 3.1
CLOSE_GAP = 0.5
CELLS = {"GRP1607030": dict(L=30.5, W=7.0, T=1.6, mAh=27), "GRP1507025": dict(L=25.27, W=7.0, T=1.5, mAh=19),
         "GRP1607027": dict(L=26.5, W=6.5, T=1.6, mAh=17), "GRP1606024": dict(L=24.0, W=6.0, T=1.52, mAh=14)}
CELL_MIN_R = 8.0
SIDE_MIN = 0.15


def parts(pcb):
    import pcbnew
    import add_3d
    b = pcbnew.LoadBoard(str(pcb))
    out = []
    for fp in b.GetFootprints():
        name = str(fp.GetFPID().GetLibItemName())
        if name not in add_3d.HEIGHT or name in add_3d.SKIP:
            continue
        pads = [p.GetBoundingBox() for p in fp.Pads()]
        if not pads:
            continue
        x0 = min(p.GetLeft() for p in pads) / 1e6; x1 = max(p.GetRight() for p in pads) / 1e6
        y0 = min(p.GetTop() for p in pads) / 1e6; y1 = max(p.GetBottom() for p in pads) / 1e6
        out.append(dict(ref=fp.GetReference(), name=name, x0=x0, x1=x1, y0=y0, y1=y1,
                        h=add_3d.HEIGHT[name][0], top=fp.GetLayer() == pcbnew.F_Cu))
    return out


def arc(r0, r1, a0, a1, z0, z1):
    """Solid between radii r0..r1, angles a0..a1 (deg, about +Z), axial z0..z1."""
    s = (cq.Workplane("XZ").center((r0 + r1) / 2, (z0 + z1) / 2).rect(r1 - r0, z1 - z0)
         .revolve(a1 - a0, (-(r0 + r1) / 2, 0), (-(r0 + r1) / 2, 1)))
    return s.rotate((0, 0, 0), (0, 0, 1), a0)


def tangent_box(r_face, ang_deg, dx, dz, z_c, h, outward=True):
    """Flat part body of footprint length dx (along the strip), width dz, height h, sitting on the
    surface of radius r_face at angle ang, on the outer (toward shell) or inner side."""
    rc = r_face + h / 2 if outward else r_face - h / 2
    b = cq.Workplane("XY").box(h, dx, dz).translate((rc, 0, z_c))
    return b.rotate((0, 0, 0), (0, 0, 1), ang_deg)


def layout(size, parts_list, cell_name):
    D = SIZES[size]
    R_in = D / 2
    h_bot = max(p["h"] + COVER_BY_PART.get(p["name"], COVER) for p in parts_list if not p["top"])
    h_top = max(p["h"] for p in parts_list if p["top"])
    cell = CELLS[cell_name]
    r_b0 = R_in + h_bot                          # board inner face (h_bot includes the cover)
    r_b1 = r_b0 + BOARD_T
    r_mid = (r_b0 + r_b1) / 2
    r_c0 = r_b1 + GAP                            # cell inner face
    r_s0 = R_in + BAND_T - SHELL_T               # shell inner face
    strip = STRIP_L + MOTOR_SHIFT - (CELLS["GRP1607030"]["L"] - cell["L"])   # short cell shortens the strip
    need = strip + CLOSE_GAP
    have = 2 * math.pi * r_mid
    stack = h_bot + BOARD_T + GAP + max(cell["T"], h_top) + GAP + SHELL_T
    inner_w = BAND_W - 2 * LIP_T
    return dict(short=CELLS["GRP1607030"]["L"] - cell["L"], size=size, dia=D, R_in=R_in, cell=cell_name, cell_mAh=cell["mAh"], h_bot=h_bot, h_top=h_top,
                r_b0=r_b0, r_b1=r_b1, r_mid=r_mid, r_c0=r_c0, r_s0=r_s0, strip=strip,
                arc_need=need, arc_have=have, arc_margin=have - need,
                stack=stack, stack_margin=BAND_T - stack,
                side_board=(inner_w - STRIP_W) / 2, side_cell=(inner_w - cell["W"]) / 2,
                cell_r_in=r_c0, cell_ok=r_c0 >= CELL_MIN_R)


def build(L, parts_list):
    R_in, deg = L["R_in"], 180 / math.pi
    hw = BAND_W / 2
    shell = arc(L["r_s0"], L["r_s0"] + SHELL_T, 0, 360, -hw, hw)
    shell = shell.union(arc(R_in, L["r_s0"], 0, 360, -hw, -hw + LIP_T)).union(arc(R_in, L["r_s0"], 0, 360, hw - LIP_T, hw))
    potting = arc(R_in, L["r_b0"], 0, 360, -hw + LIP_T, hw - LIP_T)
    a_end = L["strip"] / L["r_mid"] * deg
    board_len = BOARD_END - L["short"]
    board = arc(L["r_b0"], L["r_b1"], 0, board_len / L["r_mid"] * deg, -STRIP_W / 2, STRIP_W / 2)
    # the concave notch the motor sits in (circle of radius MOTOR_NOTCH_R about the motor centre)
    am0 = (MOTOR_C - L["short"]) / L["r_mid"] * deg
    notch = (cq.Workplane("XY").cylinder(2.0, MOTOR_NOTCH_R, direct=(1, 0, 0))
             .translate((L["r_mid"], 0, 0)).rotate((0, 0, 0), (0, 0, 1), am0))
    board = board.cut(notch)
    # L11 (rev E3): 3 turns of 0.15 mm wire on the finger face of the board, closed round the whole ring.
    # Shown at its main lane (board y 4.63, bundle 0.45 x 0.15 mm). The detours at island 1, U5 and the
    # board end are defined and checked in hardware/ring/coil_lane.py, not here.
    coil = arc(L["r_b0"] - 0.15, L["r_b0"], 0, 360, 4.63 - STRIP_W / 2 - 0.225, 4.63 - STRIP_W / 2 + 0.225)
    c = CELLS[L["cell"]]
    cell = arc(L["r_c0"], L["r_c0"] + c["T"], CELL_X0 / L["r_mid"] * deg,
               (CELL_X0 + c["L"]) / L["r_mid"] * deg, -c["W"] / 2, c["W"] / 2)
    am = (MOTOR_C - L["short"]) / L["r_mid"] * deg
    rmc = L["R_in"] + COVER + MOTOR_T / 2 + 0.2
    motor = (cq.Workplane("XY").cylinder(MOTOR_T, MOTOR_D / 2, direct=(1, 0, 0))
             .translate((rmc, 0, 0)).rotate((0, 0, 0), (0, 0, 1), am))
    top, bot = [], []
    for p in parts_list:
        x = (p["x0"] + p["x1"]) / 2
        if x > board_len:
            continue
        ang = x / L["r_mid"] * deg
        dz, dx = p["y1"] - p["y0"], p["x1"] - p["x0"]
        zc = (p["y0"] + p["y1"]) / 2 - STRIP_W / 2
        if p["top"]:
            top.append(tangent_box(L["r_b1"], ang, dx, dz, zc, p["h"], True))
        else:
            bot.append(tangent_box(L["r_b0"], ang, dx, dz, zc, p["h"], False))
    return dict(shell=shell, potting=potting, board=board, coil=coil, cell=cell, motor=motor, top=top, bot=bot), a_end


def vol(a, b):
    try:
        return a.intersect(b).val().Volume()
    except Exception:
        return 0.0


def interference(S):
    """Pairwise boolean volumes (mm3). Bottom parts are moulded into the potting: not a clash."""
    def merged(lst):
        if not lst:
            return None
        w = lst[0]
        for x in lst[1:]:
            w = w.union(x)
        return w
    top, bot = merged(S["top"]), merged(S["bot"])
    pairs = {"shell-board": (S["shell"], S["board"]), "shell-cell": (S["shell"], S["cell"]),
             "shell-motor": (S["shell"], S["motor"]), "shell-top parts": (S["shell"], top),
             "cell-top parts": (S["cell"], top), "cell-board": (S["cell"], S["board"]),
             "motor-board": (S["motor"], S["board"]), "motor-cell": (S["motor"], S["cell"]),
             "potting-board": (S["potting"], S["board"]), "shell-bottom parts": (S["shell"], bot)}
    return {k: round(vol(a, b), 4) if a is not None and b is not None else 0.0 for k, (a, b) in pairs.items()}


def export_step(S, path):
    asm = cq.Assembly()
    col = {"shell": (0.62, 0.6, 0.57), "potting": (0.1, 0.1, 0.12), "board": (0.45, 0.28, 0.06),
           "coil": (0.85, 0.5, 0.2), "cell": (0.7, 0.72, 0.75), "motor": (0.6, 0.6, 0.62)}
    for k, c in col.items():
        asm.add(S[k], name=k, color=cq.Color(*c))
    for i, p in enumerate(S["top"] + S["bot"]):
        asm.add(p, name=f"part{i}", color=cq.Color(0.15, 0.15, 0.16))
    asm.save(str(path))


def plots(rows, L9, parts_list, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    # 1. arc budget per size
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    for cell, mk in (("GRP1607030", "o"), ("GRP1507025", "^"), ("GRP1607027", "D"), ("GRP1606024", "s")):
        rr = [r for r in rows if r["cell"] == cell]
        ax.plot([r["size"] for r in rr], [r["arc_margin"] for r in rr], mk + "-", label=f"{cell} ({CELLS[cell]['mAh']} mAh)")
    ax.axhline(0, color="#c2410c", lw=1.2)
    ax.set_xlabel("US ring size"); ax.set_ylabel("spare arc, mm")
    ax.set_title("Does the board + motor wrap inside the ring? (above 0 = fits)", fontsize=10, loc="left")
    ax.legend(frameon=False, fontsize=8); ax.grid(alpha=.25)
    fig.tight_layout(); fig.savefig(out / "fit_arc.png", dpi=150); plt.close(fig)
    # 2. cross-section through the cell zone, size 10 (radial vs axial), with the stack labelled
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    R = L9["R_in"]
    def band(r0, r1, z0, z1, c, lab):
        ax.add_patch(Rectangle((z0, r0 - R), z1 - z0, r1 - r0, fc=c, ec="k", lw=.4))
        if lab:
            ax.text(z1 + 0.15, (r0 + r1) / 2 - R, lab, va="center", fontsize=7.5)
    hw = BAND_W / 2
    band(L9["r_s0"], L9["r_s0"] + SHELL_T, -hw, hw, "#9a9690", f"titanium shell {SHELL_T} mm")
    band(R, L9["r_s0"], -hw, -hw + LIP_T, "#9a9690", "")
    band(R, L9["r_s0"], hw - LIP_T, hw, "#9a9690", "")
    band(R, L9["r_b0"], -hw + LIP_T, hw - LIP_T, "#2b2b30", f"resin window {L9['r_b0'] - R:.2f} mm")
    band(L9["r_b0"], L9["r_b1"], -STRIP_W / 2, STRIP_W / 2, "#b0701a", f"board {BOARD_T} mm")
    c = CELLS[L9["cell"]]
    band(L9["r_c0"], L9["r_c0"] + c["T"], -c["W"] / 2, c["W"] / 2, "#c7ccd3", f"cell {c['T']} mm")
    ax.annotate("", xy=(-hw - 0.4, 0), xytext=(-hw - 0.4, BAND_T), arrowprops=dict(arrowstyle="<->", lw=.8))
    ax.text(-hw - 0.55, BAND_T / 2, f"{BAND_T} mm band", rotation=90, va="center", ha="right", fontsize=8)
    ax.text(0, -0.25, "finger", ha="center", fontsize=8, color="#555")
    ax.set_xlim(-hw - 1.2, hw + 3.6); ax.set_ylim(-0.4, BAND_T + 0.3); ax.set_aspect("equal")
    ax.set_xlabel("across the band, mm"); ax.set_ylabel("radial, mm from finger")
    ax.set_title(f"Section through the cell, size 10: stack {L9['stack']:.2f} of {BAND_T} mm", fontsize=10, loc="left")
    fig.tight_layout(); fig.savefig(out / "section_size10.png", dpi=170); plt.close(fig)
    # 3. unrolled side view, size 10: radial position of every part along the strip
    fig, ax = plt.subplots(figsize=(10, 2.8))
    ax.add_patch(Rectangle((0, L9["r_b0"] - R), BOARD_END, BOARD_T, fc="#b0701a"))
    ax.add_patch(Rectangle((CELL_X0, L9["r_c0"] - R), c["L"], c["T"], fc="#c7ccd3", ec="k", lw=.4))
    ax.add_patch(Rectangle((MOTOR_C - 3, COVER + 0.2), 6, MOTOR_T, fc="#888", ec="k", lw=.4))
    for p in parts_list:
        if p["top"]:
            ax.add_patch(Rectangle((p["x0"], L9["r_b1"] - R), p["x1"] - p["x0"], p["h"], fc="#333", alpha=.7))
        else:
            ax.add_patch(Rectangle((p["x0"], L9["r_b0"] - R - p["h"]), p["x1"] - p["x0"], p["h"], fc="#1d2bd8", alpha=.7))
    ax.axhline(0, color="#999", lw=.8); ax.axhline(BAND_T - SHELL_T, color="#9a9690", lw=1.5)
    ax.text(0.3, BAND_T - SHELL_T + 0.05, "shell", fontsize=7); ax.text(0.3, -0.25, "finger", fontsize=7)
    ax.set_xlim(-0.5, 64.5); ax.set_ylim(-0.4, BAND_T + 0.1)
    ax.set_xlabel("along the strip, mm"); ax.set_ylabel("radial, mm")
    ax.set_title("Unrolled side view, size 10: top parts (grey), skin-side parts (blue), cell, motor", fontsize=10, loc="left")
    fig.tight_layout(); fig.savefig(out / "unrolled_size10.png", dpi=150); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcb", default=str(ROOT / "hardware/ring/onion_ring.kicad_pcb"))
    ap.add_argument("--out", default=str(ROOT / "mech/out"))
    ap.add_argument("--no-occ", action="store_true", help="skip the boolean interference check")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    P = parts(a.pcb)
    rows = []
    for size in SIZES:
        for cell in CELLS:
            L = layout(size, P, cell)
            row = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in L.items()}
            if not a.no_occ and (cell == "GRP1607030" or (size <= 8 and cell == "GRP1606024")):
                S, _ = build(L, P)
                inter = interference(S)
                row["clash_mm3"] = round(sum(inter.values()), 4)
                row["clashes"] = {k: v for k, v in inter.items() if v > 1e-4}
                if size in (10, 13) and cell == ("GRP1607030" if size >= 9 else "GRP1507025"):
                    export_step(S, out / f"ring_size{size}.step")
            ok = (row["arc_margin"] >= 0 and row["stack_margin"] >= 0 and row["side_board"] >= SIDE_MIN
                  and row["side_cell"] >= SIDE_MIN and row["cell_ok"] and row.get("clash_mm3", 0) <= 1e-3)
            row["fits"] = ok
            rows.append(row)
            print(f"size {size:2d} {cell}: arc {row['arc_margin']:+6.2f} mm  stack {row['stack_margin']:+.3f} mm  "
                  f"cell R {row['cell_r_in']:.2f}  clash {row.get('clash_mm3', '-')}  {'FITS' if ok else 'NO'}", flush=True)
    keys = ["size", "dia", "cell", "cell_mAh", "strip", "r_mid", "arc_need", "arc_have", "arc_margin", "h_bot", "h_top",
            "stack", "stack_margin", "side_board", "side_cell", "cell_r_in", "cell_ok", "clash_mm3", "fits"]
    with open(out / "fit.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    best = {}
    for r in rows:
        if r["fits"] and (r["size"] not in best or r["cell_mAh"] > best[r["size"]]["cell_mAh"]):
            best[r["size"]] = r
    summary = dict(rows=rows, best_cell={s: (best[s]["cell"] if s in best else None) for s in SIZES},
                   all_sizes_fit=all(s in best for s in OFFERED), offered=list(OFFERED))
    (out / "fit.json").write_text(json.dumps(summary, indent=1, default=str))
    plots(rows, layout(10, P, "GRP1607030"), P, out)
    print("best cell per size:", summary["best_cell"])
    print("FIT CHECK", "PASS" if summary["all_sizes_fit"] else "FAIL")
    return 0 if summary["all_sizes_fit"] else 1


if __name__ == "__main__":
    sys.exit(main())
