# Rev E3 ECO-4: temperature cut-off at the cell tab

Run: `/usr/bin/python3.12 sim/e3/thermal_cutoff.py`. Part A is arithmetic on datasheet limits (TI SLPS593A, ABLIC S-5844A rev 2.7). Part B is simulation on the grid of `sim/thermal/ring_thermal.py` with assumed material data. Neither is a measurement.

## A. Electrical

### A1. Drop and loss in Q12 (in series with the cell)

Typical = 63 mohm (Vgs 4.5 V, 25 C). Maximum = 92 mohm (Vgs 2.5 V) x 1.15 for 60 C.

| Load | mA | Drop typ mV | Drop max mV | Loss max mW |
|---|---|---|---|---|
| sleep 0.05 mA | 0.05 | 0.0 | 0.01 | 0.0 |
| PMIC limit 100 mA | 100.0 | 6.3 | 10.58 | 1.058 |
| motor run 80 + system 20 mA | 100.0 | 6.3 | 10.58 | 1.058 |
| motor start 150 + system 13 mA | 163.0 | 10.27 | 17.25 | 2.811 |
| peak 250 mA (PI case) | 250.0 | 15.75 | 26.45 | 6.612 |
| protector max trip 452 mA | 452.0 | 28.48 | 47.82 | 21.615 |

The protector measures the voltage across Q10 + Q11 only (its VSS pin is on the board side of Q12), so its trip currents do not move. It sees the cell voltage less the drop above: under-voltage lockout comes at most 26 mV early during a 250 mA peak, over-voltage at most 1.5 mV late at the 13.5 mA charge current.

### A2. Gate drive (Q12 on while U15 is cool)

Vgs = cell voltage less the drop of U15's off-state leakage (0.1 uA max) and Q12's gate leakage (25 nA max) in R17 (1 M).

| Cell V | Vgs min V | Above the 1.30 V maximum threshold by V |
|---|---|---|
| 4.35 | 4.225 | 2.92 |
| 3.7 | 3.575 | 2.28 |
| 3.0 | 2.875 | 1.57 |
| 2.5 | 2.375 | 1.07 |

Vgs never passes 4.43 V (protector over-voltage level) against a rating of 8 V. Drain to source sees at most the cell voltage against 12 V.

### A3. Tripped state

U15 pulls the gate to the cell '-' through its open-drain output: 4.35 uA in R17, about 4.3 mV at the gate (datasheet: 0.5 V max at 0.5 mA). Q12's lowest threshold at 85 C is about 0.37 V, so the margin is 0.37 V. Charge current still flows through the body diode (0.71 V typ, 1.0 V max), so a cell that tripped the cut-off can be charged back. With the diode in the path the protector reads 0.7 V more than the cell and may stop the charge early; the charger's own thermistor window (45 C) is below the release temperature in any case.

### A4. Supply filter and standby drain

R18 x C54 = 1.0 ms against motor steps of up to about 225 mV on an aged cell (the datasheet warns that fast supply steps can upset the switch). R18 costs 5.0 mV. Standby drain 0.18 uA typ, 0.5 uA max, that is at most 4.4 mAh per year on the shelf; in use it is under 1 % of the ring's average current.

## B. Thermal: resistive fault below the protector trip, with and without the cut-off

Fault = a resistive path on the board that draws the stated power from the cell until the cell is empty (103 mWh). Surface = inner face on the finger (worn, skin 34 C, air 35 C) or the hotter of both faces (not worn, air 25 C). U15 exists with 50, 55 and 60 C trip points in the same package (S-5844A50DB / 55DB / 60DB, each +-2.5 C, release 10 C lower); every column uses the part at its highest trip temperature. Contact limits for metal (ISO 13732-1): 51 C 1 min, 48 C 10 min, 43 C 8 h. Each cell of the table: surface peak / cell peak in C, then seconds above 51 C.

