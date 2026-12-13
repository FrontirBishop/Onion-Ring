"""The firmware C library must match the Python reference byte for byte
(protocol) and meet the same heart-rate thresholds (algorithm)."""
import ctypes
import random

import numpy as np
import pytest

from firmware.lib import ringlib
from protocol import onion_proto as op
from sim.ring.synth import RingConfig, generate

pytestmark = pytest.mark.skipif(not ringlib.available(), reason="no C compiler")


def test_crc_matches_reference():
    L = ringlib.lib()
    rnd = random.Random(1)
    for n in (0, 1, 12, 100, 1000):
        data = bytes(rnd.randrange(256) for _ in range(n))
        assert L.ring_crc16_ccitt(data, len(data), 0xFFFF) == op.crc16_ccitt(data)


def test_frame_header_48_bit_time():
    L = ringlib.lib()
    b = ringlib.buf()
    t = 1_796_000_000_123  # ms, beyond 32 bits
    n = L.ring_frame_header(b, op.T_BEAT, 300 & 0xFF, ctypes.c_uint64(t))
    assert b.raw[:n] == op.frame(op.T_BEAT, 300, t, b"")


def test_ppg_payload_with_clipping():
    L = ringlib.lib()
    s = [0, 1, -1, 123456, -8388608, 8388607, 9_000_000, -9_000_000]
    arr = (ctypes.c_int32 * len(s))(*s)
    b = ringlib.buf()
    n = L.ring_ppg_payload(b, 0, 25, arr, len(s))
    assert b.raw[:n] == op.ppg_payload(0, 25, s)


def test_ppg_payload_too_long_rejected():
    L = ringlib.lib()
    arr = (ctypes.c_int32 * 80)()
    assert L.ring_ppg_payload(ringlib.buf(), 0, 25, arr, 78) == 0   # 3 + 234 > 236
    assert L.ring_ppg_payload(ringlib.buf(), 0, 25, arr, 77) == 234


def test_accel_and_beat_payloads():
    L = ringlib.lib()
    xyz = [(1, -2, 1000), (-32768, 32767, 0)]
    arr = ((ctypes.c_int16 * 3) * 2)(*[(ctypes.c_int16 * 3)(*r) for r in xyz])
    b = ringlib.buf()
    n = L.ring_accel_payload(b, 25, arr, 2)
    assert b.raw[:n] == op.accel_payload(25, xyz)
    n = L.ring_beat_payload(b, 72, 833, 95)
    assert b.raw[:n] == op.beat_payload(72, 833, 95)


def test_minute_record_pack():
    L = ringlib.lib()
    m = ringlib.Minute(epoch=1_796_000_040, hr_bpm=61, rmssd_ms=48, spo2=97,
                       skin_temp_centi_c=3312, steps=88, worn=1, asleep=0, moving=1, charging=0)
    b = ringlib.buf()
    n = L.ring_minute_pack(b, ctypes.byref(m))
    ref = op.MinuteRecord(1_796_000_040, 61, 48, 97, 33.12, 88, worn=True, moving=True).pack()
    assert b.raw[:n] == ref


@pytest.mark.parametrize("cmd,status", [
    (op.cmd_stream(op.STREAM_BEATS | op.STREAM_PPG, 60), 0),
    (op.cmd_sync(1_796_000_000), 0),
    (op.cmd_set_time(1_796_000_000), 0),
    (bytes([op.OP_SET_PROFILE, 1]), 0),
    (bytes([op.OP_SET_PROFILE, 7]), 3),
    (bytes([op.OP_STREAM, 1]), 1),
    (bytes([0x99]), 2),
])
def test_command_parse(cmd, status):
    L = ringlib.lib()
    out = ringlib.buf(16)
    assert L.ring_cmd_parse(cmd, len(cmd), out) == status


def _c_mae(rec):
    t, hr, q, mv = ringlib.estimate_hr(rec.ppg, rec.accel)
    truth = np.array([rec.true_hr(c - 4, c + 4) for c in t])
    return float(np.nanmean(np.abs(hr - truth)))


@pytest.mark.parametrize("hr", [42, 55, 70, 95, 120, 150])
def test_c_hr_rest_within_3_bpm(hr):
    assert _c_mae(generate(RingConfig(hr_bpm=hr, seed=hr))) <= 3.0


def test_c_hr_drift_and_low_snr():
    assert _c_mae(generate(RingConfig(hr_bpm=60, hr_drift_bpm=40, seed=1))) <= 3.0
    assert _c_mae(generate(RingConfig(hr_bpm=65, ppg_snr_db=6, seed=2))) <= 3.0


def test_c_hr_typing():
    assert _c_mae(generate(RingConfig(hr_bpm=72, motion="typing", seed=3))) <= 3.0


@pytest.mark.parametrize("hr", [80, 105, 130])
def test_c_hr_walking_within_5_bpm(hr):
    assert _c_mae(generate(RingConfig(hr_bpm=hr, motion="walking", seed=4))) <= 5.0
