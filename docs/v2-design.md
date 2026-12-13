# Onion Ring v2 design summary

Revision of 10 December 2026, after the adversarial design review. Numbers are
design targets or model results.

## Envelope

8.0 mm wide, 3.2 mm thick (decided 12 Dec 2026, was 3.0 mm; prototype sizes 10 and up), titanium shell, IP68 and 5 ATM for the
first build. Rigid islands under 4 mm long; components on both sides.

| Layer, shell to skin | mm |
| --- | --- |
| Titanium shell | 0.30 |
| Cell or components on flex | 1.60 |
| Rigid-flex and adhesive | 0.35 |
| Inner resin and optical window | 0.40 |
| Cell swell allowance and assembly clearance | 0.35 |
| Total | 3.00 |

## Parts

| Block | Part | Package (mm) | Notes |
| --- | --- | --- | --- |
| SoC | Nordic nRF54LM20B | 3.02 x 2.43 CSP61 | Axon NPU, 2 MB NVM, 512 KB RAM. Fallback and simulation reference: nRF54L15 |
| Sensor front end | ams OSRAM AS7058A | 2.82 x 2.55 WLCSP42 | PPG, ECG, BioZ, EDA. Alternate: MAX86178 |
| PPG emitters | SFH 7016 x 2 | 1.85 x 1.65 x 0.6 | two clusters |
| Photodiodes | SFH 2704 class x 3 | 2.0 x 1.8 x 0.6 | confirm lifecycle / successor |
| Electrode protection | series R + low-leakage TVS x 3 | 0201/0402 | |
| Motion | LIS2DUX12 always on; BMI323 behind a load switch | 2.0 x 2.0; 2.5 x 3.0 | double tap enters controller mode |
| Temperature | MAX30208 x 2 | 2.0 x 2.0 | skin and shell |
| Haptics | INEED C0620BLDCL27 coin motor + FET | 6.0 dia x 2.0 | alerts only |
| Halo | Kingbright APGF1012GBRC-07 x 3, 220 R ballasts | 1.0 x 1.0 x 0.25 | light guide in resin |
| Charging | Renesas PTX30W + flex coil + 0.1 mm ferrite; 2 pogo pads fitted option | 1.78 x 1.78 | shipping mode between charges |
| Rails and gauge | Nordic nPM1304, wired to the cell | CSP | |
| Cell protection | protection IC + FET pair, NTC on cell | | hardware safety layer |
| Battery | Grepow GRP1607030, 27 mAh, 4.35 V, 1C | 1.6 x 7.0 x 30.5 | shorter cell for sizes 6-8 |
| Storage | 64 Mbit NOR | WLCSP | waveforms + second firmware slot |
| PCB | 6-layer rigid-flex HDI | | test pads, functional test before potting |

Removed after review: Boreas BOS1921 piezo driver and piezo element (sensing
draws 1.9 mA; no actuator fits).

## Power model (revision 3)

Run `python3 sim/power/power_model.py`. 2x optical margin, 100 Hz night
sampling, 80% usable capacity, 10 uA logging/protection/self-discharge,
PTX30W in shipping mode, 10 coin-motor alerts a day.

| Profile | Average current (uA) | Days |
| --- | --- | --- |
| Continuous heart rate | 155 | 5.8 |
| Balanced | 129 | 7.0 |
| Endurance | 76 | 11.9 |
| Continuous, optical margin 3x | 211 | 4.3 |
| Continuous, PTX30W left in standby | 173 | 5.2 |

Ten minutes at 1C adds about 1.5 days.

## Claims

ECG waveform and heart rate as wellness information. No rhythm screening.
Blood pressure trend labelled experimental. Continuous heart rate is reported
with a quality flag; no "every beat" claim during motion.

## Open checks before layout

1. Coil coupling and eddy loss with shell, cell and ferrite; pass = 1C charge with cell under 45 C at 35 C ambient.
2. Antenna on a hand phantom; pass = total efficiency of -15 dB or better.
3. Mechanical assembly at sizes 6, 9 and 13.
4. Heart rate on ring datasets with motion (tau-Ring, HealthRing).

See the full review for all 18 findings.
