#!/usr/bin/env python3
"""Field runs for the two middle sizes of the 3.2 mm band (11 and 12), which antenna_per_size.py had
only interpolated. Same model as antenna_band32.py; the return contact angle scales with 1/radius
(the board is the same length in every size). One size per process:
    LD_LIBRARY_PATH=/opt/openEMS/lib /opt/openEMS/venv/bin/python sim/e3/antenna_band32_mid.py 11
    LD_LIBRARY_PATH=/opt/openEMS/lib /opt/openEMS/venv/bin/python sim/e3/antenna_band32_mid.py 12
Writes sim/e3/antenna_sweeps/band32_size11.npz / band32_size12.npz and antenna_band32_mid_<size>.json.
"""
import json
import sys
from pathlib import Path

import numpy as np

import antenna_e3 as A

HERE = Path(__file__).resolve().parent
size = sys.argv[1]
R_IN = {"11": 10.3, "12": 10.7}[size]              # inner radius mm (inner diameter 20.6 / 21.4 mm)
kw = dict(r_in=R_IN, z_feed=-2.6, phi_ret=round(6.4 * 9.9 / R_IN, 2), z_ret=2.6, band_t=3.2)
name = f"band32_size{size}"
f, zin, eta = A.solve(name, f"/tmp/antenna_b32_{size}", **kw)
i0 = np.argmin(abs(f - A.F0))
b = A.best_two_caps(f, zin, eta)
r = dict(case=name, geometry=kw, Zin=[round(float(zin[i0].real), 1), round(float(zin[i0].imag), 1)],
         eta_rad_dB=round(float(10 * np.log10(eta)), 1), best_total_dB=round(float(b[0]), 1),
         best_values=f"C60 {b[3]} pF shunt, C9 {b[4]} pF series")
(HERE / f"antenna_band32_mid_{size}.json").write_text(json.dumps(r, indent=1))
print(r, flush=True)
