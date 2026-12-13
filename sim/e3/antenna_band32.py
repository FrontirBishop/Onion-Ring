#!/usr/bin/env python3
"""ECO-3 antenna with the 3.2 mm band chosen on 12 Dec 2026 (prototype sizes 10 and up).
Same model as antenna_e3.py, shell 0.2 mm further out. Scores the fitted pair (C60 0.9 pF, C9 0.7 pF)
and the best 0.1 pF-step pair. Simulation only.
    LD_LIBRARY_PATH=/opt/openEMS/lib /opt/openEMS/venv/bin/python sim/e3/antenna_band32.py
"""
import json
from pathlib import Path

import numpy as np

import antenna_e3 as A

HERE = Path(__file__).resolve().parent
rows = []
for name, kw in [("band32_size10", dict(r_in=9.9, z_feed=-2.6, phi_ret=6.4, z_ret=2.6, band_t=3.2)),
                 ("band32_size13", dict(r_in=11.1, z_feed=-2.6, phi_ret=5.8, z_ret=2.6, band_t=3.2))]:
    f, zin, eta = A.solve(name, "/tmp/antenna_b32", **kw)
    i0 = np.argmin(abs(f - A.F0))
    t, w, _ = A.score(f, zin, eta, [("shunt", "C", 0.9e-12), ("series", "C", 0.7e-12)])
    b = A.best_two_caps(f, zin, eta)
    r = dict(case=name, Zin=[round(float(zin[i0].real), 1), round(float(zin[i0].imag), 1)], eta_rad_dB=round(float(10 * np.log10(eta)), 1),
             fitted_total_dB=round(float(t), 1), fitted_worst_s11_dB=round(float(w), 1), best_total_dB=round(float(b[0]), 1),
             best_values=f"C60 {b[3]} pF shunt, C9 {b[4]} pF series")
    rows.append(r)
    print(r, flush=True)
(HERE / "antenna_band32.json").write_text(json.dumps(rows, indent=1))
