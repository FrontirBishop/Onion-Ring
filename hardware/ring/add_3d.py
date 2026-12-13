#!/usr/bin/env python3
"""Give every footprint a 3D body for renders and the STEP model.

Standard packages use the official KiCad 3D library models (lib/3d/kicad/, see KICAD below):
0201/0402/0603 chips, the LGA-12 and Bosch LGA-14 IMUs, the WSON-6 protector and the 2016 crystal.
Parts with no public vendor or library model (nRF54 CSP61, nPM1304, PTX30W and W25Q64JW WLCSPs,
AS7058A, MAX30208, SFH 7016, SFH 2704, APGF1012 LED, SLG59M1558V, CSD17483F4, 0201 TVS/Schottky,
2012 crystal) get a datasheet-sized model built here: body plus solder balls for the ball-grid parts,
and a clear lens for the optical parts. The list of vendor models that need a CAD-portal login is
in lib/3d/README.md.

The body footprint is the pad extent (plus the package outline for chips), the height comes from
the part's datasheet (HEIGHT below, mm). Models go to lib/3d/<name>.wrl and .step; the board refers
to the .wrl, and `kicad-cli pcb export step --subst-models` swaps in the .step of the same name.

    python3 add_3d.py [board]      # edits the board in place
    kicad-cli pcb render ...       # see README
"""
import sys
from pathlib import Path

import pcbnew

import gen_pcb as G

HERE = Path(__file__).resolve().parent
LIB = HERE / "lib" / "3d"

# Body height (mm) and colour by footprint name. Heights from the datasheets' package drawings.
HEIGHT = {
    "nRF54LM20B_CSP61": (0.40, (0.12, 0.12, 0.13)), "nPM1304_CSP": (0.40, (0.12, 0.12, 0.13)),
    "AS7058A": (0.50, (0.15, 0.15, 0.16)), "SLG59M1558V": (0.40, (0.12, 0.12, 0.13)),
    "PTX30W_WLCSP16": (0.45, (0.12, 0.12, 0.13)), "BMI323": (0.83, (0.15, 0.15, 0.16)),
    "LIS2DUX12": (0.74, (0.15, 0.15, 0.16)), "MAX30208": (0.75, (0.15, 0.15, 0.16)),
    "W25Q64JW": (0.50, (0.12, 0.12, 0.13)), "BQ2970x_DSE": (0.40, (0.15, 0.15, 0.16)),
    "SFH7016": (0.60, (0.90, 0.90, 0.82)), "RGB_LED_CA": (0.20, (0.95, 0.95, 0.92)),
    "Photodiode": (0.60, (0.10, 0.10, 0.12)), "NMOS": (0.35, (0.12, 0.12, 0.13)),
    "LDO_X2SON4": (0.40, (0.12, 0.12, 0.13)),   # TI X2SON (DQN) 0.4 mm max
    "C": (0.30, (0.62, 0.50, 0.34)), "R": (0.25, (0.10, 0.10, 0.10)), "L": (0.50, (0.25, 0.25, 0.27)),
    "FB": (0.30, (0.25, 0.25, 0.27)), "TVS": (0.30, (0.20, 0.20, 0.22)), "NTC": (0.30, (0.30, 0.25, 0.20)),
    "XTAL": (0.50, (0.75, 0.75, 0.78)), "D_Schottky": (0.30, (0.20, 0.20, 0.22)),
}
# footprint name -> {rounded pad-extent width: KiCad library model}. KiCad models are centred on
# the footprint origin in KiCad's standard orientation, which these footprints follow.
KICAD = {
    "C": {0.80: "C_0201_0603Metric", 1.45: "C_0402_1005Metric", 2.40: "C_0603_1608Metric"},
    "R": {0.80: "R_0201_0603Metric"}, "NTC": {0.80: "R_0201_0603Metric"},
    "L": {0.80: "L_0201_0603Metric", 2.40: "L_0603_1608Metric"}, "FB": {0.80: "L_0201_0603Metric"},
    "LIS2DUX12": {1.90: "LGA-12_2x2mm_P0.5mm"}, "BMI323": {2.80: "Bosch_LGA-14_3x2.5mm_P0.5mm"},
    "BQ2970x_DSE": {1.90: "WSON-6_1.5x1.5mm_P0.5mm"}, "XTAL": {2.00: "Crystal_SMD_2016-4Pin_2.0x1.6mm"},
}
BALLS = {"nRF54LM20B_CSP61", "nPM1304_CSP", "PTX30W_WLCSP16", "W25Q64JW"}   # wafer-level ball grids
LENS = {"SFH7016", "Photodiode", "RGB_LED_CA"}                              # clear epoxy top
SKIP = {"TestPad", "PogoPad", "Electrode", "Antenna", "Battery", "Motor", "Coil"}   # pads only / off board


