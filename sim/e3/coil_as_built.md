# Rev E3 charging coil as wound (FastHenry, simulation only)

Run: `/usr/bin/python3.12 sim/e3/coil_as_built.py`. Wire path from `hardware/ring/coil_lane.py`; board copper and cell foil as open sheets (assumed thickness and distance, coarse mesh). 3.2 mm band, grade 5 shell with lips.

| Size | Model | L nH | R ohm | Q | k | Best link eff. | Coil mA at 3.5 V RMS | Total C for 14.0 MHz pF | C22 fitted pF | Resonance with C22 +-2 % and 8 to 20 pF of chip and track MHz |
|---|---|---|---|---|---|---|---|---|---|---|
| 10 | ideal circle, no board (coil_design.py) | 376 | 0.640 | 50.1 | 0.216 | 83% | 109 | 344 | 330 | 13.75 to 14.26 |
| 10 | real path, no board | 371 | 0.934 | 33.9 | 0.174 | 76% | 111 | 348 | 330 | 13.83 to 14.35 |
| 10 | real path + board copper | 230 | 1.076 | 18.2 | 0.164 | 65% | 178 | 561 | 560 | 13.64 to 14.06 |
| 10 | real path + board + cell | 229 | 1.076 | 18.1 | 0.162 | 65% | 179 | 565 | 560 | 13.68 to 14.10 |
| 11 | real path + board + cell | 239 | 1.148 | 17.8 | 0.141 | 63% | 172 | 540 | 510 | 14.00 to 14.44 |
| 12 | real path + board + cell | 250 | 1.223 | 17.4 | 0.124 | 61% | 164 | 517 | 510 | 13.69 to 14.13 |
| 13 | real path + board + cell | 260 | 1.292 | 17.2 | 0.110 | 60% | 158 | 496 | 470 | 13.96 to 14.41 |
| 13 | real path + board + cell, 8.9 mm dock post | 260 | 1.292 | 17.2 | 0.151 | 62% | 158 | 497 | 470 | 13.96 to 14.41 |
