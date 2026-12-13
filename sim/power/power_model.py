"""Onion Ring v2 battery-life model, revision 6 (13 Dec 2026: ECO-4 cut-off current and the HID host case
of the production firmware added; revision 5 added the E3 motor and advertising changes; revision 4 took duty
cycles from simulation).

All results are battery-side average currents in microamps.
Figures tagged DS come from public datasheets or product pages (see SOURCES).
Everything else is an assumption to be replaced by Power Profiler Kit II
measurements in Phase 1.

Changes from revision 3: duty cycles measured in simulation replace guesses.
- Radio: charge per advertising event, per connection event and per byte of
  bulk transfer comes from the BabbleSim run of the real firmware and Bluetooth
  controller (radio_duty.py -> radio_duty.json).
- CPU: instructions per sample and per heart-rate estimate come from running
  ring_hr.c, built for the Cortex-M33, in an instruction-set emulator
  (cpu_cycles.py -> cpu_cycles.json). Motion windows cost 3.6x a still one.
- Sync is costed from bytes actually sent (12-byte minute records) instead of
  6 s of continuous transmission.
- New lines for a phone left connected (live view) and for the firmware's
  25 Hz sensor polling, which a FIFO-watermark interrupt would cut to 1 Hz.

Changes from revision 2, from the adversarial design review:
- Piezo haptics and force sensing removed (BOS1921 draws 1.9 mA while sensing).
  Haptics are an optional coin motor for alerts; default is none.
- PTX30W held in shipping mode (100 nA) unless the dock field wakes it; its
  datasheet standby of 18-39 uA is kept as a scenario.
- Night HRV sampling at 100 Hz, optical margin 2x, 80% usable capacity, and a
  10 uA line for flash logging, cell protection and self-discharge.
- Second cell option: 27 mAh for an 8.0 x 3.0 mm band.

Changes from revision 1:
- Optical/biopotential front end is the ams OSRAM AS7058A, whose datasheet is
  public, so PPG and ECG currents are datasheet values instead of guesses.
- Adds haptics, halo light, controller (HID) mode, on-ring inference and EDA.
- Cell is a 21 mAh 4.4 V curved Li-Po (Grepow GRP1606027 class).
"""
import json
import pathlib
from dataclasses import dataclass, replace

_HERE = pathlib.Path(__file__).resolve().parent


def _load(name):
    f = _HERE / name
    return json.loads(f.read_text()) if f.exists() else None


RADIO = _load("radio_duty.json")     # from radio_duty.py (BabbleSim)
CPU = _load("cpu_cycles.json")       # from cpu_cycles.py (Cortex-M33 emulation)

SOURCES = {
    "as7058_ppg": "AS7058 datasheet DS001077 v2-00 Table 5: PPG 25 Hz, 10 mA LED, "
                  "58 us: IVDD 17 uA, ILED 15 uA; 117 us: IVDD 28 uA, ILED 29 uA",
    "as7058_ecg": "AS7058 datasheet Table 5: ECG 400 Hz 0.66 mA; power-down ~2 uA total",
    "nrf54lm20b": "Nordic nRF54LM20B product page: sleep 0.7-4.3 uA, TX 5.0 mA @0 dBm, "
                  "RX 3.3 mA; DevZone: NPU active ~2.7-3.5 mA",
    "lis2dux12": "ST LIS2DUX12: 2.7 uA @1.6 Hz ULP, 6.2 uA @50 Hz LP",
    "max30208": "ADI MAX30208 datasheet: 67 uA during 15 ms conversion, 0.5 uA standby",
    "cell": "Grepow GRP1606027: 21 mAh, 4.4 V, 1.52 x 6.5 x 27.4 mm",
}

V_BAT = 3.85         # nominal voltage of a 4.4 V cell
V_RAIL = 1.8
BUCK_EFF = 0.85      # assumption: buck efficiency at light load


def rail(i_ua: float) -> float:
    """Convert a 1.8 V rail current to battery-side current."""
    return i_ua * V_RAIL / (V_BAT * BUCK_EFF)


