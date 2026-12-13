#!/usr/bin/env python3
"""Signal-integrity check of the routed ring board.

1. Cross-sections (2D finite-difference Laplace solver, quasi-TEM, on the flex_check.STACK
   stack-up): single-ended impedance and delay of a 50 um track on each layer, the width that
   gives 50 ohm for the 2.4 GHz antenna feed (SOC_ANT, RF_MATCH), and the coupling between two
   tracks at minimum spacing (capacitive and inductive coupling -> backward crosstalk Kb).
2. Electrical length: every net's longest routed path against the critical length for its rise
   time (l_crit = t_r / (6 t_pd)). Shorter nets need no termination.
3. Crosstalk: every pair of parallel segments on the same or adjacent layers, different nets,
   where one net is a noisy aggressor (clocks, switch nodes, NFC, motor, LED pulses) and the other
   a sensitive victim (photodiodes, ECG/BIOZ electrodes, 32 MHz/32 kHz crystal, NTC). The coupled
   length and spacing give a backward-crosstalk voltage from the 2D solver's coupling, scaled
   by coupled length over the saturation length. Pass limits per victim class are below.
4. The antenna feed track width against the 50 ohm width.

Usage: python3 checks/si_check.py [--pcb board] [--json out.json]. Exit 1 on failure.
"""
import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import flex_check  # noqa: E402

C0 = 299.792458      # mm/ns
EPS0 = 8.854e-12

# Aggressor: (edge rate ns, swing V). Victim: (limit mV, why).
AGGRESSORS = {
    "SPI_SCK": (2.0, 1.8), "SPI_MOSI": (2.0, 1.8), "SPI_MISO": (2.0, 1.8), "I2C_SCL": (30, 1.8),
    "IMU_SCL": (30, 1.8), "SWDCLK": (2.0, 1.8), "PMIC_SW1": (1.0, 4.4), "MOTOR_3V0": (20, 4.4),
    "MOTOR_ON": (5, 1.8), "MOTOR_EN": (5, 1.8), "COIL_A": (18, 10.0), "COIL_B": (18, 10.0),
    "NFC_RF1": (18, 10.0), "NFC_RF2": (18, 10.0),
    "LEDA_G_K": (10, 4.0), "LEDA_R_K": (10, 4.0), "LEDA_IR_K": (10, 4.0),
    "LEDB_G_K": (10, 4.0), "LEDB_R_K": (10, 4.0), "LEDB_IR_K": (10, 4.0),
    "UART_TX": (5, 1.8), "AFE_SYNC": (5, 1.8), "FLASH_CS": (2, 1.8), "AFE_CS": (2, 1.8),
}
VICTIMS = {
    # photodiode cathodes into the AFE TIA: a 10 mV glitch is ~1 LSB-scale for a few us; limit 5 mV
    "PD1_K": (5, "photodiode"), "PD2_K": (5, "photodiode"), "PD3_K": (5, "photodiode"), "PDREF": (5, "photodiode"),
    "ECG_INP": (5, "ECG"), "ECG_INN": (5, "ECG"), "ECG_REF": (5, "ECG"), "ELEC_IN": (5, "ECG electrode"),
    "ELEC_OUT": (5, "ECG electrode"), "ELEC_REF": (5, "ECG electrode"), "BIOZ1": (5, "bio-Z"), "BIOZ2": (5, "bio-Z"),
    "XC1": (20, "32 MHz crystal"), "XC2": (20, "32 MHz crystal"), "XL1": (20, "32 kHz crystal"),
    "XL2": (20, "32 kHz crystal"), "NTC_PMIC": (20, "NTC"), "NTC_PTX": (20, "NTC"),
    "SPI_SCK": (360, "clock edge (20 % of 1.8 V)"), "I2C_SCL": (360, "clock edge"), "IMU_SCL": (360, "clock edge"),
}
# Victims behind a low-pass before the pin they feed: the electrode nets reach the AFE through
# 10 kohm series resistors (R31-R33) into ~10 pF of pin and TVS capacitance, tau ~100 ns. A
# crosstalk pulse as long as the aggressor edge is attenuated by about t_r / tau.
VICTIM_TAU_NS = {"ELEC_IN": 100.0, "ELEC_OUT": 100.0, "ELEC_REF": 100.0}
RISE_NS = 5.0        # default edge: nRF54 GPIO standard drive into a few pF (high drive is not used)


