"""Virtual validation of requirements R6 (heart rate) and R7 (HRV) against the
simulated ring. Thresholds are the Phase 0 spec values."""
import numpy as np
import pytest

from sim.ring.synth import RingConfig, generate
from algorithms.hr import estimate_hr, rmssd_ms


def _mae(rec, **kw):
    t, hr, q = estimate_hr(rec.ppg, rec.cfg.fs_ppg, rec.accel, rec.cfg.fs_accel, **kw)
    truth = np.array([rec.true_hr(c - 4, c + 4) for c in t])
    return float(np.nanmean(np.abs(hr - truth)))


@pytest.mark.parametrize("hr", [42, 55, 70, 95, 120, 150])
def test_r6_rest_hr_within_3_bpm(hr):
    rec = generate(RingConfig(hr_bpm=hr, seed=hr))
    assert _mae(rec) <= 3.0


def test_r6_drifting_hr():
    rec = generate(RingConfig(hr_bpm=60, hr_drift_bpm=40, seed=1))
    assert _mae(rec) <= 3.0


def test_r6_low_snr():
    rec = generate(RingConfig(hr_bpm=65, ppg_snr_db=6, seed=2))
    assert _mae(rec) <= 3.0


def test_typing_motion():
    rec = generate(RingConfig(hr_bpm=72, motion="typing", seed=3))
    assert _mae(rec) <= 3.0


@pytest.mark.parametrize("hr", [80, 105, 130])
def test_walking_motion_within_5_bpm(hr):
    rec = generate(RingConfig(hr_bpm=hr, motion="walking", seed=4))
    assert _mae(rec) <= 5.0


@pytest.mark.xfail(reason="Known limit: step cadence (108/min) equal to heart "
                          "rate cannot be separated yet", strict=False)
def test_walking_cadence_equals_heart_rate():
    rec = generate(RingConfig(hr_bpm=108, motion="walking", seed=4))
    assert _mae(rec) <= 5.0


@pytest.mark.parametrize("fs,jitter", [(50.0, 15.0), (50.0, 40.0), (25.0, 30.0)])
def test_r7_rmssd_within_10_percent(fs, jitter):
    rec = generate(RingConfig(fs_ppg=fs, hr_bpm=55, rr_jitter_ms=jitter,
                              duration_s=300, ppg_snr_db=35, seed=5))
    est, truth = rmssd_ms(rec.ppg, fs), rec.true_rmssd_ms()
    assert abs(est - truth) / truth <= 0.10
