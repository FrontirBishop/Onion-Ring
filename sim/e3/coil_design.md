# Rev E3 charging coil study (FastHenry, simulation only)

Run: `python3 sim/e3/coil_design.py`. Grade 5 titanium shell with both side lips, no ferrite, dock winding 4 turns at 7.8 mm radius and 2 mm pitch.
Solver self-check: 10 mm loop 46.5 nH against 47.4 nH from the closed formula.

| Size | Coil | Turns | L nH | R ohm | Q | k | C for 13.56 MHz pF | C for 14.2 MHz pF | Best link eff. | Coil mA at 3.5 V RMS | Coil loss mW |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 9 | centre flex | 2 | 154 | 0.450 | 29.2 | 0.251 | 895 | 816 | 79% | 267 | 32.0 |
| 9 | side wire | 3 | 166 | 3.156 | 4.5 | 0.030 | 830 | 757 | 4% | 247 | 193.2 |
| 9 | lane wire | 2 | 168 | 0.268 | 53.5 | 0.248 | 820 | 748 | 84% | 244 | 16.0 |
| 9 | lane wire | 3 | 341 | 0.544 | 53.5 | 0.261 | 404 | 368 | 85% | 120 | 7.9 |
| 10 | centre flex | 2 | 161 | 0.469 | 29.3 | 0.221 | 854 | 778 | 79% | 255 | 30.4 |
| 10 | side wire | 3 | 172 | 3.317 | 4.4 | 0.026 | 800 | 729 | 3% | 238 | 188.6 |
| 10 | lane wire | 2 | 176 | 0.280 | 53.7 | 0.218 | 782 | 713 | 84% | 233 | 15.2 |
| 10 | lane wire | 3 | 358 | 0.568 | 53.7 | 0.230 | 385 | 351 | 84% | 115 | 7.5 |
| 11 | centre flex | 2 | 168 | 0.490 | 29.2 | 0.197 | 822 | 749 | 78% | 245 | 29.4 |
| 11 | side wire | 3 | 179 | 3.441 | 4.4 | 0.022 | 769 | 701 | 3% | 229 | 181.1 |
| 11 | lane wire | 2 | 183 | 0.293 | 53.2 | 0.195 | 752 | 686 | 83% | 224 | 14.7 |
| 11 | lane wire | 3 | 372 | 0.596 | 53.2 | 0.205 | 370 | 338 | 84% | 110 | 7.3 |
| 13 | centre flex | 2 | 180 | 0.526 | 29.2 | 0.161 | 764 | 697 | 77% | 228 | 27.3 |
| 13 | side wire | 3 | 193 | 3.645 | 4.5 | 0.018 | 715 | 652 | 3% | 213 | 165.9 |
| 13 | lane wire | 2 | 197 | 0.317 | 52.9 | 0.158 | 699 | 637 | 82% | 208 | 13.8 |
| 13 | lane wire | 3 | 401 | 0.646 | 52.8 | 0.167 | 344 | 314 | 83% | 103 | 6.8 |
