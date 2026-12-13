#!/usr/bin/env python3
"""Shell squeeze and drop FEA of the assembled ring (gmsh + CalculiX, linear static, C3D10).

Model: mech/ring_geom.py, sizes 10 / 13 on the 3.2 mm band. Grade-5 titanium shell, potting epoxy fill, resin window,
polyimide/copper board, the cell (pouch, soft) and the motor, all bonded (shared nodes).

Load cases
  squeeze  the ring pressed between two flat plates across a diameter, 100 N (a hard pinch;
           a firm grip is 20-40 N). Bottom contact patch held, top patch loaded.
  drop     1.5 m onto concrete, landing on the band. Peak force from the energy balance
           F = sqrt(2 m g h k) with k the squeeze stiffness of the same model (quasi-static, no
           rebound losses: conservative), then scaled from the 100 N result (linear).
  edge     the same 100 N squeeze applied across the band width (axial) on one side.
Pass: titanium von Mises below yield (rev E shell: grade 5 Ti-6Al-4V, 880 MPa; grade 2, 275 MPa, is
reported for comparison and yields in the drop), epoxy below
40 MPa, cell compressive stress below 1 MPa (pouch cells tolerate about 1-2 MPa without damage).

    python3 mech/fea_shell.py [--sizes 10 13] [--lc 0.45]   (3.2 mm band, offered sizes 10-13)
Writes mech/out/fea_shell.json, fea_shell.csv, fea_squeeze_size<smallest>.png, fea_sizes.png.
"""
import argparse
import os
import csv
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import gmsh
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mech"))
import ring_geom as RG  # noqa: E402

OUT = ROOT / "mech/out"
# E (MPa), nu, density (t/mm3), limit (MPa)
MAT = {"shell": (114e3, 0.34, 4.43e-9, 880.0),   # grade 5 Ti-6Al-4V (rev E; grade 2 yields in the drop)
        "fill": (2.5e3, 0.35, 1.15e-9, 40.0),
       "window": (3.0e3, 0.35, 1.2e-9, 40.0), "board": (12e3, 0.34, 2.2e-9, 100.0),
       "board_ptx": (12e3, 0.34, 2.2e-9, 100.0), "board_pmic": (12e3, 0.34, 2.2e-9, 100.0),
       "cell": (1.0e3, 0.3, 2.4e-9, 1.0),
       "motor": (100e3, 0.3, 6.0e-9, 200.0)}
F_SQUEEZE = 100.0
MEMBERS = {}
LOCAL_R = 1.5            # mm: stresses within this distance of a plate contact are reported as local (dent)
DROP_H = 1500.0          # mm
G = 9810.0               # mm/s2


def mesh(size, lc, path):
    gmsh.initialize(); gmsh.option.setNumber("General.Terminal", 0)
    L = RG.radii(size, "GRP1607030" if size >= 9 else "GRP1507025")
    groups = RG.build(L, lc=lc)
    gmsh.model.mesh.generate(3)
    gmsh.option.setNumber("Mesh.SecondOrderLinear", 1)   # straight mid-side nodes: no inverted thin tets
    gmsh.model.mesh.setOrder(2)
    gmsh.option.setNumber("Mesh.SaveAll", 0)
    gmsh.option.setNumber("Mesh.SaveGroupsOfNodes", 0)
    gmsh.write(str(path))
    tags, xyz, _ = gmsh.model.mesh.getNodes()
    xyz = xyz.reshape(-1, 3)
    vol, members = {}, {}
    for name, tg in groups.items():
        vol[name] = sum(gmsh.model.occ.getMass(3, t) for t in tg)
        members[name] = {}
        for t in tg:
            et, etags, enodes = gmsh.model.mesh.getElements(3, t)
            for typ, tags_, nn in zip(et, etags, enodes):
                npe = len(nn) // len(tags_)
                nn = nn.reshape(-1, npe)[:, :4]
                for e, corner in zip(tags_.astype(int), nn):
                    members[name][e] = corner
    nid, nxyz, _ = gmsh.model.mesh.getNodes()
    pos = dict(zip(nid.astype(int), nxyz.reshape(-1, 3)))
    for name in members:
        members[name] = {e: np.mean([pos[int(n)] for n in c], axis=0) for e, c in members[name].items()}
    gmsh.finalize()
    global MEMBERS
    MEMBERS = members
    return L, dict(zip(tags.astype(int), xyz)), vol


