#!/usr/bin/env python3
"""Coordinates of the pads that are not machine-placed parts: test pads, shell and dock contacts,
electrodes, cell tabs, motor and coil lands. Board coordinates in mm (KiCad, y down).
    python3 checks/contacts_csv.py onion_ring.kicad_pcb out.csv
"""
import csv
import re
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
rows = []
for f in b.GetFootprints():
    ref = f.GetReference()
    if not re.match(r"^(TP\d+|E\d+|AE\d+|J5\d|BT\d+|M\d+|L11)$", ref):
        continue
    for pad in f.Pads():
        c = pad.GetPosition()
        rows.append([ref, pad.GetNumber(), pad.GetNetname(), f.GetValue(), "%.3f" % pcbnew.ToMM(c.x), "%.3f" % pcbnew.ToMM(c.y),
                     "top" if pad.IsOnLayer(pcbnew.F_Cu) else "bottom"])
rows.sort(key=lambda r: (re.sub(r"\d", "", r[0]), int(re.sub(r"\D", "", r[0]) or 0), r[1]))
with open(sys.argv[2], "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["Ref", "Pad", "Net", "Value", "X_mm", "Y_mm", "Side"])
    w.writerows(rows)
print(len(rows), "pads written")
