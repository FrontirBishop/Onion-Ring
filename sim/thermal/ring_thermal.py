#!/usr/bin/env python3
"""Thermal check of the ring: charging on the dock, a stalled-motor alert, and wear.

Model: the band unrolled into a 2D finite-volume grid, x around the circumference (periodic)
by r through the thickness, uniform across the 8 mm width. Radial layers, inside out, for the 3.2 mm
band decided on 12 Dec 2026 (same numbers as mech/ring_cad.py layout()):
  resin window 0.75 mm (sensor height + cover, filled epoxy, k 0.5), board 0.253 mm (k in-plane from
  its copper share, 0.3 through), cell layer 1.897 mm (adhesive 0.03 + cell 1.60 + 0.267 reserve,
  the reserve assumed potted: over x 27.6-58.1 an effective medium of cell k 25 in-plane / 1 through
  in series with potting 0.3, potting 0.3 elsewhere), grade-5 titanium shell 0.30 mm (k 6.7).
Default ring size 10 (smallest offered, least surface); set_size(13) for the largest.
Heat leaves the inner and outer faces and the two side faces by natural convection plus
radiation, h = 12 W/m2K (still air, both faces; the dock post inside the ring is plastic).
On the finger the inner face instead sees skin at 34 C through h = 150 W/m2K.

Heat sources while charging: sim/e3/charge_losses.py (wound coil L11 as built, PTX30W at 9 mA worst
case, wired dock 13.5 mA, aged cell). Cases: wireless only, wired only, both at once (bound).
Pass: cell under 45 C and every surface under 43 C at 35 C ambient (IEC 62368-1 TS1 limit for
metal touched more than 8 h is 43 C... the ring is not worn while it charges, but someone may
pick it up). Alert: stalled motor for the whole firmware budget of 2 s (ECO-1 brushless motor from
the 3.0 V LDO U14: 150 mA start current = 0.45 W in the motor, plus the LDO drop from a 4.35 V cell,
0.2 W at the cell tab zone) on top of wear steady state; pass: shell and inner face under 43 C.
Writes sim/thermal/results.json and a temperature map PNG.
"""
import json
import math
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent

SIZES = {10: 19.8, 11: 20.6, 12: 21.4, 13: 22.2}   # US size: inner diameter mm (mech/ring_cad.py)
SIZE = 10
ID = SIZES[SIZE] * 1e-3
W = 8e-3                          # band width
H_BOT, BOARD_T, BAND_T, SHELL_T = 0.75e-3, 0.253e-3, 3.2e-3, 0.30e-3   # mech/ring_cad.py layout()
CELL_T, ADH_T = 1.60e-3, 0.03e-3
PARTS_T = BAND_T - H_BOT - BOARD_T - SHELL_T                            # 1.897 mm
_RES_T = PARTS_T - CELL_T - ADH_T                                       # potted reserve
K_POT = 0.3
CELL_KX = (25.0 * CELL_T + K_POT * (PARTS_T - CELL_T)) / PARTS_T
CELL_KR = PARTS_T / (CELL_T / 1.0 + (PARTS_T - CELL_T) / K_POT)
CELL_RC = (2.5e6 * CELL_T + 1.8e6 * (PARTS_T - CELL_T)) / PARTS_T
LAYERS = [  # name, thickness m, k_x, k_r, rho*c (J/m3K)
    ("resin", H_BOT, 0.5, 0.5, 1.9e6),
    ("board", BOARD_T, 0.0, 0.3, 2.2e6),      # k_x set from copper share below
    ("parts", PARTS_T, K_POT, K_POT, 1.8e6),  # cell zone overrides
    ("shell", SHELL_T, 6.7, 6.7, 2.43e6),     # grade 5 Ti-6Al-4V (rev E)
]


def set_size(size):
    """Switch the model to another ring size (inner diameter only; the radial stack is the same)."""
    global SIZE, ID
    SIZE, ID = size, SIZES[size] * 1e-3
