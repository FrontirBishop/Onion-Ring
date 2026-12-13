#!/usr/bin/env python3
"""Bending stress in the flex board, its copper and the solder joints (CalculiX, plane strain, NLGEOM).

Two 2D models, each a structured mesh of 8-node plane-strain quads (CPE8), layer by layer from
hardware/ring/checks/flex_check.py STACK:

  A. Skin-side part under the cell. The full 253 um stack is bent to the board radius of the ring
     size (the strip under the cell follows the ring), with an SFH 7016 emitter (1.85 x 0.6 mm,
     mould compound) soldered on the B side by two 0.35 mm SAC305 pads, 30 um thick. The B side
     faces the finger, so it is the concave side. This is the worst part: longest body on the bent
     stretch (the photodiodes are 2.0 mm but sit on the same pads pattern; the result scales).
  B. Hinge. Only the In2/In3 core with coverlay (104 um) continues through a 0.8 mm hinge that
     takes one island pitch of angle (flex_check), bent between two rigid islands.

The bend is imposed as a rotation of the two end faces about the stack mid-plane (geometrically
non-linear), so the strip takes the required curvature and the part resists it as it would.
Pass: copper strain below 10 % (install-once, flex_check), solder von Mises below 30 MPa
(SAC305 yield at 25 C, so no plastic creep from the static bend), polyimide below 230 MPa.

    python3 mech/fea_bend.py [--sizes 10 13]   (offered sizes 10-13; the board radius does not depend on the band)
Writes mech/out/fea_bend.json, fea_bend.csv and plots for the smallest size (fea_bend_*_size<N>.png).
"""
import argparse
import csv
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hardware/ring/checks"))
sys.path.insert(0, str(ROOT / "mech"))
import flex_check as FC  # noqa: E402
import ring_cad as RC  # noqa: E402

OUT = ROOT / "mech/out"
WORK = Path("/tmp/onion_bend")
# E MPa, nu, limit MPa (von Mises) or strain limit for copper
MAT = {"cu": (117e3, 0.34), "pi": (4.0e3, 0.34), "bond": (3.0e3, 0.35), "mask": (2.5e3, 0.35),
       "cover": (3.5e3, 0.34), "solder": (45e3, 0.36), "body": (18e3, 0.3), "steel": (193e3, 0.29),
       "ceramic": (120e3, 0.3), "silicon": (130e3, 0.28),
       "underfill": (8.0e3, 0.30)}     # capillary underfill (e.g. Henkel Loctite Eccobond UF 3810 class, 8 GPa)
STIFF = (0.05, 0.10, 0.15)   # stiffener thicknesses tried, mm (rev D only)
# Rev E: what is actually soldered on the bent strip under the cell (largest of each kind), and
# the optics on the flat island. (name, body length, pad length, body height, body material)
UNDER_CELL = [("C22 0402 C0G", 1.0, 0.25, 0.50, "ceramic"), ("Q50 CSD17483F4", 1.0, 0.30, 0.35, "silicon"),
              ("0201 chip", 0.6, 0.15, 0.30, "ceramic")]
ISLAND_PART = ("SFH 2704 photodiode", 2.0, 0.40, 0.60, "body")
SOLDER_YIELD = 35.0      # SAC305 at 25 C, elastic-perfectly plastic
LIM = {"cu_strain": 0.10, "solder": 30.0, "pi": 230.0}


def layer_kind(name, kind):
    if kind == "copper":
        return "cu"
    if "Mask" in name:
        return "mask"
    if kind == "prepreg":
        return "bond"
    return "pi"


