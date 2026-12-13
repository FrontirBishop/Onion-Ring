> **Status: simulation-verified, revision E3.** DRC, ERC and schematic parity at zero violations. The fabrication outputs are a design-review package: read the release checks in FAB_NOTES before ordering.

# E2 engineering review

Use the [review report](routing-review/README.md) and [fabrication notes](FAB_NOTES.md). The saved board and schematic sheets include routing, DNP, library and net-name edits. Regenerating the project with the old scripts would discard them. The previous design and generation instructions below are historical.

# Ring core schematic (rev A)

KiCad 9 project for the v2 ring electronics. The schematic files are
generated: edit `gen_schematic.py`, never the `.kicad_sch` files.

```
python3 hardware/ring/gen_schematic.py
kicad-cli sch erc hardware/ring/onion_ring.kicad_sch            # 0 errors, 0 warnings
kicad-cli sch export netlist -o hardware/ring/onion_ring.net hardware/ring/onion_ring.kicad_sch
python3 hardware/ring/check_netlist.py                           # netlist == intended nets
kicad-cli sch export pdf -o hardware/ring/onion_ring_schematic.pdf hardware/ring/onion_ring.kicad_sch
```

Every pin carries a net label at its connection point, so the PDF reads like a
labelled netlist rather than a wired drawing. `check_netlist.py` proves that
the netlist KiCad builds is exactly the one the generator describes.

Status: 106 parts, 80 nets, four sheets (power, SoC, sensors, I/O). ERC is
clean with all severities on. Footprints are not assigned yet; each part carries
a `Package` field, and footprints come with the layout step.

## Sources for pin tables

| Part | Source |
| --- | --- |
| nRF54LM20B CSP61 | Nordic nRF54LM20 datasheet v1.0, Table 80 and the reference BOM (Table 88) |
| nPM1304 CSP | Nordic nPM1304 datasheet, pin assignments Table 2; VSET table from the BUCK chapter |
| PTX30W WLCSP16 | Renesas R35DS0090EU0102 rev 1.02, section 2.2 |
| AS7058A | ams OSRAM DS001077 v2-00, Table 2 |
| LIS2DUX12 | ST DS14071 rev 9, Table 1 |
| BMI323 | Bosch BST-BMI323-DS000-13, Table 56 |
| MAX30208 | ADI 19-100550 rev 1, pin description and Table 3 (address) |
| BQ2970x | TI SLUSBU9, Table 5-1 and Figure 9-1 |
| SFH 7016 | ams OSRAM datasheet v1.5, pin description |
| W25Q64JW | Standard 8-pin SPI NOR pinout (USON/WSON); confirm against the package chosen at layout |
| APGF1012GBRC-07 | Kingbright DSAQ0031 V.1B: common anode; symbol pin 1 = anode, 2/3/4 = R/G/B cathodes. Map to the datasheet pad numbers when the footprint is drawn |

## Power tree

- Cell (27 mAh, 4.35 V) with a low-side BQ2970x protector and a common-drain
  dual NMOS. `VBAT` is pack plus; `GND` is pack minus.
- nPM1304: charger from the dock pad (`VBUS_DOCK`), `VSYS` for the LEDs and
  motor, BUCK1 at 1.8 V (`V1V8`, VSET1 = 47 kΩ) for everything digital and
  analog. BUCK2 is off. LOADSW1 makes `V_IMU`, so the BMI323 is fully
  unpowered when not in use.
- PTX30W charges the same cell over NFC. Its I/O reference (VDMCU) is `V1V8`,
  as the D7 variant requires.
- AS7058A: AVDD1/2 on `V1V8_A` through a ferrite bead; LED supply (VCSELS)
  from `VSYS`, inside its 2.7 to 5.5 V range.

## SoC pin map

