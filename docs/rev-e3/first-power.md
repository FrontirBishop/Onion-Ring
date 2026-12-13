# Onion Ring rev E3: first power and bring-up procedure

Status: written from the design files and simulations. Nothing here has been
measured. Every step has a stop condition. If a stop condition is met, switch
the supply off, write down what happened and do not go to the next step.

There is one board run. The order below is chosen so that a mistake at any step
damages at most one board and never a cell that is attached to a person.

## 0. Rules for the whole bring-up

1. No lithium cell is connected before step 9. Steps 1 to 8 use a bench supply
   or a cell emulator on the cell tab lands (VBAT and the "-" land, net CELL_T).
2. Never fault-test a live pouch cell. Protector and fault tests (step 7) are
   done on the bench supply only.
3. Nobody wears an assembly until wearable use is released.
   That needs measurements this procedure
   produces plus vendor cell data.
4. Cell work (steps 9 and 10) is done on a non-flammable surface, with a
   metal lidded container or sand bucket within reach, eye protection, and a
   thermocouple or thermal camera on the cell. Never leave a charging
   prototype unattended.
5. ESD strap and mat for all handling. The board is 0.25 mm flex with
   wafer-level parts: support it on a flat carrier, never bend an island, and
   do not bend a hinge below the 8 mm inner radius more than needed.
6. Keep a log per board serial: every measured value in the tables below.

Equipment: bench supply with adjustable current limit and 1 mA readout (or a
source-measure unit), 6.5 digit or good 4.5 digit multimeter, oscilloscope
100 MHz with a x10 probe, current probe or 0.1 ohm shunt, SWD probe for the
nRF54L family (nRF54LM20 DK debug-out or J-Link), 1.8 V UART adapter, thermal
camera or two fine thermocouples, vector network analyser to 3 GHz with a
0.1 pF-capable calibration, LCR meter or the same analyser at 13.56 MHz,
resistor decade or fixed 0.1 % resistors (10 k, 4.7 k, 27 k, 5.6 k), electronic
load, microscope.

Test points: TP1 SWDIO, TP2 SWDCLK, TP3 nRESET, TP4 UART_TX, TP5 UART_RX,
TP6 V1V8, TP7 GND, TP50 SHPHLD, J50 dock +5 V, J51 dock GND, cell tab lands
VBAT and CELL_T (the cell "-" land) at x 27.65 to 30.6 mm, motor pads at (58.45, 0.65) "+" (MOTOR_3V0) and
(58.45, 6.35) "-" (GND). All coordinates are in
`hardware/ring/fab/assembly/contacts_and_test_pads.csv`.

## 1. Bare board, before assembly (fab coupons and 2 unpopulated boards)

| Check | Expect | Stop if |
|---|---|---|
| Fab electrical test report (IPC-D-356 netlist from the package) | 100 % pass | any open or short |
| Microsection or fab report of laser vias 0.15 / 0.075 mm | copper filled, no voids at the capture pad, annular ring present on all sides | breakout, or unfilled via under a WLCSP pad |
| Finished thickness on islands | 0.253 mm +-10 % | above 0.28 mm (shell stack has 37 um radial margin at size 9) |
| Resistance VBAT to CELL_N, VBAT to GND, V1V8 to GND, VSYS to GND, MOTOR_3V0 to GND, VBUS_DOCK to GND | open (> 20 Mohm) on a bare board | any reading below 1 Mohm |
| Resistance SHELL (AE1 pad) to SHELL_RET (E2 pad) | open. In E2 these were one net; ECO-3 separates them | continuity |
| Coil pads L11.1 to L11.2 | open on a bare board | continuity |
| Bend one scrap board over an 8 mm radius mandrel 10 times at each hinge | no cracked trace (continuity of the D356 nets across hinges) | any open |

## 2. Assembled board, unpowered

Inspect under the microscope and by X-ray if the assembler offers it (the
WLCSP and CSP parts have no visible joints): U1, U4 (AS7058A), U7, U11, U12,
U14, the four TVS diodes D32, D33, D34, D54 (0.4 mm pitch lands with paste
apertures 0.256 mm square, the commonest tombstone risk on this board).

