#!/usr/bin/env python3
"""Rev E3 battery, motor and charging margins with tolerances (Monte Carlo + corner tables).

Everything here is calculation from datasheet limits and stated assumptions. Nothing was measured.
Cell data (internal resistance, pulse rating, charge limits) is NOT vendor confirmed: Grepow's
specification for the GRP1607030 is not public. The assumed ranges are in ASSUME below and every
result that depends on them is marked "assumed cell".

Sections
  1. Protector trip current (BQ29704 + 2 x CSD17483F4) against the real loads of rev E3.
  2. Motor start from the cell through U14: voltage at the motor, cell sag, PMIC power-fail margin.
  3. Faults that never trip the protector: power, duration, energy, rough temperature rise.
  4. Charging: currents and voltages of both chargers against the cell and the protector.

    python3 sim/e3/power_safety.py        -> sim/e3/power_safety.json, power_safety.md
"""
import json
from pathlib import Path

import numpy as np

rng = np.random.default_rng(20261212)
N = 400_000
HERE = Path(__file__).resolve().parent

ASSUME = dict(
    cell_mAh=27.0, cell_r_new=(0.8, 1.5), cell_r_aged=(2.0, 4.0), cold_factor_0C=2.5,
    cell_note="GRP1607030 27 mAh 4.35 V; internal resistance, pulse and charge limits not vendor confirmed",
    motor_run_mA=80.0, motor_start_mA=150.0, motor_start_ms=190.0, motor_vmin_run=2.7, motor_vstart=2.5,
    motor_note="INEED C0620BLDCL27 specification maxima; typical values not published",
    ldo_vout=(2.958, 3.042), ldo_dropout_ohm=(0.45, 0.87), ldo_ilim_mA=(360, 700), ldo_short_mA=170,
    ldo_note="TI TLV73330P: +-1.4 % over temperature, dropout 260 mV max / 135 mV typ at 300 mA",
    feed_ohm=0.132, feed_note="pi_check: 19.8 mV at 150 mA from U14 to the motor pad",
    vbat_path_ohm=0.048, vbat_note="pi_check: 12.0 mV at 250 mA from the tab to U14 and PMIC",
    pmic_pof_V=2.8,   # nPM13xx VSYSPOF default: 2.7 V in the newer nPM1300 sheet, 2.8 V in the older one; worst taken (13 Dec 2026)
    pmic_vsys_dc_max_mA=100.0, pmic_ibatlim_typ_mA=210.0,
    system_mA=dict(radio=8.0, soc=5.0, halo=45.0, led_pulse=60.0),
    rth_air_K_per_W=60.0, rth_finger_K_per_W=(12.0, 25.0),
    rth_note="whole-ring average from sim/thermal/ring_thermal.py (114 mW -> +6.9 K in still air); "
             "finger value is an estimate from the same model's inner-face coefficient; a local fault is hotter",
)

OCV = np.array([[0, 3.00], [5, 3.45], [10, 3.62], [20, 3.72], [40, 3.80], [60, 3.92], [80, 4.10], [100, 4.33]])


def ocv(soc):
    return np.interp(soc, OCV[:, 0], OCV[:, 1])


def protector(n=N):
    """Same model as sim/faults/protection_mc.py."""
    vocd = rng.uniform(0.110, 0.140, n)
    vgs = rng.uniform(3.0, 4.35, n)
    f = (vgs - 2.5) / 2.0
    typ = 0.240 + (0.200 - 0.240) * f
    mx = 0.310 + (0.260 - 0.310) * f
    r25 = rng.triangular(0.8 * typ, typ, mx)
    temp = rng.uniform(0.0, 60.0, n)
    rds = r25 * (1 + 0.0035 * (temp - 25))
    return vocd / (2 * rds), 2 * rds


def pct(a, q):
    return float(np.percentile(a, q))


out = dict(assumptions=ASSUME)
md = ["# Rev E3 battery, motor and charging margins", "",
      "Calculated, not measured. Cell values are assumed (no vendor data). Script: `sim/e3/power_safety.py`.", ""]

