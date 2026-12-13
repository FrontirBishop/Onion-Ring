"""Validate the heart-rate algorithm on the public BIDMC PPG dataset.

BIDMC (PhysioNet, ODC licence) has 53 eight-minute ICU recordings with finger
PPG and ECG at 125 Hz and monitor heart rate at 1 Hz. The PPG is resampled to
the ring's 25 Hz before the algorithm sees it.

    python3 tools/validate_bidmc.py DATA_DIR [--records 53]

Files are downloaded into DATA_DIR if missing. Do not commit them.
"""
import argparse
import csv
import pathlib
import sys
import urllib.request

import numpy as np
from scipy.signal import resample_poly

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from algorithms.hr import estimate_hr  # noqa: E402

BASE = "https://physionet.org/files/bidmc/1.0.0/bidmc_csv/"


def fetch(data_dir: pathlib.Path, name: str) -> pathlib.Path:
    path = data_dir / name
    if not path.exists():
        urllib.request.urlretrieve(BASE + name, path)
    return path


def column(path: pathlib.Path, key: str) -> np.ndarray:
    with open(path, newline="") as fh:
        rows = list(csv.reader(fh))
    idx = [h.strip().upper() for h in rows[0]].index(key)
    out = []
    for r in rows[1:]:
        try:
            out.append(float(r[idx]))
        except (ValueError, IndexError):
            out.append(np.nan)
    return np.array(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir", type=pathlib.Path)
    ap.add_argument("--records", type=int, default=53)
    ap.add_argument("--impl", choices=["python", "c"], default="python",
                    help="python reference, or the firmware C code through ctypes")
    args = ap.parse_args()
    args.data_dir.mkdir(parents=True, exist_ok=True)

    errs, per_record = [], []
    for i in range(1, args.records + 1):
        sig = fetch(args.data_dir, f"bidmc_{i:02d}_Signals.csv")
        num = fetch(args.data_dir, f"bidmc_{i:02d}_Numerics.csv")
        ppg = column(sig, "PLETH")
        ref = column(num, "HR")                      # ECG-derived, 1 Hz
        ppg = np.nan_to_num(ppg, nan=float(np.nanmean(ppg)))
        ppg25 = resample_poly(ppg, 1, 5)             # 125 Hz -> 25 Hz
        if args.impl == "c":
            from firmware.lib import ringlib
            still = np.tile([0.0, 0.0, 1.0], (len(ppg25), 1))   # BIDMC has no accelerometer
            t, hr, _, _ = ringlib.estimate_hr(ppg25, still)
        else:
            t, hr, _ = estimate_hr(ppg25, 25.0)
        e = []
        for tc, h in zip(t, hr):
            w = ref[int(max(tc - 4, 0)):int(tc + 4)]
            w = w[np.isfinite(w) & (w > 0)]
            if len(w):
                e.append(abs(h - float(np.mean(w))))
        if e:
            per_record.append((i, float(np.mean(e))))
            errs.extend(e)
    errs = np.array(errs)
    print(f"implementation: {args.impl}")
    print(f"records: {len(per_record)}  windows: {len(errs)}")
    print(f"MAE: {errs.mean():.2f} bpm   median: {np.median(errs):.2f} bpm")
    print(f"windows within 3 bpm: {100 * np.mean(errs <= 3):.1f}%   "
          f"within 5 bpm: {100 * np.mean(errs <= 5):.1f}%")
    worst = sorted(per_record, key=lambda r: -r[1])[:5]
    print("worst records (id, MAE):", [(i, round(m, 1)) for i, m in worst])


if __name__ == "__main__":
    main()
