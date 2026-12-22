# Field Diagnostics v1: Low-Cost Blood and Community Health Reader

Status: Concept and Decision Record (separate hardware line from Patch v1).
**Warning:** This is an open hardware research concept, not a medical device. Any real-world screening or diagnostic deployment requires clinical validation, quality-controlled test strips, cold-chain/storage testing, and local regulatory approval.

## Goal

Design an ultra-low-cost, rugged, battery-powered handheld or pocket reader that uses **replaceable disposable test strips** to run basic point-of-care tests and send clear plain-language readbacks to a basic phone (Web Bluetooth, USB-serial, or offline SMS/text summary via a local phone app).

Built specifically for community clinics, hospitals, low-resource/low-connectivity regions, and remote field/military triage where a full lab is far away but a basic Android smartphone is common.

## Why this must be a separate model from the ring/patch

- Continuous optical rings and skin patches **cannot** reliably measure blood chemistry (glucose, hemoglobin, malaria antigens, electrolytes, ketones) without invasive sampling or heavy clinical calibration.
- Trying to cram blood analysis into a worn patch adds cost, skin risk, and false readings.
- A dedicated reader using **proven electrochemical or lateral-flow test strips** costs far less per unit, works with standard mass-produced strips, stays clean and reusable for hundreds of patients, and separates the electronics from biohazard waste.

## Target architecture (minimum viable)

Instead of Onion Ring's expensive high-density wireless/optical stack, use cheap, widely available parts:

| Block | Role | Why |
| --- | --- | --- |
| MCU + BLE | Low-cost nRF52840 / nRF54L15 / ESP32-C3 | Drops NPU cost; plenty of power for signal math, local storage, and BLE |
| Electrochemical front end | Low-cost potentiostat (e.g., LMP91000 / AD5940 / discrete op-amp) | Reads tiny currents (nA to uA) from enzymatic electrochemical strips |
| Optical strip reader (optional v2) | Single white/RGB LED + photodiode/color sensor (e.g., AS7341) | Reads lateral-flow rapid test strips (RDTs) objectively instead of squinting in bad light |
| NFC tag / tap interface | Dynamic NFC tag IC (e.g., ST25DV, ~$0.40 to $0.80) + optional NTAG213 cassette sticker (~$0.05 to $0.10) | Tap-to-pull anonymized results even with a dead battery; auto-loads test type, lot, expiry, and calibration from the strip |
| Strip connector | Standard replaceable edge-card / audio-jack-style slot | Accepts low-cost disposable strips; easy to clean and replace |
| Display / indicators | Tiny 1-bit e-ink or OLED + buzzer + pass/fail LEDs | Readable in direct sunlight, works even without a phone paired |
| Power | AA/AAA rechargeable or 18650 / flat Li-Po + USB-C (5 V) | Easy to charge from a cheap phone charger or small solar panel |
| Enclosure | Thick, gasket-sealed plastic shell (drop-resistant, wipe-clean) | Survives dust, humidity, heat, and bleach/alcohol wipe-downs |

## Phone readback and NGO access design (low-tech / low-bandwidth)

- **Offline first:** firmware runs the test, validates strip insertion/temperature/error codes, stores the result on-device, and displays a simple result code immediately.
- **Tap-to-pull via NFC:** a field worker or NGO team taps any NFC-enabled Android phone to the reader to pull the latest result, quality flag, and anonymized batch count immediately. Zero Bluetooth pairing menus, and passive tag memory remains readable even if the reader battery dies.
- **Auto-identify cassettes (optional):** a tiny passive NFC sticker on each RDT cassette pre-encodes test type (malaria, dengue, HIV, etc.), lot number, expiry date, and optical threshold profile so the reader picks the right algorithm and rejects expired lots automatically.
- **Basic Android and fallback support:** connects over BLE, USB OTG cable, or NFC to a lightweight offline app (no cloud required). Keep a QR code or tiny screen fallback for ultra-budget phones without NFC hardware.
- **SMS / text relay:** encodes anonymized results as a tiny short text string so a community health worker can relay flags or stock counts over basic 2G/SMS when a connection appears.
- **Plain-language readback:** no raw voltage or confusing numbers by default; show value, reference range, quality check ("good sample" / "repeat test"), and clear next action (e.g., "seek clinic review").
- **Multi-language & icon UI:** support symbols and simple local-language prompts so low-literacy workflows still work safely.