# ------------------------------------------------------------------------------------------------
# 1. protector trip current against loads
# ------------------------------------------------------------------------------------------------
i_trip, r_pair = protector()
S = ASSUME["system_mA"]
loads = {
    "idle + radio": S["radio"] + S["soc"],
    "motor run 80 mA + radio (LEDs held off)": 80 + S["radio"] + S["soc"],
    "motor start 150 mA + radio (LEDs held off)": 150 + S["radio"] + S["soc"],
    "motor start 150 mA + radio + halo (no interlock)": 150 + S["radio"] + S["soc"] + S["halo"],
    "motor start 120 mA (assumed typical) + radio": 120 + S["radio"] + S["soc"],
    "PMIC at its 100 mA VSYS maximum, no motor": 100.0,
}
rows = []
for name, ma in loads.items():
    p = float(np.mean(i_trip * 1e3 < ma))
    rows.append(dict(load=name, mA=ma, margin_to_min_mA=float(i_trip.min() * 1e3 - ma), share_of_units_that_trip=p))
out["protector"] = dict(trip_min_mA=float(i_trip.min() * 1e3), trip_p01_mA=pct(i_trip, 0.1) * 1e3,
                        trip_median_mA=float(np.median(i_trip) * 1e3), trip_max_mA=float(i_trip.max() * 1e3),
                        delay_ms=(6.4, 9.6), loads=rows)
md += ["## 1. Protector trip current against real loads", "",
       f"Trip current over {N} samples (threshold 110-140 mV, FET pair resistance with gate voltage 3.0-4.35 V, "
       f"part spread and 0-60 C): min {i_trip.min()*1e3:.0f} mA, 0.1 % {pct(i_trip,0.1)*1e3:.0f} mA, "
       f"median {np.median(i_trip)*1e3:.0f} mA, max {i_trip.max()*1e3:.0f} mA. Delay 8 ms +-20 %.", "",
       "| Load lasting longer than 8 ms | mA | Margin to the lowest trip | Share of corner samples that trip |",
       "|---|---|---|---|"]
for r in rows:
    md.append(f"| {r['load']} | {r['mA']:.0f} | {r['margin_to_min_mA']:+.0f} mA | {100*r['share_of_units_that_trip']:.3f} % |")
md += ["", f"Reading: with the LEDs held off, a motor start at the specification maximum leaves {rows[2]['margin_to_min_mA']:.0f} mA to the "
       "lowest corner. Without the interlock a share of worst-corner units would trip. The firmware interlock "
       "(no halo, no optical measurement while the motor starts) is therefore a requirement, and the real start "
       "current must be measured on samples.", ""]

# ------------------------------------------------------------------------------------------------
# 2. motor start from the cell
# ------------------------------------------------------------------------------------------------
cases = []
for age, rr in (("new", ASSUME["cell_r_new"]), ("aged", ASSUME["cell_r_aged"])):
    for tname, tf in (("25 C", 1.0), ("0 C", ASSUME["cold_factor_0C"])):
        for soc in (100, 50, 20, 10, 5):
            rc = rng.uniform(rr[0], rr[1], 20000) * tf
            rf = protector(20000)[1]
            i_m = ASSUME["motor_start_mA"] / 1e3
            i_sys = (S["radio"] + S["soc"]) / 1e3
            v_cell = ocv(soc) - (i_m + i_sys) * (rc + rf + ASSUME["vbat_path_ohm"])
            rdo = rng.uniform(*ASSUME["ldo_dropout_ohm"], 20000)
            vreg = rng.uniform(*ASSUME["ldo_vout"], 20000)
            v_mot = np.minimum(vreg, v_cell - i_m * rdo) - i_m * ASSUME["feed_ohm"]
            cases.append(dict(cell=age, temp=tname, soc=soc, ocv=float(ocv(soc)),
                              vcell_min=float(v_cell.min()), vmotor_min=float(v_mot.min()),
                              motor_ok=bool(v_mot.min() >= ASSUME["motor_vmin_run"]),
                              starts=bool(v_mot.min() >= ASSUME["motor_vstart"]),
                              pmic_ok=bool(v_cell.min() >= ASSUME["pmic_pof_V"] + 0.1)))
out["motor_start"] = cases
md += ["## 2. Motor start from the cell through U14 (assumed cell)", "",
       "150 mA motor start plus 13 mA system. Minimum over the tolerance spread. The motor needs 2.5 V to start "
       "and 2.7 V to stay inside its operating range; the PMIC power-fail level is taken as 2.8 V on VSYS (worst nPM13xx default; a 0.1 V margin is asked).", "",
       "| Cell | Temp | SoC | OCV | Cell terminal min | Motor min | Motor >= 2.7 V | Starts (>= 2.5 V) | PMIC margin |",
       "|---|---|---|---|---|---|---|---|---|"]
for c in cases:
    md.append(f"| {c['cell']} | {c['temp']} | {c['soc']} % | {c['ocv']:.2f} | {c['vcell_min']:.2f} V | {c['vmotor_min']:.2f} V | "
              f"{'yes' if c['motor_ok'] else 'NO'} | {'yes' if c['starts'] else 'NO'} | {'ok' if c['pmic_ok'] else 'NO'} |")
