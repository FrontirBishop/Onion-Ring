#!/usr/bin/env python3
"""Photoreal renders of the ring assembly, built from the routed board (Mitsuba 3, CPU).

The flat board is wrapped onto its ring radius: x along the strip becomes the angle, y the
position across the band. Each footprint gets its own 3D model (the STEP the board uses, add_3d.py),
on the outer face (toward the cell) for top-side parts and on the inner face (toward the skin)
for bottom-side parts. Shell, resin window, cell and motor use the dimensions in docs/v2-design.md
and sim/charging (size 9).

    python3 sim/render/ring_render.py [--pcb board] [--spp 128] [--out DIR]
Writes ring_hero.png (closed ring) and ring_cutaway.png (shell and window cut open) and
ring_assembly.step (CadQuery is not used for the mesh; the STEP has shell, window, cell, motor,
board as solids for Fusion).
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "hardware" / "ring"))

R_IN = 18.9 / 2          # finger
WIN_T = 0.40             # resin window over the optics
BOARD_T = 0.253
SHELL_T = 0.30
BAND_W = 8.0
R_SHELL_IN = R_IN + 2.7
R_BOARD = R_IN + WIN_T + 0.05


def arc_block(r0, r1, a0, a1, z0, z1, n=48):
    """Curved block between radii r0..r1, angles a0..a1 (rad), axial z0..z1."""
    ang = np.linspace(a0, a1, n)
    verts, faces = [], []
    for a in ang:
        for r in (r0, r1):
            for z in (z0, z1):
                verts.append((r * math.cos(a), r * math.sin(a), z))
    V = np.array(verts)
    for i in range(n - 1):
        b0, b1 = 4 * i, 4 * (i + 1)
        # quads: inner (r0), outer (r1), bottom z0, top z1
        for (p, q) in ((0, 1), (2, 3), (0, 2), (1, 3)):
            pass
        quads = [(b0 + 0, b1 + 0, b1 + 1, b0 + 1), (b0 + 2, b0 + 3, b1 + 3, b1 + 2),
                 (b0 + 0, b0 + 2, b1 + 2, b1 + 0), (b0 + 1, b1 + 1, b1 + 3, b0 + 3)]
        for a, b, c, d in quads:
            faces += [(a, b, c), (a, c, d)]
    for b0, flip in ((0, False), (4 * (n - 1), True)):
        a, b, c, d = b0, b0 + 1, b0 + 3, b0 + 2
        faces += [(a, c, b), (a, d, c)] if not flip else [(a, b, c), (a, c, d)]
    m = trimesh.Trimesh(V, np.array(faces), process=True)
    m.fix_normals()
    return m


def ring(r0, r1, z0, z1, a0=0.0, a1=2 * math.pi, n=160):
    if abs(a1 - a0 - 2 * math.pi) < 1e-9:         # closed ring: watertight annulus
        m = trimesh.creation.annulus(r_min=r0, r_max=r1, height=z1 - z0, sections=n)
        m.apply_translation((0, 0, (z0 + z1) / 2))
        return m
    return arc_block(r0, r1, a0, a1, z0, z1, n)


_MESH = {}


def model_mesh(path):
    """Triangle mesh of a part's STEP model (the same file the board's 3D view uses), cached."""
    if path not in _MESH:
        import cadquery as cq
        shape = cq.importers.importStep(str(path))
        v, f = shape.val().tessellate(0.005, 0.3)
        _MESH[path] = (np.array([(p.x, p.y, p.z) for p in v]), np.array(f))
    return _MESH[path]


def parts(pcb):
    """Every footprint with its 3D model placed on the flat board: vertices in board millimetres,
    x along the strip, y across it (KiCad, down), z away from the board face the part sits on."""
    import pcbnew
    import add_3d
    b = pcbnew.LoadBoard(str(pcb))
    prj = Path(pcb).parent
    out = []
    for fp in b.GetFootprints():
        name = str(fp.GetFPID().GetLibItemName())
        if name not in add_3d.HEIGHT or not len(fp.Models()):
            continue
        m = fp.Models()[0]
        path = Path(str(m.m_Filename).replace("${KIPRJMOD}", str(prj)))
        if not path.exists():
            continue
        V, F = model_mesh(path)
        V = V + np.array([m.m_Offset.x, m.m_Offset.y, m.m_Offset.z])
        top = fp.GetLayer() == pcbnew.F_Cu
        if not top:                                   # KiCad flips bottom parts about the x axis
            V = V * np.array([1, -1, -1])
        th = math.radians(fp.GetOrientationDegrees())
        x = fp.GetPosition().x / 1e6 + V[:, 0] * math.cos(th) - V[:, 1] * math.sin(th)
        y = fp.GetPosition().y / 1e6 - (V[:, 0] * math.sin(th) + V[:, 1] * math.cos(th))
        z = np.abs(V[:, 2])
        t, rgb = add_3d.HEIGHT[name]
        out.append(dict(x=x, y=y, z=z, faces=F, rgb=rgb, top=top, name=name))
    return out


def build(pcb, cut=False):
    meshes = {}
    a_cut = (math.radians(-15), math.radians(170)) if cut else None   # opens the island side
    shell_ranges = [(0, 2 * math.pi)] if not cut else [(a_cut[1], 2 * math.pi + a_cut[0])]
    meshes["shell"] = [ring(R_SHELL_IN, R_SHELL_IN + SHELL_T, -BAND_W / 2, BAND_W / 2, *r) for r in shell_ranges]
    # side walls of the shell (titanium lips), 0.3 mm
    for z in (-BAND_W / 2, BAND_W / 2 - SHELL_T):
        meshes["shell"] += [ring(R_IN + 0.0, R_SHELL_IN, z, z + SHELL_T, *r) for r in shell_ranges]
    meshes["window"] = [ring(R_IN, R_IN + WIN_T, -BAND_W / 2 + SHELL_T, BAND_W / 2 - SHELL_T, *r) for r in shell_ranges]
    # board: strip wraps from angle 0; strip length 58.9 mm at the board radius
    rb = R_BOARD
    meshes["board"] = [arc_block(rb, rb + BOARD_T, 0, 58.9 / rb, -3.5, 3.5, 200)]
    meshes["cell"] = [arc_block(rb + BOARD_T + 0.05, rb + BOARD_T + 1.65, 27.6 / rb, 58.0 / rb, -3.5, 3.5, 120)]
    ac = 61.0 / rb
    motor = trimesh.creation.cylinder(radius=3.0, height=2.0, sections=64)
    rot = trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0])
    motor.apply_transform(rot)
    rm = rb + 1.0
    motor.apply_transform(trimesh.transformations.rotation_matrix(ac, [0, 0, 1]))
    motor.apply_translation((rm * math.cos(ac), rm * math.sin(ac), 0))
    meshes["motor"] = [motor]
    comps = {}
    for p in parts(pcb):
        a = p["x"] / rb
        r = rb + BOARD_T + p["z"] if p["top"] else rb - p["z"]
        V = np.stack([r * np.cos(a), r * np.sin(a), p["y"] - 3.5], axis=1)
        m = trimesh.Trimesh(V, p["faces"], process=True)
        m.fix_normals()
        comps.setdefault(p["rgb"], []).append(m)
    return meshes, comps


def render(meshes, comps, out, spp, cam_origin, target, fov=34, size=(1600, 1000)):
    import mitsuba as mi
    mi.set_variant("scalar_rgb")
    tmp = out.parent / "_mesh"
    tmp.mkdir(exist_ok=True)
    scene = {"type": "scene", "integrator": {"type": "path", "max_depth": 10},
             "sensor": {"type": "perspective", "fov": fov,
                        "to_world": mi.ScalarTransform4f().look_at(origin=cam_origin, target=target, up=[0, 0, 1]),
                        "film": {"type": "hdrfilm", "width": size[0], "height": size[1], "rfilter": {"type": "gaussian"}},
                        "sampler": {"type": "independent", "sample_count": spp}},
             "env": {"type": "constant", "radiance": {"type": "rgb", "value": [0.55, 0.57, 0.62]}},
             "key": {"type": "rectangle", "to_world": mi.ScalarTransform4f().look_at(origin=[40, -60, 70], target=[0, 0, 0], up=[0, 0, 1]).scale(25),
                     "emitter": {"type": "area", "radiance": {"type": "rgb", "value": [9, 8.6, 8.0]}}},
             "rim": {"type": "rectangle", "to_world": mi.ScalarTransform4f().look_at(origin=[-70, 40, 30], target=[0, 0, 0], up=[0, 0, 1]).scale(18),
                     "emitter": {"type": "area", "radiance": {"type": "rgb", "value": [5, 5.4, 6.2]}}},
             "floor": {"type": "rectangle", "to_world": mi.ScalarTransform4f().translate([0, 0, -12]).scale(400),
                       "bsdf": {"type": "diffuse", "reflectance": {"type": "rgb", "value": [0.82, 0.82, 0.84]}}}}
    mats = {
        "shell": {"type": "roughconductor", "material": "none", "alpha": 0.18,
                  "specular_reflectance": {"type": "rgb", "value": [0.62, 0.60, 0.57]}},
        "window": {"type": "roughplastic", "diffuse_reflectance": {"type": "rgb", "value": [0.03, 0.03, 0.035]}, "alpha": 0.05},
        "board": {"type": "roughplastic", "diffuse_reflectance": {"type": "rgb", "value": [0.45, 0.28, 0.06]}, "alpha": 0.25},
        "cell": {"type": "roughconductor", "material": "Al", "alpha": 0.6},
        "motor": {"type": "roughconductor", "material": "Cr", "alpha": 0.25},
    }
    k = 0
    for name, ms in meshes.items():
        for m in ms:
            p = tmp / f"m{k}.ply"; m.export(p); k += 1
            scene[f"s{k}"] = {"type": "ply", "filename": str(p), "bsdf": mats[name]}
    for rgb, ms in comps.items():
        m = trimesh.util.concatenate(ms)
        p = tmp / f"c{k}.ply"; m.export(p); k += 1
        scene[f"s{k}"] = {"type": "ply", "filename": str(p), "face_normals": True,
                          "bsdf": {"type": "twosided", "bsdf": {"type": "roughplastic", "diffuse_reflectance": {"type": "rgb", "value": list(rgb)}, "alpha": 0.2}}}
    img = mi.render(mi.load_dict(scene))
    mi.util.write_bitmap(str(out), img)
    print("wrote", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcb", default=str(ROOT / "hardware/ring/onion_ring.kicad_pcb"))
    ap.add_argument("--spp", type=int, default=96)
    ap.add_argument("--out", default=str(ROOT / "sim/render"))
    a = ap.parse_args()
    out = Path(a.out)
    meshes, comps = build(a.pcb, cut=False)
    render(meshes, comps, out / "ring_hero.png", a.spp, cam_origin=[34, -52, 30], target=[0, 0, -1])
    meshes, comps = build(a.pcb, cut=True)
    render(meshes, comps, out / "ring_cutaway.png", a.spp, cam_origin=[22, 44, 30], target=[0, 3, -1], fov=30)
    # assembly STEP for Fusion: shell, window, cell, board, motor as meshes -> STL bundle
    full, _ = build(a.pcb, cut=False)
    for name, ms in full.items():
        trimesh.util.concatenate(ms).export(out / f"ring_{name}.stl")
    print("wrote STL parts for CAD import:", ", ".join(full))


if __name__ == "__main__":
    main()
