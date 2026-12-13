#!/usr/bin/env python3
"""Rev E3 charging coil L11: the path of the hand-wound wire on the finger side (B side) of the board.

L11 is 3 turns of 0.15 mm enamelled copper wire. No copper is changed for it: the wire is laid on the
back of the board, tacked with UV adhesive, and its two ends are soldered to the existing L11 pads on
the shell side. This file is the single definition of the path. It

  check   verifies the path against every part on the B side of the real board (body outlines)
  draw    writes the path and the lead route onto the User.1 layer of the board (drawing only)
  plot    writes a winding drawing (PNG)

    python3 coil_lane.py check onion_ring.kicad_pcb
    python3 coil_lane.py draw  onion_ring.kicad_pcb
    python3 coil_lane.py plot  onion_ring.kicad_pcb out.png

Bundle shapes: "flat" = 3 wires side by side (0.45 mm wide, 0.15 mm high); "stack" = 2 wires with the
third on top (0.30 mm wide, 0.30 mm high) for the narrow places.
"""
import sys

WIRE = 0.15
TURNS = 3
HALF = {"flat": TURNS * WIRE / 2, "stack": WIRE}
HEIGHT = {"flat": WIRE, "stack": 2 * WIRE}
MIN_GAP = 0.03          # mm between the bundle edge and a part body; the wire is enamelled, the parts are potted afterwards
BOARD_X = (0.0, 58.9)
BOARD_Y = (0.0, 7.0)

# Centre line, in board mm (KiCad coordinates), following the ring once. Each entry: x, y, shape of the
# bundle from this point to the next. The turn closes across the gap between the board end (x 58.9) and
# the board start (x 0), where the wire simply continues at the same y.
PATH = [
    (27.40, 4.63, "flat"),     # start and end of the winding: leads leave here (see LEADS)
    (54.50, 4.60, "stack"),    # under the cell: past the dock pads (y > 5.44) and the electrodes E1, E3 (y < 4.31)
    (57.50, 6.80, "stack"),    # move to the edge lane before the board end
    (58.90, 6.80, "stack"),    # board end ... gap ... board start
    (0.00, 6.80, "stack"),     # island 1: edge lane outside TP5 (y < 6.61), D33 and L1
    (4.35, 6.80, "stack"),
    (5.15, 4.60, "flat"),      # across the first hinge, left of fiducial FID3
    (13.30, 4.60, "flat"),
    (14.80, 6.60, "flat"),     # round U5 (MAX30208, y 4.04 to 6.16) on the edge side
    (17.35, 6.60, "flat"),
    (18.40, 4.60, "stack"),
    (26.37, 4.63, "flat"),     # between LEDs D31/D30 (y < 4.38) and photodiodes PD3/PD2 (y > 4.89)
    (27.40, 4.63, "flat"),     # over the TVS D32 (0.30 mm high): the only part the wire crosses
]
CROSS_OK = {"D32": "0201-size TVS, 0.30 mm high; flat bundle on top reaches 0.45 mm of the 0.75 mm inner layer"}

# Leads: from the start/end point round the board edge at the hinge x 27.2-27.6 (no parts on either side),
# then on the shell side between D34 (y < 4.99) and Q11 (y > 5.29) to the two L11 pads.
LEADS_B = [(27.40, 4.63), (27.40, 7.00)]
LEADS_F = [(27.40, 7.00), (27.40, 5.14), (25.50, 5.14), (25.50, 4.75)], [(27.40, 7.00), (27.40, 5.14), (24.80, 5.14), (24.80, 4.75)]


def segments():
    out = []
    for (x0, y0, shape), (x1, y1, _) in zip(PATH, PATH[1:]):
        if abs(x0 - BOARD_X[1]) < 1e-6 and abs(x1 - BOARD_X[0]) < 1e-6:
            continue                                    # the gap between board end and board start
        out.append((x0, y0, x1, y1, shape))
    return out


def y_of_x(x):
    """Centre line y at board position x (used by the field model). Unique because the path is monotonic in x per section."""
    for x0, y0, x1, y1, _ in segments():
        lo, hi = min(x0, x1), max(x0, x1)
        if lo <= x <= hi and hi > lo:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    raise ValueError(x)


def length_on_board():
    return sum(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5 for x0, y0, x1, y1, _ in segments())


def _dist_seg_box(x0, y0, x1, y1, box, n=200):
    bx0, by0, bx1, by1 = box
    best = 1e9
    for i in range(n + 1):
        t = i / n
        x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        dx = max(bx0 - x, 0, x - bx1)
        dy = max(by0 - y, 0, y - by1)
        best = min(best, (dx * dx + dy * dy) ** 0.5)
    return best


def bodies(pcb, layer):
    import pcbnew
    b = pcbnew.LoadBoard(pcb)
    mm = pcbnew.ToMM
    out = []
    for f in b.GetFootprints():
        if f.GetLayer() != layer:
            continue
        r = f.GetBoundingBox(False, False)
        out.append((f.GetReference(), (mm(r.GetLeft()), mm(r.GetTop()), mm(r.GetRight()), mm(r.GetBottom()))))
    return out