@dataclass
class Scenario:
    name: str
    battery_mah: float = 27.0           # Grepow GRP1607030, 8.0 x 3.0 mm band
    usable_frac: float = 0.80           # ageing + cutoff margin

    # --- PPG, per optical path at 25 Hz (DS) ---
    ppg_ivdd_ua: float = 17.0           # rail side
    ppg_iled_ua: float = 15.0           # LED supply, taken from the battery
    hr_paths: float = 1.0               # simultaneous optical paths for HR
    real_world_factor: float = 2.0      # assumption: finger needs more LED current than DS bench
    day_hours: float = 16.0
    day_hr_duty: float = 1.0            # 1.0 = every beat, all day
    night_rate_mult: float = 4.0        # 100 Hz at night for HRV timing
    night_hr_duty: float = 1.0
    # --- SpO2: red + IR, 117 us integration (DS), two channels ---
    spo2_ivdd_ua: float = 2 * 28.0
    spo2_iled_ua: float = 2 * 29.0
    night_spo2_duty: float = 0.25
    # --- ECG / EDA ---
    ecg_ma: float = 0.66                # DS, 400 Hz
    ecg_checks_per_day: int = 3
    ecg_seconds: float = 30.0
    eda_ua: float = 100.0               # assumption
    eda_duty: float = 0.05              # 3 s every minute
    # --- SoC (nRF54LM20B) ---
    soc_sleep_ua: float = 4.3           # DS upper bound
    cpu_active_ma: float = 2.5          # assumption
    # CPU duty of the HR estimator while PPG runs (SIM: cpu_cycles.json), and the share of
    # day windows with motion (assumption)
    hr_cpu_duty_still: float = CPU["still"]["cpu_duty"] if CPU else 0.003
    hr_cpu_duty_moving: float = CPU["moving"]["cpu_duty"] if CPU else 0.003
    day_moving_frac: float = 0.3
    other_cpu_duty: float = 0.0005      # assumption: BLE host, store, temperature, housekeeping
    wakes_per_s: float = 25.0           # firmware polls the AFE every 40 ms (main.c)
    wake_us: float = 30.0               # assumption: wake, SPI FIFO read, back to sleep
    npu_ma: float = 3.5                 # DevZone upper figure
    npu_ms_per_inference: float = 20.0  # assumption
    inferences_per_day: float = 1440.0  # one per minute for sleep / rhythm models
    # --- BLE (SIM: radio_duty.json; SoC-supply charge, converted with rail()) ---
    adv_interval_s: float = 2.0
    adv_event_uc: float = RADIO["advertising"]["uc_per_event"] if RADIO else 10.0
    conn_event_uc: float = RADIO["streaming"]["uc_per_event"] if RADIO else 1.0
    syncs_per_day: int = 4
    sync_setup_events: float = 40.0     # SIM: connect + pairing check + time set, ~2 s at 50 ms
    bulk_us_per_byte: float = RADIO["bulk"]["us_per_byte"] if RADIO else 4.0
    ble_tx_ma: float = 5.0              # DS, 0 dBm
    record_bytes: float = 12.0          # minute record (docs/ble-protocol.md)
    records_per_day: float = 1440.0
    connected_hours: float = 0.0        # phone left connected (live view)
    conn_interval_s: float = 0.05       # SIM run used 50 ms
    # --- Controller (HID) mode: gyro on, short connection interval ---
    controller_min_per_day: float = 20.0
    controller_ma: float = 0.9          # assumption: gyro 0.4 + BLE 0.3 + CPU/NPU 0.2
    # --- Haptics and halo light ---
    # Rev E3: brushless motor on its own 3.0 V LDO from the cell, so cell current = motor current.
    # INEED spec: 80 mA max running, 150 mA max for the first 190 ms. A double tap is 2 x 250 ms on.
    haptic_ma: float = 80.0
    haptic_start_ma: float = 150.0
    haptic_start_s: float = 0.19
    haptic_starts_per_event: float = 2.0
    haptic_events_per_day: float = 10.0 # coin-motor alerts
    haptic_seconds: float = 0.5
    motor_ldo_off_ua: float = 1.0       # TLV733P shutdown current, datasheet maximum class figure (typ 0.1)
    adv_fast_s_per_day: float = 0.0     # seconds a day spent in 30-60 ms fast advertising (30 s per disconnect)
    adv_fast_interval_s: float = 0.045
    halo_ma: float = 2.0                # assumption (battery side)
    halo_events_per_day: float = 30.0
    halo_seconds: float = 2.0
    # --- Always-on support ---
    accel_ua: float = 4.5               # LIS2DUX12 ~25 Hz, interpolated from DS
    temp_samples_per_min: float = 24.0  # rev E3: both sensors every 5 s for the over-temperature watch
    flash_ua: float = 2.0               # assumption
    misc_ua: float = 10.0               # flash logging, cell protection, self-discharge
    pmic_iq_ua: float = 1.5             # assumption
    afe_powerdown_ua: float = 2.0       # DS
    nfc_charger_iq_ua: float = 0.1      # PTX30W shipping mode (DS); standby is 18-39 uA
    # --- ECO-4 temperature cut-off (13 Dec 2026): U15 S-5844A IDD max 0.5 uA (ABLIC rev 2.7 table 10),
    # Q12 CSD13380F3 gate leakage and R17 pull-up carry no current while the switch is cold.
    tco_ua: float = 0.5