def layer_z():
    """z (mm, from bottom of B.Mask) of each copper layer's bottom face, and the dielectric map."""
    z, out, diel = 0.0, {}, []
    for n, kind, t, mat, er, tg in reversed(flex_check.STACK):
        if kind == "copper":
            out[n] = (z, t)
        diel.append((z, z + t, er or 3.5))
        z += t
    return out, diel, z


def solve(conds, diel, top, width=1.2, h=0.004, eps_on=True):
    """conds: list of (x0, x1, z0, z1, potential, idx). Ground planes are conductors at 0 V.
    Returns charge on each conductor idx >= 1 per unit length (C/m) for the given potentials."""
    nx = int(width / h) + 1
    nz = int((top + 0.3) / h) + 1
    xs = np.linspace(-width / 2, width / 2, nx)
    zs = np.arange(nz) * h - 0.05
    eps = np.ones((nz, nx))
    if eps_on:
        for z0, z1, er in diel:
            eps[(zs >= z0) & (zs < z1), :] = er
    fixed = np.full((nz, nx), np.nan)
    owner = np.zeros((nz, nx), int)
    for x0, x1, z0, z1, v, idx in conds:
        m = ((zs[:, None] >= z0 - 1e-9) & (zs[:, None] <= z1 + 1e-9) & (xs[None, :] >= x0 - 1e-9) & (xs[None, :] <= x1 + 1e-9))
        fixed[m] = v
        owner[m] = idx
    fixed[0, :] = 0.0; fixed[-1, :] = 0.0
    N = nz * nx
    idx = np.arange(N).reshape(nz, nx)
    free = np.isnan(fixed)
    rows, cols, vals = [], [], []
    b = np.zeros(N)
    for dz, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        j0 = slice(max(dz, 0), nz + min(dz, 0)); i0 = slice(max(dx, 0), nx + min(dx, 0))
        j1 = slice(max(-dz, 0), nz + min(-dz, 0)); i1 = slice(max(-dx, 0), nx + min(-dx, 0))
        e = 0.5 * (eps[j0, i0] + eps[j1, i1])
        a = idx[j0, i0].ravel(); c = idx[j1, i1].ravel(); ev = e.ravel()
        rows += [a, a]; cols += [a, c]; vals += [-ev, ev]
    # Neumann at the side walls is implicit (missing neighbours)
    A = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(N, N))
    fv = np.nan_to_num(fixed.ravel())
    fr = free.ravel()
    Aff = A[fr][:, fr]
    rhs = -A[fr][:, ~fr] @ fv[~fr]
    phi = fv.copy()
    phi[fr] = spl.spsolve(Aff.tocsc(), rhs)
    phi = phi.reshape(nz, nx)
    # charge on conductor k: sum of flux leaving its cells into free cells
    q = defaultdict(float)
    for dz, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        j0 = slice(max(dz, 0), nz + min(dz, 0)); i0 = slice(max(dx, 0), nx + min(dx, 0))
        j1 = slice(max(-dz, 0), nz + min(-dz, 0)); i1 = slice(max(-dx, 0), nx + min(-dx, 0))
        e = 0.5 * (eps[j0, i0] + eps[j1, i1])
        src = owner[j0, i0]; dst_free = free[j1, i1]
        flux = e * (phi[j0, i0] - phi[j1, i1]) * dst_free
        for k in np.unique(src[src > 0]):
            q[int(k)] += float(flux[src == k].sum())
    return {k: v * EPS0 for k, v in q.items()}


