# ECO-1 (rev E3): haptic motor on its own 3.0 V regulator

Base: the reviewed E2 board. Tool: KiCad 9.0.9 (`tool_versions.txt`).

## Why

M1 is an INEED C0620BLDCL27. It is a brushless coin motor with a driver IC inside. The INEED
specification gives 3.0 V rated, 2.7 to 3.3 V operating, "do not apply more than DC 3.8 V",
80 mA rated current and 150 mA start current. Rev E2 connected M1+ to VSYS (cell voltage up to
4.35 V, 5.0 to 5.5 V on the dock) and chopped the low side at 25 kHz with Q50. That exceeds the
absolute limit whenever the cell is above 3.8 V and chops the supply of an IC. The earlier
simulations modelled the motor as a 20 ohm / 100 uH brushed winding, so
their PWM, stall and brown-out results do not describe this part.

## Second finding: the motor cannot run from VSYS

The first version of this ECO put the regulator on VSYS. That is not safe
either. Nordic's nPM1304 datasheet allows 100 mA DC on VSYS when the system runs from the battery,
and says that when the discharge limiter acts (210 mA typical, "not designed for accurate current
limiting") VSYS falls below the power-fail level and the device resets. The motor may draw 150 mA
for up to 190 ms every time it starts. The regulator therefore takes its input straight from the
cell (VBAT), which also means it never sees the 5 V dock supply.

## What changed

| Item | E2 | E3 |
|---|---|---|
| Motor supply | VSYS direct, low-side FET Q50, flyback D50 | U14 TLV73330PDQNR 3.0 V LDO from VBAT, C53 1 uF in, C52 1 uF out |
| Control | MOTOR_PWM (PWM20, 25 kHz) -> R51 -> gate | MOTOR_ON (GPIO P1.06) -> R51 100 R -> MOTOR_EN, R52 100 k pull-down |
| Nets | MOTOR_DRV, MOTOR_G, MOTOR_PWM | MOTOR_3V0, MOTOR_EN, MOTOR_ON |
| Where | Q50, D50 on island 2 | U14, C52, C53 on the back of the cell tab zone (x 28.4 to 30.4, y 0.2 to 2.5), which was empty |
| Enable route | - | reuses the old gate and low-side copper from island 2 to x 27; In3 to x 30.2, then In4 up to U14 |
| Feed to M1 | 46 mm, 0.111 to 0.25 mm wide | 29 mm on In3 in the top lane under the cell, 0.40 mm wide |
| M1 pads | "+" VSYS, "-" low side | "+" MOTOR_3V0 (same pad), "-" GND (same pad, through the old through via) |
| In3 under the cell | VSYS plane (only load: the motor) | second ground plane, tied to In2 by the buried ground vias |
| C51 10 uF | motor reservoir on VSYS | stays as VSYS bulk for LED pulses |
| Parts | 122 schematic parts, 126 footprints | 123 parts, 127 footprints (Q50, D50 out; U14, C52, C53 in) |

Islands 1 to 5 keep their E2 copper except for the two removed parts. `tab_zone_layers.png` shows
the new area layer by layer. No design rule, net class, checker limit or DRC exclusion was changed.

## Checker changes (all listed)

* `guide_check.py`, `si_check.py`: net names only. `MOTOR_ON` stays in the clock set and
  `MOTOR_3V0` keeps the old aggressor numbers (20 ns, 4.4 V), so nothing is checked less strictly.
* `pi_check.py`: the motor load moved with the design. The VBAT case is now 100 mA into the PMIC
  plus 150 mA into U14 (was 140 mA into the PMIC); the two VSYS cases no longer contain the
  motor; the motor feed and the ground return are checked at 150 mA (the INEED start maximum,
  was 110 mA). Limits unchanged.
* `pi_check.py` model correction: zone fills of the same net that touch on the same layer are now
  joined. Before, each fill was its own mesh, so in the model current could cross a hinge only
  through tracks. Measured on the board: the island planes and the hatched hinge planes meet edge
  to edge with zero gap along 5 to 6.5 mm at every hinge. `PI_JOIN_FILLS=0` restores the old
  model; `pi_check_old_model.md` is that run. With the old model the only failure is the motor
  ground return, which the old model forces through single tracks across the cell hinge.
  This is a modelling assumption, not a measurement: the fab must confirm that the hatched hinge
  plane is continuous with the island planes on film.

## Results

| Check | Command (from hardware/ring) | E2 | E3 after ECO-1 | Evidence |
|---|---|---|---|---|
| ERC | `kicad-cli sch erc --severity-all` | 0 | 0 | `erc_kicad909.json` |
| DRC, all severities, parity, zones refilled | `kicad-cli pcb drc --severity-all --schematic-parity` | 0 / 0 open / 0 parity | 0 / 0 / 0 | `drc_kicad909.json` |
| Netlist vs generator | `python3 check_netlist.py` | 92 nets, 0 problems | 92 nets, 0 problems | |
| Pad groups | `python3 checks/pad_groups.py net.xml onion_ring.kicad_pcb` | 0 differences | 0 differences | `pad_groups.txt` |
| Layout rules | `python3 checks/guide_check.py` | 37 of 37 | 37 of 37 | `guide_check.txt` |
| Power drops and ampacity | `python3 checks/pi_check.py` | 21 of 21 (motor 110 mA) | 21 of 21 (motor 150 mA) | `pi_check.md`, `pi_check_before_e2.md` |
| Same, old plane model | `PI_JOIN_FILLS=0 python3 checks/pi_check.py` | 21 of 21 | 20 of 21 (see above) | `pi_check_old_model.md` |
| Signal integrity | `python3 checks/si_check.py` | pass | pass | `si_check.txt` |
| Flex | `python3 checks/flex_check.py` | pass | pass | `flex_check.txt` |

Motor feed: 19.8 mV at 150 mA from U14 to the motor pad (limit 50 mV), every piece inside the
IPC-2221 10 C current. Cell to U14 and PMIC at 250 mA: 12.0 mV (limit 30 mV).

## Not proven by this ECO

* The battery protector trips between 173 and 447 mA (it senses the FET resistance). A motor start
  at the 150 mA maximum plus system load comes close to the lower end of that range. Firmware must
  not pulse the LEDs while the motor starts, and the start current must be measured on samples.
* U14, C52 and C53 are on the back of the board at the cell tab. The mechanical model still has to
  confirm 0.4 mm of height there.

* All of the above is simulation and rule checking. Nothing was measured.
* The INEED numbers come from the public specification sheet. Start current, stall behaviour and
  the lead colours must be confirmed on a sample before the motor is soldered.
* The manufacturing files under `hardware/ring/fab` are still the inherited E2 set and must not
  be used. They are regenerated at the end of the E3 work.
