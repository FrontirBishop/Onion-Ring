# Onion Ring v2 check run

Revision E3, full run on 2026-12-13 09:16 UTC

| Check | What it proves | Result | Time | Last line |
|---|---|---|---|---|
| schematic_erc | schematic electrical rules, all severities | PASS | 0 s | ERC violations (errors and warnings): 0 |
| netlist | schematic matches the netlist the board was built from | PASS | 0 s | 96 multi-pin schematic nets, 154 named PCB nets, 0 differences |
| pcb_drc | board design rules, every net connected, board matches schematic | PASS | 2 s | DRC violations (all severities) 0, unconnected 0, schematic parity issues 0 |
| layout_guide | routing, return paths, RF, decoupling and flex layout | PASS | 2 s | guide_check: 37 of 37 rules pass |
| power_integrity | DC drop and current density on every supply path (22 cases) | PASS | 36 s | 22 of 22 scenarios pass |
| flex_bend | stack-up, hinge and under-cell bend for ring sizes 6-13, hinge copper rules | PASS | 0 s | FLEX CHECK PASS |
| signal_integrity | impedance, antenna feed return loss, crosstalk onto sensor and crystal nets | PASS | 10 s | SI CHECK PASS |
| thermal | charging (wound coil, wireless/wired/both) and stalled-motor temperatures, 3.2 mm band, sizes 10 and 13 (finite-volume model) | PASS | 1 s | RING THERMAL PASS |
| unit_tests | protocol, HR algorithm, haptic table, store, power model (pytest) | PASS | 8 s | 59 passed, 1 xfailed in 7.11s |
| web_protocol | web app decodes exactly what the firmware encodes | PASS | 0 s | 8 passed |
| web_e2e | web app against the simulated ring in a real browser | PASS | 8 s | PASS |
| protection_mc | battery protector trips on faults but never on the worst real load | PASS | 1 s | note: soft faults between 173 and 447 mA may not trip OCD; the PMIC limiter (210 mA) and UVP cover them (spice |
| coil_lane | the hand-wound coil's wire path is clear of every part on the finger side | PASS | 0 s | COIL LANE PASS |
| power_safety | rev E3: battery, motor and charging margins over tolerance (reports the open sub-threshold gap) | PASS | 0 s | The hardware limit on charge current is only the charger setting. A firmware fault that writes a high current  |
| mech_stack | rev E3: tolerance stack of cell, board and shell (Monte Carlo) | PASS | 1 s | / GRP1507025 19 mAh / 3.2 / 0 to 8 % / 13 / 100.0 / 88 / 227 / 10.59 / 0.096 / |
| firmware_e2e | real firmware + phone over simulated Bluetooth (BabbleSim) | PASS | 40 s | ok: skin temperature read through the MAX30208 driver |
| firmware_faults | 5 injected faults: firmware must recover (BabbleSim) | PASS | 454 s | 0 scenario(s) failed |
| spice_faults | ESD, wrong charger, shorts, stall, brown-out (ngspice) | PASS | 6 s | / F8 / Aged cell (4 ohm), motor start 150 mA + radio, at the firmware gate voltages / with the interlock (LEDs |
| ring_fit | board, cell, coil and motor fit inside the 3.2 mm shell, offered sizes 10-13, no 3D clashes (CadQuery) | PASS | 7 s | FIT CHECK PASS |
| shell_fea | titanium shell: 100 N pinch, edge squeeze, 1.5 m drop (CalculiX, sizes 10/13, 3.2 mm band) | PASS | 415 s | FEA SHELL PASS |
| bend_fea | solder and copper strain: optics on a flat island, hinges, nothing soldered under the cell (CalculiX) | FAIL | 397 s | FEA BEND FAIL |
| thermal_3d | 3D charging temperatures, wound coil, sizes 10/13, wireless and wired (Elmer) | PASS | 50 s | ELMER THERMAL PASS (normal charging: wireless, wired) |
| thermal_e3 | rev E3: thermistor-to-cell offset, cold dock, resistive fault hot spot (simulation) | PASS | 6 s | Reading: without the assist a 1.0 to 1.5 W fault holds the inner face at 58 to 71 C for 4 to 6 minutes (above  |
| thermal_cutoff | rev E3 ECO-4: temperature cut-off at the cell tab, what it covers and what it does not (simulation) | PASS | 132 s | - Not modelled: the 0.4 mm part's own lag to the tab copper (a few seconds), contact resistance of the tab wel |
| coil_as_built | rev E3: wire coil on its real path with the board copper (FastHenry) | PASS | 1318 s | size 13 real path + board + cell, 8.9 mm dock post   L   260 nH  R 1.292  Q 17.2  k 0.151  eta 62%  C22 470 pF |

1 check(s) failed. Logs: one file per check next to this summary.
