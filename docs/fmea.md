# Onion Ring v2: failure modes and effects (FMEA)

What can break, what the user would notice, what stops it from getting worse, and which test
in this repo proves the mitigation works. Severity: 5 = safety (heat, fire, skin burn),
4 = ring unusable, 3 = a feature lost, 2 = degraded, 1 = cosmetic.
"Verified by" names a script you can re-run (`tools/run_all_checks.sh` runs them all).

Status: **verified** = a test exercises the fault and passes; **design** = mitigation is in the
design but only checked by calculation or review; **open** = needs hardware or a decision.

## Battery and power

| # | Item | Failure mode | Effect | Sev | Mitigation | Verified by | Status |
|---|---|---|---|---|---|---|---|
| P1 | Cell / VBAT | Hard short after the protector (crushed flex, solder bridge) | Up to 2 A from the cell, heat | 5 | BQ29704 short-circuit detector (0.5 V across Q10+Q11) opens the FETs in 250 us | `sim/faults/spice_faults.py` F5: trips at 250 us, 2.1 A peak, under the FET's 5 A pulse rating | verified |
| P2 | Cell / VBAT | Soft short 4-14 ohm | 260-1000 mA, heat at the fault | 5 | BQ29704 over-current detector (125 mV, 8 ms) | F6: 10 ohm trips at 8.0 ms; F6b: anything below 14 ohm trips at a full cell | verified |
| P3 | Cell / VBAT | Resistive fault below the protector trip (about 10-25 ohm on VBAT) | Rev E3 analysis: 170-452 mA trip spread, so up to 1.0-1.5 W continues until the cell is empty (4-9 min). Simulated inner-face temperature 58-71 C on a finger | 5 | No hardware interrupts it (the PMIC limiter is not in this path). Partial: firmware over-temperature alarm (42 C skin, 48 C NTC) stops loads and pulses motor + halo to push the total over the trip level; guaranteed only for faults of about 14 ohm or less and only with running firmware | `sim/e3/power_safety.py`, `sim/e3/thermal_e3.py`, BabbleSim fault S11, `tests/test_power.py` | **open: wearable use waits for bench fault tests.** Rev E3 ECO-4 adds a temperature cut-off at the cell tab (row P3b); it covers faults at or near the tab and limits cell temperature off the finger, not hot spots elsewhere on a worn ring. Needs bench fault tests |
| P3b | Cell tab | Rev E3 ECO-4: the tab gets hot for any reason the protector cannot see (resistive fault near the tab, hot surroundings) | Cell above its temperature limit | 5 | U15 (S-5844A55DB, 55 C +-2.5 C) opens Q12 in the cell '-' lead and closes it 10 C lower; independent of the protector and of firmware; charge current still passes through Q12's body diode. New failure modes: Q12 or R17 open = ring dead (safe); Q12 shorted or U15 stuck off = cut-off absent, protector unchanged; false trip on supply steps (R18/C54 filter) = reset | `sim/e3/thermal_cutoff.py`: tab-zone fault off the finger, cell 54-56 C instead of 62-115 C; fault at the far end of the cell still 70-87 C; worn, faults away from the tab do not open it | simulated only. Bench: `first-power.md` step 7b |
| P4 | Protector | Trips on a real load (false alarm), ring resets during an alert | Ring reboots mid-vibration | 4 | FET pair sized so the trip point is above the worst sustained load | `protection_mc.py`: 200k samples, min trip 173 mA vs worst load 147 mA (26 mA margin); LED pulses are below the 8 ms filter and the 0.5 V detector needs > 606 mA | verified |
| P5 | Cell aged (4 ohm) | Motor start pulls VSYS under the PMIC power-fail level | Brown-out reset at every alert | 4 | Firmware brown-out guard: motor volts <= 4 x (VBAT - 3.0 V), off below 3.4 V, halo carries the alert | F8 (before: 2.68 V at 3.4 V cell, after: 3.04 V); `tests/test_haptic.py::test_brownout_guard` | superseded in rev E3: motor on its own 3.0 V regulator from the cell; firmware start gate 3.60 V (3.90 V cold), `tests/test_haptic.py`, simulated only |
| P6 | Motor | Stalled rotor through the longest alert; supply above the motor rating | Rev E3: the motor is a 3 V brushless unit (3.8 V absolute limit) and was on VSYS (up to 5.5 V on the dock) | 4 | U14 3.0 V regulator with current limit and thermal shutdown, on/off drive, firmware on-time budget | DRC, parity and power-drop checks on the new feed (42 mV at 150 mA); the old F7 SPICE case modelled a 20 ohm winding and no longer applies | re-opened: bench check of start current and stall behaviour needed |
| P7 | Copper | Supply track too thin, IR drop or heating | LED driver runs out of headroom, hot spot | 3 | Pours, stitching vias, widened tracks, split V1V8/VSYS plane | `hardware/ring/checks/pi_check.py`, 21 scenarios | see report |
| P8 | Cell | Charged at 1C in a hot room | Cell over 45 C | 5 | Charge current limited, NTC on PTX30W | `sim/charging/coax_coupling.py` (about 42 C at 35 C ambient) | design |

