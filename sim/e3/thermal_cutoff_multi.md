# Proposal study: more temperature switches on the ECO-4 gate net (simulation, not built)

Run: `python3 sim/e3/thermal_cutoff_multi.py`. Worn, 35 C ambient, size 10, 3.2 mm band. Peak inner-face temperature in C (time above 51 C in s). Layouts: E4 = tab only (built); ISL = tab + PMIC island x 16.1 + SoC island x 2.5 (nothing under the cell); CELL = tab + x 43 + x 56 under the cell; ALL = both; ALL6 = ALL + charger island x 20.5. Trip at the worst tolerance: 55 C part 57.5 C, 50 C part 52.5 C.

| Fault place | W | E4 55 | E4 50 | ISL 55 | ISL 50 | CELL 55 | CELL 50 | ALL 55 | ALL 50 | ALL6 55 | ALL6 50 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| cell tab zone | 0.5 | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) |
| cell tab zone | 1.0 | 53.3 (222 s) | 49.2 (0 s) | 53.3 (222 s) | 49.2 (0 s) | 53.3 (222 s) | 49.2 (0 s) | 53.3 (222 s) | 49.2 (0 s) | 53.3 (222 s) | 49.2 (0 s) |
| cell tab zone | 1.5 | 53.1 (7 s) | 48.3 (0 s) | 53.1 (7 s) | 48.3 (0 s) | 53.1 (7 s) | 48.3 (0 s) | 53.1 (7 s) | 48.3 (0 s) | 53.1 (7 s) | 48.3 (0 s) |
| charger and protector island | 0.5 | 46.9 (0 s) | 46.9 (0 s) | 46.9 (0 s) | 46.9 (0 s) | 46.9 (0 s) | 46.9 (0 s) | 46.9 (0 s) | 46.9 (0 s) | 46.9 (0 s) | 46.9 (0 s) |
| charger and protector island | 1.0 | 59.6 (358 s) | 59.6 (358 s) | 58.8 (359 s) | 54.7 (251 s) | 59.6 (358 s) | 59.6 (358 s) | 58.8 (359 s) | 54.7 (251 s) | 52.6 (118 s) | 48.1 (0 s) |
| charger and protector island | 1.5 | 71.2 (264 s) | 66.9 (268 s) | 61.5 (300 s) | 57.1 (190 s) | 71.2 (264 s) | 66.9 (268 s) | 61.5 (300 s) | 57.1 (190 s) | 51.5 (0 s) | 46.2 (0 s) |
| PMIC island | 0.5 | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) |
| PMIC island | 1.0 | 60.5 (360 s) | 60.5 (360 s) | 52.4 (68 s) | 47.9 (0 s) | 60.5 (360 s) | 60.5 (360 s) | 52.4 (68 s) | 47.9 (0 s) | 52.4 (68 s) | 47.9 (0 s) |
| PMIC island | 1.5 | 73.7 (252 s) | 73.7 (252 s) | 51.3 (0 s) | 45.8 (0 s) | 73.7 (252 s) | 73.7 (252 s) | 51.3 (0 s) | 45.8 (0 s) | 51.3 (0 s) | 45.8 (0 s) |
| SoC island | 0.5 | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) | 47.4 (0 s) |
| SoC island | 1.0 | 60.6 (360 s) | 60.6 (360 s) | 52.5 (112 s) | 48.1 (0 s) | 60.6 (360 s) | 60.6 (360 s) | 52.5 (112 s) | 48.1 (0 s) | 52.5 (112 s) | 48.1 (0 s) |
| SoC island | 1.5 | 73.8 (252 s) | 73.8 (252 s) | 51.0 (0 s) | 45.6 (0 s) | 73.8 (252 s) | 73.8 (252 s) | 51.0 (0 s) | 45.6 (0 s) | 51.0 (0 s) | 45.6 (0 s) |
| board under the middle of the cell | 0.5 | 45.7 (0 s) | 45.7 (0 s) | 45.7 (0 s) | 45.7 (0 s) | 45.7 (0 s) | 45.7 (0 s) | 45.7 (0 s) | 45.7 (0 s) | 45.7 (0 s) | 45.7 (0 s) |
| board under the middle of the cell | 1.0 | 57.1 (340 s) | 57.1 (340 s) | 57.1 (340 s) | 57.1 (340 s) | 53.3 (236 s) | 49.2 (0 s) | 53.3 (236 s) | 49.2 (0 s) | 53.3 (236 s) | 49.2 (0 s) |
| board under the middle of the cell | 1.5 | 68.5 (248 s) | 68.0 (252 s) | 68.5 (248 s) | 68.0 (252 s) | 53.1 (8 s) | 48.3 (0 s) | 53.1 (8 s) | 48.3 (0 s) | 53.1 (8 s) | 48.3 (0 s) |
| motor end | 0.5 | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) | 45.9 (0 s) |
| motor end | 1.0 | 57.5 (348 s) | 57.5 (348 s) | 57.5 (348 s) | 57.5 (348 s) | 54.3 (288 s) | 50.3 (0 s) | 54.3 (288 s) | 50.3 (0 s) | 54.3 (288 s) | 50.3 (0 s) |
| motor end | 1.5 | 69.1 (248 s) | 69.1 (248 s) | 69.1 (248 s) | 69.1 (248 s) | 54.7 (128 s) | 49.8 (0 s) | 54.7 (128 s) | 49.8 (0 s) | 54.7 (128 s) | 49.8 (0 s) |

Worst inner-face peak over all fault places and powers: E4 55 73.8 C, E4 50 73.8 C, ISL 55 69.1 C, ISL 50 69.1 C, CELL 55 73.8 C, CELL 50 73.8 C, ALL 55 61.5 C, ALL 50 57.1 C, ALL6 55 54.7 C, ALL6 50 50.3 C

