# Heart-rate validation on real ring data

The heart-rate estimator is `algorithms/hr.py`. The ring runs a C port of it, `firmware/lib/ring_hr.c`, which is tested against the Python version.

Both are scored on two public datasets. All signals are resampled to the ring's 25 Hz first.

| Dataset | What it is | Script |
|---|---|---|
| BIDMC (PhysioNet) | 53 ICU patients, fingertip PPG at rest, ECG-derived reference | `tools/validate_bidmc.py DATA_DIR [--impl c]` |
| HealthRing RingDatasetV2.1 (Zenodo 18426864, CC BY 4.0) | Two research rings on 54 adults. Activities: sitting, talking, head shaking, standing, walking in place, deep squats, low-oxygen breathing. Reference is a clinical finger oximeter. Some windows also have a Samsung Galaxy Ring and an Oura Gen 3 worn at the same time. | `tools/healthring_to_npz.py` (once), then `tools/validate_healthring.py NPZ_DIR [--impl c]` |

The HealthRing files are pickles. Never load them with `pandas.read_pickle`: unpickling runs code. `tools/healthring_to_npz.py` uses an allow-listed unpickler that only builds numpy and pandas containers. Do not commit either dataset.

## Results (2026-12-10)

Error is the absolute difference from the reference in bpm. One estimate is reported per 30 s HealthRing window: the median of the 8 s estimates in its last two thirds.

### HealthRing, 3,115 windows

| Activity | Windows | MAE before | MAE now (Python) | MAE now (C) | Median now | Within 5 bpm |
|---|---|---|---|---|---|---|
| All | 3,099 | 9.92 | **8.25** | 8.98 | 2.21 | 71% |
| Sitting | 1,658 | 6.19 | 6.06 | 6.90 | 1.80 | 79% |
| Low-oxygen breathing | 732 | 7.83 | 6.56 | 6.90 | 1.74 | 80% |
| Deep squats | 216 | 35.2 | **23.8** | 25.3 | 19.3 | 18% |
| Talking | 113 | 9.41 | 9.30 | 9.64 | 2.34 | 67% |
| Head shaking | 98 | 13.7 | 12.7 | 13.0 | 2.73 | 65% |
| Standing | 84 | 11.0 | 10.7 | 12.5 | 3.77 | 58% |
| Walking in place | 68 | 31.6 | **17.4** | 18.7 | 11.7 | 31% |

Sixteen windows have a flat PPG, for example a ring not touching the skin. The estimator now reports no reading for them instead of 0 bpm. They are counted separately and left out of the error figures.

### Against commercial rings, same windows, same reference

| Ring | Windows | MAE | Median | Within 5 bpm | Within 10 bpm |
|---|---|---|---|---|---|
| Onion (Python) | 400 | **8.72** | **2.00** | **71%** | 78% |
| Onion (C, as on the ring) | 400 | 9.31 | 2.06 | 68% | 77% |
| Oura Gen 3 | 400 | 9.74 | 3.43 | 64% | **79%** |
| Onion (Python) | 303 | 9.42 | **2.07** | **71%** | 78% |
| Onion (C, as on the ring) | 303 | 10.44 | 2.22 | 67% | 76% |
| Samsung Galaxy Ring | 303 | **9.33** | 3.10 | 65% | **84%** |

What this shows:
- On a typical window Onion is closer to the reference than either commercial ring (median 2.0-2.2 bpm against 3.1-3.4).
- Onion has more large misses. Samsung's mean error and share within 10 bpm are better, so Samsung's motion handling is more robust.
- Caveats on the comparison:
  - The commercial rings report through their own apps, with their own averaging and timing, so this is indicative, not a controlled head-to-head.
  - Onion runs on the research rings' optics, not on the v2 optical front end.

### BIDMC (regression check at rest)

| Implementation | MAE | Median | Within 3 bpm |
|---|---|---|---|
| Python | 1.81 | 0.50 | 89% |
| C | 1.95 | 0.46 | 89% |

Unchanged by the motion work.

## What changed for motion

A window counts as moving when the RMS of the 0.6-3.5 Hz band-passed accelerometer exceeds 0.02 g. The old test, the standard deviation of the raw magnitude above 0.05 g, missed most squats and steps.

In a moving window the estimator does three things:
1. Lagged accelerometer regression cleans the PPG, as before.
2. The search floor rises from 36 to 60 /min. Squats and arm swing put their fundamental and first harmonics at 30-60 /min, where they used to win. A heart working through squats is not below 60.
3. Each candidate gains half the power at twice its rate. A pulse wave has a strong second harmonic; a motion peak usually has none at that spot.

The harmonic credit is off at rest. Above 105 /min the second harmonic falls outside the band, so the credit would favour half the true rate; it did on BIDMC records 21 and 40.

Things that were tried and dropped:
- Notching PPG bins where the accelerometer has energy made squats worse (36.7 MAE). Heart rate and squat cadence harmonics overlap too often.
- A 65-70 /min floor scored slightly better on this data, but it was not adopted. That would be tuning to the dataset.

## Motion: where it stands (second pass, 2026-12-10)

### Against the commercial rings in motion

The table covers squats and walking, on the windows where each ring reported. All figures are MAE, bpm.