| Signal | Ball | Port pin | Notes |
| --- | --- | --- | --- |
| SPI_SCK | A9 | P2.01 | SPIM00, clock pin |
| SPI_MOSI | B10 | P2.02 | SPIM00 |
| SPI_MISO | D10 | P2.04 | SPIM00 |
| AFE_CS | A10 | P2.00 | AS7058A |
| FLASH_CS | B9 | P2.03 | NOR flash |
| I2C_SCL | F1 | P1.13 | TWIM21, clock pin; PMIC, PTX30W, LIS2DUX12, 2x MAX30208 |
| I2C_SDA | F2 | P1.11 | TWIM21 |
| IMU_SCL | F4 | P1.14 | TWIM22, clock pin; BMI323 only |
| IMU_SDA | G8 | P1.04 | TWIM22 (rev D: moved off B4, landlocked at 50 um rules) |
| AFE_INT | H5 | P1.07 | wake source |
| AFE_SYNC | G10 | P1.31 | AS7058A EXTCLK_SYNC (moved from D6: landlocked in the ball grid) |
| ACC_INT1 | G9 | P1.03 | wake source (tap, motion) |
| ACC_INT2 | D7 | P1.25 | |
| IMU_INT1 | F9 | P1.30 | |
| PMIC_INT | E7 | P1.27 | nPM1304 GPIO0 |
| PTX_IRQ | H10 | P1.00 | |
| MOTOR_ON | G7 | P1.06 | GPIO, high = motor on (rev E3; was MOTOR_PWM on PWM20) |
| UART_TX / RX | H2 / H4 | P0.04 / P0.03 | UARTE30, test pads |
| XL1 / XL2 | B6 / B7 | P1.20 / P1.21 | 32.768 kHz crystal |

21 of 40 GPIOs are used. USB pins are left open, as the datasheet allows when
USBHS is unused. The halo moved to the nPM1304 LED sinks, which frees three
SoC pins and the PWM peripheral.

I2C addresses on the main bus: LIS2DUX12 0x18, MAX30208 skin 0x50,
MAX30208 ambient 0x52, nPM1304 0x6B, PTX30W per its OEM configuration.
BMI323 sits alone on its bus at 0x68.

## Pre-layout checks

Status on 10 December 2026. Sources are datasheets read directly or a script in `sim/`.

1. Done: nPM1304 with BUCK2 unused. VSET2 to GND, SW2 open, VOUT2 to VSYS
   (was GND). Nordic's configuration 2 ties VOUT2 to VSYS to bias the output and
   avoid leakage (Nordic DevZone answer on the nPM1300 reference circuit).
2. Done: protector BQ29704DSER (OVP 4.425 V for the 4.35 V cell, UVP 2.5 V,
   OCD 0.125 V / 8 ms, SCD 0.5 V; active part). Two TI CSD17483F4 back to back
   (Q10, Q11; 1.0 x 0.6 x 0.35 mm) replace the 40 mOhm dual: 0.48 ohm in the path
   at Vgs 2.5 V puts the discharge trip near 260-310 mA, above the motor peak
   and below 10C for the 27 mAh cell. A 40 mOhm pair would have tripped at 3 A.
3. Superseded in rev E3: PTX30W coil and match. The routed board has no coil
   artwork (L11 is two pads at (24.8, 4.75) and (25.5, 4.75)), and the earlier
   2-turn flex coil with 0.1 mm ferrite does not fit the radial stack. L11 is now
   a hand-wound coil: 3 turns of 0.15 mm enamelled wire on the finger side,
   along the path defined and checked in `coil_lane.py` (drawn on board layer
   Coil.L11; no copper changed). FastHenry with the real path, the titanium
   lips, the board copper and the cell (`sim/e3/coil_as_built.md`): 229-260 nH,
   Q about 18, k 0.16-0.11, best link efficiency 60-65 % for sizes 10-13. The
   first study without the board copper (341-401 nH, Q 53) was too optimistic.
   C20/C21 stay 0R (parallel match); C22 for 14.0 MHz: 560 pF size 10, 510 pF
   sizes 11-12, 470 pF size 13. Winding and dock notes:
   `docs/rev-e3/coil-dock-mech.md`. Simulated only: L, Q and resonance
   must be measured before C22 is fitted and before potting, and the PTX30W
   one-time parameters are not programmed.
4. Done: AS7058A photodiode polarity. The ams EVK schematic (UG001052 v1-00,
   Figure 73) puts each photodiode cathode on PDx and the anode on PDREF, as here.
