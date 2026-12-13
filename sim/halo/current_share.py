"""Current sharing of 3 parallel halo LEDs on one nPM1304 LED sink.

Diode model per colour: V = n*Vt*ln(I/Is) + I*Rs, fitted so Vf(5 mA) matches the
Kingbright APGF1012GBRC-07 typical value. n and Rs are typical small-die values
(assumption, not from the datasheet). Vf spread between parts: sigma 0.04 V (datasheet
tolerance is +/-0.1 V, so we treat +/-0.1 V as 2.5 sigma). Sink current 5 mA total.
Output: worst-of-3 brightness ratio (max/min LED current) at the 95th percentile, and
the headroom VSYS needs for the sink (0.4 V assumed) to stay in regulation.
"""
import numpy as np
from scipy.optimize import brentq

VT = 0.02585
COLOURS = {"red": (1.95, 2.5, 15.0), "green": (2.85, 4.0, 25.0), "blue": (2.80, 4.0, 25.0)}  # Vf@5mA, n, Rs
I_SINK, SINK_DROP, SIGMA = 5e-3, 0.4, 0.04

def vf(i, v5, n, rs, dv):
    is_ = 5e-3 / np.exp((v5 - 5e-3 * rs) / (n * VT))
    return n * VT * np.log(i / is_) + i * rs + dv

def led_i(v, v5, n, rs, d, rb):
    g = lambda i: vf(i, v5, n, rs, d) + i * rb - v
    if g(1e-30) > 0: return 0.0
    if g(0.05) < 0: return 0.05
    return brentq(g, 1e-30, 0.05)

def share(v5, n, rs, dvs, rb):
    v = brentq(lambda v: sum(led_i(v, v5, n, rs, d, rb) for d in dvs) - I_SINK, 0.5, 6.0)
    return np.array([led_i(v, v5, n, rs, d, rb) for d in dvs]), v

def main():
    rng = np.random.default_rng(1)
    print(f"{'colour':6} {'ballast':>8} {'p95 max/min':>12} {'VSYS min':>9}")
    for name, (v5, n, rs) in COLOURS.items():
        for rb in (0, 100, 220, 470):
            ratios, vmax = [], 0
            for _ in range(500):
                i, v = share(v5, n, rs, rng.normal(0, SIGMA, 3), rb)
                ratios.append(i.max() / i.min()); vmax = max(vmax, v)
            print(f"{name:6} {rb:>6} R {np.percentile(ratios, 95):12.2f} {vmax + SINK_DROP:8.2f} V")

if __name__ == "__main__":
    main()
