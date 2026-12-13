"""NFC charging coupling, dock post to ring coil, with and without the titanium shell.

Axisymmetric PEEC model at 13.56 MHz. Every conductor is a set of coaxial circular
filaments; mutual inductance between filaments is exact (Maxwell, elliptic integrals).
  - Poller: coil wound on the dock post (radius 7.8 mm, fits ring size 6), 4 turns.
  - Listener: circumferential traces on the ring flex, 3 turns x 2 layers.
  - Titanium shell: 0.30 mm grade-2 Ti around the outside, 8 mm wide, split into
    filaments across its width. Skin depth at 13.56 MHz is ~0.18 mm, so each filament
    carries current in one skin depth on the inner surface.
The shell either is a closed ring (filaments shorted) or has a resin-filled slot across
its width (no circulating current, so it drops out of this axisymmetric model; local
eddies around the slot remain and need the full-wave run).

Not modelled: ferrite sheet (it cannot break a shorted turn that encloses the coil),
the cell's metal foils (not a closed loop), the finger. Outputs per ring size:
listener inductance, coupling k, listener Q including shell loss, and the best-case
link efficiency eta_max = x / (1 + sqrt(1 + x))^2 with x = k^2 Q1 Q2.
Renesas PTX130W/PTX30W integration manual: k ~ 0.1 suits charging below 50 mA,
listener inductance 200-300 nH with parallel matching.
"""
import numpy as np
from scipy.special import ellipe, ellipk

MU0 = 4e-7 * np.pi
F = 13.56e6
W = 2 * np.pi * F
RHO_CU, RHO_TI = 1.72e-8, 4.2e-7


def skin(rho):
    return np.sqrt(2 * rho / (W * MU0))


def mutual(a, b, dz):
    k2 = 4 * a * b / ((a + b) ** 2 + dz ** 2)
    k = np.sqrt(k2)
    return MU0 * np.sqrt(a * b) * ((2 / k - k) * ellipk(k2) - 2 / k * ellipe(k2))


def self_l(a, w, t):
    rw = 0.2235 * (w + t)  # equivalent radius of a rectangular strip
    return MU0 * a * (np.log(8 * a / rw) - 2 + 0.25)


def build(fils):
    """fils: list of (r, z, w, t). Returns inductance matrix."""
    n = len(fils)
    m = np.empty((n, n))
    for i, (ri, zi, wi, ti) in enumerate(fils):
        for j, (rj, zj, _, _) in enumerate(fils):
            m[i, j] = self_l(ri, wi, ti) if i == j else mutual(ri, rj, zi - zj)
    return m


def coil(r, turns, pitch, w, t, layers=1, layer_gap=0.0):
    out = []
    for lay in range(layers):
        for k in range(turns):
            z = (k - (turns - 1) / 2) * pitch
            out.append((r + lay * layer_gap, z, w, t))
    return out


def strip_r(r, w, t_eff, rho):
    return rho * 2 * np.pi * r / (w * t_eff)


CU_LOSS = 3.0  # flex copper roughness, proximity and via losses vs ideal skin-depth strip (assumption)


