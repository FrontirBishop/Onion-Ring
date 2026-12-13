"""Design the antenna L-match (L3/C8 positions) from an openEMS sweep and score the band.

Reads sweep.npz written by ring_antenna.py, designs a two-element lumped match at
2.44 GHz from 50 ohm to the antenna, using real-part-of-component losses (0201
inductor Q 30, C0G capacitor Q 200 at 2.4 GHz: assumptions typical of Murata
LQP03/GJM03 data). Reports S11 over 2.400-2.4835 GHz and total efficiency
= radiation efficiency x (1 - |S11|^2) x network efficiency.

Usage: python3 match.py SWEEP.npz RAD_EFF_DB
"""
import sys

import numpy as np

F0 = 2.44e9
QL, QC = 30.0, 200.0


def zl(l, f):
    w = 2 * np.pi * f
    return w * l / QL + 1j * w * l


def zc(c, f):
    w = 2 * np.pi * f
    x = 1 / (w * c)
    return x / QC - 1j * x


def par(a, b):
    return a * b / (a + b)


def candidates(za):
    """All 2-element L-networks (series-then-shunt seen from the 50 ohm source) that match exactly, lossless."""
    out = []
    w = 2 * np.pi * F0
    # Topology A: shunt element at the antenna, series element toward 50 ohm.
    ya = 1 / za
    g, b = ya.real, ya.imag
    if g < 1 / 50:  # shunt B' so that Re(1/(G+jB')) = 50
        for sgn in (1, -1):
            bt = sgn * np.sqrt(g / 50 - g * g)
            z1 = 1 / (g + 1j * bt)
            out.append(("shunt@ant", bt - b, -z1.imag))
    # Topology B: series element at the antenna, shunt toward 50 ohm.
    r, x = za.real, za.imag
    if r < 50:
        for sgn in (1, -1):
            xt = sgn * np.sqrt(r * (50 - r))
            y1 = 1 / (r + 1j * xt)
            out.append(("series@ant", xt - x, -y1.imag))
    return out, w


def realise(kind, a, b, w):
    """a, b: (susceptance or reactance) of the first and second element. Return element specs."""
    def elem_x(x):
        return ("L", x / w) if x > 0 else ("C", -1 / (w * x))

    def elem_b(bb):
        return ("C", bb / w) if bb > 0 else ("L", -1 / (w * bb))

    if kind == "shunt@ant":
        return [("shunt", *elem_b(a)), ("series", *elem_x(b))]
    return [("series", *elem_x(a)), ("shunt", *elem_b(b))]


def network_zin(elems, za, f):
    """Antenna side first: apply elements from the antenna toward the source."""
    z = za
    for pos, kind, val in elems:
        ze = zl(val, f) if kind == "L" else zc(val, f)
        z = par(z, ze) if pos == "shunt" else z + ze
    return z


def power_to_antenna(elems, za, f):
    """Fraction of the power accepted by the network that reaches the antenna (complex power, by voltage/current solving)."""
    # Walk from antenna with V=1 at the antenna terminals.
    i_a = 1 / za
    v, i = 1.0 + 0j, i_a
    p_ant = 0.5 * (v * np.conj(i)).real
    for pos, kind, val in elems:
        ze = zl(val, f) if kind == "L" else zc(val, f)
        if pos == "shunt":
            i = i + v / ze
        else:
            v = v + i * ze
    p_in = 0.5 * (v * np.conj(i)).real
    return p_ant / p_in


def main():
    d = np.load(sys.argv[1])
    eta_rad = 10 ** (float(sys.argv[2]) / 10)
    f, zin = d["f"], d["zin"]
    za0 = np.interp(F0, f, zin.real) + 1j * np.interp(F0, f, zin.imag)
    cands, w = candidates(za0)
    band = (f >= 2.400e9) & (f <= 2.4835e9)
    best = None
    for kind, a, b in cands:
        elems = realise(kind, a, b, w)
        s11 = [(network_zin(elems, z, ff) - 50) / (network_zin(elems, z, ff) + 50) for z, ff in zip(zin[band], f[band])]
        worst = max(abs(s) for s in s11)
        net = np.mean([power_to_antenna(elems, z, ff) for z, ff in zip(zin[band], f[band])])
        tot = eta_rad * net * np.mean([1 - abs(s) ** 2 for s in s11])
        if best is None or tot > best[0]:
            best = (tot, elems, worst, net)
    tot, elems, worst, net = best
    print(f"antenna Z at 2.44 GHz: {za0.real:.1f} {za0.imag:+.1f}j ohm")
    for pos, kind, val in elems:
        unit = "nH" if kind == "L" else "pF"
        print(f"  {pos:6} {kind} {val * (1e9 if kind == 'L' else 1e12):.2f} {unit}")
    print(f"worst S11 in 2.400-2.4835 GHz: {20 * np.log10(worst):.1f} dB; network efficiency {10 * np.log10(net):.2f} dB")
    print(f"total efficiency, band average: {10 * np.log10(tot):.1f} dB ({'PASS' if tot >= 10 ** -1.5 else 'FAIL'} >= -15 dB)")


if __name__ == "__main__":
    main()
