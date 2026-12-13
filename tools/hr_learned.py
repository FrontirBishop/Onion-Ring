#!/usr/bin/env python3
"""Learned peak picking for motion heart rate, scored without subject leakage (HealthRing).

The spectral estimator in algorithms/hr.py finds good candidate peaks but often picks the wrong
one in motion. This script keeps the same front end (25 Hz, 8 s windows, 2 s hop, lagged
accelerometer regression) and replaces the arg-max with a small gradient-boosted tree model
that scores the strongest spectral peaks from features a ring can compute:
  - the peak's rate, rank and share of power in the cleaned IR spectrum,
  - the power at the same rate in the red spectrum (pulse shows in both wavelengths; motion
    artefacts differ between them), and IR/red coherence at that rate,
  - second-harmonic power, accelerometer power at the rate, at half and at twice the rate,
  - motion level,
  - distance from the previous estimate. The ring runs continuously, so the previous estimate
    carries across 30 s windows of the same recording (the windows are consecutive), just as
    it would on the finger.
Scoring: GroupKFold over subjects (5 folds): a subject is never in its own training fold.
The model is 60 trees of depth 3, exported to C as if/else (firmware/lib/ring_hr_model.h, 15.4 kB of
Cortex-M33 code at -Os).

    python3 tools/hr_learned.py /data/healthring_npz [--export firmware/lib/ring_hr_model.h]
"""
import argparse
import collections
import json
import pathlib
import sys

import numpy as np
from scipy.signal import resample, find_peaks, csd, welch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from algorithms.hr import _bandpass, _bandpass_cols, _spectrum, cancel_motion  # noqa: E402

FS = 25.0
WIN, HOP, K = 8.0, 2.0, 6
FEATS = ["bpm", "rank", "share_ir", "share_red", "coh", "harm", "acc_at", "acc_half", "acc_dbl", "motion",
         "dprev", "has_prev"]


def recordings(npz_dir):
    for f in sorted(pathlib.Path(npz_dir).glob("*.npz")):
        d = np.load(f, allow_pickle=True)
        subj = f.name.split("_")[0]
        acc = [np.column_stack([d["ax"][i], d["ay"][i], d["az"][i]]) for i in range(len(d["ax"]))]
        g = np.median([np.median(np.linalg.norm(a, axis=1)) for a in acc if len(a)])
        wins = []
        for i in range(len(d["fs"])):
            fs, ref = float(d["fs"][i]), float(d["hr"][i])
            if not (fs >= 95 and np.isfinite(ref) and 30 < ref < 220) or len(d["ir"][i]) < 20 * fs:
                wins.append(None)
                continue
            n25 = int(round(len(d["ir"][i]) / fs * FS))
            ir = resample(np.asarray(d["ir"][i], float) - np.mean(d["ir"][i]), n25)
            red = resample(np.asarray(d["red"][i], float) - np.mean(d["red"][i]), n25)
            a = resample(acc[i] / g, n25, axis=0)
            wins.append(dict(label=str(d["label"][i]), ref=ref, ir=ir, red=red, acc=a,
                             samsung=float(d["samsung_hr"][i]), oura=float(d["oura_hr"][i])))
        yield subj, f.name, wins


