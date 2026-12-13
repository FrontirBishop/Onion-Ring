import numpy as np
import pytest

from protocol import onion_proto as op
from sim.ring.synth import RingConfig, generate
from sim.ring.stream import live_frames
from algorithms.hr import estimate_hr


def test_frame_roundtrip():
    now_ms = 1796896000123            # Unix ms; does not fit 32 bits
    f = op.frame(op.T_BEAT, 300, now_ms, op.beat_payload(62, 968, 90))
    t, seq, ms, p = op.parse_frame(f)
    assert (t, seq, ms) == (op.T_BEAT, 300 & 0xFF, now_ms)
    assert op.parse_beat(p) == (62, 968, 90)


def test_payload_limit():
    with pytest.raises(ValueError):
        op.frame(op.T_PPG, 0, 0, bytes(op.MAX_PAYLOAD + 1))


def test_ppg_int24_roundtrip_and_saturation():
    vals = [0, 1, -1, 8388607, -8388608, 9000000, -9000000]
    ch, fs, out = op.parse_ppg(op.ppg_payload(1, 25, vals))
    assert (ch, fs) == (1, 25)
    assert out == [0, 1, -1, 8388607, -8388608, 8388607, -8388608]


def test_ecg_and_accel_roundtrip():
    assert op.parse_ecg(op.ecg_payload(400, [0, 1200, -350])) == (400, [0, 1200, -350])
    assert op.parse_accel(op.accel_payload(25, [(1, -2, 1000)])) == (25, [(1, -2, 1000)])


def test_minute_record_roundtrip():
    r = op.MinuteRecord(1796896000, 58, 42, 97, 34.56, 12, worn=True, asleep=True)
    assert len(r.pack()) == op.MinuteRecord.SIZE
    assert op.parse_minutes(op.minute_payload([r, r]))[1] == r


def test_max_minute_records_fit_one_frame():
    recs = [op.MinuteRecord(i) for i in range(19)]
    op.frame(op.T_MINUTE, 0, 0, op.minute_payload(recs))


def test_crc_known_value():
    assert op.crc16_ccitt(b"123456789") == 0x29B1


def test_end_to_end_hr_through_protocol():
    """Simulated ring -> frames -> decode -> algorithm still meets R6."""
    rec = generate(RingConfig(hr_bpm=64, seed=11))
    ppg = []
    for _, f in live_frames(rec):
        t, _, _, p = op.parse_frame(f)
        if t == op.T_PPG:
            ppg.extend(op.parse_ppg(p)[2])
    t, hr, _ = estimate_hr(np.array(ppg, float), rec.cfg.fs_ppg)
    truth = np.array([rec.true_hr(c - 4, c + 4) for c in t])
    assert np.nanmean(np.abs(hr - truth)) <= 3.0
