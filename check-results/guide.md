| ID | Rule | Result | Measured | Limit | Detail |
|---|---|---|---|---|---|
| D1 | Each decoupling cap, switcher inductor, crystal and RF match part at the pin it serves | PASS | 0 of 52 too far | HF caps: 0.6 mm past the IC body edge, or 1.0 mm from the pin underneath; bulk/L/crystal 2.0 mm |  |
| D2 | Smallest cap closest to the pin, bulk next | PASS | 0 inverted | 0 |  |
| D4 | Every decoupling cap has its own GND via at its GND pad (smallest loop) | PASS | 0 without, 0 shared | via within 0.3 mm, not shared |  |
| D7 | Switch node PMIC_SW1 copper as small as possible | PASS | 0.05 mm2 | <= 0.5 mm2 |  |
| D7 | Switch node SOC_DCC copper as small as possible | PASS | 0.11 mm2 | <= 0.5 mm2 |  |
| D8 | No foreign track over or under the switch node on the adjacent layer | PASS | 0 | 0 |  |
| D11 | VSYS bulk per Nordic review | PASS | 40 uF | >= 20 uF |  |
| G2 | No signal track over a gap, split or slot in its reference plane | PASS | 0.05 mm over voids | 0 mm | MOTOR_3V0 0.05 mm |
| G4 | Return path beside every signal via that changes reference plane | PASS | 0 of 177 without | GND via <= 0.5 mm or GND-plane decap <= 2 mm |  |
| G6 | Signal tracks on the GND plane only where unavoidable (hinges) | PASS | 6.8 mm on islands, 0 pieces > 2 mm | no piece > 2 mm on islands |  |
| G10 | Ground balls and pads go straight to the plane | PASS | 0 without a via within 0.35 mm | 0 |  |
| S1 | Crystal XC1/XC2 traces short and symmetric | PASS | 0.82 / 0.85 mm | each <= 1.5 mm, within 20 % |  |
| S1 | Crystal XL1/XL2 traces short and symmetric | PASS | 0.98 / 1.09 mm | each <= 1.5 mm, within 20 % |  |
| S2 | Nothing routed beside the crystal traces or under the crystal | PASS | 0 | 0 within 2W, 0 under the body |  |
| S3 | Clocks never run parallel to analog or crystal lines | PASS | 0 | <= 1 mm at < 3W |  |
| S4 | 3W spacing between a clock and any other net | PASS | 0 runs > 0.5 mm | 3W (100 um gap) |  |
| S7 | No acute track corners (acid traps) | PASS | 0 | 0 corners < 90 deg |  |
| S8 | Few vias on crystal and clock lines | PASS | AFE_SYNC 7; I2C_SCL 19; IMU_SCL 6; MOTOR_ON 4; SPI_SCK 8; XC1 1; XC2 1; XL1 1; XL2 1 | crystal <= 2 incl. via-in-pad; clock <= 4 + 2 per hinge |  |
| S5 | SPI lines of one bus matched in delay | PASS | 26.2 / 26.8 / 26.2 mm, skew 4 ps | <= 625 ps (1 % of half bit at 8 MHz) |  |
| R3 | GND via fence along the RF feed | PASS | 0.0 mm without a GND via within 0.6 mm | 0 |  |
| R4 | No other signal beside or under the RF feed | PASS | 0 | 0 within 0.2 mm / under |  |
| A1 | Photodiode cathode traces short (crosstalk itself: si_check) | PASS | 1.0 / 3.8 / 8.4 mm | <= 10 mm (PD3 sits one island away) |  |
| A3 | No digital or switching net crosses an analog trace on the adjacent layer | PASS | 0 | 0 |  |
| A4 | ECG inputs as a matched pair (series resistors to AFE) | PASS | 4.6 / 4.3 mm | within 10 % |  |
| A5 | Electrode TVS where the electrode line enters the board | PASS | 0 far | <= 1.5 mm |  |
| N2 | PTX30W antenna traces short | PASS | RF1 1.9, RF2 1.8 mm | <= 3 mm |  |
| N3 | NFC antenna pair symmetric (RF1+coil A vs RF2+coil B) | PASS | 12.4 / 11.2 mm | within 10 % |  |
| F2 | Hinge conductors perpendicular to the bend (along the strip) | PASS | 0 | within 10 deg |  |
| F3 | No corner inside a hinge | PASS | 0 | 0 |  |
| F4 | In2 and In3 hinge tracks staggered, not stacked | PASS | 0 stacked pairs | 0 |  |
| F6 | Planes in the hinges hatched, not solid | PASS | 0 solid | 0 |  |
| F11 | Every silicon part 2 mm or longer on an island is underfilled (listed in the fab notes) | PASS | 8 underfilled, 0 not in FAB_NOTES | all listed |  |
| T4 | Heat sources >= 2 mm from the skin temperature sensor | PASS | U11 3.1, U12 6.7, L10 3.0 mm | >= 2 mm |  |
| E1 | Every TVS has a GND via at its ground pad | PASS | 0 without | via within 0.25 mm |  |
| V6 | No unfilled via in a small passive's pad | PASS | 0 | 0 |  |
| V8 | Teardrops on pad and via joints (flex) | PASS | 1036 teardrop areas | > 0, on every flex-layer joint |  |
| M4 | Fiducials for assembly | PASS | 4 | >= 2 per side |  |

guide_check: 37 of 37 rules pass
