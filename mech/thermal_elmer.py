#!/usr/bin/env python3
"""3D steady thermal of the ring on the charger (gmsh + Elmer FEM), rev E3, sizes 10 and 13.

Cross-check of sim/thermal/ring_thermal.py (2D unrolled finite volume) in real 3D geometry, which
adds what the 2D model cannot have: the titanium side lips that close the band at the finger,
conduction across the 8 mm width, and the cell, the PTX30W and the PMIC as localised 3D bodies.

Geometry: mech/ring_geom.py on the 3.2 mm band (mech/ring_cad.py layout, 12 Dec 2026 decision).
Heat sources: sim/e3/charge_losses.py (13 Dec 2026): wound coil L11 as built with board copper,
cell foil and shell (FastHenry), PTX30W at 9 mA (factory 6 mA +50 %), wired dock 13.5 mA at the
PMIC, aged cell. The coil and board-copper loss is spread over the board, the shell share over the
shell. Cases: wireless, wired, and both at once. Both at once is a fault case: the production firmware stops the
PTX30W charger within 5 s when the wired dock is present, so it lasts only while firmware is not
running. It is reported, not counted in the verdict, and listed as an open item.
Every outer face sees still air at 35 C, h = 12 W/m2K (convection + radiation), as in the 2D model.
Shell grade 5 titanium (k 6.7). The ECO-4 cut-off (U15, 55 C at the cell tab) never acts here:
the cell stays far below 55 C in every charging case (reported per case).
Pass: cell < 45 C, every surface < 43 C at 35 C ambient.

    python3 mech/thermal_elmer.py [--sizes 10 13]
Writes mech/out/thermal_elmer.json, thermal_elmer.csv, thermal_elmer_shell.png, thermal_elmer_section.png
"""
import argparse
import csv
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import gmsh
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mech"))
sys.path.insert(0, str(ROOT / "sim" / "e3"))
import charge_losses as CL  # noqa: E402
import ring_geom as RG  # noqa: E402

OUT = ROOT / "mech/out"
WORK = Path("/tmp/onion_elmer")
T_AMB, H = 35.0, 12.0
ORDER = ["shell", "window", "board_ptx", "board_pmic", "board", "cell", "motor", "fill"]
K = {"shell": 6.7, "window": 0.5, "board_ptx": 23.0, "board_pmic": 23.0, "board": 23.0, "cell": 5.0,
     "motor": 20.0, "fill": 0.3}
LABEL = {"shell": "titanium shell", "window": "resin window", "board_ptx": "PTX30W", "board_pmic": "PMIC",
         "board": "flex board", "cell": "cell", "motor": "motor", "fill": "potting"}


def mesh(L, work, lc):
    gmsh.initialize(); gmsh.option.setNumber("General.Terminal", 0)
    groups = RG.build(L, lc=lc)
    gmsh.model.removePhysicalGroups()
    vols = {}
    for i, name in enumerate(ORDER, start=1):
        gmsh.model.addPhysicalGroup(3, groups[name], i, name=name)
        vols[name] = sum(gmsh.model.occ.getMass(3, t) for t in groups[name]) * 1e-9     # m3
    allv = [(3, t) for n in ORDER for t in groups[n]]
    bnd = gmsh.model.getBoundary(allv, combined=True, oriented=False)
    gmsh.model.addPhysicalGroup(2, [t for d, t in bnd], 100, name="outer")
    gmsh.model.mesh.generate(3)
    gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
    gmsh.write(str(work / "ring.msh"))
    gmsh.finalize()
    return vols