| Check | Expect | Stop if |
|---|---|---|
| VBAT to CELL_N | > 100 kohm (protector and dividers only) | < 10 kohm |
| Cell "-" land (CELL_T) to CELL_N, diode test | Q12 is off without supply: about 0.5 to 0.7 V with red on the land (body diode), open the other way | conducts both ways, or open both ways |
| VBAT to cell "-" land (CELL_T) | > 100 kohm (R17 1 M to the gate, R18 and U15) | < 10 kohm |
| VBAT to GND | > 100 kohm. GND and CELL_N are joined only through Q10/Q11, which are off without a cell | < 10 kohm |
| VSYS to GND, V1V8 to GND | > 1 kohm, rising as capacitors charge from the meter | < 100 ohm |
| MOTOR_3V0 to GND | U14 has an active discharge (about 120 ohm class when unpowered may read as kohm); record it | < 20 ohm |
| VBUS_DOCK (J50) to GND | > 100 kohm | < 10 kohm |
| NTC_PMIC to GND and NTC_PTX to GND at 25 C | 10 kohm +-3 % | outside 8 to 12 kohm |
| Diode test D54 both directions | open | conducts |

## 3. First power: bench supply on the cell lands, no cell, no motor

Connect the supply "+" to VBAT and "-" to **GND (TP7)**, not CELL_N, for this
step. This bypasses the protector on purpose so that its FETs cannot hide a
fault. Motor not connected.

1. Supply 3.0 V, current limit 5 mA. Switch on.
   - Expect: under 100 uA after the inrush (PMIC in ship or idle state,
     nothing enabled).
   - Stop if the supply goes into current limit for more than 1 s.
2. Raise to 3.8 V, limit 20 mA. Pull TP50 (SHPHLD) low for 1 s to leave ship
   mode if VSYS is absent.
   - Expect: VSYS = VBAT minus a few millivolts, V1V8 (TP6) 1.80 V +-3 %.
   - Expect: total current under 3 mA with an unprogrammed SoC.
   - Stop if V1V8 is above 1.90 V or below 1.70 V, or current is above 20 mA.
3. Thermal camera over the whole board for 2 minutes. Stop if any part is
   more than 5 K above ambient.
4. Scope V1V8 at TP6 (short ground spring): ripple under 20 mV peak to peak.
   Record the buck switching waveform frequency.

| Record | Value |
|---|---|
| I at 3.0 V | |
| I at 3.8 V | |
| VSYS | |
| V1V8 | |
| Ripple V1V8 | |
| Hottest part and rise | |

## 4. Debug access and firmware

1. Connect SWD (TP1, TP2, TP3, TP6 as the 1.8 V reference, TP7). The probe
   must be set to 1.8 V target levels. Never power the board from the probe.
2. Read the device ID. Stop if the SoC does not answer after checking the
   wiring: do not raise voltages to "help" it.
3. Flash MCUboot and the ring image built from `firmware/` for the target
   board (`west build -b nrf54lm20dk/nrf54lm20b/cpuapp ring`). The image was
   built and linked in this work but has never run on real silicon. The
   overlay uses the development kit board definition, so expect to fix pin or
   clock settings here. Known gaps: no driver yet for the BMI323 and the
   PTX30W, no watchdog, no flash persistence of settings.
4. UART at TP4 (115200 baud, 1.8 V). Expect the boot banner and the sensor
   probe results. Record which devices answer on I2C and SPI: AS7058A,
   LIS2DUX12, BMI323 (behind its load switch), 2 x MAX30208, nPM1304, flash
   JEDEC ID EF 80 17 (W25Q64JW).
   - Stop if the PMIC does not answer: firmware must never enable charging
     or the motor without it.
5. Current after boot, advertising: expect an average of about 0.1 to 0.2 mA
   in slow advertising (2 s interval after 30 s), and about 13 mA peaks with
   the radio. Record the 30 s average. The battery-life numbers in
   `sim/power/` are estimates until this is measured.
