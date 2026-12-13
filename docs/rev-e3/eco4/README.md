# ECO-4: temperature cut-off at the cell tab

## Why

The protector (BQ29704 with two CSD17483F4) senses current only. Its
discharge trip is 170 to 452 mA over tolerance, and the motor needs 163 mA
pulses. A resistive fault that draws less than the trip current (1.0 to
1.5 W) is never interrupted (`sim/e3/power_safety.md`, risk 1 of the report).

A series fuse cannot close this gap. Checked parts:

| Part | Size | Holds | Guaranteed to open | Resistance |
|---|---|---|---|---|
| Bourns SF-0402FP020F, AEM T0402FF0200, KOA TF10BN0.20 (chip fuses 0.2 A) | 0402 | 0.2 A for 4 h | 0.6 A within 5 s | 0.6 ohm typ, up to 2 ohm |
| Littelfuse 0402L020SL (resettable) | 0402 | 0.20 A | 0.50 A | 0.1 to 1.25 ohm |

Each must carry the 163 mA motor pulse and is only guaranteed to open above
the protector's own 452 mA. So the cut-off has to sense temperature, and it
has to act without the protector and without firmware.

Next to the protector (island 4) there is no room for a 1 x 1 mm part on
either side of the board without moving routed signals. The back of the cell
tab zone had about 1.5 x 3 mm with no copper on the back layer. That is also
the best place thermally: the tab is the metal path into the cell.

## Circuit

Five parts, three new nets.

| Ref | Part | Function |
|---|---|---|
| Q12 | TI CSD13380F3, 12 V N-FET, 0.73 x 0.64 x 0.36 mm, 63 mohm typ (92 mohm max at Vgs 2.5 V) | Switch in the cell "-" lead. Source = cell tab (CELL_T), drain = CELL_N (all that used to be on the tab) |
| U15 | ABLIC S-5844A55DB-A4T2U3, HSNT-4(1010) 1.0 x 1.0 x 0.4 mm | Temperature switch, 55 C +-2.5 C, releases 10 C lower, open drain, active low, 0.18 uA typ. Pulls the gate of Q12 to the cell "-" when hot. Heat-sink land soldered to the tab copper |
| R17 | 1 M 0201 | Gate pull-up to VBAT: Q12 is on while U15 is cool |
| R18 | 10 k 0201 | With C54 a 1 ms filter on U15's supply (datasheet caution on fast supply steps) |
| C54 | 100 nF 0201 | U15 supply capacitor |

Nets: CELL_T (BT1 "-", Q12 source, U15 VSS, TEST and heat sink, C54),
TCO_G (U15 DET, Q12 gate, R17), TCO_VDD (U15 VDD, R18, C54).

Behaviour:

- Cool: Q12 on. It adds 6 to 17 mV at 100 to 163 mA.
- Tab at 55 C (52.5 to 57.5 C): Q12 off, discharge stops. The protector and
  the firmware play no part.
- Tab back at about 45 C (42.5 to 47.5 C): Q12 on again. A fault that stays
  makes it cycle until the cell is empty. It limits temperature, it does not
  latch.
- Charge current passes through the body diode of Q12 when it is off, so a
  tripped ring can always be charged back.
- The protector's trip currents do not change (its VSS pin is on the board
  side of Q12).
- The same part exists with 50 C (S-5844A50DB) and 60 C (S-5844A60DB) in
  the same package. Swapping needs no board change.

- Q12's drop is in the cell lead, so the motor regulator sees up to 17 mV
  less during a start. The firmware start gate (3.60 V) has far more margin
  than that; the lowest rested cell voltage for a start in
  `sim/e3/power_safety.md` (3.16 V) moves to about 3.18 V.
- Q12's gate has an integrated protection diode (3 kV HBM, 2 kV CDM).

Assembly: the new parts, like U14, sit on the back under and beside the "+"
tab land. Soldering the tabs can re-melt their joints; see `FAB_NOTES.md`
(support fixture, low-temperature solder, re-inspection).

Tolerance arithmetic: `sim/e3/thermal_cutoff.md` part A.

## Board change

Applied to the E3 board with the checked coil path. Picture: `tab_zone.png`.

- All five parts on the back, x 27.9 to 30.0, y 0.85 to 3.5, beside U14.
  They are 0.4 mm high or lower, like U14.
- BT1 "-" land changes net to CELL_T. Its old track to the through via at
  (28.1, 5.3) is removed (2 segments).
- Two new through vias (0.20 / 0.10) at (28.35, 3.42) and (28.35, 3.72), in
  the gap between the tab lands, bring CELL_T to the back.
- Q12 drain: two laser vias in the pad, 0.8 mm of In4 track into the existing
  CELL_N pour, which still reaches the old through via and the In3 track
  across the hinge.
- 27 tracks and vias added, 2 removed, all inside x 28.05 to 29.85, y 1.0 to
  5.3. No other footprint, track, via or zone outline changed (compared by
  script against the input board).
- Footprints from the vendor drawings: `NMOS_F3` (TI SLPS593A section 7.2),
  `HSNT4_1010` (ABLIC PL004-A-L-SD-2.0, heat-sink paste 40 %).

## Checker changes (no limit was relaxed)

- `guide_check.py`: CELL_T, TCO_VDD and TCO_G join the list of DC supply and
  static nets, where CELL_N, PROT_BAT and the protector gate nets already
  are (rule G4 is about signal return current).
- `si_check.py`: CELL_T is skipped as a signal, like CELL_N.
- `pi_check.py`: the cell "-" case now ends at Q12, a new case covers the
  tab to Q12, and all three cell-path cases use the 250 mA peak for the drop
  (was 140 mA) with heating at 144 mA RMS (was 140 mA). Limits unchanged.
  22 cases (was 21).
- `onion_ring.kicad_pro`: CELL_T added to the Power net class.

## Result

| Check | Result | File |
|---|---|---|
| DRC on a refilled copy, all severities, with schematic parity | 0 violations, 0 open, 0 parity | `drc.json` |
| ERC | 0 | `erc.json` |
| Netlist rules | 96 nets, 0 problems | `netlist.log` |
| Schematic against board pads | 0 differences | `pad_groups.log` |
| Layout rules | 37 of 37 | `guide.log` |
| Power integrity | 22 of 22. Tab to Q12 1.4 mV, Q12 to protector 9.2 mV at 250 mA | `pi.log` |
| Signal integrity, flex | pass | `si.log`, `flex.log` |
| Coil wire path | pass (the wire runs at y 4.4 to 4.9, the parts end at y 3.5) | `coil_lane.log` |

## What the simulation says it does and does not do

`sim/e3/thermal_cutoff.md` part B: resistive faults of 0.3 to 1.5 W at six
places round the ring, worn and not worn.

- Fault in the tab zone, not worn: the cell peaks at 54 to 56 C instead of
  62 to 115 C.
- Fault elsewhere, not worn: the tab warms later than the fault spot. The
  far end of the cell still reaches up to 87 C (was 115 C).
- Worn: the finger cools the tab so well that the cut-off only opens for a
  fault at or next to the tab. For a fault at the SoC, the PMIC or the
  motor end the inner face reaches 58 to 76 C exactly as before.

So the cut-off lowers the risk to the cell. It does not make the ring safe
to wear with a board fault, and it cannot stop heat from inside the cell.
Wearable use waits for bench fault tests.

## Bench tests

`first-power.md` step 7b: resistance of the path, trip and release
temperature with a hot-air pencil on the tab (bench supply, no cell), motor
start with the cut-off in the path.
