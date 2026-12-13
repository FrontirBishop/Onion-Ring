#!/usr/bin/env python3
"""One capacitor pair (C60 shunt at the feed, C9 series) for all ring sizes, from the saved sweeps of
antenna_e3.py. Picks the 0.1 pF-step pair with the best worst-size total efficiency, then shows what a
+-0.05 pF part tolerance does. Simulation only.
    /usr/bin/python3.12 sim/e3/antenna_common.py
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "antenna"))
import match as M  # noqa: E402,F401

sys.modules.setdefault("CSXCAD", type(sys)("CSXCAD")).ContinuousStructure = None
sys.modules.setdefault("openEMS", type(sys)("openEMS")).openEMS = None
pc = type(sys)("openEMS.physical_constants"); pc.C0 = pc.EPS0 = 0
sys.modules.setdefault("openEMS.physical_constants", pc)
spec = importlib.util.spec_from_file_location("antenna_e3", HERE / "antenna_e3.py")
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)

# PATTERN / OUT: 3.0 mm band study by default; ANT_SET=band32 selects the 3.2 mm band (sizes 10 and 13).
import os
SET = os.environ.get("ANT_SET", "e3_eco3")
cases = {}
for p in sorted((HERE / "antenna_sweeps").glob(f"{SET}_*.npz")):
    d = np.load(p)
    cases[p.stem] = (d["f"], d["zin"], float(d["eta_rad"]))


def tot(cp, cs):
    return {n: A.score(f, z, e, [("shunt", "C", cp * 1e-12), ("series", "C", cs * 1e-12)]) for n, (f, z, e) in cases.items()}


def worst(cp, cs, tol):
    return min(v[0] for dcp in (-tol, 0, tol) for dcs in (-tol, 0, tol) for v in tot(cp + dcp, cs + dcs).values())


TOL = 0.05
best = None
for cp in np.arange(0.3, 3.01, 0.1):
    for cs in np.arange(0.2, 3.01, 0.1):
        if min(v[0] for v in tot(cp, cs).values()) < (best[0] if best else -99) - 1.5:
            continue
        w = worst(cp, cs, TOL if SET != "e3_eco3" else 0.0)      # 3.2 mm set: best worst case over size and +-0.05 pF
        if best is None or w > best[0]:
            best = (w, round(cp, 1), round(cs, 1))
out = dict(common_pair=dict(C60_pF=best[1], C9_pF=best[2]), cases={}, tolerance={})
for n, v in tot(best[1], best[2]).items():
    out["cases"][n] = dict(total_dB=round(float(v[0]), 1), worst_s11_dB=round(float(v[1]), 1))
for dcp in (-0.05, 0.05):
    for dcs in (-0.05, 0.05):
        out["tolerance"][f"C60{dcp:+.2f} C9{dcs:+.2f}"] = {n: round(float(v[0]), 1) for n, v in tot(best[1] + dcp, best[2] + dcs).items()}
out["bom_e3_first_guess_1.0_0.8"] = {n: round(float(v[0]), 1) for n, v in tot(1.0, 0.8).items()}
out["previous_fit_0.9_0.7"] = {n: [round(float(v[0]), 1), round(float(v[1]), 1)] for n, v in tot(0.9, 0.7).items()}
out["per_size_best"] = {}
for n, (f, z, e) in cases.items():
    b = A.best_two_caps(f, z, e)
    out["per_size_best"][n] = dict(total_dB=round(float(b[0]), 1), worst_s11_dB=round(float(b[1]), 1), C60_pF=b[3], C9_pF=b[4])
(HERE / ("antenna_common.json" if SET == "e3_eco3" else f"antenna_common_{SET}.json")).write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
