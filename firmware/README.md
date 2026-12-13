# Ring firmware

Zephyr 4.5 application for the nRF54LM20B, built and tested without hardware.

| Path | What it is |
| --- | --- |
| `lib/` | Pure C99 code shared by the firmware, the tests and the Python harness: `ring_hr.c` (on-ring heart rate, a causal port of `algorithms/hr.py`), `ring_proto.c` (protocol v1 encoders and command parser) |
| `ring/` | The ring application: sampling at 25 Hz, heart rate, minute store, Bluetooth (Onion Ring service, Heart Rate, Battery), bonding policy |
| `modules/onion/` | Zephyr module: AS7058A and MAX30208 drivers, and register-level emulators for the AS7058A, MAX30208, LIS2DUX12 and nPM1304 fed from `common/fixture.h` |
| `central/` | A simulated phone for BabbleSim that checks the ring end to end |
| `common/fixture.h` | The simulated wrist, generated from `sim/ring` (60 s rest at 64 bpm, then 60 s walking at 96 bpm) with ground truth |
| `bsim/run_e2e.sh` | Runs the phone and the ring on a simulated 2.4 GHz channel |

## Results (2026-12-10)

- **C library vs Python reference** (`tests/test_firmware_lib.py`, 24 tests): protocol bytes identical; heart-rate thresholds met on every synthetic case.
- **BIDMC, 53 records, C code**: MAE 1.95 bpm, median 0.46, 88.9% of windows within 3 bpm (Python reference: 1.81 bpm). Run `python3 tools/validate_bidmc.py DATA_DIR --impl c`.
- **BabbleSim end to end** on the `nrf54lm20bsim` board (same radio and core as the target):
  unencrypted access refused (ATT 0x05), LE Secure Connections bond, SET_TIME, live heart rate for all 57 windows with MAE 1.12 bpm against ground truth across rest and walking, SYNC of minute records with a matching END count and CRC. PASS.
