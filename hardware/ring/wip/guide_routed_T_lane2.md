| ID | Rule | Result | Measured | Limit | Detail |
|---|---|---|---|---|---|
| D1 | Each decoupling cap, switcher inductor, crystal and RF match part at the pin it serves | PASS | 0 of 52 too far | HF caps: 0.6 mm past the IC body edge, or 1.0 mm from the pin underneath; bulk/L/crystal 2.0 mm |  |
| D2 | Smallest cap closest to the pin, bulk next | PASS | 0 inverted | 0 |  |
| D4 | Every decoupling cap has its own GND via at its GND pad (smallest loop) | PASS | 0 without, 0 shared | via within 0.3 mm, not shared |  |
| D7 | Switch node PMIC_SW1 copper as small as possible | PASS | 0.00 mm2 | <= 0.5 mm2 |  |
| D7 | Switch node SOC_DCC copper as small as possible | PASS | 0.11 mm2 | <= 0.5 mm2 |  |
| D8 | No foreign track over or under the switch node on the adjacent layer | PASS | 0 | 0 |  |
| D11 | VSYS bulk per Nordic review | PASS | 40 uF | >= 20 uF |  |
| G2 | No signal track over a gap, split or slot in its reference plane | FAIL | 0.09 mm over voids | 0 mm | HALO_R_K 0.05 mm; HALO1_G 0.04 mm |
| G4 | Return path beside every signal via that changes reference plane | FAIL | 31 of 107 without | GND via <= 0.5 mm or GND-plane decap <= 2 mm | PMIC_SHPHLD@11.6,5.6 I2C_SCL@8.4,1.0 I2C_SCL@15.7,0.8 I2C_SCL@14.4,1.0 I2C_SCL@17.8,1.8 I2C_SDA@5.6,5.2 I2C_SDA@5.6,5.9 HALO_R_K@13.2,1.2 HALO_G_K@13.0,0.8 PTX_IRQ@21.3,5.1 PTX_IRQ@19.2,5.1 COIL_A@19.0,3.2 COIL_A@22.4,4.0 COIL_B@19.0,3.9 COIL_B@22.4,3.4 SPI_SCK@13.2,3.1 SPI_SCK@22.4,1.2 IMU_SCL@5.2, |
| G6 | Signal tracks on the GND plane only where unavoidable (hinges) | PASS | 0.0 mm on islands, 0 pieces > 2 mm | no piece > 2 mm on islands |  |
| G10 | Ground balls and pads go straight to the plane | PASS | 0 without a via within 0.35 mm | 0 |  |
| S1 | Crystal XC1/XC2 traces short and symmetric | PASS | 0.82 / 0.85 mm | each <= 1.5 mm, within 20 % |  |
| S1 | Crystal XL1/XL2 traces short and symmetric | PASS | 0.98 / 1.09 mm | each <= 1.5 mm, within 20 % |  |
| S2 | Nothing routed beside the crystal traces or under the crystal | PASS | 0 | 0 within 2W, 0 under the body |  |
| S3 | Clocks never run parallel to analog or crystal lines | PASS | 0 | <= 1 mm at < 3W |  |
| S4 | 3W spacing between a clock and any other net | PASS | 0 runs > 0.5 mm | 3W (100 um gap) |  |
| S7 | No acute track corners (acid traps) | PASS | 0 | 0 corners < 90 deg |  |
| S8 | Few vias on crystal and clock lines | PASS | AFE_SYNC 2; I2C_SCL 17; IMU_SCL 5; MOTOR_PWM 1; SPI_SCK 11; XC1 1; XC2 1; XL1 1; XL2 1 | crystal <= 2 incl. via-in-pad; clock <= 4 + 2 per hinge |  |
| S5 | SPI lines of one bus matched in delay | PASS | 28.1 / 0.0 / 0.0 mm, skew 171 ps | <= 625 ps (1 % of half bit at 8 MHz) |  |
| R3 | GND via fence along the RF feed | FAIL | 3.3 mm without a GND via within 0.6 mm | 0 |  |
| R4 | No other signal beside or under the RF feed | FAIL | 1 | 0 within 0.2 mm / under | SOC_DECA beside RF |
| A1 | Photodiode cathode traces short (crosstalk itself: si_check) | PASS | 0.7 / 3.8 / 7.8 mm | <= 10 mm (PD3 sits one island away) |  |
| A3 | No digital or switching net crosses an analog trace on the adjacent layer | PASS | 0 | 0 |  |
| A4 | ECG inputs as a matched pair (series resistors to AFE) | PASS | 4.6 / 4.3 mm | within 10 % |  |
| A5 | Electrode TVS where the electrode line enters the board | PASS | 0 far | <= 1.5 mm |  |
| N2 | PTX30W antenna traces short | PASS | RF1 1.9, RF2 1.8 mm | <= 3 mm |  |
| N3 | NFC antenna pair symmetric (RF1+coil A vs RF2+coil B) | PASS | 13.3 / 12.1 mm | within 10 % |  |
| F2 | Hinge conductors perpendicular to the bend (along the strip) | PASS | 0 | within 10 deg |  |
| F3 | No corner inside a hinge | PASS | 0 | 0 |  |
| F4 | In2 and In3 hinge tracks staggered, not stacked | PASS | 0 stacked pairs | 0 |  |
| F6 | Planes in the hinges hatched, not solid | PASS | 0 solid | 0 |  |
| F11 | Every silicon part 2 mm or longer on an island is underfilled (listed in the fab notes) | PASS | 8 underfilled, 0 not in FAB_NOTES | all listed |  |
| T4 | Heat sources >= 2 mm from the skin temperature sensor | PASS | U11 3.1, U12 6.7, L10 3.0 mm | >= 2 mm |  |
| E1 | Every TVS has a GND via at its ground pad | PASS | 0 without | via within 0.25 mm |  |
| V6 | No unfilled via in a small passive's pad | PASS | 0 | 0 |  |
| V8 | Teardrops on pad and via joints (flex) | FAIL | 0 teardrop areas | > 0, on every flex-layer joint |  |
| M4 | Fiducials for assembly | PASS | 4 | >= 2 per side |  |

guide_check: 32 of 37 rules pass