## Realistic tests (blood and non-blood)

### Tier 1: Proven, strip-based tests (most realistic for v1)

1. **Blood glucose:** mature electrochemical strip chemistry; helps screen/manage diabetes in areas with limited lab access.
2. **Blood ketones (optional companion):** useful for emergency triage in severe diabetes or prolonged fasting/starvation.
3. **Hemoglobin / anemia screening:** huge impact in low-income regions (especially maternal and child health). Usually done with photometric/optical cuvettes or specialized electrochemical strips.
4. **Lateral-flow rapid diagnostic test (RDT) reader (v2 optical bay):** standardizes reading faint lines on existing malaria, dengue, HIV, syphilis, pregnancy, or strep rapid tests, reducing human misreads in dim light and logging outbreak counts automatically.

### Tier 2: High-impact community health signals (non-blood, cheap add-ons)

Combining simple sensors with the same rugged reader or the Patch v1 node helps communities without any blood draw:

1. **Water quality checks:** cheap TDS (dissolved solids), pH, and turbidity probes to flag unsafe drinking water after floods or drought.
2. **Air quality and indoor smoke:** low-cost particulate (PM2.5) and CO/CO2 sensor add-on for areas using wood/charcoal cooking stoves or exposed to wildfire/industrial smoke.
3. **Heat stress and hydration alerts:** ambient temperature + humidity sensor (heat index/WBGT proxy) to warn outdoor workers, elders, and infants before dangerous heat waves.
4. **Pediatric/community triage vitals:** paired with a simple clip-on pulse oximeter (SpO2 + heart rate) and non-contact IR thermometer to help spot fever or low oxygen (pneumonia/respiratory distress) early.
5. **Cold-chain vaccine/medicine logging:** ultra-cheap temperature logger riding inside supply coolers to prove insulin or vaccines stayed within safe limits during transport.

## Hard realities and safety guardrails

1. **Strip supply and calibration matter more than the reader.** A \$15 reader is useless if test strips expire in humid 40 °C heat or cost \$1 each. Partnering with existing strip standards and encoding lot calibration codes in firmware is essential.
2. **Biohazard handling.** Any blood draw (finger-prick lancet + strip) requires single-use sterile lancets, gloves, alcohol swabs, and safe sharps disposal. Never reuse strips or lancets.
3. **Avoid false reassurance.** Firmware must strictly reject under-filled samples, expired/bad strips, and out-of-range ambient temperatures instead of outputting a guessed number.
4. **Do not claim medical diagnosis.** Open hardware builds start as research/educational prototypes. Clinical use requires formal accuracy testing against lab references (e.g., ISO 15197 for glucose) and local health authority clearance.
5. **Anonymized NFC payloads only.** Never store patient names, phone numbers, or personal IDs on a reader NFC tag or cassette sticker. Store only test code, lot number, result flag, quality check, and timestamp so a lost reader or discarded strip cannot expose sensitive health status (especially for HIV or syphilis tests).

## Suggested build order

1. Build a benchtop **electrochemical strip reader** prototype first (potentiostat breakout + nRF52/ESP32 + test resistors mimicking strip currents) to validate firmware, temperature correction, and BLE/phone readback safely without blood.
2. Add a simple **water/air/heat sensor bay** module on the same enclosure/firmware platform for immediate zero-biohazard community utility.
3. Add an **optical RDT strip camera/sensor tray** to read standard paper rapid test strips objectively and log anonymized counts locally.