def wrl(path, w, h, t, rgb):
    """Box from z=0 to z=t centred on the origin. KiCad VRML units are 0.1 inch."""
    s = 1 / 2.54
    x, y, z = w / 2 * s, h / 2 * s, t * s
    pts = [(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    path.write_text("#VRML V2.0 utf8\nShape {\n appearance Appearance { material Material { diffuseColor "
                    f"{rgb[0]} {rgb[1]} {rgb[2]} specularColor 0.3 0.3 0.3 shininess 0.4 }} }}\n"
                    " geometry IndexedFaceSet {\n  coord Coordinate { point [ "
                    + ", ".join(f"{a:.5f} {b:.5f} {c:.5f}" for a, b, c in pts) + " ] }\n  coordIndex [ "
                    + ", ".join(" ".join(map(str, f)) + " -1" for f in faces) + " ]\n }\n}\n")


def step(path, w, h, t, name="", pads=(), rgb=(0.15, 0.15, 0.16)):
    """Datasheet-sized body, exported as a coloured STEP assembly. Ball-grid parts: solder balls
    under a body on a 0.10 mm stand-off, pads (x, y, d) in the body frame. Optical parts: dark base
    with a clear lens on top."""
    import cadquery as cq
    asm = cq.Assembly()
    dark = cq.Color(*rgb)
    if name in BALLS and pads:
        so = 0.10
        asm.add(cq.Workplane("XY").workplane(offset=so).box(w, h, t - so, centered=(True, True, False)),
                name="body", color=dark)
        balls = None
        for x, y, d in pads:
            b = cq.Workplane("XY").sphere(min(d, 0.25) * 0.6).translate((x, y, so * 0.6))
            balls = b if balls is None else balls.union(b)
        asm.add(balls, name="balls", color=cq.Color(0.78, 0.78, 0.80))
    elif name in LENS:
        asm.add(cq.Workplane("XY").box(w, h, t * 0.45, centered=(True, True, False)), name="base",
                color=cq.Color(0.92, 0.92, 0.88) if name != "Photodiode" else cq.Color(0.1, 0.1, 0.12))
        asm.add(cq.Workplane("XY").workplane(offset=t * 0.45).box(w * 0.9, h * 0.9, t * 0.55, centered=(True, True, False))
                .edges(">Z").fillet(min(w, h) * 0.08), name="lens", color=cq.Color(0.75, 0.85, 0.95, 0.45))
    else:
        asm.add(cq.Workplane("XY").box(w, h, t, centered=(True, True, False)).edges("|Z").fillet(min(w, h) * 0.05),
                name="body", color=dark)
    asm.save(str(path), exportType="STEP")


def main():
    pcb = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "onion_ring.kicad_pcb"
    LIB.mkdir(parents=True, exist_ok=True)
    b = pcbnew.LoadBoard(str(pcb))
    made, n = set(), 0
    for fp in b.GetFootprints():
        name = str(fp.GetFPID().GetLibItemName())
        if name in SKIP or name not in HEIGHT:
            continue
        # extent of the pads in the footprint's own frame
        ang = fp.GetOrientationDegrees()
        fp.SetOrientationDegrees(0)
        xs, ys = [], []
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            xs += [bb.GetLeft(), bb.GetRight()]; ys += [bb.GetTop(), bb.GetBottom()]
        pos = fp.GetPosition()
        fp.SetOrientationDegrees(ang)
        if not xs:
            continue
        w = (max(xs) - min(xs)) / 1e6
        h = (max(ys) - min(ys)) / 1e6
        cx = ((max(xs) + min(xs)) / 2 - pos.x) / 1e6
        cy = ((max(ys) + min(ys)) / 2 - pos.y) / 1e6
        if name in ("C", "R", "L", "FB", "TVS", "NTC", "D_Schottky"):
            h = max(h, w * 0.5)               # chip body is as wide as the pads are tall
        t, rgb = HEIGHT[name]
        lib = KICAD.get(name, {}).get(round(w, 2))
        if lib:
            fname, off = f"${{KIPRJMOD}}/lib/3d/kicad/{lib}.step", (0, 0)
        else:
            # body = the datasheet package outline (gen_pcb.PKG), not the pad extent
            pk = G.PKG.get(name) or G.PKG.get({"XTAL": "XTAL_2012", "TVS": "D_Schottky"}.get(name, ""))
            if pk:
                w, h = pk["body"]
            key = f"{name}_{w:.2f}x{h:.2f}x{t:.2f}"
            if key not in made:
                pads = []
                if name in BALLS:
                    ang0 = fp.GetOrientationDegrees(); fp.SetOrientationDegrees(0)
                    pads = [((p.GetPosition().x - pos.x) / 1e6 - cx, -((p.GetPosition().y - pos.y) / 1e6 - cy),
                             min(p.GetSize().x, p.GetSize().y) / 1e6) for p in fp.Pads()]
                    fp.SetOrientationDegrees(ang0)
                wrl(LIB / f"{key}.wrl", w, h, t, rgb)
                step(LIB / f"{key}.step", w, h, t, name, pads, rgb)
                made.add(key)
            fname, off = f"${{KIPRJMOD}}/lib/3d/{key}.step", (cx, -cy)
        models = fp.Models()
        models.clear()
        m = pcbnew.FP_3DMODEL()
        m.m_Filename = fname
        m.m_Offset = pcbnew.VECTOR3D(off[0], off[1], 0)
        models.append(m)
        n += 1
    b.Save(str(pcb))
    print(f"3D bodies on {n} footprints, {len(made)} models in {LIB}")


if __name__ == "__main__":
    main()