def write_inp(base, L, nodes, case):
    R_out = L["r_s0"] + 0.30
    ids = np.array(list(nodes.keys())); X = np.array(list(nodes.values()))
    r = np.hypot(X[:, 0], X[:, 1])
    outer = np.abs(r - R_out) < 1e-3
    hw = 4.0
    if case == "squeeze":
        top = ids[outer & (X[:, 1] > R_out - 0.15)]
        bot = ids[outer & (X[:, 1] < -(R_out - 0.15))]
    else:   # edge: axial squeeze on the side faces near +y
        side_p = ids[(np.abs(X[:, 2] - hw) < 1e-3) & (X[:, 1] > R_out - 1.2)]
        side_n = ids[(np.abs(X[:, 2] + hw) < 1e-3) & (X[:, 1] > R_out - 1.2)]
        top, bot = side_p, side_n
    lines = [f"*INCLUDE, INPUT={base.name}.msh.inp"]
    for name, (E, nu, rho, _) in MAT.items():
        lines += [f"*MATERIAL, NAME=M_{name}", "*ELASTIC", f"{E}, {nu}", "*DENSITY", f"{rho}",
                  f"*SOLID SECTION, ELSET={name.upper()}, MATERIAL=M_{name}"]
    lines += ["*NSET, NSET=NTOP"] + [", ".join(map(str, top[i:i + 12])) for i in range(0, len(top), 12)]
    lines += ["*NSET, NSET=NBOT"] + [", ".join(map(str, bot[i:i + 12])) for i in range(0, len(bot), 12)]
    # rigid-body restraints: one node of the bottom patch fixed in all directions, one more in x
    b0 = bot[0]; b1 = bot[-1]
    d = 2 if case == "squeeze" else 3
    lines += ["*BOUNDARY", f"NBOT, {d}, {d}", f"{b0}, 1, 3", f"{b1}, 1, 1"]
    if case == "squeeze":
        lines += ["*BOUNDARY", f"{b1}, 3, 3"]
    else:
        lines += ["*BOUNDARY", f"{b1}, 2, 2"]
    f = -F_SQUEEZE / len(top)
    lines += ["*STEP", "*STATIC", "*CLOAD", f"NTOP, {d}, {f:.6g}",
              "*NODE FILE", "U", "*EL FILE", "S"]
    for name in MAT:
        lines += [f"*EL PRINT, ELSET={name.upper()}", "MISES" if False else "S"]
    lines += ["*NODE PRINT, NSET=NTOP", "U", "*END STEP"]
    (base.parent / f"{base.name}.inp").write_text("\n".join(lines) + "\n")
    return top, bot


def mises(s):
    sxx, syy, szz, sxy, sxz, syz = s.T
    return np.sqrt(0.5 * ((sxx - syy) ** 2 + (syy - szz) ** 2 + (szz - sxx) ** 2) + 3 * (sxy ** 2 + sxz ** 2 + syz ** 2))


def read_dat(path):
    """Per element set: integration-point stresses. Returns {set: array (n,6)} and top-node displacements."""
    out, disp, cur, mode = {}, [], None, None
    for line in Path(path).read_text().splitlines():
        m = re.match(r"\s*stresses \(elem, integ.pnt.,sxx,syy,szz,sxy,sxz,syz\) for set (\S+)", line)
        if m:
            cur, mode = m.group(1), "s"; out.setdefault(cur, []); continue
        if re.match(r"\s*displacements \(vx,vy,vz\) for set NTOP", line):
            mode = "u"; continue
        p = line.split()
        if mode == "s" and len(p) == 8:
            out[cur].append([float(v) for v in p])
        elif mode == "u" and len(p) == 4:
            disp.append([float(v) for v in p[1:]])
    return {k.lower(): np.array(v) for k, v in out.items()}, np.array(disp)