def sif(work, sources, vols, name):
    lines = ['Header', '  Mesh DB "." "ring"', 'End',
             'Simulation', '  Coordinate System = Cartesian 3D', '  Coordinate Scaling = 0.001',
             '  Simulation Type = Steady state', '  Steady State Max Iterations = 1',
             'End',
             'Solver 1', '  Equation = Heat Equation', '  Variable = Temperature', '  Procedure = "HeatSolve" "HeatSolver"',
             '  Linear System Solver = Iterative', '  Linear System Iterative Method = BiCGStab',
             '  Linear System Preconditioning = ILU0', '  Linear System Max Iterations = 5000',
             '  Linear System Convergence Tolerance = 1e-10', 'End',
             'Solver 2', '  Exec Solver = After Simulation', '  Equation = ResultOutput',
             '  Procedure = "ResultOutputSolve" "ResultOutputSolver"', f'  Output File Name = {name}',
             '  Output Format = vtu', '  Ascii Output = True', '  Save Geometry Ids = True', 'End',
             'Equation 1', '  Active Solvers(1) = 1', 'End']
    for i, n in enumerate(ORDER, start=1):
        lines += [f'Material {i}', f'  Heat Conductivity = {K[n]}', '  Density = 1.0', 'End',
                  f'Body {i}', f'  Name = "{n}"', '  Equation = 1', f'  Material = {i}']
        if sources.get(n):
            lines += [f'  Body Force = {i}']
        lines += ['End']
        if sources.get(n):
            lines += [f'Body Force {i}', f'  Heat Source = {sources[n] / vols[n]:.6g}', 'End']
    lines += ['Boundary Condition 1', '  Target Boundaries(1) = 1', f'  Heat Transfer Coefficient = {H}',
              f'  External Temperature = {T_AMB}', 'End']
    (work / f"{name}.sif").write_text("\n".join(lines) + "\n")


def run(work, name):
    (work / "ELMERSOLVER_STARTINFO").write_text(f"{name}.sif\n1\n")
    subprocess.run(["ElmerSolver", f"{name}.sif"], cwd=work, check=True, stdout=subprocess.DEVNULL)
    import meshio
    vt = sorted((work / "ring").glob(f"{name}*.vtu")) or sorted(work.glob(f"{name}*.vtu"))
    return meshio.read(vt[-1])


def body_sources(s, vols):
    """Map charge_losses sources (W) onto the 3D bodies."""
    vb = vols["board"] + vols["board_ptx"] + vols["board_pmic"]
    out = {n: s["coil"] * vols[n] / vb for n in ("board", "board_ptx", "board_pmic")}
    out["board_ptx"] += s["ptx"]
    out["board_pmic"] += s["pmic"]
    out["shell"] = s["shell"]
    out["cell"] = s["cell"]
    return out


def body_nodes(m):
    ids = m.cell_data.get("GeometryIds") or m.cell_data.get("geometryids") or m.cell_data.get("gmsh:physical")
    tet_blocks = [(c, np.asarray(i)) for c, i in zip(m.cells, ids) if c.type == "tetra"]
    nodes = {}
    for bi, n in enumerate(ORDER, start=1):
        arr = [c.data[i == bi].ravel() for c, i in tet_blocks]
        nodes[n] = np.unique(np.concatenate(arr)) if arr else np.array([], int)
    return nodes, tet_blocks