class Mesh:
    """Structured 8-node quads on a rectilinear grid; cells get a material or stay empty."""

    def __init__(self, xs, ys):
        self.xs, self.ys = np.asarray(xs), np.asarray(ys)
        self.mat = {}

    def assign(self, x0, x1, y0, y1, m):
        for i in range(len(self.xs) - 1):
            for j in range(len(self.ys) - 1):
                xc, yc = (self.xs[i] + self.xs[i + 1]) / 2, (self.ys[j] + self.ys[j + 1]) / 2
                if x0 <= xc <= x1 and y0 <= yc <= y1:
                    self.mat[(i, j)] = m

    def write(self, path, end_faces, theta, pivot_y):
        nx, ny = len(self.xs), len(self.ys)
        # node grid at half spacing
        X = np.empty(2 * nx - 1); X[0::2] = self.xs; X[1::2] = (self.xs[:-1] + self.xs[1:]) / 2
        Y = np.empty(2 * ny - 1); Y[0::2] = self.ys; Y[1::2] = (self.ys[:-1] + self.ys[1:]) / 2
        nid = lambda a, b: a * len(Y) + b + 1
        used, elems = set(), {}
        for (i, j), m in self.mat.items():
            a, b = 2 * i, 2 * j
            n = [nid(a, b), nid(a + 2, b), nid(a + 2, b + 2), nid(a, b + 2),
                 nid(a + 1, b), nid(a + 2, b + 1), nid(a + 1, b + 2), nid(a, b + 1)]
            used.update(n)
            elems.setdefault(m, []).append(n)
        L = ["*NODE"]
        coords = {}
        for a in range(len(X)):
            for b in range(len(Y)):
                k = nid(a, b)
                if k in used:
                    L.append(f"{k}, {X[a]:.7g}, {Y[b]:.7g}")
                    coords[k] = (X[a], Y[b])
        eid = 1
        self.elem_mat, self.elem_nodes = {}, {}
        for m, lst in elems.items():
            L.append(f"*ELEMENT, TYPE=CPE8, ELSET=E{m.upper()}")
            for n in lst:
                L.append(f"{eid}, " + ", ".join(map(str, n)))
                self.elem_mat[eid] = m; self.elem_nodes[eid] = n
                eid += 1
        for m, (E, nu) in MAT.items():
            if m in elems:
                L += [f"*MATERIAL, NAME={m}", "*ELASTIC", f"{E}, {nu}"]
                if m == "solder":
                    L += ["*PLASTIC", f"{SOLDER_YIELD}, 0.", f"{SOLDER_YIELD * 1.01}, 1.0"]
                if m == "cu":      # electrodeposited copper, bilinear
                    L += ["*PLASTIC", "250., 0.", "320., 0.10"]
                L += [f"*SOLID SECTION, ELSET=E{m.upper()}, MATERIAL={m}", "1."]
        # end faces move as plane sections of a mid-plane arc of radius R = x_end / theta centred
        # below the strip (the B side is concave): no stretch of the mid-plane, exact curvature
        L.append("*BOUNDARY")
        x_l, x_r = end_faces
        yc = (pivot_y[0] + pivot_y[1]) / 2
        R = x_r / theta
        for k, (x, y) in coords.items():
            for xe in (x_l, x_r):
                if abs(x - xe) < 1e-9 and pivot_y[0] - 1e-9 <= y <= pivot_y[1] + 1e-9:
                    th = xe / R
                    dy = y - yc
                    ux = (R + dy) * math.sin(th) - xe
                    uy = (R + dy) * math.cos(th) - R - dy
                    L.append(f"{k}, 1, 1, {ux:.7g}")
                    L.append(f"{k}, 2, 2, {uy:.7g}")
        L = L[:]
        body = "\n".join(L)
        # print only the last increment (time 1.0)
        step = ("\n*STEP, NLGEOM, INC=200\n*STATIC\n0.05, 1.0, 1e-5, 0.1\n*NODE FILE\nU\n*EL FILE\nS, E\n"
                + "".join(f"*EL PRINT, ELSET=E{m.upper()}, FREQUENCY=10000\nS, E\n" for m in elems)
                + ("*EL PRINT, ELSET=ESOLDER, FREQUENCY=10000\nPEEQ\n" if "solder" in elems else "") + "*END STEP\n")
        Path(path).write_text(body + step)
        self.coords = coords


def run(name, mesh, ends, theta, pivot):
    WORK.mkdir(exist_ok=True)
    inp = WORK / f"{name}.inp"
    mesh.write(inp, ends, theta, pivot)
    subprocess.run(["ccx", "-i", name], cwd=WORK, check=True, stdout=subprocess.DEVNULL,
                   env={"OMP_NUM_THREADS": "4", "PATH": "/usr/bin:/bin"})
    S, E, mode, cur = {}, {}, None, None
    for line in (WORK / f"{name}.dat").read_text().splitlines():
        m = re.match(r"\s*(stresses|strains|equivalent plastic strain) \(elem.*for set (\S+) and time\s+(\S+)", line)
        if m:
            mode, cur = m.group(1), m.group(2)[1:].lower()
            if abs(float(m.group(3)) - 1.0) > 1e-6:
                mode = "skip"
            continue
        if mode == "skip":
            continue
        p = line.split()
        if mode == "equivalent plastic strain" and len(p) == 3:
            E.setdefault("peeq", []).append([float(t) for t in p] + [0] * 5); continue
        if mode and len(p) == 8:
            try:
                v = [float(t) for t in p]
            except ValueError:
                mode = None; continue
            (S if mode == "stresses" else E).setdefault(cur, []).append(v)
    S = {k: np.array(v) for k, v in S.items()}; E = {k: np.array(v) for k, v in E.items()}
    return S, E