def line(layer, w, refs, gap=None, s=None, width=1.2):
    """Conductor list for a track (or two at spacing s) on `layer` over reference planes `refs`."""
    lz, diel, top = layer_z()
    z0, t = lz[layer]
    c = [(-w / 2 - (s + w) / 2 if s else -w / 2, (w / 2 - (s + w) / 2) if s else w / 2, z0, z0 + t, 1.0, 1)]
    if s:
        c.append((-w / 2 + (s + w) / 2, w / 2 + (s + w) / 2, z0, z0 + t, 0.0, 2))
    for r in refs:
        rz, rt = lz[r]
        c.append((-width, width, rz, rz + rt, 0.0, 0))
    if gap is not None:                         # coplanar ground on the same layer
        c.append((-width, -w / 2 - gap, z0, z0 + t, 0.0, 0))
        c.append((w / 2 + gap, width, z0, z0 + t, 0.0, 0))
    return c, diel, top


def z0_of(layer, w, refs, gap=None):
    c, diel, top = line(layer, w, refs, gap)
    C = solve(c, diel, top)[1]
    Ca = solve(c, diel, top, eps_on=False)[1]
    z0 = 1 / (C0 * 1e6 * math.sqrt(C * Ca))
    eeff = C / Ca
    return z0, eeff


def coupling(layer, w, s, refs):
    """Backward crosstalk coefficient Kb = (Cm/C + Lm/L)/4 for two tracks at spacing s."""
    c, diel, top = line(layer, w, refs, s=s)
    q = solve(c, diel, top)
    qa = solve(c, diel, top, eps_on=False)
    c11, c21 = q[1], -q.get(2, 0.0)
    a11, a21 = qa[1], -qa.get(2, 0.0)
    # L matrix from the air capacitance: [L] = mu0 eps0 [Ca]^-1
    Ca = np.array([[a11, -a21], [-a21, a11]])
    L = (1 / (C0 * 1e6) ** 2) * np.linalg.inv(Ca)
    kc = c21 / c11
    kl = L[0, 1] / L[0, 0]
    eeff = c11 / a11
    return (kc + kl) / 4, (kl - kc) / 2, eeff


REFS = {"F.Cu": ["In2.Cu"], "In1.Cu": ["In2.Cu"], "In2.Cu": ["In3.Cu"], "In3.Cu": ["In2.Cu"],
        "In4.Cu": ["In3.Cu"], "B.Cu": ["In3.Cu"]}
# In1/In4 tracks sit next to the planes on one side and the outer layers on the other; the
# nearest solid plane is the reference. F.Cu over In2 assumes In1 is cleared below RF and
# sensitive tracks; with In1 copper below, the result is closer to the In1 numbers.


def board_segments(pcb):
    import pcbnew
    b = pcbnew.LoadBoard(str(pcb))
    segs = []
    for t in b.GetTracks():
        if t.GetClass() != "PCB_TRACK":
            continue
        segs.append(dict(net=str(t.GetNetname()), layer=b.GetLayerName(t.GetLayer()),
                         a=np.array([t.GetStart().x, t.GetStart().y]) / 1e6,
                         b=np.array([t.GetEnd().x, t.GetEnd().y]) / 1e6, w=t.GetWidth() / 1e6))
    return segs


