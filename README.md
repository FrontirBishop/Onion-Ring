# Onion Ring

<!-- Exploded-view film (15 s, with sound), hosted as a GitHub upload so it plays inline. -->

https://github.com/user-attachments/assets/f9a3a54d-0618-48a6-b02b-789f2d36f902

**An open-source smart ring: heart rate, HRV, SpO2, ECG, skin temperature and motion in an 8 mm titanium band (revision E3, simulation-verified).**

⭐ **Star to follow the build**

The ring adds tap and twist control, a halo light and sealed wireless charging.
This repository holds the complete v2 design: schematic, six-layer rigid-flex
board, firmware, simulations, mechanical CAD and a web companion app.

> **Status: simulation-verified design, revision E3.** Every subsystem is
> verified in simulation: full-wave antenna, wireless-charging coil, thermal and
> fault models, power and signal integrity on the routed copper, shell FEA, and the
> real firmware running against emulated sensors over simulated Bluetooth. The
> board passes DRC, ERC and schematic parity with zero violations. Figures below
> are simulation results; bench measurements come with the first build.

<!-- Product renders: swap the files in docs/images/ring-*.png to update these. -->
<p align="center">
  <img src="docs/images/ring-hero.png" width="49%" alt="Two Onion Rings on a black surface, one showing the engraved signature and one the sensors inside">
  <img src="docs/images/ring-inner.png" width="49%" alt="Close-up of the optical sensors and the charging coil wire through the clear inner window">
  <br>
  <img src="docs/images/ring-cutaway.png" width="49%" alt="Cutaway showing the board and cell inside the shell">
  <img src="docs/images/ring-exploded.png" width="49%" alt="Exploded view: titanium shell, cell, flex board with coil and motor, clear inner window">
</p>

## Contents

