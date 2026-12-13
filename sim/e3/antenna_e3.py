#!/usr/bin/env python3
"""Rev E3 antenna check: where the feed and the return really touch the shell (openEMS FDTD).

The E2 model (sim/antenna/ring_antenna.py) fed the shell at mid width and shorted it to the flex
ground 15 degrees further round. The routed board does something else:
  feed contact AE1   board (1.2, 0.9)  -> 2.6 mm off centre towards one edge
  return contact E2  board (2.4, 6.1)  -> 2.6 mm off centre towards the other edge, 6.7 degrees round
and in E2 the two contacts, the feed and the 22 pF return capacitor were one net, with the 22 pF
at the feed contact. Cases:
  e2_model    feed and return as the E2 simulation assumed (reference; reproduces its numbers)
  e2_board    what E2 would have built: no separate return, the feed node shunted by 22 pF
  e3_eco3     ECO-3: feed at AE1, return at E2 through its own capacitor
Same phantom, materials, mesh rule and pass mark (-15 dB total, band average) as the E2 model.

    LD_LIBRARY_PATH=/opt/openEMS/lib /opt/openEMS/venv/bin/python sim/e3/antenna_e3.py
Writes sim/e3/antenna_e3.json / .md and the sweeps in sim/e3/antenna_sweeps/.
Simulation only: PEC metals, ideal contacts, one finger model. The bench measurement decides.
"""
import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "antenna"))
from CSXCAD import ContinuousStructure  # noqa: E402
from openEMS import openEMS  # noqa: E402
from openEMS.physical_constants import C0, EPS0  # noqa: E402
import match as M  # noqa: E402

F0, FC = 2.44e9, 1.2e9
T_SHELL, W_RING, W_GND = 0.30, 8.0, 7.0


def build(r_in, z_feed, phi_ret, z_ret, tand=0.02, res=0.3, band_t=3.0):
    r_gnd, r_shell = r_in + 0.75, r_in + band_t - 0.30
    fdtd = openEMS(NrTS=60000, EndCriteria=1e-4)
    fdtd.SetGaussExcite(F0, FC)
    fdtd.SetBoundaryCond(["PML_8"] * 6)
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    mesh = csx.GetGrid()
    mesh.SetDeltaUnit(1e-3)
    skin = csx.AddMaterial("skin", epsilon=38.0, kappa=1.46)
    mix = csx.AddMaterial("tendon_muscle", epsilon=45.0, kappa=1.5)
    bone = csx.AddMaterial("bone", epsilon=11.4, kappa=0.39)
    skin.AddCylinder([0, 0, -35], [0, 0, 35], r_in, priority=1)
    mix.AddCylinder([0, 0, -35], [0, 0, 35], r_in - 1.5, priority=2)
    bone.AddCylinder([0, 0, -35], [0, 0, 35], 5.0, priority=3)
    resin = csx.AddMaterial("resin", epsilon=3.0, kappa=2 * np.pi * F0 * EPS0 * 3.0 * tand)
    resin.AddCylindricalShell([0, 0, -W_RING / 2], [0, 0, W_RING / 2], (r_in + r_shell) / 2, r_shell - r_in, priority=5)
    metal = csx.AddMetal("pec")
    metal.AddCylindricalShell([0, 0, -W_RING / 2], [0, 0, W_RING / 2], r_shell + T_SHELL / 2, T_SHELL + 0.2, priority=10)
    metal.AddCylindricalShell([0, 0, -W_GND / 2], [0, 0, W_GND / 2], r_gnd, 0.3, priority=10)
    if phi_ret is not None:
        ph = np.deg2rad(phi_ret)
        metal.AddCylinder([r_gnd * np.cos(ph), r_gnd * np.sin(ph), z_ret], [r_shell * np.cos(ph), r_shell * np.sin(ph), z_ret], 0.5, priority=11)
    port = fdtd.AddLumpedPort(1, 50, [r_gnd + 0.15, -0.3, z_feed - 0.3], [r_shell, 0.3, z_feed + 0.3], "x", 1.0, priority=12)
    lam_air = C0 / (F0 + FC) / 1e-3
    fine = np.arange(-r_shell - 1.5, r_shell + 1.5 + res, res)
    xy = np.concatenate([fine, [-60, 60]])
    z = np.concatenate([np.arange(-W_RING / 2 - 1.5, W_RING / 2 + 1.5 + res, res), [-36, 36, -75, 75]])
    for d, lines in ((0, xy), (1, xy), (2, z)):
        mesh.AddLine("xyz"[d], lines)
    mesh.AddLine("x", [r_gnd + 0.15, r_shell])
    mesh.AddLine("z", [z_feed - 0.3, z_feed + 0.3])
    for ax in "xyz":
        mesh.SmoothMeshLines(ax, 1.2, 1.4)
    nf2ff = fdtd.CreateNF2FFBox(opt_resolution=[lam_air / 15] * 3)
    return fdtd, port, nf2ff


def solve(name, out, **kw):
    path = Path(out) / name
    path.mkdir(parents=True, exist_ok=True)
    fdtd, port, nf2ff = build(**kw)
    fdtd.Run(str(path), cleanup=True, verbose=0, numThreads=os.cpu_count())
    f = np.linspace(2.0e9, 2.9e9, 181)
    port.CalcPort(str(path), f)
    zin = port.uf_tot / port.if_tot
    i0 = np.argmin(abs(f - F0))
    res = nf2ff.CalcNF2FF(str(path), F0, np.arange(0, 181, 3.0), np.arange(0, 361, 5.0), center=[0, 0, 0])
    eta = float(res.Prad[0] / port.P_acc[i0])
    (HERE / "antenna_sweeps").mkdir(exist_ok=True)
    np.savez(HERE / "antenna_sweeps" / f"{name}.npz", f=f, zin=zin, eta_rad=eta)
    return f, zin, eta