5. Corrected in rev E3 (simulation): antenna. No chip antenna: the titanium
   shell is the radiator over the flex ground band. E2 had the feed contact AE1,
   the second shell contact E2 and a 22 pF capacitor at the feed on one net,
   which shorted the feed for RF (openEMS: worse than -40 dB). ECO-3 splits it:
   SHELL = feed (AE1, C9 0.5 pF series and DC block, C60 0.8-1.2 pF by size, shunt at the
   feed), SHELL_RET = return (contact E2, C8 2.2 pF to ground, L12 47 nH choke
   to the ECG input, so the shell stays the outer ECG electrode). openEMS with
   the real contact positions on a finger phantom (`sim/e3/antenna_e3.md`,
   `sim/e3/antenna_common.json`): total efficiency -11.0 dB at sizes 9 and 13
   with one capacitor pair, -10.4 to -11.6 dB over +-0.05 pF, against the
   -15 dB limit. In the 3.2 mm band, retuned on the same pads (C9 0.5 pF, C60 1.2 pF at size 10 down to 0.8 pF at size 13): -8.1 dB (size 10), -8.4 dB (size 13). The match is narrow (worst in-band S11 about -3 dB): tune C60,
   C9 and C8 on the bench before potting. Not simulated: titanium loss, contact
   resistance, the hand beyond the finger, the C8 branch as a real capacitor.
6. Done: halo current sharing. Each LED cathode has a 220 R ballast
   (R53 to R61). `sim/halo/current_share.py` puts the worst of three LEDs within
   1.3x of the brightest at p95 (5x for red without ballasts). Green and blue
   need VSYS >= 3.5 V for full current; below that the halo dims, which is fine.
7. Done: the NRND ROHM SMLP34RGBN1W3 is replaced by the Kingbright
   APGF1012GBRC-07 (active, 1.0 x 1.0 x 0.25 mm, 150 deg, common anode).
   Second source: Everlight EAST10105RGBA0 (1.0 x 1.0 x 0.3 mm).
8. Superseded in rev E3: the motor FET Q50 and flyback diode D50 are gone. M1 (INEED
   C0620BLDCL27) is a brushless motor with its own driver IC: 2.7 to 3.3 V operating,
   never more than 3.8 V, 80 mA rated, 150 mA at start. It now runs from U14, a
   TLV73330P 3.0 V regulator fed from VBAT at the cell tab (the nPM1304 allows only
   100 mA on VSYS from the battery), switched by `MOTOR_ON` (R51 100 R series, R52
   100 k pull-down, C53 1 uF in, C52 1 uF out). See
   `docs/rev-e3/eco1/README.md`.
   Rev E3 ECO-4 adds a temperature cut-off at the cell tab that does not depend on the
   protector or on firmware: U15 (ABLIC S-5844A55DB, 55 C) opens Q12 (CSD13380F3) in the
   cell "-" lead; R17, R18, C54. The tab land is net CELL_T. See
   `docs/rev-e3/eco4/README.md` and `sim/e3/thermal_cutoff.md` for what it covers
   and what it does not.
9. Done: AS7058A VCSELS sequencing. The datasheet (section 7.11) recommends
   VCSELS after AVDD/DVDD but supports all supplies starting together; the only
   effect is a brief LED flash on the very first power-up. VCSELS stays on VSYS.
10. Done, new finding: the nPM1304 delivers at most 100 mA DC on VSYS from the
   battery, and its discharge limiter (about 210 mA) resets the PMIC. Driving the
   coin motor straight from a GPIO pulls 195 mA at start. `sim/power/motor_drive.py`:
   25 kHz PWM at duty 3.0 V/VBAT with a 150 ms soft start keeps the 1 ms average
   at 86-89 mA and VSYS at or above 3.3 V at any charge level. Firmware must use
   that drive. (Rev E3: that analysis assumed a 20 ohm brushed winding and is void.
   The motor is a 3 V brushless unit behind a regulator and is switched on and off,
   never chopped.) The cell sees about 3C for the alert; ask Grepow for the pulse rating.

## Layout (rev C: routed, power-checked, not yet for fabrication)

![layers](layers.png)

Rev C (11 Dec 2026): 0 DRC errors, 0 unconnected, schematic parity clean, and all 21 cases of
the post-layout power check pass (`checks/pi_check.py`; rev B passed 10). What changed:
coil, motor driver and cell protection moved next to their loads; In3 split into V1V8
(x < 26 mm) and VSYS (x > 26 mm) with GND on In2; power pours on the signal layers
(the cell nets kept off In4 so VSYS has one unbroken pour from the PMIC to its
plane); through stitching vias between them; tracks widened up to 250 um.
AFE_SYNC moved from ball D6 (boxed in by the ball grid) to G10 on the AFE side, and XL2's
via-in-pad became a through via straight down to the crystal on B (both by hand on the
routed board; the schematic generator carries the pin move).