| Worn | Fault at | W | Tab peak C, no cut-off | No cut-off | 60 C part | 55 C part | 50 C part |
|---|---|---|---|---|---|---|---|
| yes | cell tab zone | 0.3 | 42.8 | 41.2 / 41.8, 0 s (never opens) | 41.2 / 41.8, 0 s (never opens) | 41.2 / 41.8, 0 s (never opens) | 41.2 / 41.8, 0 s (never opens) |
| yes | cell tab zone | 0.5 | 48.5 | 45.9 / 46.9, 0 s (never opens) | 45.9 / 46.9, 0 s (never opens) | 45.9 / 46.9, 0 s (never opens) | 45.9 / 46.9, 0 s (never opens) |
| yes | cell tab zone | 1.0 | 62.7 | 57.6 / 59.5, 348 s (never opens) | 57.4 / 59.2, 353 s | 53.3 / 54.0, 222 s | 49.2 / 49.0, 0 s |
| yes | cell tab zone | 1.5 | 76.9 | 69.2 / 72.0, 248 s (never opens) | 57.4 / 57.9, 417 s | 53.1 / 53.1, 7 s | 48.3 / 48.2, 0 s |
| yes | charger and protector island | 0.3 | 39.1 | 41.8 / 38.6, 0 s (never opens) | 41.8 / 38.6, 0 s (never opens) | 41.8 / 38.6, 0 s (never opens) | 41.8 / 38.6, 0 s (never opens) |
| yes | charger and protector island | 0.5 | 42.4 | 46.9 / 41.5, 0 s (never opens) | 46.9 / 41.5, 0 s (never opens) | 46.9 / 41.5, 0 s (never opens) | 46.9 / 41.5, 0 s (never opens) |
| yes | charger and protector island | 1.0 | 50.7 | 59.6 / 48.8, 358 s (never opens) | 59.6 / 48.8, 358 s (never opens) | 59.6 / 48.8, 358 s (never opens) | 59.6 / 48.8, 358 s (never opens) |
| yes | charger and protector island | 1.5 | 58.8 | 72.2 / 56.0, 250 s (never opens) | 72.2 / 56.0, 250 s (never opens) | 71.2 / 54.6, 264 s | 66.9 / 49.5, 268 s |
| yes | PMIC island | 0.3 | 37.8 | 42.1 / 37.4, 0 s (never opens) | 42.1 / 37.4, 0 s (never opens) | 42.1 / 37.4, 0 s (never opens) | 42.1 / 37.4, 0 s (never opens) |
| yes | PMIC island | 0.5 | 40.2 | 47.4 / 39.6, 0 s (never opens) | 47.4 / 39.6, 0 s (never opens) | 47.4 / 39.6, 0 s (never opens) | 47.4 / 39.6, 0 s (never opens) |
| yes | PMIC island | 1.0 | 46.2 | 60.5 / 44.9, 360 s (never opens) | 60.5 / 44.9, 360 s (never opens) | 60.5 / 44.9, 360 s (never opens) | 60.5 / 44.9, 360 s (never opens) |
| yes | PMIC island | 1.5 | 52.1 | 73.7 / 50.2, 252 s (never opens) | 73.7 / 50.2, 252 s (never opens) | 73.7 / 50.2, 252 s (never opens) | 73.7 / 50.2, 252 s (never opens) |
| yes | SoC island | 0.3 | 35.9 | 42.1 / 36.6, 0 s (never opens) | 42.1 / 36.6, 0 s (never opens) | 42.1 / 36.6, 0 s (never opens) | 42.1 / 36.6, 0 s (never opens) |
| yes | SoC island | 0.5 | 37.1 | 47.4 / 38.1, 0 s (never opens) | 47.4 / 38.1, 0 s (never opens) | 47.4 / 38.1, 0 s (never opens) | 47.4 / 38.1, 0 s (never opens) |
| yes | SoC island | 1.0 | 40.0 | 60.6 / 42.1, 360 s (never opens) | 60.6 / 42.1, 360 s (never opens) | 60.6 / 42.1, 360 s (never opens) | 60.6 / 42.1, 360 s (never opens) |
| yes | SoC island | 1.5 | 42.8 | 73.8 / 45.9, 252 s (never opens) | 73.8 / 45.9, 252 s (never opens) | 73.8 / 45.9, 252 s (never opens) | 73.8 / 45.9, 252 s (never opens) |
| yes | board under the middle of the cell | 0.3 | 38.0 | 41.1 / 41.4, 0 s (never opens) | 41.1 / 41.4, 0 s (never opens) | 41.1 / 41.4, 0 s (never opens) | 41.1 / 41.4, 0 s (never opens) |
| yes | board under the middle of the cell | 0.5 | 40.6 | 45.7 / 46.1, 0 s (never opens) | 45.7 / 46.1, 0 s (never opens) | 45.7 / 46.1, 0 s (never opens) | 45.7 / 46.1, 0 s (never opens) |
| yes | board under the middle of the cell | 1.0 | 46.9 | 57.1 / 58.0, 340 s (never opens) | 57.1 / 58.0, 340 s (never opens) | 57.1 / 58.0, 340 s (never opens) | 57.1 / 58.0, 340 s (never opens) |
| yes | board under the middle of the cell | 1.5 | 53.1 | 68.5 / 69.7, 248 s (never opens) | 68.5 / 69.7, 248 s (never opens) | 68.5 / 69.7, 248 s (never opens) | 68.0 / 69.0, 252 s |
| yes | motor end | 0.3 | 36.5 | 41.2 / 41.7, 0 s (never opens) | 41.2 / 41.7, 0 s (never opens) | 41.2 / 41.7, 0 s (never opens) | 41.2 / 41.7, 0 s (never opens) |
| yes | motor end | 0.5 | 38.1 | 45.9 / 46.7, 0 s (never opens) | 45.9 / 46.7, 0 s (never opens) | 45.9 / 46.7, 0 s (never opens) | 45.9 / 46.7, 0 s (never opens) |
| yes | motor end | 1.0 | 41.9 | 57.5 / 59.2, 348 s (never opens) | 57.5 / 59.2, 348 s (never opens) | 57.5 / 59.2, 348 s (never opens) | 57.5 / 59.2, 348 s (never opens) |
| yes | motor end | 1.5 | 45.7 | 69.1 / 71.5, 248 s (never opens) | 69.1 / 71.5, 248 s (never opens) | 69.1 / 71.5, 248 s (never opens) | 69.1 / 71.5, 248 s (never opens) |
| no | cell tab zone | 0.3 | 47.3 | 47.0 / 46.0, 0 s (never opens) | 47.0 / 46.0, 0 s (never opens) | 47.0 / 46.0, 0 s (never opens) | 47.0 / 46.0, 0 s (never opens) |
| no | cell tab zone | 0.5 | 61.5 | 61.0 / 59.2, 580 s (never opens) | 61.0 / 59.2, 580 s (never opens) | 57.1 / 55.2, 577 s | 52.2 / 50.2, 244 s |
| no | cell tab zone | 1.0 | 90.8 | 89.9 / 86.2, 450 s (never opens) | 62.1 / 58.4, 696 s | 57.1 / 53.6, 451 s | 52.2 / 48.6, 7 s |
| no | cell tab zone | 1.5 | 113.0 | 111.9 / 106.1, 392 s (never opens) | 61.9 / 57.8, 734 s | 56.9 / 52.7, 355 s | 51.6 / 47.6, 1 s |
| no | charger and protector island | 0.3 | 43.3 | 48.2 / 42.3, 0 s (never opens) | 48.2 / 42.3, 0 s (never opens) | 48.2 / 42.3, 0 s (never opens) | 48.2 / 42.3, 0 s (never opens) |
| no | charger and protector island | 0.5 | 54.8 | 62.9 / 53.0, 620 s (never opens) | 62.9 / 53.0, 620 s (never opens) | 62.9 / 53.0, 620 s (never opens) | 60.7 / 50.8, 614 s |
| no | charger and protector island | 1.0 | 77.4 | 93.9 / 74.0, 456 s (never opens) | 79.3 / 59.3, 570 s | 74.4 / 54.4, 610 s | 69.4 / 49.5, 489 s |
| no | charger and protector island | 1.5 | 93.1 | 118.0 / 87.8, 392 s (never opens) | 87.8 / 58.5, 570 s | 82.5 / 53.6, 618 s | 76.9 / 48.9, 424 s |
| no | PMIC island | 0.3 | 41.5 | 48.8 / 40.7, 0 s (never opens) | 48.8 / 40.7, 0 s (never opens) | 48.8 / 40.7, 0 s (never opens) | 48.8 / 40.7, 0 s (never opens) |
| no | PMIC island | 0.5 | 51.7 | 63.9 / 50.4, 638 s (never opens) | 63.9 / 50.4, 638 s (never opens) | 63.9 / 50.4, 638 s (never opens) | 63.9 / 50.4, 638 s (never opens) |
| no | PMIC island | 1.0 | 71.4 | 95.9 / 68.7, 456 s (never opens) | 87.3 / 59.9, 517 s | 82.4 / 55.0, 567 s | 77.5 / 50.1, 526 s |
| no | PMIC island | 1.5 | 84.1 | 121.2 / 80.0, 391 s (never opens) | 99.9 / 59.3, 514 s | 94.7 / 54.5, 560 s | 89.1 / 49.7, 490 s |
| no | SoC island | 0.3 | 38.5 | 49.0 / 39.4, 0 s (never opens) | 49.0 / 39.4, 0 s (never opens) | 49.0 / 39.4, 0 s (never opens) | 49.0 / 39.4, 0 s (never opens) |
| no | SoC island | 0.5 | 46.8 | 64.2 / 48.2, 646 s (never opens) | 64.2 / 48.2, 646 s (never opens) | 64.2 / 48.2, 646 s (never opens) | 64.2 / 48.2, 646 s (never opens) |
| no | SoC island | 1.0 | 61.6 | 96.7 / 64.3, 454 s (never opens) | 96.7 / 64.3, 454 s (never opens) | 92.8 / 60.4, 494 s | 88.0 / 55.4, 486 s |
| no | SoC island | 1.5 | 69.8 | 122.4 / 73.6, 390 s (never opens) | 115.9 / 66.9, 437 s | 111.0 / 62.0, 436 s | 105.9 / 57.1, 440 s |
| no | board under the middle of the cell | 0.3 | 41.8 | 46.9 / 45.6, 0 s (never opens) | 46.9 / 45.6, 0 s (never opens) | 46.9 / 45.6, 0 s (never opens) | 46.9 / 45.6, 0 s (never opens) |
| no | board under the middle of the cell | 0.5 | 52.2 | 60.7 / 58.5, 574 s (never opens) | 60.7 / 58.5, 574 s (never opens) | 60.7 / 58.5, 574 s (never opens) | 60.7 / 58.5, 574 s (never opens) |
| no | board under the middle of the cell | 1.0 | 72.2 | 89.3 / 84.7, 446 s (never opens) | 79.7 / 74.9, 513 s | 74.7 / 69.8, 524 s | 69.7 / 64.7, 454 s |
| no | board under the middle of the cell | 1.5 | 85.1 | 110.8 / 103.7, 392 s (never opens) | 88.3 / 80.7, 516 s | 83.3 / 75.6, 510 s | 78.0 / 70.2, 412 s |
| no | motor end | 0.3 | 39.5 | 47.0 / 45.9, 0 s (never opens) | 47.0 / 45.9, 0 s (never opens) | 47.0 / 45.9, 0 s (never opens) | 47.0 / 45.9, 0 s (never opens) |
| no | motor end | 0.5 | 48.4 | 61.0 / 59.1, 580 s (never opens) | 61.0 / 59.1, 580 s (never opens) | 61.0 / 59.1, 580 s (never opens) | 61.0 / 59.1, 580 s (never opens) |
| no | motor end | 1.0 | 64.8 | 89.9 / 85.9, 450 s (never opens) | 87.9 / 83.8, 480 s | 82.9 / 78.8, 489 s | 78.0 / 73.8, 472 s |
| no | motor end | 1.5 | 74.4 | 111.9 / 105.6, 392 s (never opens) | 100.8 / 94.3, 446 s | 95.9 / 89.3, 462 s | 90.9 / 84.2, 432 s |

