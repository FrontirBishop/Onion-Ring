# Band thickness study (no design change)

Run: `python3 sim/e3/band_thickness_study.py`. Tolerances are the assumed ones of mech_stack.py.

Nominal radial stack, 27 mAh: sensor/resin layer 0.75, board 0.253, adhesive 0.06, cell 1.60, shell wall 0.30 = 2.963 mm.
The motor (2.0 mm thick) sits beside the board end in the arc, not under or over the cell, so it is not in this sum.

| Case | Stack median mm | Thinnest band, 97 % fit with swelling | Thinnest band, 99.9 % | Arc needed mm | Smallest ring size (99.9 % arc fit) |
|---|---|---|---|---|---|
| As designed (27 mAh, motor) | 3.077 | 3.2 | 3.25 | 64.8 | 10 |
| No motor, 27 mAh | 3.077 | 3.2 | 3.25 | 59.4 | 7 |
| No motor, 19 mAh | 2.973 | 3.1 | 3.15 | 59.4 | 7 |
| Motor, 19 mAh | 2.973 | 3.1 | 3.15 | 64.5 | 9 |

Arc fit % by size: As designed (27 mAh, motor): {6: 0.0, 7: 0.0, 8: 0.0, 9: 73.4, 10: 100.0, 11: 100.0, 12: 100.0, 13: 100.0}; No motor, 27 mAh: {6: 0.0, 7: 100.0, 8: 100.0, 9: 100.0, 10: 100.0, 11: 100.0, 12: 100.0, 13: 100.0}; No motor, 19 mAh: {6: 0.0, 7: 100.0, 8: 100.0, 9: 100.0, 10: 100.0, 11: 100.0, 12: 100.0, 13: 100.0}; Motor, 19 mAh: {6: 0.0, 7: 0.0, 8: 0.0, 9: 100.0, 10: 100.0, 11: 100.0, 12: 100.0, 13: 100.0}