def vm(s):
    sxx, syy, szz, sxy = s[:, 2], s[:, 3], s[:, 4], s[:, 5]
    return np.sqrt(0.5 * ((sxx - syy) ** 2 + (syy - szz) ** 2 + (szz - sxx) ** 2) + 3 * sxy ** 2)


def stack_layers(names=None):
    out, y = [], 0.0
    for n, kind, t, *_ in reversed(FC.STACK):          # from B side (y = 0) up to F side
        if names and n not in names:
            continue
        out.append((y, y + t, layer_kind(n, kind), n)); y += t
    return out, y


def model_part(size, stiffener=0.0, part=("SFH 7016", 1.85, 0.35, 0.60, "body")):
    L = RC.layout(size, RC.parts(ROOT / "hardware/ring/onion_ring.kicad_pcb"), "GRP1607030")
    R = L["r_mid"]
    layers, T = stack_layers()
    half = 3.0
    _, body_l, pad_l, body_h, bmat = part
    sol_t = 0.030
    xs = sorted(set(np.round(np.concatenate([np.linspace(-half, -1.2, 10), np.linspace(-1.2, 1.2, 97),
                                             np.linspace(1.2, half, 10)]), 6)))
    ys = sorted(set([0.0] + [l[1] for l in layers] + list(np.linspace(-sol_t, 0, 4)) +
                    list(np.linspace(-sol_t - body_h, -sol_t, 8))))
    # split thin layers in two through the thickness
    ys = sorted(set(ys + [(a + b) / 2 for a, b in zip(ys[:-1], ys[1:]) if b - a > 0.011 and a >= 0]))
    M = Mesh(xs, ys)
    for y0, y1, m, _ in layers:
        M.assign(-half, half, y0, y1, m)
    for xp in (-body_l / 2, body_l / 2 - pad_l):
        M.assign(xp, xp + pad_l, -sol_t, 0, "solder")
    M.assign(-body_l / 2, body_l / 2, -sol_t - body_h, -sol_t, bmat)
    if stiffener:
        # stainless stiffener bonded on the F side under the part: a flat facet 2.6 mm long
        M.ys = np.array(sorted(set(list(M.ys) + list(T + np.linspace(0, stiffener, 5)[1:]))))
        M.mat = {}
        for y0, y1, m, _ in layers:
            M.assign(-half, half, y0, y1, m)
        for xp in (-body_l / 2, body_l / 2 - pad_l):
            M.assign(xp, xp + pad_l, -sol_t, 0, "solder")
        M.assign(-body_l / 2, body_l / 2, -sol_t - body_h, -sol_t, bmat)
        M.assign(-1.3, 1.3, T, T + stiffener, "steel")
    theta = half / R                       # each end face turns by its arc angle
    tag = re.sub(r"\W", "", part[0])[:8]
    S, E = run(f"part{size}{tag}s{int(stiffener * 1000)}", M, (-half, half), theta, (0.0, T))
    return L, M, S, E, theta