- [System](#system)
- [Hardware](#hardware)
- [Simulation and analysis](#simulation-and-analysis)
- [Firmware](#firmware)
- [Heart-rate algorithm](#heart-rate-algorithm)
- [Web app](#web-app)
- [Verification status](#verification-status)
- [Roadmap](#roadmap)
- [Repository layout](#repository-layout)
- [Project history](#project-history)
- [Support](#support)
- [Licence](#licence)

## System

![System block diagram](docs/images/block-diagram.png)

| Function | Part | Notes |
| --- | --- | --- |
| SoC | Nordic nRF54LM20B (CSP61) | Bluetooth LE, on-chip neural processor for gesture and sleep models |
| Optical and biopotential front end | ams OSRAM AS7058A | PPG, ECG and EDA on one SPI device; two green/red/IR emitters, three photodiodes |
| Motion | ST LIS2DUX12 + Bosch BMI323 | Always-on accelerometer; the 6-axis IMU sits on a switched rail and its own I2C bus |
| Skin temperature | 2 x Analog Devices MAX30208 | Two points around the finger |
| Haptics | Coin motor on a 3.0 V LDO (TLV733) | Regulator fed from the cell, enabled by a GPIO |
| Halo | RGB LEDs into an edge light guide | Driven by the PMIC LED sinks |
| Storage | 64 Mbit SPI NOR (W25Q64JW) | Shares the front-end SPI bus |
| Power | Nordic nPM1304 | Charger, 1.8 V buck, load switch |
| Cell protection | TI BQ29704 + dual FET, ABLIC S-5844A thermal cut-off | Current protection, and a 55 °C cut-off at the cell tab independent of firmware |
| Wireless charging | Renesas PTX30W + 3-turn wire coil | NFC charging at 13.56 MHz through the sealed shell, plus two dock contacts |
| Cell | Grepow curved Li-Po, 27 mAh | 19 mAh variant for small sizes |
| Antenna | Titanium shell as the radiator | The shell is also the outer ECG electrode |

Envelope: 8.0 mm wide, 3.2 mm thick, grade 5 titanium shell. First build in ring
sizes 10 to 13 ([band study](sim/e3/band_thickness_study.md)).
The design summary is in [docs/v2-design.md](docs/v2-design.md) and the pin and
bus budget in [docs/interface-budget.md](docs/interface-budget.md).

## Hardware

The ring electronics are one six-layer rigid-flex board, about 59 mm long,
that wraps around the inside of the shell. Rigid islands carry the parts and
thin hinges between them carry only the inner layers. KiCad 9 project:
[hardware/ring](hardware/ring).

![Outer copper of the rev E3 board: front layer in red, back layer in blue](docs/images/pcb-layout.png)

<p align="center">
  <img src="docs/images/board-3d-iso.png" width="80%" alt="Rendered view of the populated flex board">
</p>

<p align="center">
  <img src="docs/images/pcb-layer-stack.png" width="80%" alt="The six copper layers of the island section pulled apart">
</p>

All six copper layers of the rev E3 board, supply nets in colour:

![Copper layers](docs/images/pcb-layers.png)

Schematic (four sheets: power, SoC, sensors, I/O). Full PDF:
[hardware/ring/onion_ring_schematic.pdf](hardware/ring/onion_ring_schematic.pdf).

![Power schematic sheet: cell protection, thermal cut-off, PMIC and NFC charging](docs/images/schematic-power.png)

![SoC schematic sheet](docs/images/schematic-soc.png)

The board is checked by scripts in [hardware/ring/checks](hardware/ring/checks):
a layout rulebook audit, post-layout power integrity, signal integrity and
flex-bend rules, on top of KiCad ERC, DRC and schematic parity. The costed bill
of materials is in [hardware/bom](hardware/bom).

## Simulation and analysis

### Power integrity

DC drop and current density are solved on the routed copper for 22 supply
scenarios ([hardware/ring/checks/pi_check.py](hardware/ring/checks/pi_check.py)).

![Post-layout DC drop per supply path](docs/images/power-integrity.png)

### Battery life

The power model ([sim/power](sim/power)) takes radio duty from simulated
Bluetooth traffic and CPU load from emulated firmware.

<p align="center">
  <img src="docs/images/battery-life.png" width="49%" alt="Battery life by profile">
  <img src="docs/images/power-budget.png" width="49%" alt="Current budget">
</p>

### Antenna

The titanium shell is used as an inverted-F radiator against the flex ground
band, with separate feed and return contacts. Full-wave simulation in openEMS on
a three-layer finger phantom, run for every ring size in the 3.2 mm band
([sim/e3/antenna_e3.md](sim/e3/antenna_e3.md)): -8.1 to -9.3 dB total
efficiency after matching, -10.1 dB in the worst tolerance corner, against a
-15 dB pass line.

![Antenna total efficiency by ring size](docs/images/antenna-per-size.png)

### Thermal cut-off

A resistive board fault can draw less current than the battery protector's trip
point. A 1 x 1 mm temperature switch on the cell tab opens a FET in the cell
lead at 55 °C, with no firmware involved. Simulated over 48 fault cases (six
fault sites, four fault powers, on and off the finger)
([sim/e3/thermal_cutoff.md](sim/e3/thermal_cutoff.md),
[docs/rev-e3/eco4](docs/rev-e3/eco4)). For a 1.5 W fault next to the tab, off
the finger, the cell peaks at 52.7 °C with the cut-off against 106.1 °C without.
A fault at the far end of the cell heats that end before the tab trips (motor
end: 89.3 °C with, 105.6 °C without), which is what the extra switches on the
roadmap cover.

![Hottest cell temperature with and without the thermal cut-off](docs/images/thermal-cutoff.png)

<p align="center">
  <img src="docs/rev-e3/eco4/tab_zone.png" width="70%" alt="Layout of the thermal cut-off parts beside the cell tab">
</p>

### Thermal

Charging temperatures from a 3D Elmer model with the titanium shell, the
3.2 mm band and the wound coil's losses, and from a finite-volume model of the
same stack ([mech/thermal_elmer.py](mech/thermal_elmer.py),
[sim/thermal](sim/thermal), [docs/rev-e3/recheck-2026-12-13.md](docs/rev-e3/recheck-2026-12-13.md)).
Wireless charging a size 10 ring in 35 °C still air: cell 39.67 °C, PTX30W
41.82 °C, hottest outer surface 41.59 °C. Wired charging: cell 36.86 °C.

<p align="center">
  <img src="docs/images/thermal_elmer_section.png" width="49%" alt="Mid-band section of a size 10 ring on the wireless dock, with every part outlined">
  <img src="docs/images/thermal_elmer_shell.png" width="49%" alt="Outer shell temperature while charging">
</p>

![Charging temperature map](docs/images/charging_map.png)

### Mechanical

CadQuery models of the shell, board, cell and dock, with CalculiX FEA of the
shell and of the board bent into the ring ([mech](mech)). Shell FEA at sizes
10 and 13 passes, and the fit check passes for sizes 10 to 13. The bend FEA
flags the parts on the cell-tab strip, which bends under the cell (solder
plastic strain 4.54 % for the worst 0201 at size 10,
[check-results/bend_fea.log](check-results/bend_fea.log)); a mandrel bend test
on the first boards decides whether that zone gets a flat island
([section 3 of the re-check](docs/rev-e3/recheck-2026-12-13.md)).

![Strain in an 0201 on the cell-tab strip bent to the size 10 radius](mech/out/fea_bend_undercell_size10.png)

<p align="center">
  <img src="docs/images/fea_squeeze_size10.png" width="38%" alt="Shell stress under a squeeze, size 10">
  <img src="docs/images/section_size10.png" width="58%" alt="Section through the cell, size 10">
</p>

![Shell FEA by ring size](docs/images/fea_sizes.png)

### Wireless charging

A 3-turn wire coil runs on a clearance-checked path around the finger side of the
board ([hardware/ring/coil_lane.py](hardware/ring/coil_lane.py)). FastHenry
solves it with the real path, the board copper, the cell and the titanium lips
([sim/e3/coil_as_built.md](sim/e3/coil_as_built.md)): 229 to 260 nH, inside the
charger's 200 to 300 nH window, and 60 to 65 % best link efficiency.

![Charging coil link efficiency by ring size](docs/images/charging-coil.png)

![Path of the charging coil along the board](docs/rev-e3/coil_winding.png)

## Firmware

Zephyr / nRF Connect SDK application in [firmware](firmware): drivers for the
front end, temperature sensors, accelerometer and PMIC, heart-rate pipeline,
haptics, halo, a compact BLE protocol
([docs/ble-protocol.md](docs/ble-protocol.md)) and over-the-air update through
MCUboot.

The firmware runs without hardware: each sensor has a register-level emulator,
and the ring and a phone-side central talk over simulated Bluetooth in
BabbleSim. A fault-injection suite checks that the firmware recovers from
injected faults. See
[docs/firmware-simulation.md](docs/firmware-simulation.md) and
[docs/fmea.md](docs/fmea.md).

## Heart-rate algorithm

[algorithms/hr.py](algorithms/hr.py), with a C port on the ring
([firmware/lib](firmware/lib)) tested against the Python version. Scored on
two public datasets at the ring's 25 Hz sample rate:

- BIDMC (53 recordings, at rest): mean absolute error 1.81 bpm.
- HealthRing (ring PPG from 54 adults, 3,099 windows including squats and
  walking): mean absolute error 8.25 bpm, median 2.2 bpm.

![Heart-rate error on the HealthRing dataset](docs/images/hr-accuracy.png)

The commercial-ring readings in that dataset come from the rings' own apps, so
the comparison is indicative, not a controlled head-to-head. Motion artefacts are
the focus of the next algorithm work. Details: [docs/hr-validation.md](docs/hr-validation.md).

## Web app

A Web Bluetooth companion app in [app/web](app/web), tested in a real browser
against a simulated ring ([sim/ring](sim/ring)).

<p align="center">
  <img src="docs/images/web-app.png" width="55%" alt="Web app connected to the simulated ring">
</p>

## Verification status

| Area | State |
| --- | --- |
| Full check run ([check-results/summary.md](check-results/summary.md)) | 24 of 25 pass; the bend FEA is the open one |
| Schematic ERC, netlist check | 0 violations |
| Board DRC, connectivity, schematic parity | 0 violations on revision E3 |
| Layout rulebook audit | 37 of 37 rules |
| Power integrity | 22 of 22 scenarios |
| Signal integrity, flex-bend rules | Pass within model scope |
| Firmware end to end and fault injection (BabbleSim) | Pass |
| Host unit tests | 59 pass, 1 expected failure |
| Web app protocol and browser tests | Pass |
| Antenna, every ring size (openEMS) | Pass, 5 dB margin in the worst corner |
| Charging coil as wound (FastHenry) | Pass, 229-260 nH, 60-65 % link efficiency |
| Thermal cut-off, 48 fault cases | Holds faults at the tab near 55 °C; far-end faults are a roadmap item |
| Charging thermal, sizes 10 and 13 (Elmer 3D, finite volume) | Pass, wireless and wired |
| Band thickness and fit, sizes 10-13 | Pass; 3.2 mm stack fits 97 % of tolerance cases with cell swelling |
| Shell FEA, sizes 10 and 13 | Pass |
| Board-bend FEA | Open: cell-tab strip, settled by a bend test on the first boards |

Engineering notes for the current revision are in [docs/rev-e3](docs/rev-e3),
including the step-by-step [first-power procedure](docs/rev-e3/first-power.md).

## Roadmap

- **First build:** antenna and charging-coil tuning in a real titanium shell,
  bench fault tests on the thermal cut-off, a mandrel bend test of the cell-tab
  strip, vendor data for the cell and motor.
- **Next revision, full-length cell protection:** more cut-off switches
  along the cell, sharing the same gate line, so slow shorts anywhere under the
  cell are caught, not only those near the tab.
- **Algorithms:** heart rate under motion, sleep staging and gesture models on
  the on-chip neural processor.

## Repository layout

| Path | Contents |
| --- | --- |
| `hardware/ring/` | KiCad 9 project, layout scripts, checks, fabrication review outputs |
| `hardware/bom/` | Ring and dock bill of materials |
| `firmware/` | Zephyr application, drivers, emulators, BabbleSim tests |
| `algorithms/`, `protocol/` | Heart-rate estimator and BLE protocol reference |
| `sim/` | Power, antenna, charging, thermal, fault and render models |
| `mech/` | CAD, FEA and thermal models of the ring and dock |
| `app/web/` | Web Bluetooth companion app |
| `tests/`, `tools/` | Host tests, dataset validation, check runner and report generator |
| `docs/` | Design summary, protocol, validation plan, FMEA, revision notes |

Host tests need Python 3.11+, numpy, scipy and pytest: `python3 -m pytest -q tests`.
`tools/run_all_checks.sh` runs the full check set and needs KiCad 9, the Zephyr
toolchain and the simulation tools named in each folder.

## Project history

Onion Ring started in 2025 as a first-generation ring built around the
nRF52832, a MAX30102 optical sensor and an ICM-42670-P IMU. Version 2 is a
ground-up redesign with a newer SoC, a full biosensing front end, wireless
charging and a metal shell that doubles as antenna and electrode.

## Support

Onion Ring is an open hardware project built in spare time. If you'd like to
help fund the first build (boards, titanium shells, cells and test equipment),
use the **Sponsor** button at the top of this page, or sponsor directly through
[GitHub Sponsors](https://github.com/sponsors/oniondas) or
[PayPal](https://paypal.me/iamShounak). Thank you.

## Licence

- Hardware design files (`hardware/`, `mech/`, `docs/`): [CERN-OHL-P v2](LICENSE-HARDWARE).
- Software (firmware, simulations, tools, tests, web app, scripts): [MIT](LICENSE-SOFTWARE).

See [LICENSE](LICENSE) for the split. Copyright (c) 2026 oniondas.