def analyse(ring_id_mm, shell="closed", post_r=7.8e-3, turns=3):
    r_in = ring_id_mm / 2 * 1e-3
    # Listener: flex at r_in + 0.4 resin + 0.35 clearance; 3 turns, 0.6 mm trace, 0.2 gap, 2 layers 50 um apart
    lst = coil(r_in + 0.75e-3, turns, 0.8e-3, 0.6e-3, 18e-6, layers=2, layer_gap=50e-6)
    pol = coil(post_r, 4, 1.0e-3, 0.5e-3, 0.5e-3)  # 0.5 mm Litz-like winding on the post
    r_shell = r_in + 3.0e-3 - 0.30e-3
    d_ti = skin(RHO_TI)
    nsh = 16
    sh = [(r_shell + d_ti / 2, (k - (nsh - 1) / 2) * 0.5e-3, 0.5e-3, d_ti) for k in range(nsh)] if shell == "closed" else []
    fils = pol + lst + sh
    L = build(fils)
    npol, nl, ns = len(pol), len(lst), len(sh)
    d_cu = min(skin(RHO_CU), 18e-6)
    R = np.array([strip_r(f[0], 0.5e-3, skin(RHO_CU) * 4, RHO_CU) for f in pol]  # stranded post winding
                 + [CU_LOSS * strip_r(f[0], f[2], d_cu, RHO_CU) for f in lst]
                 + [strip_r(f[0], f[2], d_ti, RHO_TI) for f in sh])
    Z = 1j * W * L + np.diag(R)
    # Port incidence: series-connected turns for poller and listener; shell filaments shorted (no port).
    A = np.zeros((len(fils), 2))
    A[:npol, 0] = 1
    A[npol:npol + nl, 1] = 1
    # Solve with shell currents free: Zport = A^T (Z^-1 restricted)... use Schur complement on shell block.
    idx_p = np.arange(npol + nl)
    idx_s = np.arange(npol + nl, len(fils))
    Zpp = Z[np.ix_(idx_p, idx_p)]
    if ns:
        Zps, Zsp, Zss = Z[np.ix_(idx_p, idx_s)], Z[np.ix_(idx_s, idx_p)], Z[np.ix_(idx_s, idx_s)]
        Zpp = Zpp - Zps @ np.linalg.solve(Zss, Zsp)
    Ap = A[idx_p]
    Z2 = Ap.T @ Zpp @ Ap
    L1, L2 = Z2[0, 0].imag / W, Z2[1, 1].imag / W
    k = (Z2[0, 1].imag / W) / np.sqrt(L1 * L2)
    q1, q2 = Z2[0, 0].imag / Z2[0, 0].real, Z2[1, 1].imag / Z2[1, 1].real
    x = k ** 2 * q1 * q2
    eta = x / (1 + np.sqrt(1 + x)) ** 2
    return L2 * 1e9, k, q2, eta


def main():
    sizes = {6: 16.5, 9: 18.9, 13: 22.2}
    print(f"{'turns':>5} {'size':>4} {'shell':>7} {'L ring nH':>9} {'k':>6} {'Q ring':>7} {'eta max':>8}")
    for turns in (1, 2, 3):
        for s, d in sizes.items():
            for shell in ("slotted", "closed"):
                l2, k, q2, eta = analyse(d, shell, turns=turns)
                print(f"{2 * turns:>5} {s:>4} {shell:>7} {l2:9.0f} {k:6.3f} {q2:7.1f} {eta:8.1%}")
    # Chosen design: 2 turns, closed shell. Use a pessimistic link efficiency of half the best case.
    _, _, _, eta = analyse(22.2, "closed", turns=1)
    eta_real = eta / 2
    mw, dt = thermal(eta_real)
    print(f"\nThermal, 1C charge, size 13, closed shell, link efficiency {eta_real:.0%} (half of best case):")
    print(f"  {mw:.0f} mW dissipated in the ring, rise {dt:.1f} K, cell about {35 + dt:.0f} C at 35 C ambient "
          f"({'PASS' if 35 + dt < 45 else 'FAIL'} < 45 C)")


def thermal(eta_link, ring_id_mm=18.9):
    """Lumped steady-state ring temperature rise during a 1C charge.

    Heat sources in the ring: link loss on the ring side (half of 1 - eta, the rest
    is in the dock), PTX30W rectifier (assumed 85%), linear CC charger drop
    (VDDC about 0.3 V above VBAT). Heat leaves by convection plus radiation from the
    inner and outer surfaces (h = 15 W/m2K, assumption; no credit for the finger).
    """
    i_chg, v_bat = 27e-3, 3.9
    p_bat = i_chg * v_bat
    p_charger = i_chg * 0.3
    p_rect_in = (p_bat + p_charger) / 0.85
    p_rect = p_rect_in - p_bat - p_charger
    p_link_ring = p_rect_in * (1 / eta_link - 1) / 2
    p_ring = p_charger + p_rect + p_link_ring
    area = 2 * np.pi * (ring_id_mm / 2 + 1.5) * 1e-3 * 8e-3 * 2
    return p_ring * 1e3, p_ring / (15 * area)


if __name__ == "__main__":
    main()