def model_island(size, row, part=ISLAND_PART, edge_gap=None, underfill=False):
    """One flat island (full stack, 3.8 mm) between two half hinges (core + coverlay, 0.4 mm each),
    a photodiode soldered on the skin side in the middle. The two end faces (hinge mid-planes)
    turn by half the island-pitch angle each, so the hinges and the island share the bend as their
    stiffness decides. Shows whether the island really stays flat under the optics."""
    layers, T = stack_layers()
    core = [l for l in layers if l[3] in ("In2.Cu", "dielectric 3", "In3.Cu")]
    c0, c1 = min(l[0] for l in core), max(l[1] for l in core)
    IL, HL = 3.8, 0.8
    xe = IL / 2 + HL / 2
    _, body_l, pad_l, body_h, bmat = part
    sol_t = 0.030
    # edge_gap: the part sits with its end this far from the hinge (None = centred on the island)
    xc = 0.0 if edge_gap is None else IL / 2 - edge_gap - body_l / 2
    if edge_gap is None:
        xs = sorted(set(np.round(np.concatenate([np.linspace(-xe, -IL / 2, 9), np.linspace(-IL / 2, -1.2, 8),
                                                 np.linspace(-1.2, 1.2, 81), np.linspace(1.2, IL / 2, 8),
                                                 np.linspace(IL / 2, xe, 9)]), 6)))
    else:
        xs = sorted(set(np.round(np.concatenate([np.linspace(-xe, -IL / 2, 9), np.linspace(-IL / 2, IL / 2, 153),
                                                 np.linspace(IL / 2, xe, 9),
                                                 [xc - body_l / 2, xc - body_l / 2 + pad_l, xc + body_l / 2 - pad_l,
                                                  xc + body_l / 2]]), 6)))
    ys = sorted(set([0.0] + [l[1] for l in layers] + [c0 - FC.COVERLAY, c1 + FC.COVERLAY] +
                    list(np.linspace(-sol_t, 0, 4)) + list(np.linspace(-sol_t - body_h, -sol_t, 8))))
    ys = sorted(set(ys + [(a + b) / 2 for a, b in zip(ys[:-1], ys[1:]) if b - a > 0.011 and a >= 0]))
    M = Mesh(xs, ys)
    for y0, y1, m, _ in layers:
        M.assign(-IL / 2, IL / 2, y0, y1, m)
    for y0, y1, m, _ in core:
        M.assign(-xe, xe, y0, y1, m)
    for sx in (-1, 1):
        a, b = sorted((sx * IL / 2, sx * xe))
        M.assign(a, b, c0 - FC.COVERLAY, c0, "cover")
        M.assign(a, b, c1, c1 + FC.COVERLAY, "cover")
    for xp in (xc - body_l / 2, xc + body_l / 2 - pad_l):
        M.assign(xp, xp + pad_l, -sol_t, 0, "solder")
    if underfill:     # fill the stand-off between the joints, then put the joints back
        M.assign(xc - body_l / 2, xc + body_l / 2, -sol_t, 0, "underfill")
        for xp in (xc - body_l / 2, xc + body_l / 2 - pad_l):
            M.assign(xp, xp + pad_l, -sol_t, 0, "solder")
    M.assign(xc - body_l / 2, xc + body_l / 2, -sol_t - body_h, -sol_t, bmat)
    theta = math.radians(row["hinge_angle_deg"]) / 2
    S, E = run(f"island{size}" + ("" if edge_gap is None else f"_e{int(edge_gap * 1000)}") + ("_uf" if underfill else "")
               + f"_{int(body_l * 100)}", M, (-xe, xe), theta, (c0, c1))
    return M, S, E, theta


def model_hinge(size, row):
    names = ("In2.Cu", "dielectric 3", "In3.Cu")
    layers, T = stack_layers(names)
    # coverlay each side
    lay = [(0.0, FC.COVERLAY, "cover", "coverlay B")] + [(a + FC.COVERLAY, b + FC.COVERLAY, m, n) for a, b, m, n in layers]
    top = lay[-1][1]
    lay.append((top, top + FC.COVERLAY, "cover", "coverlay F"))
    T = top + FC.COVERLAY
    hl = 0.8
    xs = np.round(np.linspace(-hl / 2, hl / 2, 81), 6)
    ys = sorted(set([0.0] + [l[1] for l in lay]))
    ys = sorted(set(ys + [(a + b) / 2 for a, b in zip(ys[:-1], ys[1:])]))
    M = Mesh(xs, ys)
    for y0, y1, m, _ in lay:
        M.assign(-hl / 2, hl / 2, y0, y1, m)
    theta = math.radians(row["hinge_angle_deg"]) / 2
    S, E = run(f"hinge{size}", M, (-hl / 2, hl / 2), theta, (0.0, T))
    return M, S, E, theta, T