def candidates(ir, red, acc, prev):
    """Per 8 s sub-window: list of (feature rows, bpm list, motion flag)."""
    x, r, ab = _bandpass(ir, FS), _bandpass(red, FS), _bandpass_cols(acc, FS)
    n, hop = int(WIN * FS), int(HOP * FS)
    out = []
    for s in range(0, len(x) - n + 1, hop):
        seg, sr, a = x[s:s + n], r[s:s + n], ab[s:s + n]
        mot = float(np.sqrt((a ** 2).sum(axis=1).mean()))
        if mot > 0.02:
            seg, sr = cancel_motion(seg, a), cancel_motion(sr, a)
        f, p = _spectrum(seg, FS)
        _, pr = _spectrum(sr, FS)
        pa = sum(_spectrum(a[:, k], FS)[1] for k in range(3))
        band = (f >= 0.6) & (f <= 3.5)
        pb = np.where(band, p, 0)
        if not pb.any():
            out.append(None)
            continue
        pk, _ = find_peaks(pb)
        pk = pk[np.argsort(pb[pk])[::-1][:K]]
        if not len(pk):
            out.append(None)
            continue
        ff, cxy = csd(seg, sr, fs=FS, nperseg=64)
        _, pxx = welch(seg, fs=FS, nperseg=64)
        _, pyy = welch(sr, fs=FS, nperseg=64)
        coh = np.abs(cxy) ** 2 / (pxx * pyy + 1e-18)
        tot, totr, tota = pb.sum(), np.where(band, pr, 0).sum() + 1e-18, pa[band].sum() + 1e-18
        rows, bpms = [], []
        for rank, k in enumerate(pk):
            fk = f[k]
            rows.append([fk * 60, rank, pb[k] / tot, np.interp(fk, f, pr) / totr, np.interp(fk, ff, coh),
                         np.interp(2 * fk, f, p) / (pb[k] + 1e-18), np.interp(fk, f, pa) / tota,
                         np.interp(fk / 2, f, pa) / tota, np.interp(2 * fk, f, pa) / tota, mot,
                         abs(fk * 60 - prev) if prev is not None else 0.0, float(prev is not None)])
            bpms.append(fk * 60)
        out.append((np.array(rows), np.array(bpms), mot))
    return out


