# Power model

`power_model.py` estimates battery life. Its inputs come from three places: datasheets, assumptions, and two measurements taken in simulation:

| Script | What it measures | Output |
|---|---|---|
| `radio_duty.py` | Radio events and on-air time of the real firmware and Zephyr Bluetooth controller, from the BabbleSim phy dump of `firmware/bsim/run_e2e.sh`. Split into phases: advertising, live streaming, sync, DFU. | `radio_duty.json`, `radio_duty_results.txt` |
| `cpu_cycles.py` | Instructions per sample and per heart-rate estimate of `firmware/lib/ring_hr.c`. Built for the Cortex-M33 with the Zephyr SDK and run in the Unicorn emulator. | `cpu_cycles.json` |
| `motor_drive.py` | Coin-motor start-up current against the nPM1304 VSYS limit | `motor_drive_results.txt` |

Run the firmware e2e first, then:

    python3 sim/power/radio_duty.py
    python3 sim/power/cpu_cycles.py       # pip install unicorn pyelftools
    python3 sim/power/power_model.py

## Revision 5 (rev E3, 2026-12-12)

- Motor: brushless, on its own 3.0 V regulator from the cell: 80 mA running, 150 mA for the first 190 ms of each start, 0.5 s per alert.
- Usable capacity 76 % instead of 80 %: charging stops at 4.30 V until the cell maker confirms 4.35 V (assumed 5 % cost).
- Both temperature sensors every 5 s (over-temperature watch): +0.2 uA.
- Fast advertising 30 s per disconnect, then 2 s. With the E2 firmware (never slows) the every-beat figure was 3.8 days, not 5.8.
- 27 mAh: 5.3 days every beat, 6.5 balanced, 11.0 endurance. 19 mAh: 3.7 / 4.6 / 7.7. Stress case (3x optics, PTX30W in standby, 30 alerts): 3.1 and 2.2 days.
- The firmware implements the balanced and endurance optical duty cycles but no night schedule; the model's night terms (100 Hz HRV, SpO2) are still plans.
- `motor_drive.py` models the E2 PWM drive and is historical; the E3 motor supply is checked in `sim/e3/power_safety.py`.

## What the simulation changed (revision 4, 2026-12-10)

- Battery life is unchanged within 0.2 days: 5.8 days every beat, 7.2 balanced, 12.5 endurance. Optics is about 70% of the budget. Radio and CPU together are about 8%.
- Sync, priced from bytes actually sent, is negligible: 0.05 uA. Revision 3 charged 6 s of continuous transmit per sync.
- An advertising event is 5.2 uC, measured. Revision 3 assumed 10 uC.
- A phone left connected at the 50 ms interval used in the simulation costs 1.05 uC per event. That is 10 uA at the battery, about 0.4 days of life. At a 1 s interval it costs almost nothing. The app should request a long interval unless the live view is open.
- The heart-rate estimate takes 0.56 M instructions when still and 2.0 M when moving, because of the accelerometer regression. That is 0.29% and 1.03% CPU at 128 MHz. Worth optimising, but it is about 2 uA.
- The firmware wakes 25 times a second to poll the AFE. A FIFO watermark at 1 Hz saves about 1 uA. That is small, so it is left for later.
- Found by `cpu_cycles.py`: `estimate()` had a 7 KB stack frame on a 6 KB work-queue stack. The native BabbleSim build cannot see this, but on silicon it would have overflowed. Its scratch buffers are now static, and the largest frame is 848 B.

Still assumptions:
- CPI 1.3.
- Ramp and CPU cost per radio event.
- 2 Mbps RX current equal to 1 Mbps.
- Every optical figure. The real-world LED factor dominates the result.
