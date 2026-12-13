# Rev E3 battery, motor and charging margins

Calculated, not measured. Cell values are assumed (no vendor data). Script: `sim/e3/power_safety.py`.

## 1. Protector trip current against real loads

Trip current over 400000 samples (threshold 110-140 mV, FET pair resistance with gate voltage 3.0-4.35 V, part spread and 0-60 C): min 170 mA, 0.1 % 187 mA, median 276 mA, max 452 mA. Delay 8 ms +-20 %.

| Load lasting longer than 8 ms | mA | Margin to the lowest trip | Share of corner samples that trip |
|---|---|---|---|
| idle + radio | 13 | +157 mA | 0.000 % |
| motor run 80 mA + radio (LEDs held off) | 93 | +77 mA | 0.000 % |
| motor start 150 mA + radio (LEDs held off) | 163 | +7 mA | 0.000 % |
| motor start 150 mA + radio + halo (no interlock) | 208 | -38 mA | 1.898 % |
| motor start 120 mA (assumed typical) + radio | 133 | +37 mA | 0.000 % |
| PMIC at its 100 mA VSYS maximum, no motor | 100 | +70 mA | 0.000 % |

Reading: with the LEDs held off, a motor start at the specification maximum leaves 7 mA to the lowest corner. Without the interlock a share of worst-corner units would trip. The firmware interlock (no halo, no optical measurement while the motor starts) is therefore a requirement, and the real start current must be measured on samples.

## 2. Motor start from the cell through U14 (assumed cell)

150 mA motor start plus 13 mA system. Minimum over the tolerance spread. The motor needs 2.5 V to start and 2.7 V to stay inside its operating range; the PMIC power-fail level is taken as 2.8 V on VSYS (worst nPM13xx default; a 0.1 V margin is asked).

| Cell | Temp | SoC | OCV | Cell terminal min | Motor min | Motor >= 2.7 V | Starts (>= 2.5 V) | PMIC margin |
|---|---|---|---|---|---|---|---|---|
| new | 25 C | 100 % | 4.33 | 3.98 V | 2.94 V | yes | yes | ok |
| new | 25 C | 50 % | 3.86 | 3.51 V | 2.94 V | yes | yes | ok |
| new | 25 C | 20 % | 3.72 | 3.37 V | 2.94 V | yes | yes | ok |
| new | 25 C | 10 % | 3.62 | 3.27 V | 2.94 V | yes | yes | ok |
| new | 25 C | 5 % | 3.45 | 3.10 V | 2.94 V | yes | yes | ok |
| new | 0 C | 100 % | 4.33 | 3.62 V | 2.94 V | yes | yes | ok |
| new | 0 C | 50 % | 3.86 | 3.15 V | 2.94 V | yes | yes | ok |
| new | 0 C | 20 % | 3.72 | 3.00 V | 2.86 V | yes | yes | ok |
| new | 0 C | 10 % | 3.62 | 2.90 V | 2.76 V | yes | yes | ok |
| new | 0 C | 5 % | 3.45 | 2.73 V | 2.59 V | NO | yes | NO |
| aged | 25 C | 100 % | 4.33 | 3.57 V | 2.94 V | yes | yes | ok |
| aged | 25 C | 50 % | 3.86 | 3.11 V | 2.94 V | yes | yes | ok |
| aged | 25 C | 20 % | 3.72 | 2.96 V | 2.82 V | yes | yes | ok |
| aged | 25 C | 10 % | 3.62 | 2.87 V | 2.72 V | yes | yes | NO |
| aged | 25 C | 5 % | 3.45 | 2.69 V | 2.55 V | NO | yes | NO |
| aged | 0 C | 100 % | 4.33 | 2.60 V | 2.46 V | NO | NO | NO |
| aged | 0 C | 50 % | 3.86 | 2.13 V | 1.99 V | NO | NO | NO |
| aged | 0 C | 20 % | 3.72 | 1.98 V | 1.84 V | NO | NO | NO |
| aged | 0 C | 10 % | 3.62 | 1.89 V | 1.75 V | NO | NO | NO |
| aged | 0 C | 5 % | 3.45 | 1.72 V | 1.58 V | NO | NO | NO |

