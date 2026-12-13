#!/usr/bin/env python3
"""Per-size antenna match for the 3.2 mm band (value changes on the existing pads C60 and C9 only).
Rings are built per size, so C60 may differ by size while C9 stays common. Uses the sweeps of
antenna_band32.py. For each size: nominal total efficiency and worst in-band S11, then the spread with
both parts off by +-0.05 pF. Sizes 11 and 12 come from antenna_band32_mid.py (field runs of 12 Dec, night).
    /usr/bin/python3.12 sim/e3/antenna_per_size.py
"""
import json
import os
from pathlib import Path

import numpy as np

os.environ["ANT_SET"] = "band32"
HERE = Path(__file__).resolve().parent
import antenna_common as C  # noqa: E402  (loads the sweeps and the scoring from antenna_e3)

A = C.A
rows = []
for n, (f, z, e) in C.cases.items():
    cand = []
    for cs in (0.3, 0.4, 0.5, 0.6, 0.7):
        for cp in np.arange(0.6, 1.61, 0.1):
            el = lambda a, b: [("shunt", "C", a * 1e-12), ("series", "C", b * 1e-12)]
            nom = A.score(f, z, e, el(cp, cs))
            corners = [A.score(f, z, e, el(cp + a, cs + b))[0] for a in (-0.05, 0.05) for b in (-0.05, 0.05)]
            cand.append(dict(size=n.split("size")[1], C60_pF=round(float(cp), 1), C9_pF=cs, total_dB=round(float(nom[0]), 1),
                             worst_s11_dB=round(float(nom[1]), 1), tol_worst_dB=round(float(min(corners)), 1), tol_best_dB=round(float(max(corners)), 1)))
    rows += cand
out = {}
for cs in (0.3, 0.4, 0.5, 0.6, 0.7):
    pick = {}
    for size in sorted({r["size"] for r in rows}):
        c = max((r for r in rows if r["size"] == size and r["C9_pF"] == cs), key=lambda r: r["tol_worst_dB"])
        pick[size] = c
    out[f"C9 {cs} pF"] = pick
(HERE / "antenna_per_size.json").write_text(json.dumps(out, indent=1))
for k, v in out.items():
    print(k, {s: (c["C60_pF"], c["total_dB"], c["worst_s11_dB"], c["tol_worst_dB"]) for s, c in v.items()})
