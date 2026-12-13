"""ctypes binding to the firmware C library, so the Python reference and the
on-ring C code run against the same tests. Builds a host shared library with
the system C compiler on first use."""
import ctypes
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SOURCES = [HERE / "ring_hr.c", HERE / "ring_proto.c", HERE / "ring_haptic.c", HERE / "ring_power.c"]
_lib = None

WIN, HOP, FS = 200, 50, 25


class HrOut(ctypes.Structure):
    _fields_ = [("hr_bpm", ctypes.c_float), ("raw_bpm", ctypes.c_float),
                ("quality", ctypes.c_float), ("moving", ctypes.c_uint8)]


class Minute(ctypes.Structure):
    _fields_ = [("epoch", ctypes.c_uint32), ("hr_bpm", ctypes.c_uint8), ("rmssd_ms", ctypes.c_uint8),
                ("spo2", ctypes.c_uint8), ("skin_temp_centi_c", ctypes.c_int16), ("steps", ctypes.c_uint16),
                ("worn", ctypes.c_uint8, 1), ("asleep", ctypes.c_uint8, 1),
                ("moving", ctypes.c_uint8, 1), ("charging", ctypes.c_uint8, 1)]


def available() -> bool:
    return shutil.which("cc") is not None or shutil.which("gcc") is not None


def lib():
    global _lib
    if _lib is None:
        out = Path(tempfile.mkdtemp()) / "libring.so"
        cc = shutil.which("cc") or shutil.which("gcc")
        subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC",
                        "-o", str(out), *map(str, SOURCES), "-lm"], check=True)
        _lib = ctypes.CDLL(str(out))
        _lib.ring_crc16_ccitt.restype = ctypes.c_uint16
        _lib.ring_crc16_ccitt.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint16]
        for fn in ("ring_frame_header", "ring_ppg_payload", "ring_accel_payload", "ring_beat_payload",
                   "ring_minute_pack", "ring_end_payload"):
            getattr(_lib, fn).restype = ctypes.c_size_t
        for fn in ("ring_haptic_on", "ring_haptic_starting"):
            getattr(_lib, fn).restype = ctypes.c_uint8
            getattr(_lib, fn).argtypes = [ctypes.c_uint8, ctypes.c_uint32]
        _lib.ring_haptic_on_ms.restype = ctypes.c_uint32
        _lib.ring_haptic_on_ms.argtypes = [ctypes.c_uint8]
        _lib.ring_haptic_check.restype = ctypes.c_int
        _lib.ring_haptic_check.argtypes = [ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_int16, ctypes.c_uint32]
        _lib.ring_soc_from_mv.restype = ctypes.c_uint8
        _lib.ring_soc_from_mv.argtypes = [ctypes.c_uint16]
        _lib.ring_charge_decide.restype = ctypes.c_int
        _lib.ring_charge_decide.argtypes = [ctypes.c_int16, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_uint8, ctypes.c_uint8]
        _lib.ring_ppg_should_run.restype = ctypes.c_uint8
        _lib.ring_ppg_should_run.argtypes = [ctypes.c_uint8, ctypes.c_uint32, ctypes.c_uint8]
        _lib.ring_overtemp.restype = ctypes.c_uint8
        _lib.ring_overtemp.argtypes = [ctypes.c_int16, ctypes.c_int16, ctypes.c_uint8, ctypes.c_uint8]
        _lib.ring_haptic_length_ms.restype = ctypes.c_uint32
        _lib.ring_haptic_length_ms.argtypes = [ctypes.c_uint8]
        _lib.ring_frame_header.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint64]
    return _lib


def hr_state_size() -> int:
    # sizeof(struct ring_hr): 4 biquads (6 floats) + 4 buffers of WIN floats + 4 floats + 2 u32 + 1 float
    return 4 * 6 * 4 + 4 * WIN * 4 + 4 * 4 + 2 * 4 + 4 + 64   # padding margin


def estimate_hr(ppg, accel_g):
    """Run the C estimator sample by sample. Returns (t_centres, hr, quality, moving)."""
    L = lib()
    state = ctypes.create_string_buffer(hr_state_size())
    L.ring_hr_init(state)
    out = HrOut()
    acc = (ctypes.c_float * 3)()
    t, hr, q, mv = [], [], [], []
    for i, (x, a) in enumerate(zip(np.asarray(ppg, float), np.asarray(accel_g, float))):
        acc[0], acc[1], acc[2] = a
        if L.ring_hr_push(state, ctypes.c_float(x), acc, ctypes.byref(out)):
            t.append((i + 1 - WIN / 2) / FS)
            hr.append(out.hr_bpm)
            q.append(out.quality)
            mv.append(out.moving)
    return np.array(t), np.array(hr), np.array(q), np.array(mv)


def buf(n=256):
    return ctypes.create_string_buffer(n)
