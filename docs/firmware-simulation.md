# Firmware simulation

No hardware exists, so the firmware is built and tested in four layers.

| Layer | Target | What it proves | What it cannot prove |
| --- | --- | --- | --- |
| Logic and unit tests | Zephyr `native_sim` | scheduler, logging, sync state machine, gesture handling, protocol encoding; sensor drivers replaced by emulated devices fed from `sim/ring` and public datasets | timing on the real CPU, real peripherals |
| Bluetooth | Zephyr `nrf54lm20bsim` with BabbleSim | advertising, bonding and encryption, sync, HID controller mode, MCUboot update flow, against a simulated central | radio range, antenna, interference |
| Target build | `nrf54lm20dk/nrf54lm20b/cpuapp` with Zephyr SDK 1.0.1 | the image fits in flash and RAM, device tree and configuration are valid | anything at run time |
| Power cross-check | logs from the two simulations | duty cycles of radio, sensors and CPU match the power model within 10% | real currents |

Renode is not used: no nRF54L platform support was found, and it is only
needed for cycle-level timing.

Emulated devices to write: AS7058A (PPG, ECG, EDA FIFO), LIS2DUX12 (data and
tap interrupts), BMI323, MAX30208 x 2, nPM1304 (fuel gauge, charger status),
PTX30W (charge state), coin motor and halo (recorded outputs).

Zephyr 4.5 ships an `nrf54lm20bsim` BabbleSim board, so Bluetooth runs on a
model of the nRF54LM20 itself; the nRF54L15 board is no longer needed as a
stand-in. Status and results are in `firmware/README.md`.
