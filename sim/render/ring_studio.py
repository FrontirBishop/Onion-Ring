#!/usr/bin/env python3
"""Studio renders of the ring from the routed board (Blender Cycles, CPU).

    python3 board_extract.py ../../hardware/ring/onion_ring.kicad_pcb board.json
    python3 ring_studio.py --view hero|inner|cutaway|exploded|board|layers [--spp 220] [--scale 1.0] [--out DIR]
    python3 ring_studio.py --view exploded --save-blend --glb --no-render    # scene files only

Needs `pip install bpy numpy pillow` (bpy is Blender as a Python module). The set is a black mirror
table in a dark room with one soft key, an overhead softbox and two rim strips. The signature on
the band uses assets/GreatVibes.ttf (SIL Open Font Licence).

Geometry: US size 10 (19.8 mm inner diameter), 8.0 mm wide and 3.2 mm thick band, 0.30 mm titanium
shell with side lips, clear potting, the 58.9 x 7.0 mm flex board wrapped to its radius with every
footprint at its board position, the 27 mAh cell (30.5 x 7.0 x 1.6 mm), the 3-turn wire charging coil on the finger side and the
6 x 2 mm coin motor. The layers view pulls the six copper layers of the island section apart.
The outer edge radius of the shell is cosmetic.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"       # signature font (Great Vibes, SIL OFL)

# ---------------------------------------------------------------- dimensions (mm)
SIZE_DIA = 19.8
R_IN = SIZE_DIA / 2
BAND_W, BAND_T = 8.0, 3.2
SHELL_T, LIP_T = 0.30, 0.30
BOARD_T = 0.253
BOARD_L, BOARD_W = 58.9, 7.0
H_BOT = 0.75                      # tallest skin-side part (flush temperature sensor)
R_B0 = R_IN + H_BOT               # board inner face
R_B1 = R_B0 + BOARD_T
R_MID = (R_B0 + R_B1) / 2
R_S0 = R_IN + BAND_T - SHELL_T    # shell inner face
CELL = dict(x0=27.6, L=30.5, W=7.0, T=1.6, terrace=2.6)
MOTOR = dict(x=61.3, d=6.0, t=2.0)
NOTCH_C, NOTCH_R = 61.0, 3.1

# footprint name -> (long side, short side, height, kind)
PARTS = {
    "nRF54LM20B_CSP61": (3.02, 2.43, 0.40, "die"), "nPM1304_CSP": (3.08, 2.38, 0.40, "die"),
    "PTX30W_WLCSP16": (1.78, 1.78, 0.45, "die"), "W25Q64JW": (2.60, 2.03, 0.50, "die"),
    "AS7058A": (2.82, 2.55, 0.50, "die"), "NMOS_250x150": (1.00, 0.60, 0.35, "die"),
    "HSNT4_1010": (1.00, 1.00, 0.40, "mold"), "NMOS_F3": (0.73, 0.64, 0.35, "die"),
    "SLG59M1558V": (1.00, 1.00, 0.40, "mold"), "BMI323": (3.00, 2.50, 0.83, "mold"),
    "LIS2DUX12": (2.00, 2.00, 0.74, "mold"), "MAX30208": (2.00, 2.00, 0.75, "mold"),
    "BQ2970x_DSE": (1.50, 1.50, 0.40, "mold"), "LDO_X2SON4": (1.00, 1.00, 0.40, "mold"),
    "C_300x300": (0.60, 0.30, 0.30, "cap"), "C_500x550": (1.00, 0.50, 0.50, "cap"),
    "C_800x900": (1.60, 0.80, 0.80, "cap"), "R_300x300": (0.60, 0.30, 0.23, "res"),
    "NTC_300x300": (0.60, 0.30, 0.30, "ntc"), "L_300x300": (0.60, 0.30, 0.30, "ind"),
    "L_800x900": (1.60, 0.80, 0.50, "ind"), "FB": (0.60, 0.30, 0.30, "ind"),
    "TVS": (0.60, 0.30, 0.30, "diode"), "XTAL_600x1000": (2.00, 1.60, 0.50, "xtal"),
    "XTAL_600x500": (2.00, 1.20, 0.50, "xtal"), "SFH7016": (1.85, 1.65, 0.60, "led3"),
    "Photodiode": (2.00, 1.80, 0.60, "pd"), "RGB_LED_CA": (1.00, 1.00, 0.20, "rgb"),
}


# ---------------------------------------------------------------- board textures
def board_textures(board, out, ppm=80):
    """Per side: an RGB mask image. R = copper under the coverlay, G = exposed (gold) pad."""
    from PIL import Image, ImageDraw, ImageFilter
    W, H = int(BOARD_L * ppm), int(BOARD_W * ppm)
    paths = {}
    for side, cu, mask in (("F", "F.Cu", "F.Mask"), ("B", "B.Cu", "B.Mask")):
        cu_im = Image.new("L", (W, H), 0)
        pad_im = Image.new("L", (W, H), 0)
        d, dp = ImageDraw.Draw(cu_im), ImageDraw.Draw(pad_im)
        for f in board["fills"]:
            if f["layer"] == cu:
                d.polygon([(x * ppm, y * ppm) for x, y in f["pts"]], fill=150)
        for s in board["segments"]:
            if s["layer"] == cu:
                a, b, w = s["a"], s["b"], s["w"] * ppm
                d.line([(a[0] * ppm, a[1] * ppm), (b[0] * ppm, b[1] * ppm)], fill=255, width=max(1, round(w)))
                for p in (a, b):
                    d.ellipse([p[0] * ppm - w / 2, p[1] * ppm - w / 2, p[0] * ppm + w / 2, p[1] * ppm + w / 2], fill=255)
        for v in board["vias"]:
            if cu in v["layers"]:
                r = v["size"] * ppm / 2
                d.ellipse([v["p"][0] * ppm - r, v["p"][1] * ppm - r, v["p"][0] * ppm + r, v["p"][1] * ppm + r], fill=255)
        for fp in board["footprints"]:
            th = math.radians(fp["rot"])
            for p in fp["pads"]:
                if not any(l in (cu, "*.Cu") for l in p["layers"]):
                    continue
                x = fp["x"] + p["x"] * math.cos(th) + p["y"] * math.sin(th)
                y = fp["y"] - p["x"] * math.sin(th) + p["y"] * math.cos(th)
                w, h = p["size"]
                if round(p["rot"] / 90) % 2:
                    w, h = h, w
                box = [(x - w / 2) * ppm, (y - h / 2) * ppm, (x + w / 2) * ppm, (y + h / 2) * ppm]
                opened = any(l in (mask, "*.Mask") for l in p["layers"])
                for dr, im in ((d, None), (dp, None)) if opened else ((d, None),):
                    if p["shape"] == "circle":
                        dr.ellipse(box, fill=255)
                    else:
                        rad = min(w, h) * ppm * (p["rr"] if p["shape"] == "roundrect" else 0.0)
                        dr.rounded_rectangle(box, radius=rad, fill=255)
        cu_im = cu_im.filter(ImageFilter.GaussianBlur(0.8))
        pad_im = pad_im.filter(ImageFilter.GaussianBlur(0.6))
        rgb = Image.merge("RGB", (cu_im, pad_im, Image.new("L", (W, H), 0)))
        paths[side] = str(out / f"_board_{side}.png")
        rgb.save(paths[side])
    return paths


LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]


def copper_textures(board, out, ppm=80):
    """One mask image per copper layer (white = copper): zone fills, tracks, vias and pads."""
    from PIL import Image, ImageDraw
    W, H = int(BOARD_L * ppm), int(BOARD_W * ppm)
    paths = {}
    for cu in LAYERS:
        im = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(im)
        for f in board["fills"]:
            if f["layer"] == cu:
                d.polygon([(x * ppm, y * ppm) for x, y in f["pts"]], fill=255)
        for sg in board["segments"]:
            if sg["layer"] == cu:
                a, b, w = sg["a"], sg["b"], sg["w"] * ppm
                d.line([(a[0] * ppm, a[1] * ppm), (b[0] * ppm, b[1] * ppm)], fill=255, width=max(1, round(w)))
                for q in (a, b):
                    d.ellipse([q[0] * ppm - w / 2, q[1] * ppm - w / 2, q[0] * ppm + w / 2, q[1] * ppm + w / 2], fill=255)
        for v in board["vias"]:
            names = v["layers"]
            i0, i1 = sorted((LAYERS.index(names[0]), LAYERS.index(names[1])))
            if i0 <= LAYERS.index(cu) <= i1:
                r = v["size"] * ppm / 2
                d.ellipse([v["p"][0] * ppm - r, v["p"][1] * ppm - r, v["p"][0] * ppm + r, v["p"][1] * ppm + r], fill=255)
        for fp in board["footprints"]:
            th = math.radians(fp["rot"])
            for q in fp["pads"]:
                if not any(l in (cu, "*.Cu") for l in q["layers"]):
                    continue
                x = fp["x"] + q["x"] * math.cos(th) + q["y"] * math.sin(th)
                y = fp["y"] - q["x"] * math.sin(th) + q["y"] * math.cos(th)
                w, h = q["size"]
                if round(q["rot"] / 90) % 2:
                    w, h = h, w
                box = [(x - w / 2) * ppm, (y - h / 2) * ppm, (x + w / 2) * ppm, (y + h / 2) * ppm]
                if q["shape"] == "circle":
                    d.ellipse(box, fill=255)
                else:
                    d.rounded_rectangle(box, radius=min(w, h) * ppm * q["rr"], fill=255)
        paths[cu] = str(out / f"_cu_{cu.replace('.', '_')}.png")
        im.save(paths[cu])
    return paths


# ---------------------------------------------------------------- materials
def _mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return m, nt, out


def principled(name, color, metallic=0.0, rough=0.5, **kw):
    m, nt, out = _mat(name)
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metallic
    p.inputs["Roughness"].default_value = rough
    for k, v in kw.items():
        p.inputs[k].default_value = v
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def bump_noise(nt, target, scale, strength, distance=0.02, stretch=(1, 1, 1), detail=4.0):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = stretch
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = detail
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = strength
    bp.inputs["Distance"].default_value = distance
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    nt.links.new(mp.outputs[0], nz.inputs[0])
    nt.links.new(nz.outputs[0], bp.inputs["Height"])
    nt.links.new(bp.outputs[0], target.inputs["Normal"])
    return nz


FINISH_ROUGH = 0.15                 # polished titanium, no surface texture
ENGRAVE_AT = math.radians(100)      # centre of the signature on the outer face
ENGRAVE_H = 3.5                     # mm tall image strip (4:1)


def engraving_image(out, text="Onion Ring"):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    W, H = 2048, 512
    im = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(im)
    font = None
    for cand in (ASSETS / "GreatVibes.ttf", ASSETS / "Allura.ttf"):
        if cand.exists():
            font = ImageFont.truetype(str(cand), 330)
            break
    if font is None:
        font = ImageFont.load_default(200)
    box = d.textbbox((0, 0), text, font=font)
    d.text(((W - box[2] - box[0]) / 2, (H - box[3] - box[1]) / 2), text, fill=255, font=font)
    im = im.filter(ImageFilter.GaussianBlur(1.5))
    path = str(out / "_engrave.png")
    im.save(path)
    return path


def mat_titanium(engrave_path=None):
    m, nt, out = _mat("titanium")
    N, L = nt.nodes.new, nt.links.new
    p = N("ShaderNodeBsdfPrincipled")
    p.inputs["Metallic"].default_value = 1.0
    p.inputs["Anisotropic"].default_value = 0.0
    tg = N("ShaderNodeTangent")
    tg.direction_type = "RADIAL"
    tg.axis = "Z"
    L(tg.outputs[0], p.inputs["Tangent"])
    tc = N("ShaderNodeTexCoord")
    # brushing: fine lines running around the band
    mp = N("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.22, 0.22, 110.0)
    brush = N("ShaderNodeTexNoise")
    brush.inputs["Scale"].default_value = 6.0
    brush.inputs["Detail"].default_value = 8.0
    L(tc.outputs["Object"], mp.inputs[0])
    L(mp.outputs[0], brush.inputs[0])
    # handling marks: slow roughness variation
    smudge = N("ShaderNodeTexNoise")
    smudge.inputs["Scale"].default_value = 0.35
    smudge.inputs["Detail"].default_value = 3.0
    L(tc.outputs["Object"], smudge.inputs[0])
    # random hairline scratches
    mp2 = N("ShaderNodeMapping")
    mp2.inputs["Rotation"].default_value = (0.5, 0.3, 0.0)
    mp2.inputs["Scale"].default_value = (0.6, 14.0, 14.0)
    scr = N("ShaderNodeTexNoise")
    scr.inputs["Scale"].default_value = 9.0
    scr.inputs["Detail"].default_value = 2.0
    L(tc.outputs["Object"], mp2.inputs[0])
    L(mp2.outputs[0], scr.inputs[0])
    scr_r = N("ShaderNodeMapRange")
    scr_r.inputs["From Min"].default_value = 0.68
    scr_r.inputs["From Max"].default_value = 0.72
    L(scr.outputs[0], scr_r.inputs["Value"])
    r1 = N("ShaderNodeMapRange")
    r1.inputs["To Min"].default_value = 0.15
    r1.inputs["To Max"].default_value = 0.22
    L(brush.outputs[0], r1.inputs["Value"])
    r2 = N("ShaderNodeMapRange")
    r2.inputs["From Min"].default_value = 0.35
    r2.inputs["From Max"].default_value = 0.75
    r2.inputs["To Min"].default_value = 0.0
    r2.inputs["To Max"].default_value = 0.02
    L(smudge.outputs[0], r2.inputs["Value"])
    rough = N("ShaderNodeMath")
    rough.operation = "ADD"
    L(r1.outputs[0], rough.inputs[0])
    L(r2.outputs[0], rough.inputs[1])
    height = N("ShaderNodeMath")
    height.operation = "SUBTRACT"
    L(brush.outputs[0], height.inputs[0])
    sc2 = N("ShaderNodeMath")
    sc2.operation = "MULTIPLY"
    sc2.inputs[1].default_value = 1.5
    L(scr_r.outputs[0], sc2.inputs[0])
    L(sc2.outputs[0], height.inputs[1])
    base = (0.52, 0.49, 0.455, 1)
    rough_out, height_out = rough.outputs[0], height.outputs[0]
    if engrave_path:
        rot = N("ShaderNodeMapping")
        rot.inputs["Rotation"].default_value = (0, 0, -ENGRAVE_AT)
        L(tc.outputs["Object"], rot.inputs[0])
        sx = N("ShaderNodeSeparateXYZ")
        L(rot.outputs[0], sx.inputs[0])
        ang = N("ShaderNodeMath")
        ang.operation = "ARCTAN2"
        L(sx.outputs["Y"], ang.inputs[0])
        L(sx.outputs["X"], ang.inputs[1])
        span = 4 * ENGRAVE_H / (R_IN + BAND_T)
        u = N("ShaderNodeMath")
        u.operation = "MULTIPLY_ADD"
        u.inputs[1].default_value = 1 / span
        u.inputs[2].default_value = 0.5
        L(ang.outputs[0], u.inputs[0])
        v = N("ShaderNodeMath")
        v.operation = "MULTIPLY_ADD"
        v.inputs[1].default_value = 1 / ENGRAVE_H
        v.inputs[2].default_value = 0.5
        L(sx.outputs["Z"], v.inputs[0])
        uv = N("ShaderNodeCombineXYZ")
        L(u.outputs[0], uv.inputs[0])
        L(v.outputs[0], uv.inputs[1])
        tex = N("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(engrave_path)
        tex.image.colorspace_settings.name = "Non-Color"
        tex.extension = "CLIP"
        L(uv.outputs[0], tex.inputs[0])
        rad = N("ShaderNodeVectorMath")
        rad.operation = "LENGTH"
        flat = N("ShaderNodeVectorMath")
        flat.operation = "MULTIPLY"
        flat.inputs[1].default_value = (1, 1, 0)
        L(tc.outputs["Object"], flat.inputs[0])
        L(flat.outputs[0], rad.inputs[0])
        outer = N("ShaderNodeMath")
        outer.operation = "GREATER_THAN"
        outer.inputs[1].default_value = R_IN + BAND_T - 0.05
        L(rad.outputs["Value"], outer.inputs[0])
        mask = N("ShaderNodeMath")
        mask.operation = "MULTIPLY"
        L(tex.outputs[0], mask.inputs[0])
        L(outer.outputs[0], mask.inputs[1])
        col = N("ShaderNodeMix")
        col.data_type = "RGBA"
        col.inputs["A"].default_value = base
        col.inputs["B"].default_value = (0.11, 0.105, 0.10, 1)     # laser-marked titanium
        L(mask.outputs[0], col.inputs["Factor"])
        L(col.outputs["Result"], p.inputs["Base Color"])
        rm = N("ShaderNodeMix")
        rm.inputs["B"].default_value = 0.42
        L(mask.outputs[0], rm.inputs["Factor"])
        L(rough_out, rm.inputs["A"])
        rough_out = rm.outputs["Result"]
        an = N("ShaderNodeMath")
        an.operation = "MULTIPLY_ADD"
        an.inputs[1].default_value = 0.0
        an.inputs[2].default_value = 0.0
        L(mask.outputs[0], an.inputs[0])
        L(an.outputs[0], p.inputs["Anisotropic"])
        hm = N("ShaderNodeMath")
        hm.operation = "MULTIPLY_ADD"
        hm.inputs[1].default_value = -6.0
        L(mask.outputs[0], hm.inputs[0])
        L(height_out, hm.inputs[2])
        height_out = hm.outputs[0]
    else:
        p.inputs["Base Color"].default_value = base
    p.inputs["Roughness"].default_value = FINISH_ROUGH
    if engrave_path:
        rm.inputs["A"].default_value = FINISH_ROUGH
        for sock in (rm.inputs["A"], hm.inputs[2]):
            while sock.links:
                nt.links.remove(sock.links[0])
        hm.inputs[2].default_value = 0.0
        L(rm.outputs["Result"], p.inputs["Roughness"])
        bp = N("ShaderNodeBump")
        bp.inputs["Strength"].default_value = 0.3
        bp.inputs["Distance"].default_value = 0.004
        L(hm.outputs[0], bp.inputs["Height"])
        L(bp.outputs[0], p.inputs["Normal"])
    L(p.outputs[0], out.inputs[0])
    return m


def mat_resin():
    m, nt, out = _mat("resin")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.985, 0.975, 0.945, 1)
    p.inputs["Roughness"].default_value = 0.03
    p.inputs["IOR"].default_value = 1.52
    p.inputs["Transmission Weight"].default_value = 1.0
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = (0.93, 0.93, 0.92, 1)
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix.inputs[0])
    nt.links.new(p.outputs[0], mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m


def mat_board(name, image_path):
    m, nt, out = _mat(name)
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(image_path)
    tex.image.colorspace_settings.name = "Non-Color"
    tex.extension = "EXTEND"
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex.outputs[0], sep.inputs[0])
    cover = nt.nodes.new("ShaderNodeMix")
    cover.data_type = "RGBA"
    cover.inputs["A"].default_value = (0.012, 0.012, 0.013, 1)      # black coverlay
    cover.inputs["B"].default_value = (0.16, 0.085, 0.040, 1)      # copper showing through it
    nt.links.new(sep.outputs[0], cover.inputs["Factor"])
    gold = nt.nodes.new("ShaderNodeMix")
    gold.data_type = "RGBA"
    gold.inputs["B"].default_value = (1.0, 0.72, 0.30, 1)           # ENIG gold
    nt.links.new(sep.outputs[1], gold.inputs["Factor"])
    nt.links.new(cover.outputs["Result"], gold.inputs["A"])
    nt.links.new(gold.outputs["Result"], p.inputs["Base Color"])
    nt.links.new(sep.outputs[1], p.inputs["Metallic"])
    rg = nt.nodes.new("ShaderNodeMapRange")
    rg.inputs["To Min"].default_value = 0.42
    rg.inputs["To Max"].default_value = 0.30
    nt.links.new(sep.outputs[1], rg.inputs["Value"])
    nt.links.new(rg.outputs[0], p.inputs["Roughness"])
    h = nt.nodes.new("ShaderNodeMath")
    h.operation = "SUBTRACT"
    nt.links.new(sep.outputs[0], h.inputs[0])
    nt.links.new(sep.outputs[1], h.inputs[1])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.6
    bp.inputs["Distance"].default_value = 0.03
    nt.links.new(h.outputs[0], bp.inputs["Height"])
    nt.links.new(bp.outputs[0], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def mat_layer(name, image_path):
    """Bare copper pattern on a translucent polyimide film."""
    m, nt, out = _mat(name)
    N, L = nt.nodes.new, nt.links.new
    tex = N("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(image_path)
    tex.image.colorspace_settings.name = "Non-Color"
    tex.extension = "EXTEND"
    film = N("ShaderNodeBsdfPrincipled")
    film.inputs["Base Color"].default_value = (0.55, 0.22, 0.02, 1)
    film.inputs["Roughness"].default_value = 0.12
    film.inputs["IOR"].default_value = 1.15
    film.inputs["Transmission Weight"].default_value = 0.6
    cu = N("ShaderNodeBsdfPrincipled")
    cu.inputs["Base Color"].default_value = (0.98, 0.62, 0.42, 1)
    cu.inputs["Metallic"].default_value = 1.0
    cu.inputs["Roughness"].default_value = 0.28
    bp = N("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.5
    bp.inputs["Distance"].default_value = 0.03
    L(tex.outputs[0], bp.inputs["Height"])
    L(bp.outputs[0], cu.inputs["Normal"])
    mix = N("ShaderNodeMixShader")
    L(tex.outputs[0], mix.inputs[0])
    L(film.outputs[0], mix.inputs[1])
    L(cu.outputs[0], mix.inputs[2])
    L(mix.outputs[0], out.inputs[0])
    return m


def mat_pouch():
    m, nt, out = _mat("pouch")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.36, 0.38, 0.42, 1)
    p.inputs["Metallic"].default_value = 1.0
    p.inputs["Roughness"].default_value = 0.58
    pass
    nt.links.new(p.outputs[0], out.inputs[0])
    return m


def mat_emit(name, color, strength):
    m, nt, out = _mat(name)
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = (*color, 1)
    e.inputs[1].default_value = strength
    nt.links.new(e.outputs[0], out.inputs[0])
    return m


def materials(tex, glow, engrave=None):
    M = {}
    M["shell"] = mat_titanium(engrave)
    M["resin"] = mat_resin()
    M["board_F"] = mat_board("board_F", tex["F"])
    M["board_B"] = mat_board("board_B", tex["B"])
    M["board_rim"] = principled("board_rim", (0.10, 0.055, 0.02), rough=0.5)
    M["pouch"] = mat_pouch()
    M["kapton"] = principled("kapton", (0.55, 0.30, 0.04), rough=0.25, **{"Coat Weight": 0.5})
    M["nickel"] = principled("nickel", (0.70, 0.68, 0.64), metallic=1.0, rough=0.35)
    M["steel"] = principled("steel", (0.62, 0.62, 0.63), metallic=1.0, rough=0.28)
    M["die"] = principled("die", (0.035, 0.037, 0.045), rough=0.22, **{"Specular IOR Level": 0.8})
    M["mold"] = principled("mold", (0.018, 0.018, 0.019), rough=0.55)
    M["mark"] = principled("mark", (0.33, 0.33, 0.34), rough=0.6)
    M["ceramic_cap"] = principled("ceramic_cap", (0.48, 0.36, 0.24), rough=0.5)
    M["ceramic_ntc"] = principled("ceramic_ntc", (0.16, 0.14, 0.12), rough=0.5)
    M["ferrite"] = principled("ferrite", (0.07, 0.07, 0.075), rough=0.6)
    M["alumina"] = principled("alumina", (0.80, 0.80, 0.78), rough=0.6)
    M["res_top"] = principled("res_top", (0.012, 0.012, 0.013), rough=0.35)
    M["term"] = principled("term", (0.78, 0.77, 0.74), metallic=1.0, rough=0.38)
    M["lid"] = principled("lid", (0.80, 0.74, 0.60), metallic=1.0, rough=0.25)
    M["xtal_base"] = principled("xtal_base", (0.10, 0.09, 0.08), rough=0.6)
    M["led_body"] = principled("led_body", (0.86, 0.86, 0.83), rough=0.45)
    M["pd_body"] = principled("pd_body", (0.02, 0.02, 0.022), rough=0.4)
    M["lens"] = principled("lens", (1, 1, 1), rough=0.05, **{"Transmission Weight": 1.0, "IOR": 1.5})
    M["pd_die"] = principled("pd_die", (0.02, 0.025, 0.10), metallic=0.6, rough=0.12)
    g = 6.0 if glow else 0.0
    M["die_green"] = principled("die_green", (0.05, 0.35, 0.10), rough=0.3,
                                **{"Emission Color": (0.10, 1.0, 0.25, 1), "Emission Strength": g})
    M["die_red"] = principled("die_red", (0.35, 0.05, 0.04), rough=0.3)
    M["die_ir"] = principled("die_ir", (0.10, 0.08, 0.09), rough=0.3)
    M["wire"] = principled("wire", (0.85, 0.36, 0.16), metallic=1.0, rough=0.25, **{"Coat Weight": 0.6, "Coat Roughness": 0.1})
    M["bond"] = principled("bond", (1.0, 0.75, 0.33), metallic=1.0, rough=0.3)
    return M


# ---------------------------------------------------------------- mesh helpers
_BOX = {}


def rbox(w, d, h, bev):
    """Bevelled box centred on x, y, from z = 0 to h. Returns (verts, faces)."""
    key = (round(w, 4), round(d, 4), round(h, 4), round(bev, 4))
    if key not in _BOX:
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(w, d, h), verts=bm.verts)
        bmesh.ops.translate(bm, vec=(0, 0, h / 2), verts=bm.verts)
        if bev > 0:
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bev, 0.45 * min(w, d, h)), segments=2,
                            affect="EDGES", profile=0.5)
        V = np.array([v.co[:] for v in bm.verts])
        F = [[v.index for v in f.verts] for f in bm.faces]
        bm.free()
        _BOX[key] = (V, F)
    V, F = _BOX[key]
    return V.copy(), F


def cyl(r, h, bev, seg=64):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=h)
    bmesh.ops.translate(bm, vec=(0, 0, h / 2), verts=bm.verts)
    rim = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6]
    bmesh.ops.bevel(bm, geom=rim, offset=bev, segments=3, affect="EDGES", profile=0.5)
    V = np.array([v.co[:] for v in bm.verts])
    F = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    return V, F


class Bag:
    """Collects triangles/quads per material."""

    def __init__(self):
        self.items = {}

    def add(self, mat, V, F):
        vs, fs, n = self.items.setdefault(mat, [[], [], 0])
        vs.append(np.asarray(V, float))
        fs.extend([[i + n for i in f] for f in F])
        self.items[mat][2] = n + len(V)

    def objects(self, prefix, M, parent, smooth_deg=35, xform=None):
        objs = []
        for mat, (vs, fs, _) in self.items.items():
            V = np.concatenate(vs)
            if xform is not None:
                V = xform(V)
            objs.append(make_obj(f"{prefix}_{mat}", V, fs, M[mat], parent, smooth_deg))
        return objs


def make_obj(name, V, F, mat, parent=None, smooth_deg=35, uv=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in V], [], F)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    if uv is not None:
        layer = me.uv_layers.new(name="uv")
        for loop in me.loops:
            layer.data[loop.index].uv = uv[loop.vertex_index]
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(smooth_deg))
    if isinstance(mat, (list, tuple)):
        for m in mat:
            me.materials.append(m)
    else:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def fillet(points, radii, seg=10):
    """Closed polygon with rounded corners."""
    out = []
    n = len(points)
    for i, (P, rad) in enumerate(zip(points, radii)):
        P = np.array(P, float)
        if rad <= 0:
            out.append(P)
            continue
        A, B = np.array(points[i - 1], float), np.array(points[(i + 1) % n], float)
        u, v = (A - P) / np.linalg.norm(A - P), (B - P) / np.linalg.norm(B - P)
        th = math.acos(np.clip(np.dot(u, v), -1, 1))
        d = rad / math.tan(th / 2)
        bis = (u + v) / np.linalg.norm(u + v)
        C = P + bis * rad / math.sin(th / 2)
        T1, T2 = P + u * d, P + v * d
        a1 = math.atan2(*(T1 - C)[::-1])
        a2 = math.atan2(*(T2 - C)[::-1])
        da = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
        for k in range(seg + 1):
            a = a1 + da * k / seg
            out.append(C + rad * np.array([math.cos(a), math.sin(a)]))
    return np.array(out)


def revolve(profile, a0=0.0, a1=2 * math.pi, n=360):
    """Surface of revolution of a closed (r, z) profile about Z; capped when the sweep is partial."""
    full = abs(a1 - a0 - 2 * math.pi) < 1e-9
    m = len(profile)
    steps = n if full else max(8, int(n * (a1 - a0) / (2 * math.pi)))
    angs = np.linspace(a0, a1, steps + (0 if full else 1), endpoint=not full)
    V = np.array([(r * math.cos(a), r * math.sin(a), z) for a in angs for r, z in profile])
    F = []
    na = len(angs)
    for i in range(na if full else na - 1):
        i2 = (i + 1) % na
        for j in range(m):
            j2 = (j + 1) % m
            F.append([i * m + j, i2 * m + j, i2 * m + j2, i * m + j2])
    if not full:
        F.append(list(range(m)))
        F.append([(na - 1) * m + j for j in range(m)][::-1])
    return V, F


# ---------------------------------------------------------------- flat <-> ring mapping
# Board space: x along the strip, y across it (KiCad, down), z above the board mid-plane (+ = top
# copper side = toward the shell).

def flat_xform(V):
    return np.stack([V[:, 0] - BOARD_L / 2, BOARD_W / 2 - V[:, 1], V[:, 2]], axis=1)


def wrap_soft(V):
    a = V[:, 0] / R_MID
    r = R_MID + V[:, 2]
    return np.stack([r * np.cos(a), r * np.sin(a), BOARD_W / 2 - V[:, 1]], axis=1)


def wrap_rigid(V, cx):
    a = cx / R_MID
    r = R_MID + V[:, 2]
    dx = V[:, 0] - cx
    return np.stack([r * math.cos(a) - dx * math.sin(a), r * math.sin(a) + dx * math.cos(a),
                     BOARD_W / 2 - V[:, 1]], axis=1)


# ---------------------------------------------------------------- parts
def board_mesh():
    xs = list(np.arange(0, 57.9, 0.2)) + list(np.linspace(57.9, BOARD_L, 14))
    cols = []
    for x in xs:
        if x <= NOTCH_C - NOTCH_R + 1e-9:
            cols.append([(0.0, BOARD_W)])
        else:
            dy = math.sqrt(max(NOTCH_R ** 2 - (x - NOTCH_C) ** 2, 0))
            cols.append([(0.0, BOARD_W / 2 - dy), (BOARD_W / 2 + dy, BOARD_W)])
    V, F, UV, MI = [], [], [], []

    def quad(pts, mi):
        n = len(V)
        for x, y, z in pts:
            V.append((x, y, z))
            UV.append((x / BOARD_L, 1 - y / BOARD_W))
        F.append([n, n + 1, n + 2, n + 3])
        MI.append(mi)

    t = BOARD_T / 2
    for i in range(len(xs) - 1):
        xa, xb = xs[i], xs[i + 1]
        ia, ib = cols[i], cols[i + 1]
        if len(ia) != len(ib):
            ia = [(0.0, BOARD_W / 2), (BOARD_W / 2, BOARD_W)]
        for (a0, a1), (b0, b1) in zip(ia, ib):
            quad([(xa, a0, t), (xb, b0, t), (xb, b1, t), (xa, a1, t)], 0)
            quad([(xa, a0, -t), (xb, b0, -t), (xb, b1, -t), (xa, a1, -t)], 1)
            for (ya, yb) in ((a0, b0), (a1, b1)):
                quad([(xa, ya, -t), (xb, yb, -t), (xb, yb, t), (xa, ya, t)], 2)
    for x, iv in ((xs[0], cols[0]), (xs[-1], cols[-1])):
        for y0, y1 in iv:
            quad([(x, y0, -t), (x, y1, -t), (x, y1, t), (x, y0, t)], 2)
    return np.array(V), F, UV, MI


def text_mesh(s, size):
    cu = bpy.data.curves.new("t", "FONT")
    cu.body = s
    cu.size = size
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    ob = bpy.data.objects.new("t", cu)
    bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    V = np.array([v.co[:] for v in me.vertices]) if len(me.vertices) else np.zeros((0, 3))
    F = [list(p.vertices) for p in me.polygons]
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(me)
    return V, F


def component(bag, fp):
    """Adds one footprint's body to bag in board space, with z measured as height above the
    mounting face (the caller places it on the right side)."""
    spec = PARTS.get(fp["name"])
    if not spec:
        return None
    a, b, h, kind = spec
    th = math.radians(fp["rot"])
    P = np.array([(fp["x"] + p["x"] * math.cos(th) + p["y"] * math.sin(th),
                   fp["y"] - p["x"] * math.sin(th) + p["y"] * math.cos(th)) for p in fp["pads"]])
    ext = P.max(0) - P.min(0)
    cx, cy = (P.max(0) + P.min(0)) / 2
    along_x = ext[0] >= ext[1]
    if kind in ("pd",):                      # two long pads side by side: body long side follows the pads
        along_x = not along_x
    w, d = (a, b) if along_x else (b, a)

    def put(mat, V, F, dx=0.0, dy=0.0, dz=0.0):
        bag.add(mat, V + np.array([cx + dx, cy + dy, dz]), F)

    def chip2(body_mat, term_len, top_mat=None):
        tl = term_len
        ux, uy = (1, 0) if along_x else (0, 1)
        blen = a - 2 * tl
        V, F = rbox(blen if along_x else b * 0.96, b * 0.96 if along_x else blen, h * 0.96, 0.02)
        put(body_mat, V, F, dz=0.01)
        if top_mat:
            V, F = rbox((blen - 0.04) if along_x else b * 0.8, b * 0.8 if along_x else (blen - 0.04), 0.012, 0)
            put(top_mat, V, F, dz=0.01 + h * 0.96)
        for s in (-1, 1):
            V, F = rbox(tl if along_x else b, b if along_x else tl, h, 0.03)
            off = s * (a - tl) / 2
            put("term", V, F, dx=ux * off, dy=uy * off)

    if kind == "die":
        V, F = rbox(w, d, h - 0.07, 0.015)
        put("die", V, F, dz=0.07)
        if min(w, d) > 1.5:
            lines = fp["value"].replace("-", "\n", 1).split("\n")[:2]
            sz = min(0.82 * w / (0.62 * max(len(l) for l in lines)), 0.34)
            TV, TF = text_mesh("\n".join(lines), sz)
            if len(TV):
                TV = TV * np.array([1, -1, 1])       # board y is down
                TV[:, 2] = h + 0.002
                put("mark", TV, [f[::-1] for f in TF])
    elif kind == "mold":
        V, F = rbox(w, d, h - 0.02, 0.03)
        put("mold", V, F, dz=0.02)
        V, F = cyl(0.09, 0.004, 0.001, 20)
        put("mark", V, F, dx=-w / 2 + 0.25, dy=-d / 2 + 0.25, dz=h)
    elif kind == "cap":
        chip2("ceramic_cap", a * 0.25)
    elif kind == "ntc":
        chip2("ceramic_ntc", a * 0.25)
    elif kind == "ind":
        chip2("ferrite", a * 0.22)
    elif kind == "diode":
        chip2("mold", a * 0.2)
    elif kind == "res":
        chip2("alumina", a * 0.25, top_mat="res_top")
    elif kind == "xtal":
        V, F = rbox(w, d, h * 0.6, 0.03)
        put("xtal_base", V, F)
        V, F = rbox(w - 0.2, d - 0.2, h * 0.4, 0.04)
        put("lid", V, F, dz=h * 0.6)
    elif kind in ("led3", "pd", "rgb"):
        body = "pd_body" if kind == "pd" else "led_body"
        wall, floor = 0.14, h * 0.45
        V, F = rbox(w, d, floor, 0.02)
        put(body, V, F)
        for sx, sy, ww, dd in ((-1, 0, wall, d), (1, 0, wall, d), (0, -1, w, wall), (0, 1, w, wall)):
            V, F = rbox(ww, dd, h - floor, 0.0)
            put(body, V, F, dx=sx * (w - wall) / 2, dy=sy * (d - wall) / 2, dz=floor)
        V, F = rbox(w - 2 * wall + 0.02, d - 2 * wall + 0.02, h - floor - 0.03, 0.0)
        put("lens", V, F, dz=floor + 0.005)
        if kind == "pd":
            V, F = rbox(w - 0.7, d - 0.7, 0.06, 0.0)
            put("pd_die", V, F, dz=floor)
        else:
            dies = ("die_green", "die_red", "die_ir") if kind == "led3" else ("die_red", "die_green", "pd_die")
            for k, dm in enumerate(dies):
                off = (k - 1) * (w - 2 * wall) / 3.2
                V, F = rbox(0.26, 0.26, 0.09, 0.0)
                put(dm, V, F, dx=off if along_x else 0, dy=0 if along_x else off, dz=floor)
    return cx


def build_parts(board, wrapped):
    """Returns ({material: bag for top-side parts}, ...) already transformed."""
    out = Bag()
    for fp in board["footprints"]:
        one = Bag()
        cx = component(one, fp)
        if cx is None:
            continue
        top = fp["layer"] == "F.Cu"
        for mat, (vs, fs, _) in one.items.items():
            V = np.concatenate(vs)
            z = V[:, 2] + BOARD_T / 2
            V[:, 2] = z if top else -z
            V = wrap_rigid(V, cx) if wrapped else flat_xform(V)
            out.add(mat, V, fs)
    return out


def cell_mesh():
    c = CELL
    bag = Bag()
    body_l = c["L"] - c["terrace"]
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(body_l, c["W"], c["T"]), verts=bm.verts)
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.5, segments=5, affect="EDGES", profile=0.5)
    for k in range(1, 150):
        x = -body_l / 2 + body_l * k / 150
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(x, 0, 0), plane_no=(1, 0, 0))
    V = np.array([v.co[:] for v in bm.verts])
    F = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    z0 = BOARD_T / 2 + 0.03
    V = V + np.array([c["x0"] + c["terrace"] + body_l / 2, BOARD_W / 2, z0 + c["T"] / 2])
    bag.add("pouch", V, F)
    # sealed terrace with the two tabs, under a strip of polyimide tape
    n = 14
    for k in range(n):
        xa = c["x0"] + c["terrace"] * k / n
        V, F = rbox(c["terrace"] / n + 0.01, c["W"] - 0.5, 0.22, 0.0)
        bag.add("pouch", V + np.array([xa + c["terrace"] / n / 2 + 0.3, BOARD_W / 2, z0 + c["T"] / 2 - 0.11]), F)
        V, F = rbox(c["terrace"] / n + 0.01, c["W"] - 1.4, 0.05, 0.0)
        bag.add("kapton", V + np.array([xa + c["terrace"] / n / 2 + 0.3, BOARD_W / 2, z0 + c["T"] / 2 + 0.11]), F)
    for dy in (-1.4, 1.4):
        for k in range(6):
            V, F = rbox(0.26, 1.2, 0.08, 0.0)
            bag.add("nickel", V + np.array([c["x0"] + 0.85 + 0.25 * k, BOARD_W / 2 + dy, z0 + 0.02]), F)
        V, F = rbox(0.08, 1.2, c["T"] / 2 - 0.1, 0.0)
        bag.add("nickel", V + np.array([c["x0"] + 2.35, BOARD_W / 2 + dy, z0 + 0.02]), F)
    return bag


def tube(P, r, sides=8):
    """Round wire along the polyline P (N x 3)."""
    P = np.asarray(P, float)
    T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    up = np.array([0.0, 0.0, 1.0])
    V, F = [], []
    for p, t in zip(P, T):
        n1 = np.cross(t, up)
        if np.linalg.norm(n1) < 1e-6:
            n1 = np.array([1.0, 0.0, 0.0])
        n1 /= np.linalg.norm(n1)
        n2 = np.cross(t, n1)
        for k in range(sides):
            a = 2 * math.pi * k / sides
            V.append(p + r * (math.cos(a) * n1 + math.sin(a) * n2))
    for i in range(len(P) - 1):
        for k in range(sides):
            k2 = (k + 1) % sides
            F.append([i * sides + k, i * sides + k2, (i + 1) * sides + k2, (i + 1) * sides + k])
    F.append(list(range(sides)))
    F.append([(len(P) - 1) * sides + k for k in range(sides)][::-1])
    return np.array(V), F


# Charging coil L11: 3 turns of 0.15 mm enamelled wire on the finger side of the board. Centre line in
# board mm (hardware/ring/coil_lane.py): x, y, bundle shape to the next point. "flat" = 3 wires side
# by side, "stack" = 2 wires with the third on top.
COIL_WIRE = 0.15
COIL_PATH = [(27.40, 4.63, "flat"), (54.50, 4.60, "stack"), (57.50, 6.80, "stack"), (58.90, 6.80, "stack"),
             (0.00, 6.80, "stack"), (4.35, 6.80, "stack"), (5.15, 4.60, "flat"), (13.30, 4.60, "flat"),
             (14.80, 6.60, "flat"), (17.35, 6.60, "flat"), (18.40, 4.60, "stack"), (26.37, 4.63, "flat"),
             (27.40, 4.63, "flat")]
COIL_OFFS = {"flat": [(-0.15, 0.075), (0.0, 0.075), (0.15, 0.075)],
             "stack": [(-0.075, 0.075), (0.075, 0.075), (0.0, 0.205)]}


def coil_mesh():
    """Three wires once round the ring plus the two leads to the L11 pads, in board space with x
    unrolled past the board end (the turn closes across the gap)."""
    circ = 2 * math.pi * R_MID
    pts = []
    passed_gap = False
    for i, (x, y, shape) in enumerate(COIL_PATH):
        if i and COIL_PATH[i - 1][0] > x + 30:
            passed_gap = True
        pts.append((x + (circ if passed_gap else 0.0), y, shape))
    xs, ys, wf = [], [], []
    for (x0, y0, sh), (x1, y1, _) in zip(pts, pts[1:]):
        n = max(2, int(abs(x1 - x0) / 0.15) + int(abs(y1 - y0) / 0.15))
        for k in range(n):
            t = k / n
            t2 = t * t * (3 - 2 * t) if abs(y1 - y0) > 0.5 else t      # ease the lane changes
            xs.append(x0 + (x1 - x0) * t)
            ys.append(y0 + (y1 - y0) * t2)
            wf.append(1.0 if sh == "flat" else 0.0)
    xs.append(pts[-1][0]); ys.append(pts[-1][1]); wf.append(1.0)
    xs, ys, wf = np.array(xs), np.array(ys), np.array(wf)
    ker = np.ones(9) / 9
    wf = np.convolve(np.pad(wf, 4, mode="edge"), ker, mode="valid")
    ys = np.convolve(np.pad(ys, 2, mode="edge"), np.ones(5) / 5, mode="valid")
    xr = xs - circ * (xs > BOARD_L + 4)
    lift = 0.30 * np.clip(1 - np.abs(xr - 26.66) / 0.55, 0, 1) ** 0.5       # over the TVS D32
    bag = Bag()
    for w in range(3):
        fo, so = COIL_OFFS["flat"][w], COIL_OFFS["stack"][w]
        dy = wf * fo[0] + (1 - wf) * so[0]
        h = wf * fo[1] + (1 - wf) * so[1] + lift
        P = np.stack([xs, ys + dy, -(BOARD_T / 2 + h)], axis=1)
        V, F = tube(P, COIL_WIRE / 2)
        bag.add("wire", V, F)
    zt, zb = BOARD_T / 2 + 0.08, -(BOARD_T / 2 + 0.08)
    for dx, pad_x in ((-0.09, 24.8), (0.09, 25.5)):
        x = 27.4 + dx
        ctrl = [(x, 4.63, zb), (x, 6.95, zb), (x, 7.09, zb * 0.5), (x, 7.10, 0), (x, 7.09, zt * 0.5), (x, 6.95, zt),
                (x, 5.14 - dx, zt), (pad_x, 5.14 - dx, zt), (pad_x, 4.75, zt)]
        P = []
        for a, b in zip(ctrl, ctrl[1:]):
            n = max(2, int(np.linalg.norm(np.subtract(b, a)) / 0.1))
            P += [tuple(np.array(a) + (np.array(b) - np.array(a)) * k / n) for k in range(n)]
        P.append(ctrl[-1])
        V, F = tube(np.array(P), COIL_WIRE / 2)
        bag.add("wire", V, F)
    return bag


def shell_profile():
    hw = BAND_W / 2
    ro = R_IN + BAND_T
    pts = [(R_IN, -hw), (ro, -hw), (ro, hw), (R_IN, hw), (R_IN, hw - LIP_T), (R_S0, hw - LIP_T),
           (R_S0, -hw + LIP_T), (R_IN, -hw + LIP_T)]
    rad = [0.22, 0.95, 0.95, 0.22, 0.05, 0.62, 0.62, 0.05]
    return fillet(pts, rad, seg=14)


def resin_profile(liner=False):
    hw = BAND_W / 2 - LIP_T
    r1 = R_B0 - 0.02 if liner else R_S0 - 0.01
    pts = [(R_IN, -hw), (r1, -hw), (r1, hw), (R_IN, hw)]
    rad = [0, 0.05 if liner else 0.60, 0.05 if liner else 0.60, 0]
    return fillet(pts, rad, seg=10)


# ---------------------------------------------------------------- scene
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    return sc


def empty(name, parent=None):
    e = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(e)
    e.parent = parent
    return e


def build_ring(board, M, root, cut=None, explode=0.0, liner=False):
    """Ring with its axis on local Z. cut = (a0, a1) keeps shell and resin only in that sweep.
    explode = axial spacing between shell, cell, board and inner liner."""
    groups = {k: empty(k, root) for k in ("g_shell", "g_cell", "g_board", "g_resin")}
    sweep = cut or (0.0, 2 * math.pi)
    V, F = revolve(shell_profile(), *sweep)
    make_obj("shell", V, F, M["shell"], groups["g_shell"], smooth_deg=40)
    V, F = revolve(resin_profile(liner), *sweep)
    make_obj("resin", V, F, M["resin"], groups["g_resin"], smooth_deg=40)
    V, F, UV, MI = board_mesh()
    ob = make_obj("board", wrap_soft(V), F, [M["board_F"], M["board_B"], M["board_rim"]], groups["g_board"], uv=UV)
    for p, mi in zip(ob.data.polygons, MI):
        p.material_index = mi
    build_parts(board, True).objects("part", M, groups["g_board"])
    cell_mesh().objects("cell", M, groups["g_cell"], xform=wrap_soft)
    coil_mesh().objects("coil", M, groups["g_board"], xform=wrap_soft, smooth_deg=60)
    V, F = cyl(MOTOR["d"] / 2, MOTOR["t"], 0.15)
    V = V + np.array([MOTOR["x"], BOARD_W / 2, R_IN + 0.45 - R_MID])
    make_obj("motor", wrap_rigid(V, MOTOR["x"]), F, M["steel"], groups["g_board"])
    if explode:
        groups["g_shell"].location.z = -1.5 * explode
        groups["g_cell"].location.z = -0.5 * explode
        groups["g_board"].location.z = 0.5 * explode
        groups["g_resin"].location.z = 1.5 * explode
    return groups


def build_flat(board, M, root):
    V, F, UV, MI = board_mesh()
    ob = make_obj("board", flat_xform(V), F, [M["board_F"], M["board_B"], M["board_rim"]], root, uv=UV)
    for p, mi in zip(ob.data.polygons, MI):
        p.material_index = mi
    build_parts(board, False).objects("part", M, root)


def build_layers(board, M, cu_tex, root, x1=27.2, gap=3.0, t=0.10):
    """The six copper layers of the island section (board x 0..x1) pulled apart, top copper with its
    parts at the top, finger side at the bottom. Returns the label anchors in world space."""
    mats = {n: mat_layer("cu_" + n, cu_tex[n]) for n in LAYERS}
    edge = principled("pi_edge", (0.45, 0.22, 0.03), rough=0.4)
    anchors = []
    for i, name in enumerate(LAYERS):
        z = (len(LAYERS) - 1 - i) * gap
        top = M["board_F"] if i == 0 else mats[name]
        bot = M["board_B"] if i == len(LAYERS) - 1 else mats[name]
        V, F, UV, MI = [], [], [], []
        nx = 60
        for k in range(nx):
            xa, xb = x1 * k / nx, x1 * (k + 1) / nx
            for zz, mi in ((t / 2, 0), (-t / 2, 1)):
                n = len(V)
                for x, y in ((xa, 0), (xb, 0), (xb, BOARD_W), (xa, BOARD_W)):
                    V.append((x - x1 / 2, BOARD_W / 2 - y, zz))
                    UV.append((x / BOARD_L, 1 - y / BOARD_W))
                F.append([n, n + 1, n + 2, n + 3]); MI.append(mi)
        n = len(V)
        hw = BOARD_W / 2
        for (xa, ya), (xb, yb) in (((0, -hw), (x1, -hw)), ((x1, -hw), (x1, hw)), ((x1, hw), (0, hw)), ((0, hw), (0, -hw))):
            n = len(V)
            V += [(xa - x1 / 2, ya, -t / 2), (xb - x1 / 2, yb, -t / 2), (xb - x1 / 2, yb, t / 2), (xa - x1 / 2, ya, t / 2)]
            UV += [(0, 0)] * 4
            F.append([n, n + 1, n + 2, n + 3]); MI.append(2)
        holder = empty("layer_" + name, root)
        holder.location.z = z
        ob = make_obj("sheet_" + name, np.array(V), F, [top, bot, edge], holder, uv=UV)
        for p, mi in zip(ob.data.polygons, MI):
            p.material_index = mi
        anchors.append(Vector((x1 / 2, -hw, z)))
        if i in (0, len(LAYERS) - 1):
            sub = dict(board, footprints=[f for f in board["footprints"]
                                          if f["x"] < x1 - 0.6 and (f["layer"] == "F.Cu") == (i == 0)])
            ph = empty("parts_" + name, holder)
            ph.location = (BOARD_L / 2 - x1 / 2, 0, (t / 2 - BOARD_T / 2) * (1 if i == 0 else -1))
            build_parts(sub, False).objects("lp" + str(i), M, ph)
    return anchors


LAYER_LABELS = ["L1  F.Cu  20 um  parts, shell side", "L2  In1.Cu  12 um", "L3  In2.Cu  12 um  flex core",
                "L4  In3.Cu  12 um  flex core", "L5  In4.Cu  12 um", "L6  B.Cu  20 um  sensors, finger side"]


def label(path, anchors, texts, note=None):
    """Writes the layer names next to their sheets on the saved frame."""
    from bpy_extras.object_utils import world_to_camera_view
    from PIL import Image, ImageDraw, ImageFont
    sc = bpy.context.scene
    bpy.context.view_layer.update()
    im = Image.open(path).convert("RGB")
    W, H = im.size
    d = ImageDraw.Draw(im)
    font = None
    for cand in ("/usr/share/fonts/opentype/inter/Inter-Medium.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(cand).exists():
            font = ImageFont.truetype(cand, int(H * 0.024))
            break
    font = font or ImageFont.load_default(int(H * 0.024))
    for a, txt in zip(anchors, texts):
        c = world_to_camera_view(sc, sc.camera, a)
        x, y = c.x * W, (1 - c.y) * H
        d.line([(x + 0.008 * W, y), (x + 0.05 * W, y)], fill=(150, 150, 155), width=max(1, H // 600))
        d.text((x + 0.058 * W, y), txt.replace(" um", " \u00b5m"), fill=(225, 225, 228), font=font, anchor="lm")
    if note:
        d.text((0.03 * W, 0.955 * H), note, fill=(150, 150, 155), font=font, anchor="lm")
    im.save(path)


def studio(key=1.0, rim=1.0, top=1.0, top_loc=(0, 90, 150), table_rough=0.03, **_):
    """Low-key set: black mirror table, black room, a long overhead softbox for the main highlight,
    two thin strip lights behind for rim light and a small warm kicker in front."""
    sc = bpy.context.scene
    world = bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.004, 0.004, 0.005, 1)
    bg.inputs[1].default_value = 1.0
    m, mt, out = _mat("floor")
    p = mt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.004, 0.004, 0.005, 1)
    p.inputs["Roughness"].default_value = table_rough
    p.inputs["Specular IOR Level"].default_value = 1.0 if table_rough < 0.2 else 0.1
    p.inputs["IOR"].default_value = 1.6
    p.inputs["Coat Weight"].default_value = 0.0
    mt.links.new(p.outputs[0], out.inputs[0])
    V = np.array([(-3000, -3000, 0), (3000, -3000, 0), (3000, 3000, 0), (-3000, 3000, 0)], float)
    make_obj("table", V, [[0, 1, 2, 3]], m)

    def softbox(name, loc, target, size, strength, color=(1, 1, 1), fade=True):
        w, h = size
        V = np.array([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)])
        mm, nt, o = _mat(name)
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*color, 1)
        if fade:      # softbox falloff toward its edges, so highlights have a gradient
            tc = nt.nodes.new("ShaderNodeTexCoord")
            mp = nt.nodes.new("ShaderNodeMapping")
            mp.inputs["Location"].default_value = (-0.5, -0.5, 0)
            mp.inputs["Scale"].default_value = (2, 2, 1)
            g = nt.nodes.new("ShaderNodeTexGradient")
            g.gradient_type = "QUADRATIC_SPHERE"
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            mul.inputs[1].default_value = strength * 1.6
            nt.links.new(tc.outputs["UV"], mp.inputs[0])
            nt.links.new(mp.outputs[0], g.inputs[0])
            nt.links.new(g.outputs[1], mul.inputs[0])
            nt.links.new(mul.outputs[0], e.inputs[1])
        else:
            e.inputs[1].default_value = strength
        nt.links.new(e.outputs[0], o.inputs[0])
        uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
        ob = make_obj(name, V, [[0, 1, 2, 3]], mm, uv=uv)
        ob.location = loc
        ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        ob.visible_camera = False
        return ob

    softbox("top", top_loc, (0, 0, 8), (220, 110), 10.0 * top, (1.0, 0.98, 0.96))
    softbox("key", (-150, -130, 70), (0, 0, 8), (190, 130), 9.0 * key, (1.0, 0.95, 0.88))
    softbox("strip_f", (75, -170, 45), (0, 0, 8), (16, 150), 26.0 * key, (0.92, 0.96, 1.0), fade=False)
    softbox("fill", (60, -300, 90), (0, 0, 10), (420, 220), 2.6 * key, (0.9, 0.94, 1.0))
    softbox("rim_r", (150, 110, 60), (0, 0, 10), (16, 200), 60.0 * rim, (0.78, 0.89, 1.0), fade=False)
    softbox("rim_l", (-160, 100, 55), (0, 0, 10), (16, 200), 40.0 * rim, (0.86, 0.93, 1.0), fade=False)


def camera(loc, target, lens=90, fstop=11, focus=None, res=(1600, 1000)):
    sc = bpy.context.scene
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    sc.collection.objects.link(cam)
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cd.lens = lens
    cd.sensor_width = 36
    cd.clip_start, cd.clip_end = 1, 5000
    cd.dof.use_dof = True
    cd.dof.focus_distance = (Vector(focus or target) - Vector(loc)).length
    cd.dof.aperture_fstop = fstop / 1000.0      # scene units are millimetres
    cd.dof.aperture_blades = 9
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = res
    return cam


def render_settings(spp, scale):
    sc = bpy.context.scene
    c = sc.cycles
    c.samples = spp
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.01
    c.use_denoising = True
    c.max_bounces = 16
    c.transmission_bounces = 16
    c.glossy_bounces = 8
    c.transparent_max_bounces = 16
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.sample_clamp_indirect = 8.0
    sc.render.resolution_percentage = int(100 * scale)
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - High Contrast"
    sc.render.image_settings.file_format = "PNG"
    sc.render.threads_mode = "AUTO"


def render(path, spp, scale):
    render_settings(spp, scale)
    sc = bpy.context.scene
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    finish(str(path))
    print("wrote", path)


def finish(path):
    """Lens finish on the saved frame: highlight bloom, vignette and a little sensor grain."""
    from PIL import Image, ImageFilter
    im = Image.open(path).convert("RGB")
    a = np.asarray(im).astype(np.float32) / 255.0
    hi = np.clip((a - 0.82) / 0.18, 0, 1) * a
    glow = Image.fromarray((np.clip(hi, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(im.size[0] / 90))
    a = 1 - (1 - a) * (1 - 0.5 * np.asarray(glow).astype(np.float32) / 255.0)
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    r2 = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2
    a *= (1 - 0.16 * np.clip(r2 / 2, 0, 1) ** 1.5)[..., None]
    rng = np.random.default_rng(7)
    
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)


def Rz(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Z")


def Rx(deg):
    return Matrix.Rotation(math.radians(deg), 4, "X")


def Ry(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Y")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--view", required=True)
    ap.add_argument("--board", default=str(HERE / "board.json"))
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--spp", type=int, default=256)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--spin", type=float, default=None)
    ap.add_argument("--text", default="Onion Ring")
    ap.add_argument("--save-blend", action="store_true", help="save the scene with textures packed")
    ap.add_argument("--glb", action="store_true", help="export the model (no lights or table) as GLB")
    ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    board = json.load(open(a.board))
    reset()
    tex = board_textures(board, out)
    M = materials(tex, glow=a.view == "inner", engrave=engraving_image(out, a.text))
    root = empty("ring")
    RO = R_IN + BAND_T
    v = a.view
    if v == "hero":
        build_ring(board, M, root)
        root.matrix_world = Matrix.Translation((-7, -9, BAND_W / 2)) @ Rz(270 - math.degrees(ENGRAVE_AT) - 6)
        root2 = empty("ring2")
        build_ring(board, M, root2)
        root2.matrix_world = Matrix.Translation((13, 17, RO)) @ Rz(-38) @ Rx(90) @ Rz(80)
        studio()
        camera((0, -160, 46), (3, 0, 7.5), lens=90, fstop=45, focus=(-7, -9 - RO, 4))
    elif v == "inner":
        build_ring(board, M, root)
        spin = 150 if a.spin is None else a.spin
        root.matrix_world = Matrix.Translation((0, 0, RO)) @ Rz(-24) @ Rx(90) @ Rz(spin)
        studio()
        camera((0, -85, 50), (0, 0.5, 5.0), lens=150, fstop=40, focus=(0, 0, 3.4))
    elif v == "cutaway":
        build_ring(board, M, root, cut=(math.radians(232), math.radians(360 + 18)))
        spin = 150 if a.spin is None else a.spin
        root.matrix_world = Matrix.Translation((0, 0, BAND_W / 2)) @ Rz(spin)
        studio()
        camera((0, -130, 62), (0, -1, 2.5), lens=125, fstop=70, focus=(0, -RO * 0.8, 3))
    elif v == "exploded":
        build_ring(board, M, root, explode=13.0, liner=True)
        spin = 150 if a.spin is None else a.spin
        root.matrix_world = Matrix.Translation((0, 0, RO + 6)) @ Rz(52) @ Rx(90) @ Rz(spin)
        studio(key=2.2, top=1.6)
        camera((0, -220, 95), (0, 0, RO + 5), lens=110, fstop=120)
    elif v == "board":
        build_flat(board, M, root)
        root.matrix_world = Matrix.Translation((0, 0, BOARD_T / 2 + 0.9)) @ Rz(24)
        studio(key=2.2, top=1.6)
        camera((-14, -95, 60), (-13, -1, 0.5), lens=105, fstop=45, focus=(-14, -5, 1))
    elif v == "layers":
        anchors = build_layers(board, M, copper_textures(board, out), root)
        root.matrix_world = Matrix.Translation((-8, 0, 1.6)) @ Rz(28)
        anchors = [root.matrix_world @ a for a in anchors]
        studio(key=2.0, top=2.2, table_rough=0.7)
        camera((0, -95, 105), (0, 1, 7.0), lens=90, fstop=90, focus=(-6, -4, 8))
    else:
        sys.exit("unknown view")
    if a.save_blend or a.glb:
        render_settings(a.spp, a.scale)
    if a.save_blend:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(out / f"onion_ring_{v}.blend"), compress=True)
    if a.glb:
        studio_names = {"table", "top", "key", "strip_f", "fill", "rim_r", "rim_l"}
        for ob in bpy.context.scene.objects:
            ob.select_set(ob.type in ("MESH", "EMPTY") and ob.name not in studio_names)
        bpy.ops.export_scene.gltf(filepath=str(out / f"onion_ring_{v}.glb"), export_format="GLB",
                                  use_selection=True, export_apply=True, export_yup=True)
    if a.no_render:
        return
    render(out / f"{v}.png", a.spp, a.scale)
    if v == "layers":
        label(str(out / f"{v}.png"), anchors, LAYER_LABELS,
              note="Island section of the six-layer flex, layers pulled apart. 25 \u00b5m polyimide between layers.")


if __name__ == "__main__":
    main()