The routed board in this folder is the source of truth. `gen_pcb.py` holds the board geometry,
stack-up and placement tables that the check scripts read. To re-run the checks:

    python3 checks/pi_check.py        # post-layout IR drop and current density, 21 cases
    python3 checks/render_board.py --pcb onion_ring.kicad_pcb --out layers.png
    kicad-cli pcb drc --severity-error onion_ring.kicad_pcb

### Board

- Strip 64 x 7 mm, wrapped inside the shell.
- Six 3.8 mm rigid islands joined by 0.8 mm flex hinges. Hinges allow no vias, pads or parts.
- The cell sits over x = 27.6-58 mm, with no vias under it.
- The strip ends at x = 58.9 mm in a concave notch that the coin motor sits in. The motor pads are on the two corners beside the notch.
- Vias are allowed under the cell only in the last patch (x > 53.6 mm), beside the far temperature sensor and the coil part, and at the cell tab lands (x 27.6-30.6 mm), which the soldered nickel tabs stiffen. Without the tab vias the battery current ran 25 mm out and 32 mm back (104 mV drop).
- HDI stack-up 1+4+1:
  - 40 um track and gap.
  - 0.2/0.1 mm laser microvias.
  - GND plane on In2, 1.8 V plane on In3.
- Ball-grid parts escape through via-in-pad, which needs filled, capped vias (VIPPO) at the fab.
- Optics, electrodes and the charging coil are fixed on the skin side.

### Result (2026-12-10, fully routed)

- 0 DRC errors and 0 of 293 connections open.
- 1,696 track segments and 333 vias.
- How it got there:
  - Placement: 0.30 mm part spacing (was 0.10), passives on both sides, and each passive on the
    island of the IC it serves. The autorouter then leaves 10 open instead of 48.
  - The motor pads used to sit inside the motor cut-out keep-out, so they could never be reached.
    The cut-out is now an end notch with the pads beside it.
  - A grid maze router closed the last 10.
- A widening pass then widened 600 segments of the supply, coil, motor and LED nets to 150, 100
  or 70 um. Some necks stay at 40 um (see item 1 below).
- DRC warnings left: 19 dangling vias (unused fan-out), 16 isolated plane fragments, and one
  microvia stacked on a buried via (COIL_B), which needs a copper-filled buried via.
- Every land pattern comes from a manufacturer's drawing. Photodiodes are SFH 2704 (ams
  datasheet v1.5 recommended pads); the flash is the W25Q64JW 12-ball WLCSP (body length still to
  confirm with Winbond). The nRF54LM20B CSP61 uses the Nordic datasheet ball map (9 x 7 grid with
  C1 and D3 off-grid; see `csp61()`), the MAX30208 uses ADI outline 21-100265.
- The PTX30W startup load switch (U13 SLG59M1558V, Renesas app note R35AN0029) is in.

### Fab outputs

`fab/onion_ring_fab.zip` holds Gerber X2 for the six copper layers, mask, paste, silk and outline,
Excellon drill files per via span (through, F-In1, In1-In4, In4-B), the pick-and-place file, the
BOM and the DRC report. They are complete and consistent with the board file, but read the list
below before sending them anywhere.

### Before this can be fabricated

1. Power integrity. The board is connected and DRC clean, not yet electrically checked. Long necks
   remain at 40 um on VBAT (12.6 mm), VBUS_DOCK (19 mm), LEDB cathodes (up to 27 mm) and V_IMU,
   and COIL_A runs 39 mm at 70 um. Each needs an IR-drop check or a wider reroute; the coil
   leads are better fixed by moving the PTX30W matching parts next to the coil.
2. Confirm the W25Q64JW WLCSP body length with Winbond (the datasheet gives ball positions only).
3. PTX30W caps follow the Renesas HW integration manual fig. 7 (C18 22 uF VDDC, C19 1 uF VDBUFC, C25 1 nF NTC, C24 22 uF VDBAT); cross-check with the secure datasheet when available.
4. Model the flex layer stack properly. Today every copper layer is allowed across the hinges and
   under the cell; the real flex has two.
5. Impedance-control the RF feed.
6. Pick a fab that does 40 um HDI rigid-flex with filled via-in-pad, and run its DFM check.
7. Have a human layout review.

`onion_ring.step` has the board outline only; the parts have no 3D models yet.