def read_frd(path):
    """Nodal displacements and stresses from the .frd (for plots)."""
    U, S, block = {}, {}, None
    for line in Path(path).read_text().splitlines():
        if line.startswith(" -4"):
            block = line.split()[1]
            continue
        if line.startswith(" -1") and block in ("DISP", "STRESS"):
            nid = int(line[3:13])
            vals = [float(line[13 + 12 * k: 25 + 12 * k]) for k in range((len(line) - 13) // 12)]
            (U if block == "DISP" else S)[nid] = vals
        if line.startswith(" -3"):
            block = None
    return U, S


def run_case(size, lc, case, work):
    base = work / f"ring{size}_{case}"
    L, nodes, vol = mesh(size, lc, Path(str(base) + ".msh.inp"))
    write_inp(base, L, nodes, case)
    subprocess.run(["ccx", "-i", base.name], cwd=work, check=True, stdout=subprocess.DEVNULL,
                   env={"OMP_NUM_THREADS": os.environ.get("CCX_THREADS", "4"), "CCX_NPROC_EQUATION_SOLVER": os.environ.get("CCX_THREADS", "4"), "PATH": "/usr/bin:/bin"})
    st, du = read_dat(work / f"{base.name}.dat")
    U, S = read_frd(work / f"{base.name}.frd")
    res = {"size": size, "case": case, "nodes": len(nodes)}
    R_out = L["r_s0"] + 0.30
    pc = [np.array([0, R_out, 0]), np.array([0, -R_out, 0])] if case == "squeeze" else \
         [np.array([0, R_out - 0.6, 4.0]), np.array([0, R_out - 0.6, -4.0])]
    for name, (E, nu, rho, lim) in MAT.items():
        if name not in st or not len(st[name]):
            continue
        a = st[name]
        cen = MEMBERS[name]
        X = np.array([cen[int(e)] for e in a[:, 0]])
        vm = mises(a[:, 2:8])
        d = np.min([np.linalg.norm(X - p, axis=1) for p in pc], axis=0)
        far = d > LOCAL_R
        # 99.9th percentile of the integration points: drops the single-element spikes at the bonded
        # re-entrant corners (lip to wall, cell edge), which grow without bound as the mesh is refined
        res[f"{name}_mises_max"] = float(np.percentile(vm[far], 99.9)) if far.any() else 0.0   # ring bending
        res[f"{name}_mises_local"] = float(np.percentile(vm, 99.9))                          # incl. plate contact
        res[f"{name}_mises_singular"] = float(vm.max())
        if name == "cell":
            # pressure on the pouch: mean normal compression per element
            pr = -(a[:, 2] + a[:, 3] + a[:, 4]) / 3
            res["cell_compression_max"] = float(pr.max())
    res["deflection_mm"] = float(-du[:, 1 if case == "squeeze" else 2].mean()) * (2 if False else 1)
    res["stiffness_N_per_mm"] = F_SQUEEZE / res["deflection_mm"]
    mass = sum(vol[k] * MAT[k][2] for k in vol) * 1e3          # t -> kg ... vol mm3 * t/mm3 = t
    res["mass_g"] = sum(vol[k] * MAT[k][2] for k in vol) * 1e6
    return res, base, L, nodes


def plot_section(base, L, nodes, res, png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.tri as mtri
    U, S = read_frd(Path(str(base) + ".frd"))
    ids = np.array([i for i in nodes if i in S and abs(nodes[i][2]) < 0.12])
    X = np.array([nodes[i] for i in ids]); Uu = np.array([U[i][:3] for i in ids]); Ss = np.array([S[i][:6] for i in ids])
    vm = mises(Ss)
    scale = 0.12 * L["R_in"] / max(1e-9, np.abs(Uu).max())
    x, y = X[:, 0] + scale * Uu[:, 0], X[:, 1] + scale * Uu[:, 1]
    tri = mtri.Triangulation(X[:, 0], X[:, 1])
    a = X[tri.triangles]; r = np.hypot(a[..., 0], a[..., 1])
    side = np.max(np.linalg.norm(a - np.roll(a, 1, axis=1), axis=2), axis=1)
    tri.set_mask((side > 0.9) | (r.max(1) - r.min(1) > 1.5))
    tri2 = mtri.Triangulation(x, y, tri.triangles, mask=tri.mask)
    fig, ax = plt.subplots(figsize=(6.4, 5.6))
    tc = ax.tripcolor(tri2, vm, shading="gouraud", cmap="viridis", vmin=0, vmax=np.percentile(vm, 99.5))
    th = np.linspace(0, 2 * math.pi, 300)
    R0 = L["r_s0"] + 0.3
    ax.plot(R0 * np.cos(th), R0 * np.sin(th), color="#999", lw=.6, ls="--")
    ax.annotate("", xy=(0, R0 + 0.2), xytext=(0, R0 + 2.0), arrowprops=dict(arrowstyle="->", lw=1.4))
    ax.text(0.5, R0 + 1.2, "100 N", ha="left", va="center")
    ax.plot([-4, 4], [-R0 - 0.05] * 2, color="k", lw=3)
    ax.set_aspect("equal"); ax.axis("off")
    cb = fig.colorbar(tc, ax=ax, shrink=.75); cb.set_label("von Mises stress at mid-band, MPa")
    ax.set_title(f"Size {res['size']} squeezed between plates, 100 N\n(deformation x{scale:.0f}; dashed = undeformed)",
                 fontsize=10, loc="left", pad=16)
    fig.tight_layout(); fig.savefig(png, dpi=160); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", type=int, nargs="+", default=[10, 13])
    ap.add_argument("--lc", type=float, default=0.45)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    work = Path("/tmp/onion_fea"); work.mkdir(exist_ok=True)
    rows = []
    for size in a.sizes:
        for case in ("squeeze", "edge"):
            res, base, L, nodes = run_case(size, a.lc, case, work)
            if case == "squeeze":
                m = res["mass_g"] * 1e-3
                E = m * 9.81 * DROP_H / 1e3                   # J
                k = res["stiffness_N_per_mm"] * 1e3           # N/m
                F = math.sqrt(2 * E * k)
                res["drop_force_N"] = F
                res["drop_shell_mises"] = res["shell_mises_max"] * F / F_SQUEEZE
                res["drop_shell_local"] = res["shell_mises_local"] * F / F_SQUEEZE
                res["cell_limit_force_N"] = F_SQUEEZE * 1.0 / max(1e-9, res.get("cell_compression_max", 0))
                res["drop_cell_compression"] = res.get("cell_compression_max", 0) * F / F_SQUEEZE
                if size == min(a.sizes):
                    plot_section(base, L, nodes, res, OUT / f"fea_squeeze_size{size}.png")
            # pass: no permanent ovalisation from a hard pinch or the drop (global Ti stress under
            # yield), epoxy intact, and a firm 40 N grip keeps the cell under 1 MPa. A local dent at
            # the point of impact is cosmetic and reported separately.
            res["ok"] = bool(res["shell_mises_max"] < 880 and res["fill_mises_max"] < 40
                             and res.get("cell_limit_force_N", 1e9) > 40
                             and res.get("drop_shell_mises", 0) < 880)
            # the same shell in grade 2 (E 105 GPa, stresses within 1 %), yield 275 MPa: for comparison
            res["ok_grade2"] = bool(res["shell_mises_max"] < 275 and res.get("drop_shell_mises", 0) < 275)
            rows.append(res)
            print(f"size {size} {case}: {res['nodes']} nodes, deflection {res['deflection_mm']*1e3:.1f} um, "
                  f"Ti {res['shell_mises_max']:.1f} MPa (contact {res['shell_mises_local']:.0f}), fill {res['fill_mises_max']:.2f} MPa, "
                  f"cell {res.get('cell_compression_max', 0):.3f} MPa"
                  + (f", drop {res['drop_force_N']:.0f} N -> Ti {res['drop_shell_mises']:.0f} MPa (contact {res['drop_shell_local']:.0f}),"
                     f" cell 1 MPa at {res['cell_limit_force_N']:.0f} N" if case == "squeeze" else "")
                  + f"  {'PASS' if res['ok'] else 'FAIL'}", flush=True)
    keys = sorted({k for r in rows for k in r})
    with open(OUT / "fea_shell.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)
    (OUT / "fea_shell.json").write_text(json.dumps(rows, indent=1))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    sq = [r for r in rows if r["case"] == "squeeze"]
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    s = [r["size"] for r in sq]
    ax[0].bar([str(v) for v in s], [r["shell_mises_max"] for r in sq], color="#1d2bd8", width=.5, label="100 N squeeze")
    ax[0].bar([str(v) for v in s], [r["drop_shell_mises"] for r in sq], color="#c2410c", width=.25, label="1.5 m drop")
    ax[0].axhline(275, color="k", lw=1, ls="--"); ax[0].text(-0.4, 285, "grade 2 yield 275 MPa", fontsize=7.5)
    ax[0].axhline(880, color="#555", lw=1, ls=":"); ax[0].text(-0.4, 890, "grade 5 yield 880 MPa", fontsize=7.5)
    ax[0].set_ylabel("titanium von Mises, MPa"); ax[0].set_xlabel("ring size"); ax[0].legend(frameon=False, fontsize=8)
    ax[1].bar([str(v) for v in s], [r["deflection_mm"] * 1e3 for r in sq], color="#047857", width=.5)
    ax[1].set_ylabel("diameter change at 100 N, um"); ax[1].set_xlabel("ring size")
    fig.suptitle("Shell strength across sizes (CalculiX)", fontsize=10, x=0.02, ha="left")
    fig.tight_layout(); fig.savefig(OUT / "fea_sizes.png", dpi=150); plt.close(fig)
    ok = all(r["ok"] for r in rows)
    print("FEA SHELL", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