def breakdown(s: Scenario) -> dict:
    night = 24 - s.day_hours
    path = (rail(s.ppg_ivdd_ua) + s.ppg_iled_ua) * s.hr_paths * s.real_world_factor
    hr_day = path * s.day_hours * s.day_hr_duty / 24
    hr_night = path * s.night_rate_mult * night * s.night_hr_duty / 24
    spo2 = (rail(s.spo2_ivdd_ua) + s.spo2_iled_ua) * s.real_world_factor \
        * night * s.night_spo2_duty / 24
    ecg = rail(s.ecg_ma * 1000) * s.ecg_checks_per_day * s.ecg_seconds / 86400
    eda = rail(s.eda_ua) * s.eda_duty
    ppg_frac = (s.day_hours * s.day_hr_duty + night * s.night_hr_duty) / 24
    day_frac = s.day_hours * s.day_hr_duty / 24
    hr_duty = (ppg_frac - day_frac) * s.hr_cpu_duty_still + day_frac * (
        (1 - s.day_moving_frac) * s.hr_cpu_duty_still + s.day_moving_frac * s.hr_cpu_duty_moving)
    wake_duty = s.wakes_per_s * s.wake_us * 1e-6 * ppg_frac
    soc = rail(s.soc_sleep_ua + s.cpu_active_ma * 1000 * (hr_duty + wake_duty + s.other_cpu_duty))
    npu = rail(s.npu_ma * 1000) * s.npu_ms_per_inference / 1000 * s.inferences_per_day / 86400
    adv = rail(s.adv_event_uc / s.adv_interval_s) * (1 - s.connected_hours / 24)
    sync_uc = s.syncs_per_day * s.sync_setup_events * s.conn_event_uc \
        + s.records_per_day * s.record_bytes * s.bulk_us_per_byte * s.ble_tx_ma / 1000
    sync = rail(sync_uc / 86400)
    live = rail(s.conn_event_uc / s.conn_interval_s) * s.connected_hours / 24
    ctrl = rail(s.controller_ma * 1000) * s.controller_min_per_day * 60 / 86400
    haptic = (s.haptic_ma * s.haptic_seconds + (s.haptic_start_ma - s.haptic_ma) * s.haptic_start_s
              * s.haptic_starts_per_event) * 1000 * s.haptic_events_per_day / 86400 + s.motor_ldo_off_ua
    adv += rail(s.adv_event_uc / s.adv_fast_interval_s) * s.adv_fast_s_per_day / 86400
    halo = s.halo_ma * 1000 * s.halo_events_per_day * s.halo_seconds / 86400
    temp = rail(67 * 0.015 * s.temp_samples_per_min / 60 + 1.0)
    return {
        "Heart rate, day": hr_day,
        "Heart rate + HRV, night": hr_night,
        "SpO2": spo2,
        "ECG spot checks": ecg,
        "EDA (stress)": eda,
        "SoC sleep + CPU": soc,
        "On-ring inference (NPU)": npu,
        "BLE advertising + sync": adv + sync,
        "Phone connected (live view)": live,
        "Controller mode": ctrl,
        "Haptics": haptic,
        "Halo light": halo,
        "Accelerometer": rail(s.accel_ua),
        "Skin temperature x2": temp,
        "Flash, PMIC, AFE and charger standby":
            rail(s.flash_ua) + s.pmic_iq_ua + rail(s.afe_powerdown_ua) + s.nfc_charger_iq_ua,
        "Logging, protection, self-discharge": s.misc_ua,
        "Temperature cut-off U15 (ECO-4)": s.tco_ua,
    }


def days(s: Scenario) -> tuple[float, float]:
    total = sum(breakdown(s).values())
    return total, s.battery_mah * s.usable_frac * 1000 / total / 24


