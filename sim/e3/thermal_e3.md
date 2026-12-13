# Rev E3 thermal results (simulation, assumed material data)

Run: `python3 sim/e3/thermal_e3.py`. Model and layer data: `sim/thermal/ring_thermal.py` (3.2 mm band, size 10). Charging losses: `sim/e3/charge_losses.py` (wound coil as built, re-run 13 Dec 2026).

## 1. Thermistor (TH10) to cell offset while charging, steady state

Rise over ambient in K. Dock = nPM1304 13.5 mA from 5.5 V into a 3.0 V cell (worst charger loss). NFC = PTX30W at 9 mA (6 mA + 50 %) with the as-built coil loss; link scale 0.5 = coil loss doubled. Cell 4 ohm.

| Mode | Link eff. scale | h W/m2K | Loss mW | TH10 | TH11 | Cell min | Cell max | Cell max - TH10 | Cell min - TH10 | Hottest surface |
|---|---|---|---|---|---|---|---|---|---|---|
| dock | 1.0 | 6 | 34.5 | 4.5 | 4.16 | 3.22 | 3.55 | -0.94 | -1.28 | 4.5 |
| dock | 1.0 | 12 | 34.5 | 2.69 | 2.36 | 1.47 | 1.78 | -0.91 | -1.22 | 2.68 |
| dock | 1.0 | 20 | 34.5 | 1.94 | 1.62 | 0.79 | 1.07 | -0.87 | -1.16 | 1.92 |
| nfc | 1.0 | 6 | 75.8 | 8.62 | 8.97 | 7.43 | 8.05 | -0.58 | -1.2 | 8.94 |
| nfc | 1.0 | 12 | 75.8 | 4.69 | 5.04 | 3.55 | 4.14 | -0.55 | -1.14 | 5.0 |
| nfc | 1.0 | 20 | 75.8 | 3.1 | 3.44 | 2.02 | 2.57 | -0.53 | -1.07 | 3.38 |
| nfc | 0.5 | 6 | 110.4 | 12.28 | 12.62 | 10.98 | 11.67 | -0.61 | -1.3 | 12.56 |
| nfc | 0.5 | 12 | 110.4 | 6.56 | 6.91 | 5.32 | 5.98 | -0.58 | -1.24 | 6.83 |
| nfc | 0.5 | 20 | 110.4 | 4.25 | 4.59 | 3.08 | 3.69 | -0.56 | -1.17 | 4.5 |
| both | 1.0 | 6 | 111.2 | 13.22 | 13.23 | 10.75 | 11.71 | -1.5 | -2.46 | 13.31 |
| both | 1.0 | 12 | 111.2 | 7.43 | 7.44 | 5.08 | 5.98 | -1.45 | -2.35 | 7.5 |
| both | 1.0 | 20 | 111.2 | 5.06 | 5.09 | 2.85 | 3.68 | -1.38 | -2.22 | 5.12 |
| both | 0.5 | 6 | 145.9 | 16.87 | 16.88 | 14.31 | 15.34 | -1.54 | -2.56 | 16.93 |
| both | 0.5 | 12 | 145.9 | 9.3 | 9.31 | 6.85 | 7.82 | -1.48 | -2.45 | 9.33 |
| both | 0.5 | 20 | 145.9 | 6.22 | 6.24 | 3.9 | 4.8 | -1.42 | -2.32 | 6.23 |

Cell hotter than TH10 by at most -0.53 K; cell colder than TH10 by at most -2.56 K.
With the firmware window 10 to 45 C on TH10, the simulated cell stays between 7.4 and 44.5 C in steady state (thermistor tolerance and ADC error not included: add about 2 K).

## 2. Cold ring placed on a dock in 22 C air

