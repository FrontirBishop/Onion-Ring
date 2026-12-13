"""Validate the ring heart-rate algorithm on HealthRing (RingDatasetV2.1, Zenodo 18426864, CC BY 4.0).

HealthRing records finger PPG (IR/red) and a 3-axis accelerometer at 100 Hz from two research
rings (ring1 reflective, ring2 transmissive) on 54 adults, with a clinical finger oximeter as
the heart-rate reference, during sitting, talking, head shaking, standing, walking in place,
deep squats and low-oxygen breathing. Some windows also carry the reading of a Samsung Galaxy
Ring and an Oura Gen 3 worn at the same time, so the same windows score the commercial rings.

Each 30 s window is resampled to the ring's 25 Hz, the accelerometer is scaled so the file's
median magnitude is 1 g, and the algorithm's estimates in the window are reduced to their
median. Windows with a broken sample rate (< 95 Hz) or no reference are skipped. A window where the ring
has no usable signal (flat PPG) counts as "no reading" and is left out of the error figures,
and out of the commercial comparison.

    python3 -I tools/healthring_to_npz.py RAW_DIR NPZ_DIR      # once, safe pickle conversion
    python3 tools/validate_healthring.py NPZ_DIR [--impl python|c] [--ring ring1|ring2|all]
"""
import argparse
import collections
import pathlib
import sys

import numpy as np
from scipy.signal import resample

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from algorithms.hr import estimate_hr  # noqa: E402

FS = 25.0


def windows(npz_dir, ring):
    for f in sorted(pathlib.Path(npz_dir).glob("*.npz")):
        if ring != "all" and ring not in f.name:
            continue
        d = np.load(f, allow_pickle=True)
        acc = [np.column_stack([d["ax"][i], d["ay"][i], d["az"][i]]) for i in range(len(d["ax"]))]
        g = np.median([np.median(np.linalg.norm(a, axis=1)) for a in acc if len(a)])
        for i in range(len(d["fs"])):
            fs, ref = float(d["fs"][i]), float(d["hr"][i])
            if not (fs >= 95 and np.isfinite(ref) and 30 < ref < 220) or len(d["ir"][i]) < 20 * fs:
                continue
            n25 = int(round(len(d["ir"][i]) / fs * FS))
            ppg = resample(np.asarray(d["ir"][i], float) - np.mean(d["ir"][i]), n25)
            a = resample(acc[i] / g, n25, axis=0)
            yield dict(file=f.name, label=str(d["label"][i]), ref=ref, ppg=ppg, acc=a,
                       samsung=float(d["samsung_hr"][i]), oura=float(d["oura_hr"][i]))


def estimate(w, impl):
    if impl == "c":
        from firmware.lib import ringlib
        t, hr, _, _ = ringlib.estimate_hr(w["ppg"], w["acc"])
    else:
        t, hr, _ = estimate_hr(w["ppg"], FS, accel=w["acc"], fs_accel=FS)
    hr = np.asarray(hr)
    hr = hr[len(hr) // 3:]
    hr = hr[np.isfinite(hr) & (hr > 0)]
    return float(np.median(hr)) if len(hr) else np.nan   # nan: ring reports no reading


def summary(name, e):
    e = np.asarray(e, float)
    gaps = int(np.sum(~np.isfinite(e)))
    e = e[np.isfinite(e)]
    if not len(e):
        return f"{name:14} n=0"
    return (f"{name:14} n={len(e):5d}  no reading {gaps:3d}  MAE {e.mean():5.2f}  median {np.median(e):5.2f}  "
            f"<=5 bpm {100 * np.mean(e <= 5):5.1f}%  <=10 bpm {100 * np.mean(e <= 10):5.1f}%")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("npz_dir")
    ap.add_argument("--impl", choices=["python", "c"], default="python")
    ap.add_argument("--ring", choices=["ring1", "ring2", "all"], default="all")
    args = ap.parse_args()
    by_label = collections.defaultdict(list)
    ours_s, sams, ours_o, oura = [], [], [], []
    allerr = []
    for w in windows(args.npz_dir, args.ring):
        err = abs(estimate(w, args.impl) - w["ref"])
        allerr.append(err)
        by_label[w["label"]].append(err)
        if not np.isfinite(err):          # compare commercial rings only where we report
            continue
        if np.isfinite(w["samsung"]) and w["samsung"] > 0:
            ours_s.append(err)
            sams.append(abs(w["samsung"] - w["ref"]))
        if np.isfinite(w["oura"]) and w["oura"] > 0:
            ours_o.append(err)
            oura.append(abs(w["oura"] - w["ref"]))
    print(f"HealthRing, implementation {args.impl}, rings {args.ring}")
    print(summary("all windows", allerr))
    for lab in sorted(by_label, key=lambda k: -len(by_label[k])):
        print(summary(lab, by_label[lab]))
    print("Same windows as the commercial rings (reference: clinical finger oximeter):")
    print(summary("Onion (S win)", ours_s))
    print(summary("Samsung Ring", sams))
    print(summary("Onion (O win)", ours_o))
    print(summary("Oura Gen 3", oura))


if __name__ == "__main__":
    main()