| Comparison | Windows | Onion | Commercial ring |
|---|---|---|---|
| vs Samsung Galaxy Ring | 58 | 22.2 (median 17.5) | 35.3 (median 36.0) |
| vs Oura Gen 3 | 66 | 24.4 (median 18.2) | 40.8 (median 40.3) |

Both commercial rings mostly fail in these windows. Onion is 13-16 bpm better on mean error.

### tau-Ring

tau-Ring (arXiv 2505.04172, RingTool) turns out to be an earlier release of the same study as HealthRing:
- Same two rings.
- Same activities.
- Same oximeter reference.
- Only one fold is public.

So it adds no new data. Its paper is still a useful benchmark. On motion windows:
- Plain FFT: 39 bpm.
- Peak detection: 21-29 bpm.
- The best deep-learning models (ResNet, InceptionTime, Transformer, Mamba), trained on this data: 16-18.5 bpm.

Onion's 21-24 bpm uses no training.

### Ideas tried this pass

Each idea was tuned on even-numbered subjects and checked on odd-numbered ones. On the tuning half, motion MAE was 23.65 bpm before any change. None of them helped.

| Idea | Motion MAE (tuning half) |
|---|---|
| 16 s window when moving (finer frequency resolution) | 25.2 |
| 12 s window when moving | 24.7 |
| Narrow notches at the cadence harmonics (helped walking, hurt squats) | 23.65 |
| Adding the red channel's spectrum | 24.0 |
| Reporting only high-quality estimates | worse at every threshold: confident peaks in motion are usually wrong ones |

### Why the spectrum runs out

For 55% of the squat and walking windows, the true heart rate is not among the three strongest spectral peaks after motion cancellation. Peak choice alone cannot fix those windows.

The next step that can is a learned model that:
- Uses both wavelengths and the accelerometer.
- Is trained without leakage between subjects.
- Is small enough for the nRF54's NPU.

It needs the firmware to stream red as well as IR, and more motion data than these 284 windows.

## Remaining gap and next steps

Squats and walking are still well short of rest. At 25 Hz with an 8 s window the spectrum cannot separate a heart rate from a motion harmonic within about 7 /min.

Options, in order of expected value:
1. A beat-to-beat time-domain tracker, used when the spectrum is ambiguous.
2. Using the second wavelength (red or green) as a motion reference. Motion moves both wavelengths, while pulse amplitude differs between them.
3. A small learned model, once a training set without leakage between subjects is set up. The tau-Ring set (arXiv 2505.04172) is the next dataset to try.

## Third pass (2026-12-11): learned peak choice

`tools/hr_learned.py` keeps the same front end (25 Hz, 8 s windows, 2 s hop, accelerometer
regression) and replaces "take the strongest peak" with a small gradient-boosted tree model that
scores the six strongest spectral peaks. Its features are things the ring can compute in each
window: the peak's rate, rank and power share in the cleaned IR spectrum, the power at the same
rate in the red spectrum and the IR/red coherence there, the second-harmonic power, accelerometer
power at the rate and at half and twice the rate, the motion level, and the distance from the
previous estimate. The previous estimate now carries across consecutive 30 s windows of a
recording, as it does on a ring that runs all day.

Scoring is 5-fold by subject: no subject is ever in its own training fold, and at test time the
model only sees its own previous estimates, never the reference.

| Activity | Windows | MAE before (2nd pass) | Strongest peak + carried history | **Learned, subject-wise CV** | Median | Within 5 bpm |
|---|---|---|---|---|---|---|
| All | 3,099 | 8.25 | 8.64 | **6.37** | 2.06 | 75% |
| Sitting | 1,658 | 6.06 | 5.46 | **4.79** | 1.76 | 83% |
| Low-oxygen breathing | 732 | 6.56 | 6.73 | **5.56** | 1.79 | 82% |
| Deep squats | 216 | 23.8 | 31.7 | **19.5** | 14.4 | 17% |
| Walking in place | 68 | 17.4 | 25.6 | **11.3** | 7.6 | 34% |
| Head shaking | 98 | 12.7 | 10.9 | **4.15** | 2.02 | 77% |
| Talking | 113 | 9.30 | 8.76 | **6.61** | 1.77 | 73% |
| Standing | 84 | 10.7 | 9.97 | **6.95** | 2.79 | 60% |

Against the commercial rings on the same windows (MAE, bpm):

| Comparison | Windows | Onion (learned) | Commercial ring |
|---|---|---|---|
| vs Samsung Galaxy Ring, all | 303 | **8.65** | 9.33 |
| vs Samsung Galaxy Ring, squats + walking | 58 | **20.6** | 35.3 |
| vs Oura Gen 3, all | 400 | **7.60** | 9.74 |
| vs Oura Gen 3, squats + walking | 66 | **21.0** | 40.8 |

Squats are now at 19.5 bpm, inside the 16-18.5 bpm range the tau-Ring paper reports for deep
networks trained on this data, with 60 small trees instead of a network. Walking dropped from
17.4 to 11.3. The model is exported to C (`firmware/lib/ring_hr_model.h`, 15.4 kB at -Os on the
M33); the firmware still runs the second-pass estimator until the red channel and the feature
code are ported (next step). Results: `docs/hr_learned_results.json`.
