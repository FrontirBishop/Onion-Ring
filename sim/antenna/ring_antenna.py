"""2.4 GHz ring antenna on a finger phantom, openEMS FDTD (pre-layout check 5).

Antenna: the titanium shell is the radiator of an inverted-F antenna whose ground is
the copper band of the flex. A feed (lumped 50 ohm port) bridges flex ground to shell
at angle 0; a shorting strap bridges them at angle PHI_SHORT. On the board both the
feed and the short go through capacitors (DC block), so the shell can stay the outer
ECG electrode: at 2.44 GHz 22 pF is about 3 ohm.

Phantom (size 9): finger cylinder 18.9 mm diameter, 70 mm long: skin 1.5 mm
(er 38.0, sigma 1.46 S/m), tendon/muscle mix (er 45, sigma 1.5), bone core 5 mm radius
(er 11.4, sigma 0.39); Gabriel tissue values near 2.45 GHz. Metals are PEC (Ti shell
loss not modelled; it would lower efficiency slightly). Inner resin er 3.0, tan d 0.02.

Outputs: S11, input impedance, radiation efficiency (radiated / accepted) and total
efficiency (radiated / incident, includes mismatch) at 2.44 GHz, from an NF2FF box.
Pass (docs/v2-design.md): total efficiency >= -15 dB after matching.

Usage: python3 ring_antenna.py [--free] [--phi DEG] [--out DIR]
"""
import argparse
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, "/opt/openEMS/venv/lib/python3.13/site-packages")
from CSXCAD import ContinuousStructure  # noqa: E402
from openEMS import openEMS  # noqa: E402
from openEMS.physical_constants import C0, EPS0  # noqa: E402

F0, FC = 2.44e9, 1.2e9
R_IN = 9.45            # finger radius / ring inner radius, mm (size 9)
R_GND = R_IN + 0.75    # flex copper band
R_SHELL = R_IN + 2.70  # inner face of the titanium shell
T_SHELL = 0.30
W_RING = 8.0
W_GND = 7.0


def sigma(er, tand, f=F0):
    return 2 * np.pi * f * EPS0 * er * tand


def build(sim_path, free=False, phi_short=40.0, res=0.3, tand=0.02):
    fdtd = openEMS(NrTS=60000, EndCriteria=1e-4)
    fdtd.SetGaussExcite(F0, FC)
    fdtd.SetBoundaryCond(["PML_8"] * 6)
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    mesh = csx.GetGrid()
    mesh.SetDeltaUnit(1e-3)

    # Materials
    if not free:
        skin = csx.AddMaterial("skin", epsilon=38.0, kappa=1.46)
        mix = csx.AddMaterial("tendon_muscle", epsilon=45.0, kappa=1.5)
        bone = csx.AddMaterial("bone", epsilon=11.4, kappa=0.39)
        skin.AddCylinder([0, 0, -35], [0, 0, 35], R_IN, priority=1)
        mix.AddCylinder([0, 0, -35], [0, 0, 35], R_IN - 1.5, priority=2)
        bone.AddCylinder([0, 0, -35], [0, 0, 35], 5.0, priority=3)
    resin = csx.AddMaterial("resin", epsilon=3.0, kappa=sigma(3.0, tand))
    resin.AddCylindricalShell([0, 0, -W_RING / 2], [0, 0, W_RING / 2], (R_IN + R_SHELL) / 2, R_SHELL - R_IN, priority=5)
    metal = csx.AddMetal("pec")
    metal.AddCylindricalShell([0, 0, -W_RING / 2], [0, 0, W_RING / 2], R_SHELL + T_SHELL / 2, T_SHELL + 0.2, priority=10)
    metal.AddCylindricalShell([0, 0, -W_GND / 2], [0, 0, W_GND / 2], R_GND, 0.3, priority=10)
    # Shorting strap, 1 mm wide, radial at phi_short
    ph = np.deg2rad(phi_short)
    a, b = R_GND, R_SHELL
    metal.AddCylinder([a * np.cos(ph), a * np.sin(ph), 0], [b * np.cos(ph), b * np.sin(ph), 0], 0.5, priority=11)

    # Feed: lumped port along +x at y=0, z=0, between ground band and shell
    port = fdtd.AddLumpedPort(1, 50, [R_GND + 0.15, -0.3, -0.3], [R_SHELL, 0.3, 0.3], "x", 1.0, priority=12)

    # Mesh: fine over the ring, graded outward
    lam_air = C0 / (F0 + FC) / 1e-3
    fine = np.arange(-R_SHELL - 1.5, R_SHELL + 1.5 + res, res)
    xy = np.concatenate([fine, [-60, 60]])
    z = np.concatenate([np.arange(-W_RING / 2 - 1.5, W_RING / 2 + 1.5 + res, res), [-36, 36, -75, 75]])
    for d, lines in ((0, xy), (1, xy), (2, z)):
        mesh.AddLine("xyz"[d], lines)
    mesh.AddLine("x", [R_GND + 0.15, R_SHELL])
    mesh.SmoothMeshLines("x", min(lam_air / 25, 2.0) if free else 1.2, 1.4)
    mesh.SmoothMeshLines("y", min(lam_air / 25, 2.0) if free else 1.2, 1.4)
    mesh.SmoothMeshLines("z", min(lam_air / 25, 2.0) if free else 1.2, 1.4)
    nf2ff = fdtd.CreateNF2FFBox(opt_resolution=[lam_air / 15] * 3)
    return fdtd, csx, port, nf2ff, mesh


