"""Convert HealthRing (RingDatasetV2.1) window tables from pickle to plain .npz, safely.

The dataset ships pandas DataFrames as .pkl. Unpickling runs code chosen by the file, so this
loader only allows the exact numpy/pandas constructors a DataFrame of arrays needs and refuses
anything else. Output: one .npz per file: raw ir/red PPG and ax/ay/az per window, reference hr, the Samsung
Galaxy Ring and Oura Gen 3 readings for the same window where recorded, label and experiment.

    python3 -I tools/healthring_to_npz.py SRC_DIR OUT_DIR
"""
import pathlib
import pickle
import sys

import numpy as np

ALLOWED = {
    ("numpy", "dtype"), ("numpy", "ndarray"),
    ("numpy.core.multiarray", "_reconstruct"), ("numpy._core.multiarray", "_reconstruct"),
    ("numpy.core.multiarray", "scalar"), ("numpy._core.multiarray", "scalar"),
    ("numpy.core.numeric", "_frombuffer"), ("numpy._core.numeric", "_frombuffer"),
    ("pandas._libs.internals", "_unpickle_block"),
    ("pandas.core.frame", "DataFrame"),
    ("pandas.core.indexes.base", "_new_Index"),
    ("pandas.core.indexes.base", "Index"),
    ("pandas.core.indexes.range", "RangeIndex"),
    ("pandas.core.internals.managers", "BlockManager"),
    ("builtins", "slice"),
}


class SafeUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if (module, name) not in ALLOWED:
            raise pickle.UnpicklingError(f"refused global {module}.{name}")
        if module.startswith("numpy.core"):
            module = module.replace("numpy.core", "numpy._core")
        return super().find_class(module, name)


def pick(df, names):
    for n in names:
        if n in df.columns:
            return n
    return None


def main():
    src, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for p in sorted(src.glob("*_processed.pkl")):
        try:
            with open(p, "rb") as fh:
                df = SafeUnpickler(fh).load()
        except (pickle.UnpicklingError, EOFError) as e:
            print(p.name, "skipped:", e)
            continue
        if p == sorted(src.glob("*_processed.pkl"))[0]:
            print("columns:", list(df.columns))
        cols = {k: pick(df, v) for k, v in {
            "ir": ["ir-raw"], "red": ["red-raw"], "ax": ["ax-raw"], "ay": ["ay-raw"], "az": ["az-raw"],
            "hr": ["hr"], "samsung_hr": ["samsung_hr"], "oura_hr": ["oura_hr"],
            "label": ["Label"], "experiment": ["Experiment"], "fs": ["fs"]}.items()}
        keep = {}
        for k, c in cols.items():
            if c is None:
                continue
            vals = df[c].to_list()
            if k in ("hr", "fs", "samsung_hr", "oura_hr"):
                keep[k] = np.array([np.nan if v is None else float(np.nanmean(v)) if np.ndim(v) else float(v)
                                    for v in vals])
            elif k in ("label", "experiment"):
                keep[k] = np.array([str(v) for v in vals])
            else:
                keep[k] = np.array([np.asarray(v, float) for v in vals], dtype=object)
        np.savez_compressed(out / (p.stem + ".npz"), **keep, columns=np.array([str(c) for c in cols.values()]))
        print(p.name, len(df), "windows")


if __name__ == "__main__":
    main()
