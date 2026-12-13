#!/usr/bin/env python3
"""Per-layer pictures of the board with the power nets in colour, for reports.

    python3 checks/render_board.py --pcb onion_ring.kicad_pcb --out layers.png [--scale 40]

Each copper layer is one strip, top to bottom F, In1..In4, B. Planes and pours are drawn
as filled copper, tracks at their real width, pads, vias as dots. Signals are grey; the
supply nets get their own colours so a reader can follow the current path.
"""
import argparse

import pcbnew
from PIL import Image, ImageDraw, ImageFont

COL = {"GND": (70, 110, 200), "VSYS": (230, 120, 30), "VBAT": (210, 40, 40), "V1V8": (40, 160, 90),
       "CELL_N": (150, 40, 150), "CELL_T": (200, 110, 220), "PROT_D": (150, 40, 150), "VBUS_DOCK": (200, 170, 0),
       "COIL_A": (0, 160, 170), "COIL_B": (0, 160, 170), "MOTOR_3V0": (120, 80, 40)}
SIG = (150, 150, 150)
LAYERS = [("F.Cu", pcbnew.F_Cu), ("In1.Cu", pcbnew.In1_Cu), ("In2.Cu", pcbnew.In2_Cu),
          ("In3.Cu", pcbnew.In3_Cu), ("In4.Cu", pcbnew.In4_Cu), ("B.Cu", pcbnew.B_Cu)]


def colour(net, light=False):
    c = COL.get(net, SIG)
    if light:
        c = tuple(int(v + (255 - v) * 0.55) for v in c)
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcb", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scale", type=float, default=40.0)
    a = ap.parse_args()
    b = pcbnew.LoadBoard(a.pcb)
    bb = b.GetBoardEdgesBoundingBox()
    x0, y0 = pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY())
    W, H = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
    S, pad, lab = a.scale, 10, 26
    strip = int(H * S) + 2 * pad + lab
    img = Image.new("RGB", (int(W * S) + 2 * pad, strip * len(LAYERS) + 40), "white")
    dr = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    tracks = list(b.GetTracks())
    for k, (name, lid) in enumerate(LAYERS):
        oy = k * strip + lab
        P = lambda x, y: (pad + (x - x0) * S, oy + pad + (y - y0) * S)
        dr.text((pad, k * strip + 4), name + ("  (In2 GND plane, In3 split V1V8 | VSYS plane)" if k == 2 else ""),
                fill=(30, 30, 30), font=font)
        dr.rectangle([P(x0, y0), P(x0 + W, y0 + H)], outline=(0, 0, 0), fill=(250, 248, 240))
        for z in b.Zones():
            if z.GetIsRuleArea() or not z.IsOnLayer(lid) or not z.IsFilled():
                continue
            polys = z.GetFilledPolysList(lid)
            for i in range(polys.OutlineCount()):
                ol = polys.Outline(i)
                pts = [P(pcbnew.ToMM(ol.CPoint(j).x), pcbnew.ToMM(ol.CPoint(j).y)) for j in range(ol.PointCount())]
                if len(pts) > 2:
                    dr.polygon(pts, fill=colour(z.GetNetname(), light=True))
                for h in range(polys.HoleCount(i)):
                    hl = polys.Hole(i, h)
                    hp = [P(pcbnew.ToMM(hl.CPoint(j).x), pcbnew.ToMM(hl.CPoint(j).y)) for j in range(hl.PointCount())]
                    if len(hp) > 2:
                        dr.polygon(hp, fill=(250, 248, 240))
        for t in tracks:
            if t.Type() == pcbnew.PCB_TRACE_T and t.GetLayer() == lid:
                w = max(1, int(round(pcbnew.ToMM(t.GetWidth()) * S)))
                dr.line([P(pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)),
                         P(pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y))], fill=colour(t.GetNetname()), width=w)
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if not p.IsOnLayer(lid):
                    continue
                pb = p.GetBoundingBox()
                dr.rectangle([P(pcbnew.ToMM(pb.GetX()), pcbnew.ToMM(pb.GetY())),
                              P(pcbnew.ToMM(pb.GetRight()), pcbnew.ToMM(pb.GetBottom()))],
                             fill=colour(p.GetNetname()), outline=(60, 60, 60))
        for t in tracks:
            if t.Type() == pcbnew.PCB_VIA_T and t.IsOnLayer(lid):
                c = P(pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y))
                r = pcbnew.ToMM(t.GetWidth(lid)) * S / 2
                dr.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=colour(t.GetNetname()), outline=(0, 0, 0))
    ly = strip * len(LAYERS) + 8
    x = pad
    for n in ["VBAT", "CELL_N", "CELL_T", "VSYS", "V1V8", "GND", "VBUS_DOCK", "COIL_A", "MOTOR_3V0"]:
        dr.rectangle([x, ly, x + 22, ly + 20], fill=colour(n))
        dr.text((x + 28, ly), n, fill=(0, 0, 0), font=font)
        x += 40 + int(dr.textlength(n, font=font))
    dr.rectangle([x, ly, x + 22, ly + 20], fill=SIG)
    dr.text((x + 28, ly), "signals", fill=(0, 0, 0), font=font)
    img.save(a.out)
    print("wrote", a.out, img.size)


if __name__ == "__main__":
    main()