6. 32.768 kHz and 32 MHz crystals: confirm start-up from the log, then
   measure the carrier frequency error in step 8. Do not probe the crystal
   pins.

## 5. Sensors and LEDs (still on the bench supply)

1. Halo LEDs one colour at a time at the lowest brightness. Supply limit
   50 mA. Expect about 1 to 3 mA per LED.
2. AS7058A: read the ID, run one green channel at the lowest LED current,
   confirm a photodiode signal changes when the window is covered. Raise the
   LED current in steps and record the VSYS dip at the highest setting
   (limit: 110 mV at the LED cathode minus the VSYS drop, from `pi_check`).
3. Temperature sensors: both MAX30208 within 0.3 K of each other on the
   bench. NTC readings (TH10 by the PMIC) within 2 K of the MAX30208.
4. IMUs: both report 1 g +-5 % at rest.
5. ECG and bio-impedance inputs: with the three electrode pads shorted
   through 51 kohm resistors, noise floor as in the AS7058A datasheet. The
   outer electrode now reaches the front end through SHELL_RET and L12: check
   DC continuity from the E2 shell contact to ELEC_OUT (about 2 ohm through
   L12) and that the AE1 contact is DC-open to everything (C9 and C60 block).

## 6. Motor (the part that was wrong in E2)

The motor is a brushless type with its own driver IC: 3.0 V rated, 2.7 to
3.3 V, 3.8 V absolute maximum, 80 mA running, 150 mA at start. It is fed by
U14 (3.0 V regulator from VBAT, enabled by MOTOR_EN = P1.06 high).

1. Without the motor: command a haptic pulse. Scope MOTOR_3V0 at the "+" pad.
   Expect 3.00 V +-0.05 V, rise without overshoot above 3.3 V, and a fall to
   0 V within about 10 ms after the pulse (active discharge).
   - Stop if MOTOR_3V0 ever exceeds 3.5 V.
   - Stop if MOTOR_3V0 is present with MOTOR_EN low, or at reset. Check this
     during a reset and during flashing: the pin must stay low (there is a
     pull-down; confirm the value on the scope).
2. Dummy load: 20 ohm 0.5 W resistor (150 mA) on the motor pads, supply limit
   300 mA. Pulse 500 ms. Record the VBAT dip at the cell lands and the VSYS
   dip. Expect VSYS to stay above 2.9 V with the supply at 3.7 V.
3. Real motor, red lead on "+". Current probe in the lead. Record start
   current peak, time to speed, running current, at supply 4.35, 3.8, 3.6 V.
   - Design assumption to confirm: start 150 mA or less, 190 ms or less.
   - If the start current exceeds 150 mA, the margin to the protector's
     lowest trip (170 mA) is gone: report it, do not continue to step 9.
4. Firmware limits: confirm on the scope that the motor never runs more than
   2 s in any 10 s, that the halo and the optical LEDs are off during the
   start, that a pulse is refused below 3.70 V (3.90 V when the NTC reads
   below 10 C: fake this with a 27 kohm resistor in place of TH10 on a
   sacrificial board, or by cooling).
5. Locked rotor: hold the mass still for 2 s with the motor outside the
   shell. Record the current. The driver IC should limit it; the regulator
   limits at 360 mA minimum and the firmware limit is 2 s. Record the motor
   case temperature. Do this on one unit only.

## 7. Protector and fault behaviour (bench supply or cell emulator only)

Move the supply "-" to the **cell "-" land (BT1 "-", net CELL_T)** so that
the thermal cut-off Q12, the protector and its FETs are all in the path. Supply 3.8 V, limit 1 A, with a 100 uF capacitor at the lands to
look more like a cell. Electronic load from VBAT to GND.