## Charging and dock

| # | Item | Failure mode | Effect | Sev | Mitigation | Verified by | Status |
|---|---|---|---|---|---|---|---|
| C1 | Dock VBUS | 12 V adapter plugged into the dock | With the old 5 V TVS: 2.5 A, 24 W in a 0201 part, burns | 4 | D54 changed to a 14 V stand-off TVS; the nPM1304 VBUS takes 22 V and blocks above 5.5 V (OVP) | F3: VBUS 12 V, no current, nothing above rating | superseded in rev E3: motor on its own 3.0 V regulator from the cell; firmware start gate 3.60 V (3.90 V cold), `tests/test_haptic.py`, simulated only |
| C2 | Dock VBUS | Hot-plug ringing on a 1 m cable | Overshoot | 2 | C11 1 uF + TVS | F4: 8.2 V peak, under 22 V | verified |
| C3 | Dock pad | 8 kV contact ESD | Damage to the PMIC | 4 | TVS + C11 | F2: 1.2 V at the PMIC (C11 swallows the 150 pF charge) | verified |
| C4 | NFC charger | PTX30W draws standby current | 18-39 uA drain, shelf life | 2 | PTX30W kept in ship mode (100 nA), U13 load switch | design review | design |

## Sensors and electrodes

| # | Item | Failure mode | Effect | Sev | Mitigation | Verified by | Status |
|---|---|---|---|---|---|---|---|
| S1 | ECG electrode | 8 kV contact ESD from the finger or the world | AFE pin damage or latch-up | 4 | Low-capacitance TVS at the pad, 10 k series | F1: 30 A in the TVS, 4.8 mA into the AFE pin (latch-up test is 100 mA) | verified |
| S2 | AS7058A bus | One failed SPI transfer | Samples lost, HR gap | 2 | Driver drains the 20 s FIFO on the next read; no restart for glitches | BabbleSim fault S1: "no samples lost", HR 55/57 windows | verified (driver bug fixed tonight: backlog was dropped) |
| S3 | AS7058A | Silent for seconds (brown-out, latch-up) | No heart rate | 3 | Restart after 1 s of failed reads, retry every second, health bit set | BabbleSim fault S2: restarted, HR back, phone checks pass | verified |
| S4 | LIS2DUX12 | Accelerometer not answering | No motion compensation | 2 | HR continues without motion input; retry every 25 polls | BabbleSim fault S1 | verified |
| S5 | MAX30208 | Skin or shell sensor dead | No temperature trend | 2 | Minute stored as "no reading" (-32768), health byte tells the app, app shows a dash | BabbleSim faults S1, S3; `app/web/test/proto.test.mjs` | verified |
| S6 | Any sensor | Part dead at boot | Ring must still boot | 4 | `sensors_start` never aborts; health reported in GET_INFO | BabbleSim fault S3 (health 0x08 reported) | verified |

## Firmware and radio

| # | Item | Failure mode | Effect | Sev | Mitigation | Verified by | Status |
|---|---|---|---|---|---|---|---|
| F1 | DFU | Link drops mid-update | Update restarts from zero or bricks | 4 | Upload resumes from the ring's offset; MCUboot keeps the old image until the new one is confirmed | BabbleSim fault S4: dropped at 25 kB, resumed, image verified | verified |
| F2 | DFU | Corrupted image (bit flip in transit or flash) | Bad image marked for boot | 4 | Ring recomputes SHA-256 against the signed hash and wipes the slot; MCUboot checks the ECDSA signature at boot | BabbleSim fault S5: corruption caught, image not listed, not marked | verified (added tonight) |
| F3 | DFU | Update started on a low battery | Dies mid-swap | 4 | Refused below 30 % unless docked | firmware review (`ring/src/dfu.c`) | design |
| F4 | Firmware | Hang (deadlock, infinite loop) | Ring stops until the battery dies | 4 | Hardware watchdog | not testable in BabbleSim (no WDT model in the nRF54 simulation) | open: enable WDT and test on the first board |
| F5 | BLE | Unencrypted access to control or DFU | Someone nearby changes settings or flashes firmware | 5 | Control and SMP need an encrypted, bonded link | BabbleSim e2e: both refused without encryption | verified |
| F6 | Sync | Records lost or duplicated | Wrong history | 3 | END frame with count + CRC-16, ACK frees memory | BabbleSim e2e and web e2e | verified |

## Not covered yet

- Mechanical: flex cracking at the cell bend, shell dents, water ingress (needs samples).
- Thermal transient of the pours under a 0.8 s motor alert (DC check only).
- The antenna detuning when the ring is on the charger.
- Watchdog (F4) and real-silicon timing.
