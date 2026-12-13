# Virtual design and validation plan

No hardware is bought in this stage. Every block is designed completely and
checked with free tools, so the design is ready to order when funding allows.

## What a virtual flow can and cannot prove

| Claim | Virtual evidence | Still needs hardware |
| --- | --- | --- |
| The circuit is correct and manufacturable | KiCad ERC/DRC clean, fab-rule check, SPICE on rails and analog paths | bring-up |
| The parts fit a 7.0 x 2.7 mm band | 3D CAD assembly with STEP models, clearance check | tolerance stack on real parts |
| Battery life | power model from datasheet currents, firmware duty cycles taken from emulation logs | on-finger LED current, real sleep current |
| Heart rate, HRV, SpO2, sleep accuracy | algorithms scored on public datasets and on the simulated ring | accuracy on our own optics and on real fingers |
| Firmware works | Zephyr build for the target, unit tests, BLE stack exercised in simulation | sensor drivers against real silicon |
| The app works | app paired to a simulated ring over a mock or BlueZ peripheral | phone-to-ring radio behaviour |
| Antenna, NFC coil, thermal | openEMS field simulation, lumped thermal model | tuning on a body, charge heating |

## Workstreams and pass criteria

| # | Workstream | Tool | Output in repo | Pass criterion |
| --- | --- | --- | --- | --- |
| 1 | Simulated ring | Python | `sim/ring/` | reproducible PPG, ECG, accel with ground truth |
| 2 | Algorithms | Python, pytest | `algorithms/`, `tests/`, `tools/` | R6: HR within 3 bpm at rest; R7: RMSSD within 10%; SpO2 and sleep scored on public data |
| 3 | Schematic | KiCad 9 | `hardware/ring/` | ERC clean; every pin reviewed against its datasheet |
| 4 | Analog and power simulation | ngspice | `sim/spice/` | rails within tolerance across load steps; charge profile; ECG input chain gain and noise |
| 5 | PCB layout | KiCad 9 | `hardware/ring/` | DRC clean against a named fab's rigid-flex HDI rules; bend radius respected |
| 6 | Mechanical | FreeCAD or CadQuery | `mechanical/` | full assembly at sizes 7, 9 and 12 with at least 0.1 mm clearance |
| 7 | Optics | Monte Carlo photon simulation (MCX or pmcx) | `sim/optics/` | emitter-photodiode spacing chosen; signal vs rotation curve |
| 8 | RF and NFC | openEMS | `sim/rf/` | 2.4 GHz antenna S11 below -6 dB on a finger phantom; coil coupling factor to the dock post |
| 9 | Thermal | lumped model, Elmer if needed | `sim/thermal/` | skin-side temperature rise under 2 C while charging at 2C |
| 10 | Firmware | Zephyr: native_sim, and nrf54l15bsim for BLE | `firmware/` | builds for the target SoC; sensor scheduler, logging, sync and HID pass tests against the simulated ring |
| 11 | App | Flutter | `app/` | pairs, syncs and draws live waveforms from the simulated ring |
| 12 | System power check | emulation logs into the power model | `sim/power/` | duty cycles measured from firmware match the model within 10% |

## Order of work

1. Simulated ring and heart-rate algorithm (started).
2. BLE protocol definition, shared by firmware, simulator and app.
3. Schematic with ERC, then SPICE on the power tree and the ECG input.
4. Mechanical assembly and optics simulation, which fix the board outline.
5. PCB layout with DRC.
6. Firmware on native_sim and bsim, app against the simulated ring.
7. RF, NFC and thermal simulation. These are the compute-heavy steps.
8. Design review package: fab files, BOM, test report, list of what only hardware can settle.

## Known limits

- The nRF54LM20B has no instruction-level emulator support that we know of.
  Firmware logic runs on native_sim and the BLE stack on the nRF54L15 BabbleSim
  target; the build for the real SoC is compile-checked only.
- Sensor front-end behaviour is modelled from the datasheet, not from silicon.
- Public PPG datasets come from fingertip clip sensors and wrist devices, not rings.