def score(f, zin, eta, elems):
    """Band-average total efficiency for a ladder given antenna side first (match.py conventions)."""
    band = (f >= 2.400e9) & (f <= 2.4835e9)
    s11 = np.array([(M.network_zin(elems, z, ff) - 50) / (M.network_zin(elems, z, ff) + 50) for z, ff in zip(zin[band], f[band])])
    net = np.mean([M.power_to_antenna(elems, z, ff) for z, ff in zip(zin[band], f[band])])
    tot = eta * net * np.mean(1 - abs(s11) ** 2)
    return 10 * np.log10(tot), 20 * np.log10(abs(s11).max()), 10 * np.log10(net)


def best_two_caps(f, zin, eta):
    """Best shunt C at the feed (C60) + series C (C9) from standard 0.1 pF steps."""
    best = None
    for cs in np.arange(0.2, 3.01, 0.1):
        for cp in np.arange(0.0, 3.01, 0.1):
            el = ([("shunt", "C", cp * 1e-12)] if cp > 0 else []) + [("series", "C", cs * 1e-12)]
            t, w, n = score(f, zin, eta, el)
            if best is None or t > best[0]:
                best = (t, w, n, round(cp, 1), round(cs, 1))
    return best


def main():
    out = "/tmp/antenna_e3"
    rows = []
    cases = [("e2_model_size9", dict(r_in=9.45, z_feed=0.0, phi_ret=15.0, z_ret=0.0)),
             ("e3_eco3_size9", dict(r_in=9.45, z_feed=-2.6, phi_ret=6.7, z_ret=2.6)),
             ("e2_board_no_return_size9", dict(r_in=9.45, z_feed=-2.6, phi_ret=None, z_ret=0.0)),
             ("e3_eco3_size13", dict(r_in=11.1, z_feed=-2.6, phi_ret=5.8, z_ret=2.6)),
             ("e3_eco3_size9_tand0.005", dict(r_in=9.45, z_feed=-2.6, phi_ret=6.7, z_ret=2.6, tand=0.005))]
    for name, kw in cases:
        f, zin, eta = solve(name, out, **kw)
        i0 = np.argmin(abs(f - F0))
        r = dict(case=name, Zin=[round(float(zin[i0].real), 1), round(float(zin[i0].imag), 1)], eta_rad_dB=round(10 * np.log10(eta), 1))
        bom = [("shunt", "C", 1.0e-12), ("series", "C", 0.8e-12)]            # C60 1.0 pF at the feed, C9 0.8 pF
        if name.startswith("e2_board"):
            # E2 as routed: 22 pF (C60) with its 0.2 nH via at the feed node, then C9 0.8 pF; C8's 1.0 pF hangs on a
            # 4.3 mm stub and is left out (it only makes things worse).
            w = 2 * np.pi * f
            zsh = M.zc(22e-12, f) + 1j * w * 0.2e-9
            za = zin * zsh / (zin + zsh)
            band = (f >= 2.400e9) & (f <= 2.4835e9)
            share = np.mean((abs(zsh / (zin + zsh)) ** 2 * zin.real / za.real)[band])     # power into the antenna branch
            t, wst, n = score(f, za, eta * share, [("series", "C", 0.8e-12)])
            r.update(bom_total_dB=round(t, 1), bom_worst_s11_dB=round(wst, 1), note="feed node shunted by 22 pF")
            bt = max((score(f, za, eta * share, [("series", "C", c * 1e-12)])[0], c) for c in np.arange(0.2, 30, 0.2))
            r.update(best_total_dB=round(bt[0], 1), best_values=f"C9 {bt[1]:.1f} pF (no value rescues it)")
        else:
            t, wst, n = score(f, zin, eta, bom)
            b = best_two_caps(f, zin, eta)
            r.update(bom_total_dB=round(t, 1), bom_worst_s11_dB=round(wst, 1), best_total_dB=round(b[0], 1),
                     best_worst_s11_dB=round(b[1], 1), best_values=f"C60 {b[3]} pF shunt, C9 {b[4]} pF series")
        rows.append(r)
        print(r, flush=True)
    (HERE / "antenna_e3.json").write_text(json.dumps(rows, indent=1))
    md = ["# Rev E3 antenna feed and return (openEMS, simulation only)", "",
          "Run: `LD_LIBRARY_PATH=/opt/openEMS/lib /opt/openEMS/venv/bin/python sim/e3/antenna_e3.py`. Pass mark: -15 dB total, band average.", "",
          "| Case | Zin at 2.44 GHz ohm | Radiation eff. dB | Total with BOM values dB | Worst S11 dB | Best total dB | Best values |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['case']} | {r['Zin'][0]} {r['Zin'][1]:+}j | {r['eta_rad_dB']} | {r['bom_total_dB']} | {r['bom_worst_s11_dB']} | {r['best_total_dB']} | {r['best_values']} |")
    (HERE / "antenna_e3.md").write_text("\n".join(md) + "\n")


if __name__ == "__main__":
    main()