Lowest rested cell voltage at which the worst tolerance sample still keeps the PMIC 0.1 V above its power-fail level and gives the motor 2.5 V: new 25 C: 3.26 V, new 0 C: 3.62 V, aged 25 C: 3.67 V, aged 0 C: 4.64 V.
Firmware rule derived from this: measure the cell voltage first; no haptic below 3.70 V rested (was 3.60 V until 13 Dec 2026), and below 10 C the gate rises to 3.90 V. An aged cold cell cannot start the motor safely at any charge level in this model; firmware skips the alert and reports it. These gates move when the real cell resistance is known.

## 3. Resistive faults on VBAT that the protector does not interrupt (assumed cell)

A resistance from VBAT to ground after the protection FETs (cracked capacitor, contamination, damaged part). The protector only sees the FET voltage, so anything below its trip current continues until the cell reaches the 2.5 V under-voltage cut-off. Full cell: 27 mAh, about 360 J.

| Fault | Share of samples that never trip | Highest current | Highest power in the fault | Shortest time to empty | Energy into the fault | Ring average rise in air | Ring average rise on a finger |
|---|---|---|---|---|---|---|---|
| 2 ohm | 0.0 % | 0 mA | 0.00 W | 0 min | 0 J | +0 K | +0 to +0 K |
| 5 ohm | 0.0 % | 436 mA | 0.95 W | 4 min | 198 J | +57 K | +11 to +24 K |
| 10 ohm | 25.4 % | 387 mA | 1.50 W | 4 min | 270 J | +90 K | +18 to +37 K |
| 15 ohm | 91.7 % | 268 mA | 1.08 W | 6 min | 301 J | +65 K | +13 to +27 K |
| 22 ohm | 100.0 % | 188 mA | 0.77 W | 9 min | 318 J | +46 K | +9 to +19 K |
| 33 ohm | 100.0 % | 127 mA | 0.53 W | 13 min | 331 J | +32 K | +6 to +13 K |
| 47 ohm | 100.0 % | 90 mA | 0.38 W | 18 min | 339 J | +23 K | +5 to +10 K |
| 100 ohm | 100.0 % | 43 mA | 0.18 W | 38 min | 350 J | +11 K | +2 to +5 K |
| 220 ohm | 100.0 % | 20 mA | 0.09 W | 82 min | 355 J | +5 K | +1 to +2 K |

Worst case in this sweep: 10 ohm, up to 1.50 W for at least 4 minutes. The earlier 15 ohm / 0.98 W case is confirmed as a member of this family. It cannot be closed by choosing another threshold: legitimate loads reach 163 mA and the trip spread starts at 170 mA. The temperature columns are whole-ring averages from the existing thermal model; the fault site itself is hotter. A ring on a finger above 43 C for minutes is a burn hazard.

What reduces the risk (probability, not consequence): the parts on VBAT after the FETs are few (PMIC, U13, U14, C15, C53, R10, R15); C15 and C53 should be flexible-termination types; conformal coating or underfill over the tab zone; incoming inspection. What it does not change: wearable use waits until the cell maker's data and a destructive test on sacrificial units exist.

## 4. Charging

| Item | Value | Basis |
|---|---|---|
| nPM1304 charge current (firmware) | 13.5 mA = 0.50 C | 0.5 C is a common standard-charge figure for small LiCoO2 pouch cells; not vendor confirmed |
| nPM1304 termination voltage (firmware) | 4.30 V | 50 mV under the 4.35 V rating until Grepow confirms it |
| PTX30W charge current (factory default) | 6 mA +-50 % = 3 to 9 mA | Renesas datasheet defaults |
| PTX30W termination (factory default) | 4.18 V | Renesas datasheet defaults |
| Both chargers at once, worst case | 22.5 mA = 0.83 C | sum; stays under 1 C without any interlock |
| Protector charge over-current | 151 to 333 mA | 100 mV across the FET pair: no useful limit for a 27 mAh cell |
| Protector over-voltage | 4.375 to 4.475 V | BQ29704 4.425 V +-50 mV; margin to the 4.30 V setting 54 mV |
| Charge temperature window (firmware, nPM1304) | stop below 5 C and above 45 C, half current below 15 C, termination lowered to 4.10 V above 40 C | thermistor sits at the PMIC, 13 mm from the cell: the cold limits are raised by 5 K for the offset (to be confirmed by measurement) |

The hardware limit on charge current is only the charger setting. A firmware fault that writes a high current to the nPM1304 (up to 100 mA = 3.7 C) is not stopped by the protector. Firmware therefore writes the charge current from one constant, reads it back, and disables charging if the read-back differs.