def run(npz_dir, model=None, train=False):
    """Walk every recording in order. With train=True return (X, y, groups); otherwise return
    per-window results using `model` (None: pick the strongest peak, as a baseline)."""
    X, Y, G, res = [], [], [], []
    for subj, fname, wins in recordings(npz_dir):
        prev = None
        for w in wins:
            if w is None:
                continue
            ests = []
            for c in candidates(w["ir"], w["red"], w["acc"], prev):
                if c is None:
                    continue
                rows, bpms, mot = c
                if train:
                    # previous estimate during training: the reference of the previous window
                    X.append(rows); Y.append(np.abs(bpms - w["ref"]) <= 5); G.append(np.full(len(bpms), int(subj)))
                    continue
                if model is None:
                    k = 0
                else:
                    k = int(np.argmax(model.predict_proba(rows)[:, 1]))
                hr = bpms[k]
                ests.append(hr)
                prev = hr if prev is None else 0.6 * hr + 0.4 * prev
            if train:
                prev = w["ref"]
                continue
            e = ests[len(ests) // 3:]
            est = float(np.median(e)) if e else np.nan
            res.append(dict(subj=int(subj), file=fname, label=w["label"], ref=w["ref"], est=est,
                            samsung=w["samsung"], oura=w["oura"]))
    if train:
        return np.vstack(X), np.concatenate(Y), np.concatenate(G)
    return res


def report(res, name):
    by = collections.defaultdict(list)
    for r in res:
        by[r["label"]].append(abs(r["est"] - r["ref"]))
        by["all"].append(abs(r["est"] - r["ref"]))
    out = {}
    for k, v in sorted(by.items(), key=lambda kv: -len(kv[1])):
        v = np.array(v)
        v = v[np.isfinite(v)]
        out[k] = dict(n=len(v), mae=float(v.mean()), median=float(np.median(v)), w5=float(np.mean(v <= 5)))
    print(name)
    for k, s in out.items():
        print(f"  {k:10s} n={s['n']:5d} MAE {s['mae']:5.2f} median {s['median']:5.2f} <=5 bpm {100*s['w5']:4.0f}%")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("npz_dir")
    ap.add_argument("--export")
    a = ap.parse_args()
    from sklearn.ensemble import GradientBoostingClassifier
    X, y, g = run(a.npz_dir, train=True)
    subjects = np.unique(g)
    rng = np.random.default_rng(0)
    folds = np.array_split(rng.permutation(subjects), 5)
    res = []
    for k, test in enumerate(folds):
        m = GradientBoostingClassifier(n_estimators=60, max_depth=3, learning_rate=0.1, subsample=0.8, random_state=0)
        tr = ~np.isin(g, test)
        m.fit(X[tr], y[tr])
        # evaluate on the held-out subjects only
        test_res = [r for r in run_subset(a.npz_dir, m, set(int(s) for s in test))]
        res += test_res
        print(f"fold {k}: {len(test)} subjects, {len(test_res)} windows", flush=True)
    base = run(a.npz_dir, model=None)
    out = dict(baseline_strongest_peak=report(base, "Baseline (strongest peak, same front end, carried history)"),
               learned_cv=report(res, "Learned peak choice, 5-fold by subject"))
    for key, name in (("samsung", "Samsung"), ("oura", "Oura")):
        sel = [r for r in res if np.isfinite(r[key]) and r[key] > 0 and np.isfinite(r["est"])]
        mot = [r for r in sel if r["label"] in ("deep_sq", "walk", "deep", "walking") or "squat" in r["label"] or "walk" in r["label"]]
        for subset, lab in ((sel, "all"), (mot, "motion")):
            if subset:
                o = np.mean([abs(r["est"] - r["ref"]) for r in subset]); c = np.mean([abs(r[key] - r["ref"]) for r in subset])
                print(f"  vs {name}, {lab}: {len(subset)} windows, Onion {o:.2f}, {name} {c:.2f}")
                out[f"vs_{key}_{lab}"] = dict(n=len(subset), onion=o, ring=c)
    (ROOT / "docs" / "hr_learned_results.json").write_text(json.dumps(out, indent=1))
    if a.export:
        m = GradientBoostingClassifier(n_estimators=60, max_depth=3, learning_rate=0.1, subsample=0.8, random_state=0)
        m.fit(X, y)
        export_c(m, pathlib.Path(a.export))


def run_subset(npz_dir, model, subjects):
    for r in run_npz(npz_dir, model, subjects):
        yield r


def run_npz(npz_dir, model, subjects):
    # same as run(model=...) restricted to some subjects
    res = []
    for subj, fname, wins in recordings(npz_dir):
        if int(subj) not in subjects:
            continue
        prev = None
        for w in wins:
            if w is None:
                continue
            ests = []
            for c in candidates(w["ir"], w["red"], w["acc"], prev):
                if c is None:
                    continue
                rows, bpms, mot = c
                k = int(np.argmax(model.predict_proba(rows)[:, 1]))
                ests.append(bpms[k])
                prev = bpms[k] if prev is None else 0.6 * bpms[k] + 0.4 * prev
            e = ests[len(ests) // 3:]
            res.append(dict(subj=int(subj), file=fname, label=w["label"], ref=w["ref"],
                            est=float(np.median(e)) if e else np.nan, samsung=w["samsung"], oura=w["oura"]))
    return res


def export_c(m, path):
    """Write the trees as a C header: one function returning the log-odds for a feature row."""
    lines = ["/* Generated by tools/hr_learned.py: gradient-boosted peak scorer. Features: " + ", ".join(FEATS) + " */",
             "#pragma once", f"static inline float ring_hr_peak_score(const float f[{len(FEATS)}])", "{",
             f"\tfloat s = {float(m.init_.class_prior_[1] and np.log(m.init_.class_prior_[1] / m.init_.class_prior_[0])):.6f}f;"]
    for est in m.estimators_[:, 0]:
        t = est.tree_

        def node(i, ind):
            if t.children_left[i] == -1:
                return [ind + f"s += {m.learning_rate * t.value[i][0][0]:.6f}f;"]
            return ([ind + f"if (f[{t.feature[i]}] <= {t.threshold[i]:.6f}f) {{"] + node(t.children_left[i], ind + "\t")
                    + [ind + "} else {"] + node(t.children_right[i], ind + "\t") + [ind + "}"])
        lines += ["\t{"] + node(0, "\t\t") + ["\t}"]
    lines += ["\treturn s;", "}"]
    path.write_text("\n".join(lines) + "\n")
    print("wrote", path, path.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