### Summary per part

| Part | Cases where it opens (of 48) | Hottest cell point C | Hottest surface, worn C | Hottest surface, not worn C | Longest time above 51 C, worn s |
|---|---|---|---|---|---|
| none | - | 106.1 | 73.8 | 122.4 | 360 |
| 60 C | 13 | 94.3 | 73.8 | 115.9 | 417 |
| 55 C | 16 | 89.3 | 73.8 | 111.0 | 360 |
| 50 C | 18 | 84.2 | 73.8 | 105.9 | 360 |

## Reading

- What it does: it holds the tab, and the cell next to it, near the trip temperature. For a fault in the tab zone off the finger the cell peaks at 54 to 60 C instead of 62 to 115 C. Over all 48 cases the hottest point of the cell drops from 115 C to 92, 87 or 82 C (60, 55, 50 C part).
- What it does not do: the cell is 30 mm long and the sensor is at one end. A fault at the far end (motor end, under the middle of the cell) still heats that end of the cell to 70 to 92 C off the finger before the tab reaches the trip point.
- On the finger the skin takes the heat away so well that the tab stays cool while the spot at the fault is hot. Only a fault in or next to the tab zone opens the cut-off there; for the SoC, PMIC and motor end the inner face reaches 58 to 76 C exactly as without it. For those the firmware alarm on the skin sensor and the trip assist remain the only response, and neither is guaranteed. The cut-off lowers the risk to the cell; it does not make the ring safe to wear with a board fault. Wearable use waits for bench fault tests.
- Where it opens, the fault lasts longer at a lower temperature (it cycles), so the time above 51 C can go up while the peak goes down.
- More sensors of the same type can share the gate net (open-drain outputs in parallel). Two more, at the middle and the far end of the cell, would cover the cell's length. That needs two tracks under the cell and is a layout change beyond the tab zone; it was not done.
- The lower the trip point, the more worn cases it covers and the closer it sits to normal operation. Hottest simulated normal state: 42.5 C at the cell while charging in 35 C air (sim/thermal). The 50 C part can open at 47.5 C (5 K above that) and its release point can be as low as 37.5 C, close to a ring worn in hot weather. The 55 C part opens at 52.5 C at the earliest and releases at 42.5 C at the lowest. Fitted: S-5844A55DB (55 C). The other two drop in without any board change.
- While a fault stays, the cut-off cycles between its release and trip temperatures until the cell is empty. It limits temperature; it does not latch.
- It cannot stop heat that comes from inside the cell (internal short). It also disconnects the ring whenever the tab is above its trip point for any reason (a hot car), and reconnects by itself about 10 C lower.
- Not modelled: the 0.4 mm part's own lag to the tab copper (a few seconds), contact resistance of the tab weld, three-dimensional heat flow across the 7 mm width.