| Test | Method | Expect (design value) | Record |
|---|---|---|---|
| Discharge over-current | ramp the load 10 mA/s | trip between 170 and 452 mA, after 8 ms +-20 % | trip current at 3.0, 3.8, 4.35 V |
| Short circuit | 0.1 ohm through a MOSFET, supply limit 3 A | opens in 250 us +-50 % | waveform |
| Over-voltage | raise the supply slowly | charge FET opens at 4.425 V +-25 mV after about 1 s | threshold |
| Under-voltage | lower the supply slowly | opens at 2.5 V | threshold, and that the PMIC has already shut the system down above this |
| Recovery | remove the load | recovers when the load is removed (check the datasheet release condition) | yes / no |
| **Sub-threshold resistive fault** | 15 ohm 5 W resistor VBAT to GND | **the protector does not trip (about 250 mA, about 1 W).** This is the known gap | current, and firmware reaction |
| Firmware trip assist | with the 15 ohm fault in place, heat TH10 or the MAX30208 above the alarm limit (48 C NTC or 42 C skin) with warm air | firmware raises the over-temperature health flag, stops optics, and pulses motor plus halo for 400 ms up to 3 times to push the total over the trip level | whether the protector opens, at which total current |

The last two rows decide the wearable-use question. Simulation says a 1 to
1.5 W fault brings the inner face to 58 to 71 C within 4 to 6 minutes on a
finger, and that the trip assist is only guaranteed for faults of about
14 ohm or less. If the measured trip current is at the high end, a wider
band of faults is uncontained. Report the numbers; do not adjust thresholds
to make it look contained.

### 7b. Temperature cut-off at the cell tab (U15, Q12; rev E3 ECO-4)

Same connection as above: supply "-" on the cell "-" land, 3.8 V, limit
0.5 A. No cell. Thermocouple (0.1 mm wire, taped, not glued) on the tab
copper beside U15 on the back of the board.

| Test | Method | Expect (design value) | Record |
|---|---|---|---|
| Path resistance | 100 mA load VBAT to GND, measure cell "-" land to CELL_N (via at 28.1, 5.3 or C10 pin 2) | 6 to 11 mV (63 to 92 mohm plus copper) | mV at 3.0 and 4.2 V |
| Gate | voltmeter (10 M) from the cell "-" land to R17 pin 2 | supply voltage less up to 0.5 V (the meter loads the 1 M pull-up) | V |
| Trip | 20 mA load. Warm the tab slowly (about 1 K per 5 s) with a hot-air pencil, shield the rest | load current drops to zero between 52.5 and 57.5 C | temperature, 3 boards |
| Release | let it cool, load still connected | current returns between 42.5 and 47.5 C | temperature |
| Charge path while tripped | hold the tab above the trip point, apply 5 V at the dock pads with the supply set as a 3.6 V sink (or a dummy cell) | charge current flows through the body diode of Q12 | current, and whether the protector's over-voltage opens |
| Motor start through the cut-off | step 6 repeated with the supply on the cell lands at 3.6 V | motor starts, no reset, no cut-off glitch on the scope at the gate (R17 pin 2) | waveform of the gate and of VBAT |
| Fault at the tab | 15 ohm 5 W resistor VBAT to GND, its body taped to the tab zone | cut-off opens when the tab passes the trip point and cycles | time to first opening, peak temperature on the tab and on the far end of the board |
| Fault away from the tab | the same resistor taped to island 1 | **the cut-off is not expected to open** (simulation: the tab stays 15 to 30 K cooler than the fault spot) | peak temperature at the resistor and at the tab |

If the trip point of a board is outside 52.5 to 57.5 C, do not use that board
with a cell. If nuisance trips appear in normal use, the 60 C part
(S-5844A60DB) fits the same lands; if the bench shows the tab running cooler
than expected in faults, the 50 C part (S-5844A50DB) does. Record which part
is fitted on each board.

## 8. Radio and coil tuning (before any potting, before the cell)

Antenna (ECO-3). The shell is the radiator, fed at AE1 through C9 (series)
with C60 (shunt, at the feed) and returned at E2 through C8 to ground.

1. Fit the board in a real shell with both spring contacts, on a finger
   phantom or a volunteer's finger **with no cell and no power** (passive
   measurement through a coax soldered at the C9 / L2 junction with the SoC
   side lifted).