- **Real drivers against emulated chips**: the firmware reads the AS7058A FIFO over SPI and the LIS2DUX12, both MAX30208 and the nPM1304 over I2C, through the same drivers the hardware build uses (Zephyr's upstream LIS2DUX12 and nPM1304 drivers, our own AS7058A and MAX30208 drivers). The end-to-end run also checks the halo command reaches the PMIC LED sinks and skin temperature reaches the minute records.
- **Secure firmware updates (MCUboot)**: `west build --sysbuild` builds MCUboot (swap-using-move, ECDSA P-256, downgrade prevention, slot 0 validated every boot) plus the signed app. MCUboot 34 KB; app 224 KB, 23% of its 956 KB slot; 81 KB RAM. `imgtool verify` accepts the signed image and rejects a copy with one byte changed (invalid hash).
  In BabbleSim the simulated phone uploads that real signed image over MCUmgr SMP: refused before encryption (ATT 0x05), then 223,859 bytes in 27.3 s (8.2 KB/s at a 7.5 ms interval), the ring lists the image with the same SHA-256, and it is marked pending for the next boot. The ring refuses an update below 30% battery unless it is on the charger. The swap itself runs in MCUboot, which BabbleSim does not boot, so it is checked on the target build only.
- **Target build** for `nrf54lm20dk/nrf54lm20b/cpuapp` with the ring pin map overlay: 206 KB flash (10% of 2036 KB), 76 KB RAM (14%) without MCUboot.

## Set up

```
python3 -m venv ~/zvenv && ~/zvenv/bin/pip install west
west init -m https://github.com/zephyrproject-rtos/zephyr --mr v4.5.0 ~/zephyrproject && cd ~/zephyrproject
west config manifest.group-filter -- +babblesim
west config manifest.project-filter -- '-.*,+hal_nordic,+cmsis,+cmsis_6,+cmsis-dsp,+nrf_hw_models,+mbedtls,+tf-psa-crypto,+picolibc,+mcuboot,+zcbor,+segger,+babblesim_.*'
west update --narrow -o=--depth=1
pip install -r zephyr/scripts/requirements-base.txt
sudo apt-get install gcc-multilib g++-multilib device-tree-compiler   # bsim boards are 32-bit
cp tools/bsim/components/common/Makefile tools/bsim/ && make -C tools/bsim everything -j4 \
   BSIM_OUT_PATH=$PWD/tools/bsim BSIM_COMPONENTS_PATH=$PWD/tools/bsim/components
```

For the target build, install Zephyr SDK 1.0.1 (minimal plus the `arm-zephyr-eabi` GNU toolchain).

## Run

```
export ZEPHYR_BASE=~/zephyrproject/zephyr BSIM_OUT_PATH=~/zephyrproject/tools/bsim BSIM_COMPONENTS_PATH=$BSIM_OUT_PATH/components
firmware/bsim/run_e2e.sh                                   # exit 0 = pass; uploads a test image signed with the dev key
DFU_IMAGE=build/ring/zephyr/zephyr.signed.bin SIM_S=400 firmware/bsim/run_e2e.sh   # upload the real signed app
west build --sysbuild -b nrf54lm20dk/nrf54lm20b/cpuapp firmware/ring   # MCUboot + signed app
west build -b nrf54lm20dk/nrf54lm20b/cpuapp firmware/ring  # target build, needs the SDK
python3 firmware/tools/gen_fixture.py                      # regenerate the sensor replay
```

## Battery, charging and haptics (rev E3)

- `ring/src/power.c` reads cell voltage, the battery thermistor and dock supply through Zephyr's nPM1304 charger driver. The charger is off after reset. Firmware enables it only on the dock, with a thermistor reading between 5 and 45 C, a cell below 4.40 V, and after reading back the charge current (13.5 mA) and termination voltage (4.30 V) from the chip. A 4 h timer and a settings mismatch latch charging off until the ring leaves the dock. Decision logic: `lib/ring_power.c`, host tests `tests/test_power.py`.
- `ring/src/haptic.c` switches MOTOR_ON (P1.06), the enable of the motor's 3.0 V regulator. There is no PWM any more: the motor has its own driver IC and runs at rated voltage or not at all. A pattern starts only with a battery reading under 5 s old at or above 3.60 V (3.90 V below 10 C), at most 2 s of motor time per 10 s, and the halo is switched off and held off while it runs. A refused command answers status 4 on the control point.
- Over-temperature watch (`ring/src/power.c`): the skin sensor is read every 5 s. Off the dock, 42 C at the skin sensor or 48 C at the battery thermistor raises an alarm (55 C on the dock): red halo, health bit 0x20 in GET_INFO, charging off, and up to three 400 ms pulses of motor plus halo to push a suspected partial short over the battery protector's trip current (`sim/e3/thermal_e3.md`). It reduces exposure in simulation; it is not a protection device.
- BabbleSim fault runs S6 to S11 (`bsim/run_faults.sh`) cover a hot thermistor, leaving the dock, a low cell, an open thermistor, a wrong charge-current read-back, cell over-voltage, a silent PMIC and a hot skin sensor.
- Advertising is fast for 30 s after boot or a disconnect, then every 2 s. The optics follow the profile: every beat, 60 s in 300 s (balanced), 60 s in 600 s (endurance); a live stream keeps them on. There is no night schedule yet.
- None of this replaces the hardware protections, and none of it is measured: the thresholds come from assumed cell data (`sim/e3/power_safety.md`).

## Not modelled yet

- AS7058A register values for the PPG path are a first cut from the register map; the
  emulator checks the protocol, not the analog behaviour. Confirm against the ams chip library.
- No BMI323 or PTX30W driver yet. The nPM1304 emulator returns a fixed cell voltage and thermistor value (plus faults); it has no cell model, so charge progress and termination are not simulated.
- Controller mode is accepted on the control point but drives nothing. The motor is a GPIO in simulation: start current, regulator and brown-out behaviour are in `sim/e3/power_safety.py`, not in BabbleSim.
- Bonds are kept in RAM (no settings backend), and the triple-tap pairing window has no gesture source yet.
- The MCUboot swap and revert after reboot (BabbleSim does not run MCUboot). The development key `root-ec-p256.pem` signs every image here; production keys must stay offline.
