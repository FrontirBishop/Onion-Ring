#!/usr/bin/env python3
"""Fabrication drawing for the ring board: outline, flex zones, stack-up, via spans, notes.

    python3 checks/fab_drawing.py [--pcb board] [--out fab/fab_drawing.pdf]
Also writes a PNG next to the PDF. Numbers come from the board file and flex_check.STACK.
"""
import argparse
import collections
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle, Circle  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import flex_check  # noqa: E402

NOTES = [
    "1. Construction: 6-layer all-polyimide HDI flex, 1+4+1. Adhesiveless PI cores, no-flow bond ply. No FR4.",
    "2. Hinge zones (hatched): In2/In3 flex core only, outer layers and bond ply removed, PI coverlay both sides.",
    "3. Min track / gap 50 / 50 um (exact) on all layers. Finished copper: outer 20 um, inner 12 um.",
    "4. Laser drill/pad 0.075/0.150 both sides and 0.100/0.200 F-In1. Buried and through 0.100/0.200 mm.",
    "5. Via-in-pad on ball-grid parts: copper filled and capped (VIPPO), planar to +/-5 um. Buried vias copper filled.",
    "6. Finish ENIG. LPI flex solder mask, green or black, both sides. No silkscreen required.",
    "7. Install-once bend to 8.7-11.6 mm radius (ring sizes 6-13). Not a dynamic flex.",
    "8. Quality IPC-6013 class 2. 100% electrical test against the IPC-D-356 netlist.",
    "9. No stiffeners; islands are held flat by the potting. Panelise with tabs at x=0 and the notch end only.",
    "10. Data: Gerber X2 + Excellon per span, ODB++ and IPC-2581 in the same package. Units mm.",
]


def main():
    import pcbnew
    import gen_pcb as G
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcb", default=str(HERE.parent / "onion_ring.kicad_pcb"))
    ap.add_argument("--out", default=str(HERE.parent / "fab" / "fab_drawing.pdf"))
    a = ap.parse_args()
    b = pcbnew.LoadBoard(a.pcb)
    spans = collections.Counter()
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            top, bot = t.TopLayer(), t.BottomLayer()
            spans[f"{b.GetLayerName(top)}-{b.GetLayerName(bot)} ({t.GetDrill()/1e6:.3f}/{t.GetWidth(top)/1e6:.3f})"] += 1
    fig = plt.figure(figsize=(16.5, 11.7))
    ax = fig.add_axes([0.04, 0.55, 0.92, 0.38])
    ax.set_aspect("equal")
    ax.add_patch(Rectangle((0, 0), G.BOARD_END, G.STRIP_W, fill=False, lw=1.5))
    ax.add_patch(Circle(G.MOTOR_C, G.MOTOR_R, fill=False, ls="--", lw=0.8))
    hinges = [(G.ISLANDS[k][1], G.ISLANDS[k + 1][0]) for k in range(len(G.ISLANDS) - 1)] + [(G.ISLANDS[-1][1], G.CELL_X[0])]
    for x0, x1 in hinges:
        ax.add_patch(Rectangle((x0, 0), x1 - x0, G.STRIP_W, hatch="////", fill=False, lw=0.5, color="tab:blue"))
    for k, (x0, x1) in enumerate(G.ISLANDS):
        ax.text((x0 + x1) / 2, G.STRIP_W + 0.4, f"island {k}", ha="center", fontsize=8)
    ax.add_patch(Rectangle((G.CELL_X[0], 0), G.BOARD_END - G.CELL_X[0], G.STRIP_W, fill=True, alpha=0.08, color="tab:orange"))
    ax.text((G.CELL_X[0] + G.BOARD_END) / 2, G.STRIP_W / 2, "under the cell: 6 layers, no vias for 30.6 < x < 53.6\n(cell tab lands x 27.7-30.5 allow vias); see Edge.Cuts for the finished profile",
            ha="center", va="center", fontsize=9)
    ax.annotate("", (0, -0.8), (G.BOARD_END, -0.8), arrowprops=dict(arrowstyle="<->"))
    ax.text(G.BOARD_END / 2, -1.4, f"{G.BOARD_END:.1f} mm", ha="center", fontsize=9)
    ax.annotate("", (-0.8, 0), (-0.8, G.STRIP_W), arrowprops=dict(arrowstyle="<->"))
    ax.text(-1.4, G.STRIP_W / 2, f"{G.STRIP_W:.1f}", rotation=90, va="center", fontsize=9)
    ax.text(hinges[0][0], -2.4, "5 x 0.80 mm hinges and 0.40 mm cell transition at x=27.20-27.60, In2/In3 + coverlay", color="tab:blue", fontsize=9)
    ax.text(G.MOTOR_C[0], G.MOTOR_C[1], "motor\n(off board)", ha="center", va="center", fontsize=7)
    ax.set_xlim(-3, 66); ax.set_ylim(-3, 8.5); ax.axis("off")
    ax.set_title("Onion Ring board rev E2 - DFM REVIEW ONLY (all dimensions mm)", fontsize=14, loc="left")

    sx = fig.add_axes([0.04, 0.05, 0.40, 0.45]); sx.axis("off")
    rows = [[n, f"{t*1000:.1f}", m or ("copper" if k == "copper" else "")] for n, k, t, m, *_ in flex_check.STACK]
    rows.append(["total", f"{flex_check.thickness()*1000:.0f}", f"hinge {1000*(flex_check.thickness(flex_check.CORE)+2*flex_check.COVERLAY):.0f} um"])
    tb = sx.table(cellText=rows, colLabels=["layer", "um", "material"], loc="upper left", colWidths=[0.22, 0.1, 0.68])
    tb.auto_set_font_size(False); tb.set_fontsize(8.5); tb.scale(1, 1.25)
    sx.set_title("Stack-up", loc="left", fontsize=11)

    nx = fig.add_axes([0.47, 0.05, 0.50, 0.45]); nx.axis("off")
    nx.set_title("Notes", loc="left", fontsize=11)
    y = 0.98
    for n in NOTES:
        nx.text(0, y, n, fontsize=9, va="top", wrap=True); y -= 0.065
    y -= 0.02
    nx.text(0, y, "Via spans (drill / pad mm): " + "; ".join(f"{k}: {v}" for k, v in sorted(spans.items())), fontsize=9,
            va="top", wrap=True)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out)
    fig.savefig(out.with_suffix(".png"), dpi=110)
    print("wrote", out, dict(spans))


if __name__ == "__main__":
    main()