2. Measure S11 from 2.2 to 2.7 GHz. Tune C60, C9, C8 in 0.1 pF steps.
   Start values: C9 0.5 pF, C8 2.2 pF, and C60 by ring size: 1.2 pF at
   size 10, 1.1 pF at 11, 0.9 pF at 12, 0.8 pF at 13
   (`sim/e3/antenna_per_size.json`, all four sizes simulated).
   Simulated total efficiency -8.1 to -9.3 dB, worst case -10.1 dB with both
   parts off by 0.05 pF; limit -15 dB. The match is narrow (worst in-band
   S11 about -3 to -4 dB). Target: the S11 minimum centred in 2.400 to
   2.4835 GHz. If the dip is outside the band with all reasonable values,
   stop and report: do not pot.
3. Repeat with the resin sample that will be used for potting: the resin loss
   decides 1 to 7 dB of efficiency.
4. Powered check afterwards: carrier frequency error under 40 ppm, conducted
   output at the match, and a range test against a phone.

Charging coil. The E2 board has no coil artwork: L11 is two pads at
(24.8, 4.75) and (25.5, 4.75). The proposed coil is 3 turns of 0.15 mm wire
in the free lane on the finger side (`sim/e3/coil_design.md`).

1. Wind the coil on the board along the path of `hardware/ring/coil_lane.py`
   (drawing `coil_winding.png`, board layer Coil.L11), fit the board in the
   real shell with a cell dummy, and measure L and Q at 13.56 MHz. Expect
   229 to 260 nH and Q about 18 (sizes 10 to 13) if the board copper acts as
   in the model, up to 370 nH if it acts less. Stop and report if Q is
   under 10.
2. Choose C22 from the measured L for resonance at 14.0 MHz in the closed
   shell (the Renesas manual asks for the listener to be tuned high).
   Simulated start values: 560 pF at size 10, 510 pF at sizes 11 and 12,
   470 pF at size 13.
3. With the dock poller: measure the voltage at the PTX30W RF pins at the
   closest and furthest ring positions. Stop if the RF current can exceed
   300 mA RMS.
4. The PTX30W charge parameters are one-time programmable. **Do not program
   them** until steps 9 and 10 have passed on a dummy cell and real cell
   data is available. Its defaults are 6 mA and 4.18 V, and by default it
   stops only at its extreme-hot threshold.

## 9. Charger on a dummy cell

Dummy cell: source-measure unit in sink mode, or a 4700 uF capacitor in
parallel with an electronic load in constant-voltage mode, on VBAT and
the cell "-" land (CELL_T). TH10 replaced by the decade box on one board.

| Test | Method | Expect | Stop if |
|---|---|---|---|
| Charging is off by default | dock 5.0 V on J50/J51, firmware halted | 0 mA into the dummy cell | any charge current without firmware enabling it |
| Configuration read-back | boot firmware on the dock | log shows 13.5 mA, 4.30 V, NTC window 5 / 15 / 40 / 45 C and "charger enabled" only after the read-back matches | mismatch |
| Charge current | dummy at 3.8 V | 13.5 mA +-10 % | above 16 mA |
| Termination | raise the dummy slowly | current tapers and stops at 4.30 V +-1 % (the protector's 4.425 V is the backstop, not the limit) | charging continues above 4.35 V |
| Cold stop | decade 22.6 kohm (about 5 C) and above | charging stops | continues |
| Cool region | 14.8 kohm (about 15 C) | half current | full current |
| Warm region | 5.81 kohm (about 40 C) | termination falls to 4.10 V | stays at 4.30 V |
| Hot stop | 4.90 kohm (about 45 C) and below | charging stops | continues |
| NTC open and short | open the decade, then 0 ohm | charging stops, health flag set | continues |
| Firmware hang | halt the CPU on the dock | PMIC keeps its own limits (voltage, NTC, safety timer). Record what happens. There is no watchdog in firmware yet | charging continues past 4.30 V |
| Dock over-voltage | 12 V on J50 through a 100 mA limit | PMIC blocks (OVP 5.5 V), D54 does not conduct, no charge | current above a few mA |
| Dock reverse | -5 V through a 20 mA limit on a sacrificial board | record. There is no dedicated reverse protection besides the TVS | - |

Use the resistance values from the Murata NCP03XH103 table for the exact
temperatures; the numbers above are for beta 3380 and are for orientation.

## 10. First real cell (only if steps 1 to 9, including 7b, passed and are logged)

Preconditions: the cell supplier's datasheet is in hand (maximum charge
voltage and current, temperature window, impedance, bend radius, tab
material), the cell is at 30 to 50 % charge, measured open-circuit voltage
is between 3.6 and 3.9 V, and it shows no swelling.