def run(free, phi, out, tand=0.02):
    sim_path = Path(out) / ((f"free_phi{phi:g}" if free else f"finger_phi{phi:g}") + f"_tand{tand:g}")
    sim_path.mkdir(parents=True, exist_ok=True)
    fdtd, csx, port, nf2ff, mesh = build(sim_path, free, phi, tand=tand)
    ncells = len(mesh.GetLines("x")) * len(mesh.GetLines("y")) * len(mesh.GetLines("z"))
    print(f"mesh {len(mesh.GetLines('x'))} x {len(mesh.GetLines('y'))} x {len(mesh.GetLines('z'))} = {ncells/1e6:.2f} M cells")
    fdtd.Run(str(sim_path), cleanup=True, verbose=0, numThreads=os.cpu_count())
    f = np.linspace(2.0e9, 2.9e9, 181)
    port.CalcPort(str(sim_path), f)
    s11 = port.uf_ref / port.uf_inc
    zin = port.uf_tot / port.if_tot
    i0 = np.argmin(abs(f - F0))
    p_inc = port.P_inc[i0]
    p_acc = port.P_acc[i0]
    res = nf2ff.CalcNF2FF(str(sim_path), F0, np.arange(0, 181, 3.0), np.arange(0, 361, 5.0), center=[0, 0, 0])
    p_rad = res.Prad[0]
    eta_rad = p_rad / p_acc
    eta_tot = p_rad / p_inc
    imin = np.argmin(abs(s11))
    lines = [
        f"case {'free space' if free else 'finger phantom'}, short at {phi:g} deg",
        f"S11 at 2.44 GHz {20*np.log10(abs(s11[i0])):.1f} dB; best {20*np.log10(abs(s11[imin])):.1f} dB at {f[imin]/1e9:.3f} GHz",
        f"Zin at 2.44 GHz {zin[i0].real:.1f} {zin[i0].imag:+.1f}j ohm",
        f"radiation efficiency {10*np.log10(eta_rad):.1f} dB ({eta_rad:.1%}); total as fed {10*np.log10(eta_tot):.1f} dB",
    ]
    (sim_path / "result.txt").write_text("\n".join(lines) + "\n")
    np.savez(sim_path / "sweep.npz", f=f, s11=s11, zin=zin)
    print("\n".join(lines))
    return zin[i0], eta_rad


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--free", action="store_true")
    ap.add_argument("--phi", type=float, default=40.0)
    ap.add_argument("--out", default="/tmp/ring_antenna")
    ap.add_argument("--tand", type=float, default=0.02, help="resin loss tangent (0 = solver check)")
    a = ap.parse_args()
    run(a.free, a.phi, a.out, a.tand)