CU_SHARE = (4 * 12 + 2 * 20) / 253            # copper thickness share of the board stack
K_BOARD_X = CU_SHARE * 390 * 0.6 + 0.3        # 60 % copper coverage on average
CELL_X = (27.6e-3, 58.1e-3)
PTX_X = (19.0e-3, 21.0e-3)
MOTOR_X = (59.0e-3, 63.0e-3)
H_AIR, H_SKIN, T_SKIN = 12.0, 150.0, 34.0
NX, NR_PER = 256, 4


def grid():
    r0 = ID / 2
    rs, kinds = [], []
    for li, (name, t, *_r) in enumerate(LAYERS):
        for k in range(NR_PER):
            rs.append(t / NR_PER)
            kinds.append(li)
    dr = np.array(rs)
    rc = r0 + np.cumsum(dr) - dr / 2
    L = 2 * math.pi * (r0 + dr.sum() / 2)
    dx = L / NX
    xc = (np.arange(NX) + 0.5) * dx
    return dr, rc, np.array(kinds), xc, dx, L


def props(dr, kinds, xc):
    nr = len(dr)
    kx = np.zeros((nr, NX)); kr = np.zeros((nr, NX)); cap = np.zeros((nr, NX))
    for j in range(nr):
        name, t, kxx, krr, rc = LAYERS[kinds[j]]
        kx[j] = K_BOARD_X if name == "board" else kxx
        kr[j] = krr
        cap[j] = rc
        if name == "parts":
            cell = (xc >= CELL_X[0]) & (xc <= CELL_X[1])
            kx[j, cell] = CELL_KX; kr[j, cell] = CELL_KR; cap[j, cell] = CELL_RC
    return kx, kr, cap


def assemble(dr, rc, kinds, xc, dx, kx, kr, worn):
    nr = len(dr)
    N = nr * NX
    idx = np.arange(N).reshape(nr, NX)
    rows, cols, vals = [], [], []
    diag = np.zeros(N)
    b = np.zeros(N)
    amb_g = np.zeros(N)
    for j in range(nr):
        for i in range(NX):
            p = idx[j, i]
            # circumferential neighbour (periodic), area dr*W
            q = idx[j, (i + 1) % NX]
            g = 1 / (dx / 2 / (kx[j, i] * dr[j] * W) + dx / 2 / (kx[j, (i + 1) % NX] * dr[j] * W))
            rows += [p, q]; cols += [q, p]; vals += [-g, -g]; diag[p] += g; diag[q] += g
            if j + 1 < nr:
                q = idx[j + 1, i]
                g = 1 / (dr[j] / 2 / (kr[j, i] * dx * W) + dr[j + 1] / 2 / (kr[j + 1, i] * dx * W))
                rows += [p, q]; cols += [q, p]; vals += [-g, -g]; diag[p] += g; diag[q] += g
            # side faces (two, each dr * dx)
            gs = 2 * H_AIR * dr[j] * dx
            diag[p] += gs; amb_g[p] += gs
        # inner / outer faces
    for i in range(NX):
        p_in, p_out = idx[0, i], idx[-1, i]
        g_out = H_AIR * dx * W
        diag[p_out] += g_out; amb_g[p_out] += g_out
        g_in = (H_SKIN if worn else H_AIR) * dx * W
        diag[p_in] += g_in
        if worn:
            b[p_in] += g_in * (T_SKIN)
        else:
            amb_g[p_in] += g_in
    A = sp.csr_matrix((vals, (rows, cols)), shape=(N, N)) + sp.diags(diag)
    return A.tocsc(), b, amb_g, idx


def charging_sources(mode="nfc", **kw):
    """W per source from sim/e3/charge_losses.py for the current SIZE."""
    import sys
    sys.path.insert(0, str(ROOT / "sim" / "e3"))
    import charge_losses as CL
    return getattr(CL, mode)(SIZE, **kw)