1. Tab attach: per the cell maker's instructions (laser or resistance weld to
   a nickel tab, or the maker's pre-tabbed flex). Never solder directly on
   the pouch tab with an iron near the seal. Supply "+" first is not
   relevant here: connect the "-" tab (CELL_T) last and check for no spark and under 1 mA
   standing current with a meter in series before making the joint
   permanent.
2. Thermocouple on the cell face. Run the firmware for 30 minutes off-dock:
   cell rise under 1 K.
3. First charge at the firmware setting (13.5 mA, 0.5C) with the ring in
   free air, in the safe container, attended. Log voltage, current, cell
   and TH10 temperature every minute. Expect a rise of a few kelvin at most.
   - Stop if the cell rises more than 8 K, exceeds 45 C, or swells.
   - Compare the TH10 reading with the cell thermocouple: the thermal model
     predicts TH10 within 1.5 K of the cell. If the gap is larger, tighten
     the firmware window by the measured gap before any further charge.
4. One full discharge at the firmware's every-beat profile: record capacity
   and run time against `sim/power/` (5.3 days predicted for 27 mAh, so use
   a logging supply measurement plus a shortened test).
5. Three haptic pulses at 100 %, 50 % and 20 % charge at room temperature:
   record the cell terminal dip. This gives the real cell resistance that
   replaces the assumed value in `sim/e3/power_safety.py`.
6. Wireless charging with the dock only after step 8.4 has been decided.

## 11. Mechanical fit before potting

1. Dry-fit board, cell, motor and coil in the 3.2 mm shell (size 10 or
   larger, decided 12 Dec 2026). The tolerance study gives 100 % fit for a
   fresh 27 mAh cell and 97 % with end-of-life swelling; nominal radial
   reserve 237 um. Measure the real radial gap with feeler stock.
2. The motor sits at x 61.3 mm beside the board end on its wire leads. Check
   0.2 mm clearance to the cell end and that the leads are strain-relieved.
3. Do not pot the first units. Potting is irreversible and hides every test
   point. Pot one unit only after the antenna was tuned with that resin.
4. Cell-tab zone bend test (bend FEA FAIL, recheck-2026-12-13.md section 3;
   decided 13 Dec 2026: no layout change, test on the first boards). U14,
   C52, C53, U15, Q12, R17, R18 and C54 sit on the strip that bends under the
   cell; simulated solder plastic strain 4.5 % at size 10. On one unpotted
   board: measure U14 output (3.0 V with MOTOR_EN high) and the cut-off gate
   (TCO_G at VBAT) flat, then bend the strip over a 10.8 mm radius mandrel
   (size 10) ten times and re-measure; X-ray or cross-section the 0201 and
   HSNT-4 joints. Any open, shift or crack: stop, and make the tab zone a flat
   island (hinge just past x 30.6) before the next order.

## 12. What this procedure cannot show

- Cell safety under abuse, ageing or swelling: needs cell vendor data and
  cell-level certification reports (IEC 62133-2, UN 38.3).
- Skin safety of the materials and of surface temperature in a fault: needs
  measurements on potted units and a biocompatibility review.
- Radio and wireless-charging compliance: needs a test lab.

Until those exist, wearable use waits, whatever the bench results are.