| Ring start C | h W/m2K | Seconds until TH10 reads 12 C | Coldest cell point then | Warmest cell point then |
|---|---|---|---|---|
| -10 | 6 | 454 | 11.82 | 11.88 |
| -10 | 12 | 228 | 11.67 | 11.78 |
| -10 | 20 | 137 | 11.46 | 11.63 |
| -5 | 6 | 387 | 11.82 | 11.87 |
| -5 | 12 | 194 | 11.66 | 11.76 |
| -5 | 20 | 117 | 11.5 | 11.67 |
| 0 | 6 | 306 | 11.81 | 11.86 |
| 0 | 12 | 154 | 11.69 | 11.79 |
| 0 | 20 | 92 | 11.47 | 11.63 |

Lowest cell temperature when charging may start: 11.46 C (cell charge limit 10 C from the public Grepow cell sheets; the 2 K hysteresis covers the offset in this model).

## 3. Resistive fault on the cell rail in the tab zone, below the protector trip

Fault runs until the whole cell (103 mWh) is spent: an upper bound on duration. Contact limits (ISO 13732-1, metal): 51 C for 1 min, 48 C for 10 min, 43 C for 8 h. Detection columns: seconds until TH10 or TH11 reads 45 C, or the skin sensor U5 reads 42 C.

| Worn | Ambient C | Fault W | Lasts s | Inner face peak C | Shell peak C | Cell peak C | s > 43 C | s > 48 C | s > 51 C | TH10 45 C at s | TH11 45 C at s | U5 42 C at s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| yes | 35 | 0.5 | 739 | 45.9 | 44.2 | 46.9 | 712 | 0 | 0 | never | never | never |
| yes | 35 | 1.0 | 369 | 57.6 | 54.2 | 59.5 | 380 | 362 | 348 | never | 35 | 68 |
| yes | 35 | 1.5 | 246 | 69.2 | 64.0 | 72.0 | 274 | 256 | 248 | 55 | 14 | 30 |
| yes | 25 | 0.5 | 739 | 44.7 | 42.3 | 45.3 | 688 | 0 | 0 | never | never | never |
| yes | 25 | 1.0 | 369 | 56.4 | 52.2 | 57.9 | 376 | 358 | 340 | never | 48 | 108 |
| yes | 25 | 1.5 | 246 | 68.0 | 62.1 | 70.4 | 268 | 252 | 246 | 72 | 19 | 40 |
| no | 25 | 0.5 | 739 | 61.0 | 55.4 | 59.2 | 748 | 645 | 580 | 282 | 185 | 193 |
| no | 25 | 1.0 | 369 | 89.9 | 78.6 | 86.2 | 542 | 483 | 450 | 94 | 53 | 69 |
| no | 25 | 1.5 | 246 | 111.9 | 94.7 | 106.1 | 472 | 420 | 392 | 56 | 27 | 41 |

## 4. Same fault with the firmware over-temperature trip assist (firmware/lib/ring_power.c)

The firmware cannot open the cell path itself. When the skin sensor reads 42 C off the dock it warns the wearer and switches its own loads on for under a second (motor 80 to 150 mA from the cell, halo and LEDs through the PMIC), so that fault current plus firmware load passes the protector's trip level; the protector then opens and stays open while the fault remains. Guaranteed by the tolerance analysis only when fault current + 180 mA exceeds the 452 mA worst-case trip, that is for faults of about 14 ohm and lower at 3.8 V (1.0 W and up). Higher-resistance faults are only warned about.

| Ambient C | Fault W | Fault ends at s | Inner face peak C | s > 43 C | s > 48 C | s > 51 C |
|---|---|---|---|---|---|---|
| 35 | 1.0 | 74 | 55.5 | 80 | 65 | 51 |
| 35 | 1.5 | 36 | 62.0 | 46 | 37 | 33 |
| 25 | 1.0 | 114 | 55.5 | 118 | 102 | 84 |
| 25 | 1.5 | 46 | 62.2 | 54 | 45 | 41 |

Reading: without the assist a 1.0 to 1.5 W fault holds the inner face at 58 to 71 C for 4 to 6 minutes (above every contact limit). With it the exposure above 51 C drops to the times in the table. That is a reduction of harm, not a safe state, and it rests on simulated heat flow to one sensor 11.5 mm from the fault. Wearable use waits for bench fault tests.

