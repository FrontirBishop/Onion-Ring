# Patch v1: Lifestyle Skin Patch (Decision Record and Spec)

Status: Draft design spec (derived from Onion Ring rev E3).
Not a medical device. Wellness and lifestyle information only.

## Goal

Move Onion Ring's core biosensing stack out of an 8 mm curved titanium band into a flat, reusable, waterproof stick-on skin patch pod that snaps into disposable medical-grade adhesive pads.

Target placement: upper sternum / chest (primary) or upper arm (alternate).

## Why a patch over a ring

- Drops the 6-layer rigid-flex HDI board for a flat 4-layer rigid PCB.
- Eliminates the board-bend solder strain issue open in Onion Ring rev E3 (4.54% plastic strain on the cell-tab strip).
- Turns ECG from an awkward two-hand touch check into continuous, hands-free single-lead ECG.
- Cuts motion artifacts dramatically (chest moves far less than a hand), directly addressing Onion Ring's main heart-rate accuracy bottleneck (1.81 bpm rest MAE vs. 8.25 bpm moving MAE).
- Fits a 4 to 5x larger flat battery while staying thin and comfortable.
- Moves the Bluetooth antenna off a metal shell onto open air facing away from the skin.

## Envelope and mechanical target

- Reusable electronics pod: approx. 42 x 26 x 5.5 mm (rounded oval), potted or gasket-sealed TPU/polycarbonate enclosure (IP67/IP68).
- Disposable patch: breathable hydrocolloid or medical acrylic adhesive backing with two snap-in Ag/AgCl electrode pads (50 to 80 mm spacing on the adhesive carrier for strong ECG signal).
- Weight target: under 15 g with battery.

## BOM delta vs. Onion Ring rev E3

### Stays (reused directly)

| Block | Part | Notes |
| --- | --- | --- |
| SoC | Nordic nRF54LM20B (or nRF54L15 fallback) | Same Zephyr firmware base and BLE stack |
| Sensor front end | ams OSRAM AS7058A | Supports PPG, ECG, BioZ, and EDA on one chip |
| Motion | ST LIS2DUX12 + Bosch BMI323 | Same always-on + switched 6-axis IMU design |
| Temperature | 2 x Analog Devices MAX30208 | One on skin face, one ambient/board side for gradient compensation |
| Storage | 64 Mbit SPI NOR (W25Q64JW) | Holds multi-day waveforms + OTA slot |
| Power management | Nordic nPM1304 | Charger, 1.8 V buck, load switch, fuel gauge |
| Cell protection | TI BQ29704 + dual FET + S-5844A thermal cut-off | Kept as independent hardware safety layer |
| Firmware & app | Zephyr app, `algorithms/hr.py` + C port, `app/web/` | Reuses existing protocol and Web Bluetooth UI |

### Changes

| Block | Onion Ring E3 | Patch v1 | Reason |
| --- | --- | --- | --- |
| PCB | 6-layer rigid-flex, ~59 mm curved strip | Flat 4-layer rigid PCB (~36 x 20 mm) | Much lower fab cost, easier hand assembly, no bend strain |
| Battery | Grepow curved Li-Po, 27 mAh | Flat pouch Li-Po, 100 to 150 mAh (120 mAh target) | Longer runtime, better heat spread, easier sourcing |
| Antenna | Titanium shell inverted-F | 2.4 GHz chip antenna or PCB trace on outward face | No per-size shell tuning, reliable link away from skin |
| ECG electrodes | Ring shell + inner contact | Two snap-in stainless/gold contacts mating to disposable Ag/AgCl pads | Continuous hands-free single-lead ECG and BioZ |
| Charging | 3-turn wound NFC coil + PTX30W | 2 recessed magnetic pogo pads (primary) or flat Qi/NFC coil (optional) | Much cheaper and simpler to tune; pogo pads drop PTX30W cost |
| Debug/test | Microscope test pads | Exposed SWD + UART pads inside enclosure (pre-seal) | Fast flashing and bench debug |

### Dropped (ring-specific)

- Titanium machined shell (replaced with low-cost injection-molded or 3D-printed TPU/PC pod).
- RGB halo LEDs (Kingbright APGF1012GBRC-07 x 3) and edge light guide (keep one tiny status LED if needed).
- Optional: optical PPG emitters/photodiodes can be depopulated in an ECG-first build to save cost and power, or kept for dual-mode chest/arm testing (note: SpO2 is less reliable on chest than on finger/ear).

### Optional additions

- Coin haptic motor (INEED C0620BLDCL27) kept for silent posture/breathing/stress nudges.
- Piezo contact mic or accelerometer-based chest vibration pipeline for breathing, cough, and snoring trends.

## Estimated battery life

Baseline from `docs/v2-design.md` power model (27 mAh, 80% usable = 21.6 mAh):
- Continuous heart rate: 155 uA average -> 5.8 days.
- Balanced: 129 uA average -> 7.0 days.
- Endurance: 76 uA average -> 11.9 days.

Scaled to a flat 120 mAh cell (80% usable = 96 mAh, ~4.4x ring capacity), assuming similar radio duty and continuous single-lead ECG replacing heavy optical LED drive:
- Continuous logging: ~20 to 26 days (actual depends on ECG/BioZ sample rate and LED usage).
- Balanced lifestyle mode: ~28 to 32 days.
- Endurance mode: ~45+ days.

*(Simulation estimates only; bench current measurements required on first PCB.)*

## Lifestyle and wellness metrics supported

With ECG + BioZ/EDA + dual temperature + 6-axis IMU on the chest:

- **Sleep and recovery:** sleep timing, restlessness, overnight resting heart rate, HRV trend, skin temperature delta (early fatigue or illness signal).
- **Stress and nervous system load:** continuous EDA (electrodermal activity) + HRV drops to flag sustained high-stress windows.
- **Breathing and posture:** respiration rate derived from ECG/BioZ, chest tilt/slouch angle from the 6-axis IMU, and optional night-time coughing/snoring events.
- **Activity and sedentary habits:** steps, movement intensity, sitting duration, and optional haptic stand-up reminders.
- **Hydration proxy (experimental):** BioZ impedance trend over time paired with temperature and sweat/activity context. Must be labelled experimental until calibrated against real data.
- **Caffeine / alcohol / late-meal impact:** passive before/after tagging in the app correlated with overnight resting HR, HRV, and sleep quality.

## Primary risks

1. **Skin irritation:** mitigated with medical-grade hydrocolloid/acrylic pads, rounded edges, and resting skin when changing pads.
2. **Sweat/water ingress around electrode snaps:** requires recessed gasket seals and conformal coating inside the pod.
3. **SpO2 accuracy on chest:** lower blood perfusion than a finger; keep ECG/HRV as the primary reliable signal and mark chest SpO2 experimental.
4. **Thermal safety:** flat pouch + BQ29704 + S-5844A thermal cut-off stays mandatory; add a second NTC/cut-off if needed on large cells.

## Next implementation steps

1. Lock PCB outline (~36 x 20 mm) and electrode snap spacing.
2. Decide charging option (magnetic pogo pins for v1 cheapest build vs. flat NFC/Qi coil).
3. Strip ring-only parts from a copy of `hardware/ring` into `hardware/patch` and run KiCad ERC/DRC.
4. Add a `patch_v1` Zephyr board overlay under `firmware/` disabling PTX30W/halo and enabling continuous ECG/BioZ sampling.
