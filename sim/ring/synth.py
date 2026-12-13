"""Simulated ring: synthetic PPG, ECG and accelerometer streams.

This is the reference signal source for the virtual validation flow. Firmware
(in emulation), algorithms and the app all consume the same streams, so a
result can be traced to a known ground truth.

The PPG model is a sum of two Gaussians per beat (systolic peak and dicrotic
wave) placed at beat times drawn from a heart-rate trajectory with respiratory
sinus arrhythmia. Motion couples into the PPG as an additive artifact derived
from the accelerometer signal.
"""
from dataclasses import dataclass
import numpy as np


@dataclass
class RingConfig:
    fs_ppg: float = 25.0         # Hz, design default for heart rate
    fs_ecg: float = 400.0        # Hz, AS7058 datasheet ECG mode
    fs_accel: float = 25.0       # Hz
    duration_s: float = 120.0
    hr_bpm: float = 60.0         # mean heart rate
    hr_drift_bpm: float = 0.0    # linear drift over the recording
    rsa_ms: float = 30.0         # respiratory sinus arrhythmia amplitude on RR
    resp_hz: float = 0.25
    rr_jitter_ms: float = 15.0   # beat-to-beat random variation (std)
    ppg_snr_db: float = 30.0     # white-noise SNR relative to the pulsatile part
    baseline_wander: float = 0.5 # relative amplitude of respiration baseline
    motion: str = "rest"         # rest | typing | walking
    seed: int = 0


@dataclass
class RingRecording:
    cfg: RingConfig
    t_ppg: np.ndarray
    ppg: np.ndarray
    t_ecg: np.ndarray
    ecg: np.ndarray
    t_accel: np.ndarray
    accel: np.ndarray            # shape (n, 3), in g
    beat_times: np.ndarray       # ground-truth R-peak times, s

    def true_hr(self, t0: float, t1: float) -> float:
        b = self.beat_times[(self.beat_times >= t0) & (self.beat_times < t1)]
        if len(b) < 2:
            return float("nan")
        return 60.0 / float(np.mean(np.diff(b)))

    def true_rmssd_ms(self) -> float:
        rr = np.diff(self.beat_times) * 1000.0
        return float(np.sqrt(np.mean(np.diff(rr) ** 2)))


def _beat_times(cfg: RingConfig, rng: np.random.Generator) -> np.ndarray:
    times, t = [], 0.3
    while t < cfg.duration_s:
        times.append(t)
        hr = cfg.hr_bpm + cfg.hr_drift_bpm * t / cfg.duration_s
        rr = 60.0 / hr
        rr += cfg.rsa_ms / 1000.0 * np.sin(2 * np.pi * cfg.resp_hz * t)
        rr += rng.normal(0.0, cfg.rr_jitter_ms / 1000.0)
        t += max(rr, 0.25)
    return np.array(times)


def _accel(cfg: RingConfig, t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    g = np.zeros((len(t), 3))
    g[:, 2] = 1.0
    g += rng.normal(0.0, 0.003, g.shape)
    if cfg.motion == "typing":
        bursts = (rng.random(len(t)) < 0.15).astype(float)
        g[:, 0] += 0.08 * bursts * rng.normal(0, 1, len(t))
        g[:, 1] += 0.05 * bursts * rng.normal(0, 1, len(t))
    elif cfg.motion == "walking":
        step_hz = 1.8
        g[:, 0] += 0.35 * np.sin(2 * np.pi * step_hz * t)
        g[:, 1] += 0.20 * np.sin(2 * np.pi * step_hz / 2 * t + 0.7)
        g[:, 2] += 0.25 * np.sin(2 * np.pi * step_hz * t + 1.1)
    return g


def generate(cfg: RingConfig) -> RingRecording:
    rng = np.random.default_rng(cfg.seed)
    beats = _beat_times(cfg, rng)

    # PPG: pulse arrives ~200 ms after the R peak
    t_ppg = np.arange(0, cfg.duration_s, 1.0 / cfg.fs_ppg)
    ppg = np.zeros_like(t_ppg)
    rr = np.diff(beats, append=beats[-1] + 60.0 / cfg.hr_bpm)
    for bt, r in zip(beats, rr):
        ts = t_ppg - (bt + 0.20)
        ppg += np.exp(-0.5 * (ts / (0.09 * r / 0.8 + 0.02)) ** 2)
        ppg += 0.35 * np.exp(-0.5 * ((ts - 0.32 * r) / (0.12 * r / 0.8 + 0.02)) ** 2)
    ppg -= ppg.mean()
    ac_rms = ppg.std()
    ppg += cfg.baseline_wander * ac_rms * np.sin(2 * np.pi * cfg.resp_hz * t_ppg)
    ppg += rng.normal(0.0, ac_rms / 10 ** (cfg.ppg_snr_db / 20), len(t_ppg))

    t_acc = np.arange(0, cfg.duration_s, 1.0 / cfg.fs_accel)
    acc = _accel(cfg, t_acc, rng)
    dyn = acc - np.array([0.0, 0.0, 1.0])
    # Motion artifact: delayed, partly non-linear function of acceleration, so
    # it cannot be removed by a memoryless linear fit.
    lin = dyn[:, 0] * 6.0 + dyn[:, 2] * 4.0
    nonlin = 8.0 * (dyn[:, 0] ** 2 - np.mean(dyn[:, 0] ** 2))
    artifact = np.interp(t_ppg - 0.08, t_acc, lin + nonlin)
    ppg += artifact * ac_rms

    # ECG: narrow R wave plus small P and T waves
    t_ecg = np.arange(0, cfg.duration_s, 1.0 / cfg.fs_ecg)
    ecg = np.zeros_like(t_ecg)
    for bt in beats:
        ts = t_ecg - bt
        ecg += 1.0 * np.exp(-0.5 * (ts / 0.010) ** 2)
        ecg += 0.12 * np.exp(-0.5 * ((ts + 0.16) / 0.025) ** 2)
        ecg += 0.25 * np.exp(-0.5 * ((ts - 0.25) / 0.045) ** 2)
    ecg += rng.normal(0.0, 0.02, len(t_ecg))

    return RingRecording(cfg, t_ppg, ppg, t_ecg, ecg, t_acc, acc, beats)