# firmware gate: lowest rested cell voltage at which every tolerance sample keeps the PMIC alive
gate = {}
for age, rr in (("new", ASSUME["cell_r_new"]), ("aged", ASSUME["cell_r_aged"])):
    for tname, tf in (("25 C", 1.0), ("0 C", ASSUME["cold_factor_0C"])):
        r_tot = rr[1] * tf + protector(20000)[1].max() + ASSUME["vbat_path_ohm"]
        need = max(ASSUME["pmic_pof_V"] + 0.1 + 0.163 * r_tot,
                   ASSUME["motor_vstart"] + 0.15 * ASSUME["feed_ohm"] + 0.15 * ASSUME["ldo_dropout_ohm"][1] + 0.163 * r_tot)
        gate[f"{age} {tname}"] = round(float(need), 2)
out["haptic_gate_rested_V"] = gate
md += ["", "Lowest rested cell voltage at which the worst tolerance sample still keeps the PMIC 0.1 V above its "
       "power-fail level and gives the motor 2.5 V: " + ", ".join(f"{k}: {v:.2f} V" for k, v in gate.items()) + ".",
       "Firmware rule derived from this: measure the cell voltage first; no haptic below 3.70 V rested (was 3.60 V until 13 Dec 2026), and below "
       "10 C the gate rises to 3.90 V. An aged cold cell cannot start the motor safely at any charge level in this "
       "model; firmware skips the alert and reports it. These gates move when the real cell resistance is known.", ""]

# ------------------------------------------------------------------------------------------------
# 3. faults below the protector threshold
# ------------------------------------------------------------------------------------------------
frows = []
cap_C = ASSUME["cell_mAh"] * 3.6            # coulombs
for rfault in (2, 5, 10, 15, 22, 33, 47, 100, 220):
    rc = rng.uniform(ASSUME["cell_r_new"][0], ASSUME["cell_r_aged"][1], N)
    v0 = rng.uniform(3.6, 4.35, N)
    i = v0 / (rfault + rc + r_pair + ASSUME["vbat_path_ohm"])
    trips = i > i_trip
    p_fault = i ** 2 * rfault
    stay = ~trips
    if stay.any():
        pmax = float(p_fault[stay].max()); imax = float(i[stay].max())
        t_min = cap_C / imax / 60.0
        e_J = float((ASSUME["cell_mAh"] * 3.6 * 3.7) * rfault / (rfault + rc[stay].mean() + r_pair[stay].mean()))
    else:
        pmax = imax = t_min = e_J = 0.0
    frows.append(dict(r_fault=rfault, share_not_tripping=float(stay.mean()), i_max_mA=imax * 1e3, p_fault_max_W=pmax,
                      minutes_to_empty_at_imax=t_min, energy_in_fault_J=e_J,
                      dT_air_K=pmax * ASSUME["rth_air_K_per_W"],
                      dT_finger_K=(pmax * ASSUME["rth_finger_K_per_W"][0], pmax * ASSUME["rth_finger_K_per_W"][1])))
out["sub_threshold_faults"] = frows
md += ["## 3. Resistive faults on VBAT that the protector does not interrupt (assumed cell)", "",
       "A resistance from VBAT to ground after the protection FETs (cracked capacitor, contamination, damaged "
       "part). The protector only sees the FET voltage, so anything below its trip current continues until the "
       "cell reaches the 2.5 V under-voltage cut-off. Full cell: 27 mAh, about 360 J.", "",
       "| Fault | Share of samples that never trip | Highest current | Highest power in the fault | Shortest time to empty | Energy into the fault | Ring average rise in air | Ring average rise on a finger |",
       "|---|---|---|---|---|---|---|---|"]
for r in frows:
    md.append(f"| {r['r_fault']} ohm | {100*r['share_not_tripping']:.1f} % | {r['i_max_mA']:.0f} mA | {r['p_fault_max_W']:.2f} W | "
              f"{r['minutes_to_empty_at_imax']:.0f} min | {r['energy_in_fault_J']:.0f} J | +{r['dT_air_K']:.0f} K | "
              f"+{r['dT_finger_K'][0]:.0f} to +{r['dT_finger_K'][1]:.0f} K |")