def check(pcb):
    import pcbnew
    bad, rows = [], []
    for ref, box in bodies(pcb, pcbnew.B_Cu):
        for x0, y0, x1, y1, shape in segments():
            gap = _dist_seg_box(x0, y0, x1, y1, box) - HALF[shape]
            if gap < 0.25:
                rows.append((round(gap, 3), ref, shape, (x0, y0, x1, y1)))
            if gap < MIN_GAP and ref not in CROSS_OK:
                bad.append((ref, round(gap, 3)))
    for x0, y0, x1, y1, shape in segments():
        for y in (y0, y1):
            if not (BOARD_Y[0] + HALF[shape] <= y <= BOARD_Y[1] - HALF[shape]):
                bad.append(("board edge", y))
    # leads on the shell side
    for ref, box in bodies(pcb, pcbnew.F_Cu):
        if ref == "L11":
            continue
        for lead in LEADS_F:
            for (x0, y0), (x1, y1) in zip(lead, lead[1:]):
                gap = _dist_seg_box(x0, y0, x1, y1, box) - WIRE / 2
                if gap < 0.25:
                    rows.append((round(gap, 3), ref + " (shell side, lead)", "lead", (x0, y0, x1, y1)))
                if gap < MIN_GAP:
                    bad.append((ref + " lead", round(gap, 3)))
    seen = {}
    for gap, ref, shape, seg in sorted(rows):
        seen.setdefault(ref, (gap, shape))
    print("Closest parts to the wire (gap from the bundle edge to the part body, mm):")
    for ref, (gap, shape) in sorted(seen.items(), key=lambda kv: kv[1][0]):
        note = "  CROSSED: " + CROSS_OK[ref] if ref in CROSS_OK else ""
        print(f"  {ref:22s} {gap:6.3f}  {shape}{note}")
    print(f"Wire on the board per turn: {length_on_board():.1f} mm (strip is {BOARD_X[1]} mm)")
    print("COIL LANE", "FAIL " + str(bad) if bad else "PASS")
    return not bad


def draw(pcb):
    import pathlib
    import pcbnew
    pro = pathlib.Path(pcb).with_suffix(".kicad_pro")
    keep = pro.read_bytes()
    b = pcbnew.LoadBoard(pcb)
    layer = pcbnew.User_1
    b.SetLayerName(layer, "Coil.L11")
    for d in list(b.GetDrawings()):
        if d.GetLayer() == layer:
            b.Delete(d)

    def line(x0, y0, x1, y1, w):
        s = pcbnew.PCB_SHAPE(b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x0), pcbnew.FromMM(y0)))
        s.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
        s.SetWidth(pcbnew.FromMM(w))
        s.SetLayer(layer)
        b.Add(s)

    for x0, y0, x1, y1, shape in segments():
        line(x0, y0, x1, y1, 2 * HALF[shape])
    for (x0, y0), (x1, y1) in zip(LEADS_B, LEADS_B[1:]):
        line(x0, y0, x1, y1, 2 * WIRE)
    for lead in LEADS_F:
        for (x0, y0), (x1, y1) in zip(lead, lead[1:]):
            line(x0, y0, x1, y1, WIRE)
    t = pcbnew.PCB_TEXT(b)
    t.SetText("L11: 3 turns 0.15 mm enamelled wire on the finger side; ends round the edge at x 27.4 to the L11 pads (hardware/ring/coil_lane.py)")
    t.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(29.0), pcbnew.FromMM(-0.9)))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.5), pcbnew.FromMM(0.5)))
    t.SetTextThickness(pcbnew.FromMM(0.08))
    b.Add(t)
    b.Save(pcb)
    pro.write_bytes(keep)
    print("coil path drawn on layer User.1 (Coil.L11)")


def plot(pcb, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pcbnew
    fig, axes = plt.subplots(2, 1, figsize=(16, 5.2), gridspec_kw=dict(height_ratios=[1, 1]))
    for ax, (x_lo, x_hi) in zip(axes, ((-0.5, 30.0), (29.0, 59.4))):
        ax.add_patch(plt.Rectangle((0, 0), BOARD_X[1], BOARD_Y[1], fc="#f3efe6", ec="#555", lw=0.8))
        for ref, (x0, y0, x1, y1) in bodies(pcb, pcbnew.B_Cu):
            ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, fc="#c9c4b8" if ref not in CROSS_OK else "#e6b8a2", ec="#777", lw=0.4))
            if x_lo < (x0 + x1) / 2 < x_hi and (x1 - x0) * (y1 - y0) > 0.3:
                ax.text((x0 + x1) / 2, (y0 + y1) / 2, ref, ha="center", va="center", fontsize=4.5, color="#333")
        for x0, y0, x1, y1, shape in segments():
            ax.plot([x0, x1], [y0, y1], color="#b5651d" if shape == "flat" else "#7a3b00", lw=3.2 if shape == "flat" else 2.2, solid_capstyle="round")
        ax.plot(*zip(*LEADS_B), color="#b5651d", lw=1.6)
        for lead in LEADS_F:
            ax.plot(*zip(*lead), color="#1f6f8b", lw=1.0, ls="--")
        ax.set_xlim(x_lo, x_hi); ax.set_ylim(7.4, -0.4); ax.set_aspect("equal")
        ax.set_ylabel("y mm"); ax.tick_params(labelsize=7)
    axes[0].set_title("L11 wire coil on the finger side of the board (parts shown: finger side). Light brown: 3 wires side by side. "
                      "Dark brown: stacked 2 + 1. Dashed blue: leads on the shell side to the L11 pads.", fontsize=8, loc="left")
    axes[1].set_xlabel("x mm along the strip (the turn closes from x 58.9 back to x 0)")
    fig.tight_layout()
    fig.savefig(out, dpi=220)
    print("wrote", out)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "check":
        sys.exit(0 if check(sys.argv[2]) else 1)
    elif cmd == "draw":
        draw(sys.argv[2])
    elif cmd == "plot":
        plot(sys.argv[2], sys.argv[3])