PMIC_X = (15.0e-3, 17.2e-3)
TAB_X = (27.65e-3, 30.6e-3)


def place_sources(q, dr, kinds, xc, s):
    place(q, dr, kinds, xc, 1, PTX_X, s["ptx"])
    place(q, dr, kinds, xc, 1, PMIC_X, s["pmic"])
    place(q, dr, kinds, xc, 1, None, s["coil"])
    place(q, dr, kinds, xc, 3, None, s["shell"])
    place(q, dr, kinds, xc, 2, CELL_X, s["cell"])


def place(q, dr, kinds, xc, layer, x_rng, P):
    rows = np.where(kinds == layer)[0]
    cols = np.where((xc >= x_rng[0]) & (xc <= x_rng[1]))[0] if x_rng else np.arange(NX)
    n = len(rows) * len(cols)
    for j in rows:
        q[j, cols] += P / n


def run_size():
    dr, rc, kinds, xc, dx, L = grid()
    kx, kr, cap = props(dr, kinds, xc)
    nr = len(dr)
    res = {}

    # Charging, off the finger, 25 and 35 C ambient, three source cases
    A, b, amb_g, idx = assemble(dr, rc, kinds, xc, dx, kx, kr, worn=False)
    res["size"] = SIZE
    res["charging_cases"] = {}
    ok_chg = True
    out_both = None
    for mode in ("nfc", "dock", "both"):
        s = charging_sources(mode)
        q = np.zeros((nr, NX))
        place_sources(q, dr, kinds, xc, s)
        out = {}
        for ta in (25.0, 35.0):
            T = spl.spsolve(A, q.ravel() + amb_g * ta).reshape(nr, NX)
            cell = T[kinds == 2][:, (xc >= CELL_X[0]) & (xc <= CELL_X[1])]
            out[ta] = dict(cell_max=float(cell.max()), ptx=float(T[kinds == 1][:, (xc >= PTX_X[0]) & (xc <= PTX_X[1])].max()),
                           board_max=float(T[kinds == 1].max()),
                           shell_max=float(T[-1].max()), inner_max=float(T[0].max()), T=T)
        total = sum(v for k, v in s.items() if k != "info")
        ok = out[35.0]["cell_max"] < 45 and max(out[35.0]["shell_max"], out[35.0]["inner_max"]) < 43
        ok_chg &= ok
        res["charging_cases"][mode] = dict(
            sources_mW={k + "_mW": round(v * 1e3, 1) for k, v in s.items() if k != "info"}, total_mW=round(total * 1e3, 1),
            **{f"amb{int(ta)}": {k: round(v, 1) for k, v in o.items() if k != "T"} for ta, o in out.items()}, ok=bool(ok))
        print(f"Size {SIZE}, charging '{mode}': " + ", ".join(f"{k} {v * 1e3:.1f} mW" for k, v in s.items() if k != "info")
              + f", total {total * 1e3:.0f} mW")
        for ta, o in out.items():
            print(f"  ambient {ta:.0f} C: cell max {o['cell_max']:.1f} C, PTX30W {o['ptx']:.1f} C, shell {o['shell_max']:.1f} C, "
                  f"inner face {o['inner_max']:.1f} C")
        print(f"  {'PASS' if ok else 'FAIL'} (cell < 45 C, surfaces < 43 C at 35 C ambient)")
        if mode == "both":
            out_both = out
    res["charging"] = res["charging_cases"]["nfc"]      # wireless dock = the normal charging case
    out = out_both

    # Wear steady state (every-beat mode ~5 mW average) + 800 ms stalled-motor alert transient
    A2, b2, amb2, _ = assemble(dr, rc, kinds, xc, dx, kx, kr, worn=True)
    q2 = np.zeros((nr, NX))
    place(q2, dr, kinds, xc, 1, None, 5e-3)
    ta = 35.0
    T0 = spl.spsolve(A2, q2.ravel() + b2 + amb2 * ta)
    C = (cap * (dr[:, None] * dx * W)).ravel()
    qm = q2.copy()
    place(qm, dr, kinds, xc, 2, MOTOR_X, 0.45)          # 150 mA x 3.0 V in the motor
    place(qm, dr, kinds, xc, 1, TAB_X, 0.15 * (4.35 - 3.0))   # LDO U14 drop at the cell tab zone
    dt = 0.01
    M = sp.diags(C / dt) + A2
    lu = spl.splu(M.tocsc())
    T = T0.copy()
    peak = T0.reshape(nr, NX)[-1].max()
    peak_in = T0.reshape(nr, NX)[0].max()
    for step in range(int(5.0 / dt)):
        src = (qm if step * dt < 2.0 else q2).ravel()
        T = lu.solve(C / dt * T + src + b2 + amb2 * ta)
        Tm = T.reshape(nr, NX)
        peak = max(peak, Tm[-1].max())
        peak_in = max(peak_in, Tm[0].max())
    motor_layer = T.reshape(nr, NX)[kinds == 2][:, (xc >= MOTOR_X[0]) & (xc <= MOTOR_X[1])].max()
    ok_alert = peak < 43 and peak_in < 43
    res["alert"] = dict(wear_steady_inner=round(float(T0.reshape(nr, NX)[0].max()), 2), shell_peak=round(float(peak), 2),
                        inner_peak=round(float(peak_in), 2), ok=bool(ok_alert))
    print(f"Worn at 35 C ambient, 5 mW average: inner face {T0.reshape(nr, NX)[0].max():.1f} C. Stalled-motor "
          f"alert for 2 s (0.45 W motor + 0.2 W LDO): shell peak {peak:.1f} C, inner face peak {peak_in:.1f} C -> {'PASS' if ok_alert else 'FAIL'}")
    res["ok"] = bool(ok_chg and ok_alert)
    return res, out