worst = max(frows, key=lambda r: r["p_fault_max_W"])
out["sub_threshold_worst"] = worst
md += ["", f"Worst case in this sweep: {worst['r_fault']} ohm, up to {worst['p_fault_max_W']:.2f} W for at least "
       f"{worst['minutes_to_empty_at_imax']:.0f} minutes. The earlier 15 ohm / 0.98 W case is confirmed as a member of this "
       "family. It cannot be closed by choosing another threshold: legitimate loads reach 163 mA and the trip "
       f"spread starts at {i_trip.min()*1e3:.0f} mA. The temperature columns are whole-ring averages from the existing thermal "
       "model; the fault site itself is hotter. A ring on a finger above 43 C for minutes is a burn hazard.",
       "", "What reduces the risk (probability, not consequence): the parts on VBAT after the FETs are few "
       "(PMIC, U13, U14, C15, C53, R10, R15); C15 and C53 should be flexible-termination types; conformal coating "
       "or underfill over the tab zone; incoming inspection. What it does not change: wearable use waits "
       "until the cell maker's data and a destructive test on sacrificial units exist.", ""]

# ------------------------------------------------------------------------------------------------
# 4. charging
# ------------------------------------------------------------------------------------------------
C = ASSUME["cell_mAh"]
chg = dict(
    npm1304=dict(range_mA=(4.0, 100.0), step_mA=0.5, chosen_mA=13.5, chosen_C=13.5 / C,
                 vterm_options="3.50-3.65 V and 4.00-4.65 V in 50 mV steps", chosen_vterm=4.30,
                 vterm_tol_pct=0.5, ntc="10 k B3380 at the PMIC (TH10)",
                 jeita_firmware=dict(cold_stop_C=5, cool_C=15, warm_C=40, hot_stop_C=45)),
    ptx30w=dict(default_ichg_mA=6.0, tol_pct=50, vterm_default=4.18, hot_stop_C=54, cold_stop_C=2,
                note="OEM parameters are one-time programmable; leave the defaults for the first build"),
)
i_both = chg["npm1304"]["chosen_mA"] + chg["ptx30w"]["default_ichg_mA"] * 1.5
chg["both_chargers_mA"] = i_both
chg["both_chargers_C"] = i_both / C
occ = 0.100 / r_pair            # BQ29704 charge over-current -100 mV typ
chg["protector_charge_overcurrent_mA"] = (float(occ.min() * 1e3), float(occ.max() * 1e3))
chg["ovp_V"] = (4.375, 4.475)
chg["margin_vterm_to_ovp_mV"] = (4.375 - 4.30 * 1.005) * 1e3
out["charging"] = chg
md += ["## 4. Charging", "",
       "| Item | Value | Basis |", "|---|---|---|",
       f"| nPM1304 charge current (firmware) | {chg['npm1304']['chosen_mA']} mA = {chg['npm1304']['chosen_C']:.2f} C | "
       "0.5 C is a common standard-charge figure for small LiCoO2 pouch cells; not vendor confirmed |",
       f"| nPM1304 termination voltage (firmware) | {chg['npm1304']['chosen_vterm']:.2f} V | 50 mV under the 4.35 V rating until Grepow confirms it |",
       f"| PTX30W charge current (factory default) | 6 mA +-50 % = 3 to 9 mA | Renesas datasheet defaults |",
       f"| PTX30W termination (factory default) | 4.18 V | Renesas datasheet defaults |",
       f"| Both chargers at once, worst case | {i_both:.1f} mA = {i_both/C:.2f} C | sum; stays under 1 C without any interlock |",
       f"| Protector charge over-current | {occ.min()*1e3:.0f} to {occ.max()*1e3:.0f} mA | 100 mV across the FET pair: no useful limit for a 27 mAh cell |",
       f"| Protector over-voltage | 4.375 to 4.475 V | BQ29704 4.425 V +-50 mV; margin to the 4.30 V setting {chg['margin_vterm_to_ovp_mV']:.0f} mV |",
       "| Charge temperature window (firmware, nPM1304) | stop below 5 C and above 45 C, half current below 15 C, termination lowered to 4.10 V above 40 C | "
       "thermistor sits at the PMIC, 13 mm from the cell: the cold limits are raised by 5 K for the offset (to be confirmed by measurement) |",
       "", "The hardware limit on charge current is only the charger setting. A firmware fault that writes a high "
       "current to the nPM1304 (up to 100 mA = 3.7 C) is not stopped by the protector. Firmware therefore writes "
       "the charge current from one constant, reads it back, and disables charging if the read-back differs.", ""]

(HERE / "power_safety.json").write_text(json.dumps(out, indent=1))
(HERE / "power_safety.md").write_text("\n".join(md) + "\n")
print("\n".join(md))
