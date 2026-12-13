# SoC interface budget

Input to the schematic. Signal counts are per device interface; exact ball
assignments are made in the schematic against each datasheet.

| Device | Bus | Signals to the SoC | GPIO count |
| --- | --- | --- | --- |
| AS7058A front end | SPIM00 (port 2) | SCK, MOSI, MISO, CS, INT, SYNC | 6 |
| 64 Mbit NOR flash | SPIM00 (shared) | CS | 1 |
| LIS2DUX12 accelerometer | TWIM21 (main I2C) | SDA, SCL (shared), INT1, INT2 | 4 |
| BMI323 IMU | TWIM22 (own I2C) | SDA, SCL, INT1 | 3 |
| MAX30208 x2 | TWIM21 | none beyond the shared bus (address strap) | 0 |
| nPM1304 PMIC | TWIM21 | INT | 1 |
| PTX30W NFC charger | TWIM21 | IRQ | 1 |
| Coin motor | PWM20 | gate drive | 1 |
| Halo RGB LEDs | nPM1304 LED sinks | none | 0 |
| 32.768 kHz crystal | XL1, XL2 | dual-use pins | 2 |
| Debug | SWD | SWDIO, SWDCLK, nRESET on dedicated balls | 0 |
| Factory test pads | UARTE30 | TX, RX | 2 |
| **Total** | | | **21 of 40** |

The ball-level map is in `hardware/ring/README.md`; the schematic is the source of truth.

Notes:

- The nRF54LM20B CSP61 exposes 40 GPIOs, so 19 remain spare.
- The main I2C bus carries five devices with pull-ups on the always-on 1.8 V
  rail. The gated IMU has its own bus, so when its load switch is off it
  cannot clamp the main bus.
- The AS7058A interrupt and the accelerometer interrupt are the two wake
  sources in normal use; both go to pins that can wake the SoC from sleep.
- LED anodes and the motor take VSYS, not the 1.8 V rail.
- Tooling: `kicad-cli` ERC and DRC need KiCad 8 or newer. Ubuntu 24.04 ships
  KiCad 7, so CI must install KiCad from the KiCad PPA or run the official
  container image.