def main():
    import sys
    sizes = [int(a) for a in sys.argv[1:]] or [10, 13]
    allres = {}
    for sz in sizes:
        set_size(sz)
        r, out = run_size()
        allres[sz] = (r, out)
    first = sizes[0]
    res = dict(allres[first][0])
    res["by_size"] = {str(s): r for s, (r, _) in allres.items()}
    res["ok"] = all(r["ok"] for r, _ in allres.values())
    (HERE / "results.json").write_text(json.dumps(res, indent=1))
    set_size(first)
    plot(allres[first][1])
    print("RING THERMAL", "PASS" if res["ok"] else "FAIL")
    return 0 if res["ok"] else 1


def plot(out):
    dr, rc, kinds, xc, dx, L = grid()

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        T = out[35.0]["T"]
        fig, ax = plt.subplots(figsize=(8, 2.2), dpi=150)
        edges = np.concatenate([[0], np.cumsum(dr)]) * 1e3
        im = ax.pcolormesh(np.linspace(0, L * 1e3, NX + 1), edges, T, cmap="inferno", shading="flat")
        ax.set_xlabel("around the ring (mm)"); ax.set_ylabel("depth from inner face (mm)")
        ax.set_title(f"Size {SIZE}, wireless + wired charging at once (bound), 35 C ambient: temperature (C)", fontsize=9, pad=14)
        for x0, x1, lab in ((*CELL_X, "cell"), (*PTX_X, "PTX30W")):
            ax.annotate(lab, ((x0 + x1) / 2 * 1e3, edges[-1] + 0.05), ha="center", fontsize=7, annotation_clip=False)
        fig.colorbar(im, ax=ax, pad=0.01)
        fig.tight_layout()
        fig.savefig(HERE / "charging_map.png")
    except Exception as e:  # plot is optional
        print("plot skipped:", e)


if __name__ == "__main__":
    raise SystemExit(main())