def plot_part(M, S, E, size, png, title, xlim=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    by = {}
    for m, arr in E.items():
        if m == "peeq":
            continue
        for row in arr:
            # equivalent (von Mises) total strain from the in-plane components
            exx, eyy, ezz, exy = row[2], row[3], row[4], row[5]
            ev = math.sqrt(2 / 3 * (exx ** 2 + eyy ** 2 + ezz ** 2 + 2 * exy ** 2))
            by.setdefault(int(row[0]), []).append(ev * 100)
    polys, vals = [], []
    for e, vs in by.items():
        polys.append([M.coords[k] for k in M.elem_nodes[e][:4]]); vals.append(max(vs))
    fig, ax = plt.subplots(figsize=(9, 3.2))
    pc = PolyCollection(polys, array=np.array(vals), cmap="magma", edgecolors="none")
    pc.set_clim(0, np.percentile(vals, 99.5))
    ax.add_collection(pc); ax.autoscale()
    if xlim:
        ax.set_xlim(*xlim)
    ax.set_xlabel("along the strip, mm"); ax.set_ylabel("through the stack, mm")
    cb = fig.colorbar(pc, ax=ax); cb.set_label("equivalent strain, %")
    ax.set_title(title, fontsize=10, loc="left")
    fig.tight_layout(); fig.savefig(png, dpi=160); plt.close(fig)


def soldered_under_cell():
    """Footprints with solder joints on the strip under the cell (bare pads and the cell tabs excluded)."""
    import pcbnew
    sys.path.insert(0, str(ROOT / "hardware/ring"))
    import gen_pcb as G
    import add_3d
    b = pcbnew.LoadBoard(str(ROOT / "hardware/ring/onion_ring.kicad_pcb"))
    out = []
    for fp in b.GetFootprints():
        name = str(fp.GetFPID().GetLibItemName())
        x = fp.GetPosition().x / 1e6
        pads_only = name in add_3d.SKIP or any(name.startswith(k + "_") for k in add_3d.SKIP)   # e.g. Electrode_1500x1500_E1
        if G.CELL_X[0] < x < G.BOARD_END and not pads_only:
            out.append(fp.GetReference())
    return sorted(out)


EDGE_PARTS = [("0402 cap", 1.0, 0.25, 0.50, "ceramic"), ("nRF54 CSP 3.14 mm", 3.14, 0.20, 0.45, "silicon"),
              ("SFH 2704 photodiode", 2.0, 0.40, 0.60, "body")]


def edge_sweep(size=7, gaps=(0.05, 0.15, 0.3, 0.5)):
    """Solder plastic strain for a part whose end sits `gap` from the hinge edge (rulebook F11)."""
    flex = {r["size"]: r for r in FC_rows()}
    rows = []
    for part in EDGE_PARTS:
        for g in gaps:
            if part[1] + g > 3.8 - 0.05:
                g = round((3.8 - part[1]) / 2, 3)         # widest part: centred, both ends this far
            M, S, E, th = model_island(size, flex[size], part=part, edge_gap=g)
            pe = E.get("peeq", np.zeros((1, 3)))[:, 2]
            r = dict(size=size, part=part[0], edge_gap_mm=g, solder_peeq95_pct=float(np.percentile(pe, 95) * 100),
                     solder_peeq_peak_pct=float(pe.max() * 100), solder_mises=float(vm(S["solder"]).max()),
                     cu_strain_pct=float(np.abs(E["cu"][:, 2:4]).max() * 100))
            r["ok"] = bool(r["solder_peeq95_pct"] < 0.1)
            rows.append(r)
            print(f"{part[0]:22s} gap {g:.2f} mm: solder PEEQ95 {r['solder_peeq95_pct']:.3f} % peak {r['solder_peeq_peak_pct']:.2f} %"
                  f" {r['solder_mises']:.1f} MPa, Cu {r['cu_strain_pct']:.2f} %  {'PASS' if r['ok'] else 'FAIL'}", flush=True)
            if part[0].startswith("0402") and g == gaps[0]:
                plot_part(M, S, E, size, OUT / f"fea_bend_edge_size{size}.png",
                          f"Size {size}: 0402 cap {g:.2f} mm from the hinge edge (strain)")
            if part[1] + g >= 3.8 - 0.05 - 1e-6:
                break
    with open(OUT / "fea_bend_edge.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    (OUT / "fea_bend_edge.json").write_text(json.dumps(rows, indent=1))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", type=int, nargs="+", default=[10, 13])
    ap.add_argument("--edge", action="store_true", help="only the hinge-edge sweep (rulebook F11)")
    a = ap.parse_args()
    if a.edge:
        rows = edge_sweep(min(a.sizes))
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    flex = {r["size"]: r for r in FC_rows()}
    rows = []
    under = soldered_under_cell()
    print("soldered parts under the cell:", under or "none")
    for size in a.sizes:
        r = dict(size=size, parts_under_cell=" ".join(under) or "none",
                 board_radius_mm=round(RC.layout(size, RC.parts(ROOT / "hardware/ring/onion_ring.kicad_pcb"), "GRP1607030")["r_mid"], 3))
        worst = (0.0, "none")
        for part in (UNDER_CELL if under else []):
            L, M, S, E, th = model_part(size, part=part)
            pe = E.get("peeq", np.zeros((1, 3)))[:, 2]
            tag = part[0].split()[0]
            r["board_radius_mm"] = round(L["r_mid"], 3)
            r[f"cell_{tag}_solder_peeq_pct"] = float(np.percentile(pe, 95) * 100)
            r[f"cell_{tag}_solder_peeq_peak_pct"] = float(pe.max() * 100)
            r[f"cell_{tag}_solder_mises"] = float(vm(S["solder"]).max())
            r[f"cell_{tag}_cu_strain_pct"] = float(np.abs(E["cu"][:, 2:4]).max() * 100)
            if worst is None or r[f"cell_{tag}_solder_peeq_pct"] > worst[0]:
                worst = (r[f"cell_{tag}_solder_peeq_pct"], tag)
            if size == min(a.sizes) and tag == "0201":         # the worst part under the cell
                plot_part(M, S, E, size, OUT / f"fea_bend_undercell_size{size}.png",
                          f"Size {size}: 0201 chip on the strip bent to R {L['r_mid']:.2f} mm under the cell tab (strain)",
                          xlim=(-1.0, 1.0))
        r["cell_worst_part"] = worst[1]
        r["cell_solder_peeq_pct"] = worst[0]
        r["part_cu_strain_pct"] = max([v for k, v in r.items() if k.startswith("cell_") and k.endswith("cu_strain_pct")] or [0.0])
        Mi, Si, Ei, thi = model_island(size, flex[size])
        pe = Ei.get("peeq", np.zeros((1, 3)))[:, 2]
        r.update(island_solder_peeq_pct=float(np.percentile(pe, 95) * 100), island_solder_peeq_peak_pct=float(pe.max() * 100),
                 island_solder_mises=float(vm(Si["solder"]).max()),
                 island_cu_strain_pct=float(np.abs(Ei["cu"][:, 2:4]).max() * 100))
        if size == min(a.sizes):
            plot_part(Mi, Si, Ei, size, OUT / f"fea_bend_island_size{size}.png",
                      f"Size {size}: photodiode on a flat island between two hinges, one island pitch of bend (strain)")
        Mh, Sh, Eh, thh, T = model_hinge(size, flex[size])
        r.update(hinge_radius_mm=flex[size]["hinge_radius_mm"], hinge_angle_deg=flex[size]["hinge_angle_deg"],
                 hinge_cu_strain_pct=float(np.abs(Eh["cu"][:, 2:4]).max() * 100),
                 hinge_cover_mises=float(vm(Sh["cover"]).max()), hinge_pi_mises=float(vm(Sh["pi"]).max()),
                 hinge_cu_strain_analytic_pct=flex[size]["hinge_strain_pct"])
        if size == min(a.sizes):
            plot_part(Mh, Sh, Eh, size, OUT / f"fea_bend_hinge_size{size}.png",
                      f"Size {size}: hinge core bent through {flex[size]['hinge_angle_deg']:.0f} deg (local R {flex[size]['hinge_radius_mm']:.2f} mm)")
        # pass: every solder joint stays elastic (95th-percentile plastic strain under 0.1 %),
        # copper under 10 % strain everywhere
        r["ok"] = bool(r["cell_solder_peeq_pct"] < 0.1 and r["island_solder_peeq_pct"] < 0.1
                       and max(r["part_cu_strain_pct"], r["island_cu_strain_pct"], r["hinge_cu_strain_pct"]) < 100 * LIM["cu_strain"])
        rows.append(r)
        print(f"size {size}: under cell R {r['board_radius_mm']:.2f} mm, worst {worst[1]} solder plastic {worst[0]:.3f} % | "
              f"island photodiode solder plastic {r['island_solder_peeq_pct']:.3f} % ({r['island_solder_mises']:.1f} MPa) | "
              f"hinge Cu {r['hinge_cu_strain_pct']:.2f} %  {'PASS' if r['ok'] else 'FAIL'}", flush=True)
    with open(OUT / "fea_bend.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    (OUT / "fea_bend.json").write_text(json.dumps(rows, indent=1))
    ok = all(r["ok"] for r in rows)
    print("FEA BEND", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def FC_rows():
    """flex_check's bend table, recomputed here so the hinge angle per size is the same number."""
    import io
    import contextlib
    buf = io.StringIO()
    tmp = WORK / "flex.json"; WORK.mkdir(exist_ok=True)
    with contextlib.redirect_stdout(buf):
        subprocess.run([sys.executable, str(ROOT / "hardware/ring/checks/flex_check.py"), "--json", str(tmp)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return json.loads(tmp.read_text())["sizes"]


if __name__ == "__main__":
    sys.exit(main())