# Rev E3: charging stops at 4.30 V instead of the cell's 4.35 V until the maker confirms the cell
# (firmware/lib/ring_power.h). Assumed cost: 5 % of capacity, taken off usable_frac (0.80 -> 0.76).
EVERY_BEAT = Scenario("Every beat, 27 mAh, 10 alerts", usable_frac=0.76, adv_fast_s_per_day=4 * 30)
BALANCED = dict(day_hr_duty=0.2)
ENDURANCE = dict(day_hr_duty=0.1, night_hr_duty=0.5, night_spo2_duty=0.1,
                 controller_min_per_day=0, adv_interval_s=4)
SCENARIOS = [
    EVERY_BEAT,
    replace(EVERY_BEAT, name="Balanced (day HR 1 min in 5), 27 mAh, 10 alerts", **BALANCED),
    replace(EVERY_BEAT, name="Endurance, 27 mAh, 10 alerts", **ENDURANCE),
    replace(EVERY_BEAT, name="Every beat, no alerts", haptic_events_per_day=0),
    replace(EVERY_BEAT, name="Every beat, 30 alerts", haptic_events_per_day=30),
    replace(EVERY_BEAT, name="Every beat, optical margin 3x", real_world_factor=3.0),
    replace(EVERY_BEAT, name="Every beat, PTX30W left in standby (18 uA)",
            nfc_charger_iq_ua=18.0),
    replace(EVERY_BEAT, name="Every beat, 19 mAh cell (GRP1507025, sizes 7-8)", battery_mah=19),
    replace(EVERY_BEAT, name="Balanced, 19 mAh cell", battery_mah=19, **BALANCED),
    replace(EVERY_BEAT, name="Endurance, 19 mAh cell", battery_mah=19, **ENDURANCE),
    replace(EVERY_BEAT, name="Every beat, advertising never slows (E2 firmware)", adv_interval_s=0.045),
    replace(EVERY_BEAT, name="Stress: 3x optics, PTX30W standby 39 uA, 30 alerts, 27 mAh", real_world_factor=3.0,
            nfc_charger_iq_ua=39.0, haptic_events_per_day=30),
    replace(EVERY_BEAT, name="Stress, 19 mAh", real_world_factor=3.0, nfc_charger_iq_ua=39.0,
            haptic_events_per_day=30, battery_mah=19),
    replace(EVERY_BEAT, name="Aged cell (70 % capacity), every beat, 27 mAh", usable_frac=0.76 * 0.7),
    replace(EVERY_BEAT, name="Every beat, all-day motion (60% of day windows)", day_moving_frac=0.6),
    replace(EVERY_BEAT, name="Every beat, phone connected 2 h/day at 50 ms", connected_hours=2),
    replace(EVERY_BEAT, name="Every beat, phone connected 24 h at 50 ms", connected_hours=24),
    replace(EVERY_BEAT, name="Every beat, phone connected 24 h at 1 s", connected_hours=24,
            conn_interval_s=1.0),
    replace(EVERY_BEAT, name="Every beat, AFE FIFO watermark (1 wake/s)", wakes_per_s=1.0),
    # production firmware: HID over GATT. A host (PC, phone) may reconnect and hold the link at a short interval.
    replace(EVERY_BEAT, name="Every beat, HID host connected 24 h at 15 ms", connected_hours=24,
            conn_interval_s=0.015),
    replace(EVERY_BEAT, name="Every beat, HID host connected 8 h at 30 ms", connected_hours=8,
            conn_interval_s=0.030),
]

if __name__ == "__main__":
    print("Simulated inputs:", "radio_duty.json" if RADIO else "radio MISSING (defaults)", "/",
          "cpu_cycles.json" if CPU else "cpu MISSING (defaults)")
    print("Breakdown, 'Every beat' scenario (battery-side uA):")
    for k, v in sorted(breakdown(EVERY_BEAT).items(), key=lambda kv: -kv[1]):
        print(f"  {k:40s} {v:6.1f}")
    print()
    print(f"{'Scenario':56s} {'avg uA':>7s} {'days':>6s}")
    for s in SCENARIOS:
        t, d = days(s)
        print(f"{s.name:56s} {t:7.1f} {d:6.1f}")
    t, _ = days(SCENARIOS[1])
    # rev E3 charge current: 13.5 mA on the dock pins (0.5C on 27 mAh)
    mah_10min = 13.5 * 10 / 60
    print(f"\n10 min at 13.5 mA adds {mah_10min:.2f} mAh = "
          f"{mah_10min * 1000 / t / 24:.1f} days in the Balanced profile")
