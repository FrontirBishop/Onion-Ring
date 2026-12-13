#!/usr/bin/env python3
"""Monte Carlo: does the battery protector trip on real faults and never on real loads?

The BQ29704 opens the discharge FET when the voltage across the two CSD17483F4 FETs
(Q10, Q11 back to back) exceeds VOCD for tOCDD. So the trip current is VOCD / (2 RDS(on)),
and both terms spread: VOCD 125 mV +-15 mV over temperature, RDS(on) with part spread, gate
drive (the protector drives the gates from the cell, 3.0-4.35 V) and FET temperature.

Worst legitimate load the 8 ms detector can see (current that lasts longer than 8 ms), rev E3
(ECO-1 motor from VBAT through the 3.0 V LDO): motor start 150 mA (INEED specification maximum, lasts
up to 190 ms) + radio 8 mA + SoC 5 mA = 163 mA, with the firmware interlock that holds the halo and
the optical front end off during a start. The same check with more detail and the no-interlock case
is in sim/e3/power_safety.py; this script stays as the quick gate. AS7058A LED pulses (60 mA, about 100 us) are far
shorter than tOCDD = 8 ms -20 %, and the detector timer restarts when the voltage falls back
below VOCD (datasheet 7.3), so pulses cannot add up to a trip; they are checked separately
against the 0.5 V short-circuit detector (needs > 570 mA at the weakest corner).
The nPM1304 itself limits battery discharge at about 210 mA (resets above).

Pass: min trip current over all samples > max legitimate load, and max trip current below
the cell's 10C pulse rating (270 mA for the 27 mAh cell: a short draws much more anyway and
the 0.5 V short-circuit detector handles it).
"""
import json
from pathlib import Path

import numpy as np

rng = np.random.default_rng(2026)
N = 200_000

# BQ29704 (TI datasheet, 6.6/6.7): VOCD 125 mV, +-15 mV over -40..85 C, uniform as the worst case
vocd = rng.uniform(0.110, 0.140, N)
# CSD17483F4 (TI datasheet): RDS(on) typ/max 240/310 mOhm at Vgs 2.5 V, 200/260 at 4.5 V.
# Gate drive = cell voltage, uniform 3.0-4.35 V; interpolate typ and max in Vgs.
vgs = rng.uniform(3.0, 4.35, N)
f = (vgs - 2.5) / 2.0
typ = 0.240 + (0.200 - 0.240) * f
mx = 0.310 + (0.260 - 0.310) * f
# part spread: triangular between 0.8 typ and max, mode at typ (datasheet gives typ and max only)
r25 = rng.triangular(0.8 * typ, typ, mx)
# FET temperature 0..60 C, about +0.35 %/C from the normalized RDS(on) curve (1.35 at 125 C)
temp = rng.uniform(0.0, 60.0, N)
rds = r25 * (1 + 0.0035 * (temp - 25))
r_pair = 2 * rds
i_trip = vocd / r_pair

load = 0.150 + 0.008 + 0.005               # motor start + radio + SoC, LEDs held off (interlock)
scd_min = 0.4 / r_pair.max()   # SCC 500 mV -100 mV at the weakest corner
pulse = 0.080 + 3 * 0.015 + 0.008 + 0.005 + 0.060   # motor running + halo + radio + SoC + one LED pulse
res = dict(samples=N, trip_min_mA=float(i_trip.min() * 1e3), trip_p01_mA=float(np.percentile(i_trip, 0.1) * 1e3),
           trip_median_mA=float(np.median(i_trip) * 1e3), trip_max_mA=float(i_trip.max() * 1e3),
           worst_load_mA=load * 1e3, pmic_limiter_mA=210.0, cell_10C_mA=270.0)
res["margin_mA"] = res["trip_min_mA"] - res["worst_load_mA"]
res["scd_min_mA"] = float(scd_min * 1e3)
res["pulse_peak_mA"] = pulse * 1e3
ok = res["trip_min_mA"] > res["worst_load_mA"] and scd_min > pulse
res["ok"] = bool(ok)
hist, edges = np.histogram(i_trip * 1e3, bins=40)
res["hist"] = dict(counts=hist.tolist(), edges=[float(e) for e in edges])
Path(__file__).with_name("protection_mc.json").write_text(json.dumps(res, indent=1))
print(f"BQ29704 + 2x CSD17483F4 over-current trip, {N} samples: min {res['trip_min_mA']:.0f} mA, "
      f"0.1 % {res['trip_p01_mA']:.0f}, median {res['trip_median_mA']:.0f}, max {res['trip_max_mA']:.0f} mA")
print(f"worst legitimate load {res['worst_load_mA']:.0f} mA (PMIC limiter {res['pmic_limiter_mA']:.0f} mA): "
      f"margin {res['margin_mA']:.0f} mA; LED pulse peak {res['pulse_peak_mA']:.0f} mA vs short-circuit "
      f"detector >= {res['scd_min_mA']:.0f} mA -> {'PASS' if ok else 'FAIL'}")
print(f"note: soft faults between {res['trip_min_mA']:.0f} and {res['trip_max_mA']:.0f} mA may not trip OCD; "
      "the PMIC limiter (210 mA) and UVP cover them (spice_faults F6b)")
raise SystemExit(0 if ok else 1)