def solve_size(size, lc):
    work = WORK / f"s{size}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    L = RG.radii(size)
    vols = mesh(L, work, lc)
    subprocess.run(["ElmerGrid", "14", "2", "ring.msh", "-autoclean"], cwd=work, check=True, stdout=subprocess.DEVNULL)
    cases = {"wireless": CL.nfc(size), "wired": CL.dock(size), "wireless+wired": CL.both(size)}
    rows, keep = [], {}
    for cname, s in cases.items():
        src = body_sources(s, vols)
        name = cname.replace("+", "_")
        sif(work, src, vols, name)
        m = run(work, name)
        T = np.asarray(m.point_data["temperature"]).ravel()
        X = m.points * (1000.0 if np.abs(m.points).max() < 1 else 1.0)    # Elmer writes metres
        nodes, _ = body_nodes(m)
        res = {"size": size, "case": cname, "total_mW": round(CL.total(s) * 1e3, 1),
               **{f"src_{k}_mW": round(v * 1e3, 1) for k, v in s.items() if k != "info"}}
        for n in ORDER:
            if len(nodes[n]):
                res[f"{n}_max"] = round(float(T[nodes[n]].max()), 2)
        r = np.hypot(X[:, 0], X[:, 1])
        R_out = L["r_s0"] + RG.RC.SHELL_T
        surf = (np.abs(r - R_out) < 1e-3) | (np.abs(r - L["R_in"]) < 1e-3) | (np.abs(np.abs(X[:, 2]) - RG.RC.BAND_W / 2) < 1e-3)
        res["surface_max"] = round(float(T[surf].max()), 2)
        res["inner_face_max"] = round(float(T[np.abs(r - L["R_in"]) < 1e-3].max()), 2)
        res["cutoff_55C_opens"] = bool(res["cell_max"] >= 55.0 - 2.5)       # U15 lower tolerance 52.5 C
        res["ok"] = bool(res["cell_max"] < 45 and res["surface_max"] < 43)
        res["kind"] = "fault (firmware stopped)" if cname == "wireless+wired" else "normal"
        rows.append(res); keep[cname] = (m, T, X)
        print(f"size {size} {cname}: {res['total_mW']} mW, cell {res['cell_max']} C, PTX30W {res['board_ptx_max']} C, "
              f"PMIC {res['board_pmic_max']} C, shell {res['shell_max']} C, surfaces max {res['surface_max']} C  "
              f"{'PASS' if res['ok'] else 'FAIL'}", flush=True)
    return L, rows, keep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", type=int, nargs="+", default=[10, 13])
    ap.add_argument("--lc", type=float, default=0.35)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    rows, plotted = [], None
    for size in a.sizes:
        L, r, keep = solve_size(size, a.lc)
        rows += r
        if plotted is None:
            plotted = (L, r, keep)
    th = json.loads((ROOT / "sim/thermal/results.json").read_text())
    for r in rows:
        fv = th.get("by_size", {}).get(str(r["size"]), {}).get("charging_cases", {})
        fvc = fv.get("nfc" if r["case"] == "wireless" else "both", {}).get("amb35", {})
        r["fv2d_cell_max"] = fvc.get("cell_max"); r["fv2d_ptx"] = fvc.get("ptx"); r["fv2d_shell_max"] = fvc.get("shell_max")
    with open(OUT / "thermal_elmer.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=sorted({k for r in rows for k in r})); w.writeheader(); w.writerows(rows)
    (OUT / "thermal_elmer.json").write_text(json.dumps(rows, indent=1))
    L, r, keep = plotted
    plots(keep["wireless"], L, r[0])
    ok = all(r["ok"] for r in rows if r["kind"] == "normal")
    for r in rows:
        if r["kind"] != "normal" and not r["ok"]:
            print(f"OPEN (not counted in the verdict, listed in docs/rev-e3/recheck-2026-12-13.md): size {r['size']} "
                  f"{r['case']} = both chargers at once, only if firmware is not running (with the production firmware the PTX30W "
                  f"charger stops within 5 s when the wired dock is present): surface {r['surface_max']} C > 43 C, "
                  f"cell {r['cell_max']} C < 45 C")
    print("ELMER THERMAL", "PASS" if ok else "FAIL", "(normal charging: wireless, wired)")
    return 0 if ok else 1


def section_grid(m, T, X, L, n_r=90, n_t=1440):
    """Temperature on the mid-plane z = 0, sampled on a fine polar grid by linear interpolation inside
    the tetrahedra of the solved mesh (no triangles dropped, so no holes)."""
    from scipy.interpolate import LinearNDInterpolator
    sel = np.abs(X[:, 2]) < 0.9
    f = LinearNDInterpolator(X[sel], T[sel])
    R_out = L["r_s0"] + RG.RC.SHELL_T
    r = np.linspace(L["R_in"] + 1e-3, R_out - 1e-3, n_r)
    t = np.linspace(0, 2 * math.pi, n_t, endpoint=False)
    rr, tt = np.meshgrid(r, t, indexing="ij")
    P = np.stack([rr * np.cos(tt), rr * np.sin(tt), np.zeros_like(rr)], -1).reshape(-1, 3)
    V = f(P).reshape(rr.shape)
    if np.isnan(V).any():                      # points on the hull edge: nearest neighbour
        from scipy.interpolate import NearestNDInterpolator
        g = NearestNDInterpolator(X[sel], T[sel])
        bad = np.isnan(V)
        V[bad] = g(P.reshape(rr.shape + (3,))[bad])
    return r, t, V


def outlines(L):
    """Mid-plane outlines of every body as (label, r0, r1, a0, a1) in mm / rad."""
    RC = RG.RC
    rm = L["r_mid"]; a = lambda x: x / rm
    c = RC.CELLS[L["cell"]]
    R_out = L["r_s0"] + RC.SHELL_T
    return [("titanium shell", L["r_s0"], R_out, 0, 2 * math.pi),
            ("resin window", L["R_in"], L["r_b0"], 0, 2 * math.pi),
            ("flex board", L["r_b0"], L["r_b1"], 0, a(RC.BOARD_END)),
            ("PMIC", L["r_b0"], L["r_b1"], a(RG.PMIC_X[0]), a(RG.PMIC_X[1])),
            ("PTX30W", L["r_b0"], L["r_b1"], a(RG.PTX_X[0]), a(RG.PTX_X[1])),
            ("cell", L["r_b1"], L["r_s0"], a(RC.CELL_X0), a(RC.CELL_X0 + c["L"])),
            ("motor", L["R_in"] + 0.3, L["R_in"] + 0.3 + RC.MOTOR_T, a(RG.MOTOR_X[0]), a(RG.MOTOR_X[1]))]


def plots(res, L, row):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.tri as mtri
    from matplotlib.patches import Wedge
    m, T, X = res
    RC = RG.RC
    # 1. outer titanium surface, unrolled
    r = np.hypot(X[:, 0], X[:, 1]); ang = np.arctan2(X[:, 1], X[:, 0]) % (2 * math.pi)
    R_out = L["r_s0"] + RC.SHELL_T
    s = np.abs(r - R_out) < 1e-3
    arc = ang[s] * L["r_mid"]
    fig, ax = plt.subplots(figsize=(9.5, 2.9))
    tri = mtri.Triangulation(arc, X[s, 2])
    aa = np.stack([arc[tri.triangles[:, k]] for k in range(3)], 1)
    tri.set_mask(aa.max(1) - aa.min(1) > 5)
    vmin, vmax = float(T[s].min()), float(T[s].max())
    tc = ax.tricontourf(tri, T[s], levels=np.linspace(vmin, vmax, 25), cmap="inferno")
    c = RC.CELLS[L["cell"]]
    for x0, x1, lab in ((RC.CELL_X0, RC.CELL_X0 + c["L"], "cell"), (*RG.PTX_X, "PTX30W"), (*RG.PMIC_X, "PMIC"),
                        (*RG.MOTOR_X, "motor")):
        ax.plot([x0, x1], [4.3, 4.3], color="k", lw=2); ax.text((x0 + x1) / 2, 4.5, lab, ha="center", fontsize=7.5)
    ax.set_ylim(-4.2, 5.1); ax.set_xlabel("around the ring, mm along the board"); ax.set_ylabel("across band, mm")
    cb = fig.colorbar(tc, ax=ax); cb.set_label("outer surface, °C")
    ax.set_title(f"Size {row['size']}, wireless charging at 35 °C ambient, outer titanium surface (Elmer 3D): "
                 f"{vmin:.1f} to {vmax:.1f} °C", fontsize=9.5, loc="left")
    fig.tight_layout(); fig.savefig(OUT / "thermal_elmer_shell.png", dpi=150); plt.close(fig)

    # 2. mid-band section: interpolated inside the solved tetrahedra, parts outlined and labelled
    rg, tg, V = section_grid(m, T, X, L)
    vmin, vmax = float(np.nanmin(V)), float(np.nanmax(V))
    fig, ax = plt.subplots(figsize=(8.6, 7.4))
    TT, RR = np.meshgrid(np.append(tg, 2 * math.pi), rg)
    VV = np.concatenate([V, V[:, :1]], 1)
    pc = ax.pcolormesh(RR * np.cos(TT), RR * np.sin(TT), VV, shading="gouraud", cmap="inferno", vmin=vmin, vmax=vmax,
                       rasterized=True)
    ol = outlines(L)
    for lab, r0, r1, a0, a1 in ol:
        ax.add_patch(Wedge((0, 0), r1, math.degrees(a0), math.degrees(a1), width=r1 - r0, fill=False,
                           ec="#e6e6e6" if lab == "titanium shell" else "white",
                           lw=0.6 if lab == "resin window" else 0.9, ls=":" if lab == "resin window" else "-"))
    geo = {lab: (r0, r1, a0, a1) for lab, r0, r1, a0, a1 in ol}
    geo["potting"] = (L["r_b1"], L["r_s0"], 0.0, geo["cell"][2])
    # label: (point on the part: radius fraction, angle deg or None = middle of the part), (text radius, text angle deg)
    inner_txt = L["R_in"] - 2.3
    place = {"titanium shell": ((0.5, 42), (R_out + 2.4, 42)), "potting": ((0.5, 18), (R_out + 2.6, 14)),
             "PMIC": ((0.5, None), (R_out + 2.6, 74)), "PTX30W": ((0.5, None), (R_out + 2.6, 104)),
             "cell": ((0.5, 230), (R_out + 2.4, 230)), "motor": ((0.5, None), (R_out + 2.6, 322)),
             "flex board": ((0.5, 205), (inner_txt, 205)), "resin window": ((0.5, 165), (inner_txt, 165))}
    for lab, ((fr, ad), (rt, at)) in place.items():
        r0, r1, a0, a1 = geo[lab]
        ap = math.radians(ad) if ad is not None else (a0 + a1) / 2
        rp = r0 + fr * (r1 - r0)
        ax.annotate(lab, xy=(rp * math.cos(ap), rp * math.sin(ap)),
                    xytext=(rt * math.cos(math.radians(at)), rt * math.sin(math.radians(at))),
                    ha="center", va="center", fontsize=8.5, arrowprops=dict(arrowstyle="-", lw=0.6, color="#444"))
    # hottest point in the section
    i, j = np.unravel_index(np.nanargmax(V), V.shape)
    hx, hy = rg[i] * math.cos(tg[j]), rg[i] * math.sin(tg[j])
    ax.plot(hx, hy, marker="+", color="cyan", ms=10, mew=1.5)
    ax.annotate(f"hottest point {vmax:.1f} °C", xy=(hx, hy), xytext=(0, L["R_in"] - 3.2), ha="center", fontsize=9,
                color="#222", arrowprops=dict(arrowstyle="->", lw=0.7, color="#222"))
    ax.set_aspect("equal"); ax.axis("off")
    lim = R_out + 4.2
    ax.set_xlim(-lim, lim); ax.set_ylim(-lim, lim)
    cb = fig.colorbar(pc, ax=ax, shrink=0.78, pad=0.02); cb.set_label("temperature in this section, °C")
    ax.set_title(f"Size {row['size']} ring on the wireless dock, 35 °C still air: mid-band section (Elmer 3D)\n"
                 f"section {vmin:.1f} to {vmax:.1f} °C · cell max {row['cell_max']} °C · PTX30W {row['board_ptx_max']} °C · "
                 f"outer surfaces max {row['surface_max']} °C · heat {row['total_mW']} mW",
                 fontsize=9.5, loc="left")
    ax.text(0, -lim + 0.4, "Radial scale as built (3.2 mm band). Board, PMIC, PTX30W and cell outlined in white; "
            "the motor sits in the arc after the board.", ha="center", fontsize=7.5, color="#555")
    fig.tight_layout(); fig.savefig(OUT / "thermal_elmer_section.png", dpi=170); plt.close(fig)


if __name__ == "__main__":
    sys.exit(main())