def parallel_overlap(s1, s2):
    """Coupled length and edge gap if two segments run parallel (within 10 degrees)."""
    d1 = s1["b"] - s1["a"]; d2 = s2["b"] - s2["a"]
    l1, l2 = np.linalg.norm(d1), np.linalg.norm(d2)
    if l1 < 0.05 or l2 < 0.05:
        return 0, 9
    u = d1 / l1
    if abs(abs(np.dot(u, d2 / l2)) - 1) > 0.015:
        return 0, 9
    nrm = np.array([-u[1], u[0]])
    off = abs(np.dot(s2["a"] - s1["a"], nrm))
    p = sorted([np.dot(s2["a"] - s1["a"], u), np.dot(s2["b"] - s1["a"], u)])
    ov = min(l1, p[1]) - max(0, p[0])
    gap = off - (s1["w"] + s2["w"]) / 2
    return max(ov, 0), gap


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcb", default=str(HERE.parent / "onion_ring.kicad_pcb"))
    ap.add_argument("--json")
    a = ap.parse_args()
    ok = True
    out = {}

    # 1. cross-sections
    xs = []
    for layer, refs in REFS.items():
        z0, ee = z0_of(layer, 0.05, refs)
        xs.append(dict(layer=layer, w_um=50, z0=round(z0, 1), eeff=round(ee, 2), tpd_ps_mm=round(math.sqrt(ee) / C0 * 1e3, 2)))
    print("Single 50 um track:")
    for r in xs:
        print(f"  {r['layer']:7s} Z0 {r['z0']:5.1f} ohm  eps_eff {r['eeff']:.2f}  {r['tpd_ps_mm']:.2f} ps/mm")
    out["cross_sections"] = xs
    # 50 ohm RF width: F.Cu over In2 (In1 cleared), grounded coplanar gap 0.15 mm
    lo, hi = 0.03, 0.4
    for _ in range(18):
        mid = (lo + hi) / 2
        z0, _ = z0_of("F.Cu", mid, ["In2.Cu"], gap=0.15)
        lo, hi = (mid, hi) if z0 > 50 else (lo, mid)
    w50 = (lo + hi) / 2
    print(f"50 ohm antenna feed: {w50*1000:.0f} um on F.Cu over In2 GND (In1 cleared), 150 um gap to F.Cu ground")
    out["rf_w50_um"] = round(w50 * 1000)

    kb, kf, ee = coupling("In3.Cu", 0.05, 0.05, ["In2.Cu"])
    kb_o, kf_o, _ = coupling("F.Cu", 0.05, 0.05, ["In2.Cu"])
    print(f"Coupling at 50 um / 50 um: In3 Kb {kb:.3f} Kf {kf:.4f}; F.Cu Kb {kb_o:.3f} Kf {kf_o:.4f}")
    out["kb"] = dict(inner=kb, outer=kb_o, kf_outer=kf_o)
    tpd = max(r["tpd_ps_mm"] for r in xs) / 1000      # ns/mm
    lcrit = RISE_NS / (6 * tpd)

    def lc(n):
        return AGGRESSORS.get(n, (RISE_NS,))[0] / (6 * tpd)

    # 2. lengths
    segs = board_segments(Path(a.pcb))
    per_net = defaultdict(float)
    for s in segs:
        per_net[s["net"]] += np.linalg.norm(s["b"] - s["a"])
    sig = {n: L for n, L in per_net.items() if n not in ("GND", "V1V8", "VSYS", "VBAT", "CELL_N", "CELL_T", "PROT_D", "V1V8_A")}
    longest = sorted(sig.items(), key=lambda x: -x[1])[:8]
    over = [n for n, L in sig.items() if L > lc(n)]
    print(f"Critical length for a {RISE_NS} ns edge: {lcrit:.0f} mm (2 ns SPI edges: {lc('SPI_SCK'):.0f} mm). "
          f"Longest nets (total copper): "
          + ", ".join(f"{n} {L:.1f}" for n, L in longest))
    print(f"Nets over the critical length: {over or 'none'}")
    out["lcrit_mm"] = lcrit
    out["longest"] = longest
    # COIL and NFC nets are 13.56 MHz, LED/motor are slow: only fast digital nets matter here
    # COIL/NFC (13.56 MHz sine), LED and motor nets are slow or analog: only digital edges count
    fast_over = [n for n in over if n not in VICTIMS and not n.startswith(("COIL", "NFC", "LED", "MOTOR"))]
    print(f"Digital nets over their critical length: {fast_over or 'none'}")
    out["over_lcrit"] = fast_over
    ok &= not fast_over

    # 3. crosstalk
    by_layer = defaultdict(list)
    for s in segs:
        by_layer[s["layer"]].append(s)
    hits = defaultdict(lambda: [0.0, 9.0, "", []])   # total length, closest gap, layer, (length, gap, layer) per pair
    for layer, ss in by_layer.items():
        ag = [s for s in ss if s["net"] in AGGRESSORS]
        vi = [s for s in ss if s["net"] in VICTIMS]
        for s1 in vi:
            for s2 in ag:
                if s1["net"] == s2["net"]:
                    continue
                ov, gap = parallel_overlap(s1, s2)
                if ov <= 0 or gap > 0.5:
                    continue
                key = (s1["net"], s2["net"])
                h = hits[key]
                h[0] += ov
                h[1] = min(h[1], gap)
                h[2] = layer
                h[3].append((ov, gap, layer))
    xt = []
    kcache = {}
    # Each parallel section couples at its own spacing: sum the sections (conservative, since
    # backward crosstalk from sections at different places along the line arrives at different
    # times). Rev D and earlier lumped the total length at the closest gap.
    for (v, g), (L, gap, layer, parts) in hits.items():
        tr, swing = AGGRESSORS[g]
        vx = 0.0
        for Li, gi, li in parts:
            s = max(round(gi / 0.025) * 0.025, 0.05)
            ck = (li in ("F.Cu", "B.Cu"), s)
            if ck not in kcache:
                lyr = "F.Cu" if ck[0] else "In3.Cu"
                kcache[ck] = coupling(lyr, 0.05, s, REFS[lyr])
            kb_s, _, ee = kcache[ck]
            lsat = tr / (2 * math.sqrt(ee) / C0)           # mm
            vx += swing * kb_s * min(1.0, Li / lsat) * 1000   # mV at the victim trace
        vx *= min(1.0, tr / VICTIM_TAU_NS.get(v, tr))   # after the victim's RC, if it has one
        lim, why = VICTIMS[v]
        row = dict(victim=v, aggressor=g, layer=layer, coupled_mm=round(L, 2), gap_um=round(gap * 1000),
                   mV=round(vx, 2), limit_mV=lim, ok=vx <= lim, why=why)
        xt.append(row)
        ok &= row["ok"]
    xt.sort(key=lambda r: -r["mV"] / r["limit_mV"])
    print(f"Aggressor/victim parallel runs found: {len(xt)}")
    for r in xt[:12]:
        print(f"  {r['victim']:8s} <- {r['aggressor']:9s} {r['layer']:7s} {r['coupled_mm']:5.2f} mm at {r['gap_um']:3d} um: "
              f"{r['mV']:6.2f} mV (limit {r['limit_mV']}) {'ok' if r['ok'] else 'FAIL'}")
    out["crosstalk"] = xt

    # 4. RF feed width on the board
    # Cascade every feed segment as a lossless line with its own Z0 (layer, width), 50 ohm load,
    # and read the return loss at 2.44 GHz. Pass: return loss of the feed alone above 15 dB
    # (mismatch loss under 0.14 dB); the matching network (RF_MATCH) then tunes the antenna.
    rf = [s for s in segs if s["net"] in ("SOC_ANT", "RF_MATCH")]
    zc = {}
    Ab = np.eye(2, dtype=complex)
    rflen = 0.0
    for s in rf:
        key = (s["layer"], round(s["w"], 3))
        if key not in zc:
            zc[key] = z0_of(s["layer"], s["w"], REFS[s["layer"]])
        z0, ee = zc[key]
        L = float(np.linalg.norm(s["b"] - s["a"]))
        rflen += L
        bl = 2 * math.pi * 2.44 / C0 * math.sqrt(ee) * L
        Ab = Ab @ np.array([[math.cos(bl), 1j * z0 * math.sin(bl)], [1j * math.sin(bl) / z0, math.cos(bl)]])
    zin = (Ab[0, 0] * 50 + Ab[0, 1]) / (Ab[1, 0] * 50 + Ab[1, 1])
    gam = abs((zin - 50) / (zin + 50))
    rl = -20 * math.log10(max(gam, 1e-6))
    print(f"Antenna feed: {rflen:.1f} mm in {len(rf)} segments, Z0 by layer/width "
          + ", ".join(f"{k[0]} {k[1]*1000:.0f} um {v[0]:.0f} ohm" for k, v in zc.items())
          + f"; return loss {rl:.1f} dB, mismatch loss {-10*math.log10(1-gam**2):.2f} dB")
    rf_ok = rl > 15
    print(f"  {'PASS' if rf_ok else 'FAIL: widen the F.Cu/B.Cu feed toward the 50 ohm width'}")
    out["rf"] = dict(len_mm=rflen, return_loss_db=rl, z0={f"{k[0]} {k[1]}": v[0] for k, v in zc.items()})
    ok &= rf_ok
    out["ok"] = ok
    print("SI CHECK", "PASS" if ok else "FAIL")
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1, default=float))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
