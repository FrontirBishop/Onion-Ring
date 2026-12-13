"""Heart rate and HRV from ring PPG.

Written with numpy only and in a streaming-friendly shape (fixed windows, no
look-ahead beyond one window) so it can be ported to C for the ring.
"""
import numpy as np
from scipy.signal import butter, sosfiltfilt, find_peaks

HR_MIN_BPM, HR_MAX_BPM = 36.0, 210.0


def _bandpass(x: np.ndarray, fs: float, lo: float = 0.6, hi: float = 3.5) -> np.ndarray:
    hi = min(hi, 0.45 * fs)
    sos = butter(3, [lo, hi], btype="band", fs=fs, output="sos")
    return sosfiltfilt(sos, x)


def _bandpass_cols(a: np.ndarray, fs: float) -> np.ndarray:
    return np.column_stack([_bandpass(a[:, i], fs) for i in range(a.shape[1])])


def _spectrum(x: np.ndarray, fs: float, nfft: int = 4096):
    w = np.hanning(len(x))
    spec = np.abs(np.fft.rfft((x - x.mean()) * w, nfft)) ** 2
    return np.fft.rfftfreq(nfft, 1.0 / fs), spec


def cancel_motion(seg, acc, lags=3):
    """Least-squares removal of the part of a PPG window explained by lagged
    accelerometer samples. seg and acc must share a sample rate and length."""
    cols = []
    for axis in range(acc.shape[1]):
        a = acc[:, axis] - acc[:, axis].mean()
        for lag in range(-lags, lags + 1):
            cols.append(np.roll(a, lag))
    X = np.column_stack(cols)
    coef, *_ = np.linalg.lstsq(X, seg, rcond=None)
    return seg - X @ coef


def estimate_hr(ppg, fs, accel=None, fs_accel=None, window_s=8.0, step_s=2.0,
                motion_thresh_g=0.02, moving_floor_bpm=60.0, harmonic_weight=0.5):
    """Windowed spectral heart rate with motion handling and tracking.

    Motion is the RMS of the 0.6-3.5 Hz band-passed accelerometer (all axes).
    In a moving window the PPG is first cleaned by lagged accelerometer
    regression, and the search floor rises to moving_floor_bpm: limb motion
    (squats, arm swing, steps) puts its fundamental and first harmonics at
    30-60 /min, where a heart that is working that hard does not sit.
    In a moving window every candidate is also credited with harmonic_weight
    times the power at twice its rate, because a pulse wave has a strong
    second harmonic and a motion peak usually does not line up with one. At
    rest the credit is off: above 105 /min the second harmonic leaves the band,
    so the credit would favour half the true rate (BIDMC records 21 and 40).

    Returns (t_centres, hr_bpm, quality). quality is 0..1; windows whose
    spectrum is dominated by motion are still reported but flagged low, and
    a window with no signal at all repeats the previous estimate at quality 0.
    """
    x = _bandpass(np.asarray(ppg, float), fs)
    acc = None
    if accel is not None:
        a = np.asarray(accel, float)
        if fs_accel != fs:   # put the accelerometer on the PPG time base
            ta = np.arange(len(a)) / fs_accel
            tp = np.arange(len(x)) / fs
            a = np.column_stack([np.interp(tp, ta, a[:, i]) for i in range(a.shape[1])])
        acc = _bandpass_cols(a[:len(x)], fs)
    n, hop = int(window_s * fs), int(step_s * fs)
    out_t, out_hr, out_q = [], [], []
    prev = None
    for start in range(0, len(x) - n + 1, hop):
        seg = x[start:start + n]
        moving = False
        if acc is not None and len(acc) >= start + n:
            a = acc[start:start + n]
            moving = float(np.sqrt((a ** 2).sum(axis=1).mean())) > motion_thresh_g
            if moving:
                seg = cancel_motion(seg, a)
        f, p = _spectrum(seg, fs)
        band = (f >= HR_MIN_BPM / 60) & (f <= HR_MAX_BPM / 60)
        p = np.where(band, p, 0.0)
        if moving:
            p = p + harmonic_weight * np.interp(2 * f, f, p, right=0.0)
            p = np.where(f >= moving_floor_bpm / 60, p, 0.0)
        if prev is not None:
            # favour continuity: Gaussian prior around the previous estimate
            p = p * np.exp(-0.5 * ((f * 60 - prev) / (25.0 if moving else 40.0)) ** 2)
        if not p.any():
            out_t.append((start + n / 2) / fs)
            out_hr.append(prev if prev is not None else np.nan)
            out_q.append(0.0)
            continue
        k = int(np.argmax(p))
        hr = f[k] * 60.0
        q = float(p[k] / (p.sum() + 1e-12))
        prev = hr if prev is None else 0.6 * hr + 0.4 * prev
        out_t.append((start + n / 2) / fs)
        out_hr.append(prev)
        out_q.append(min(1.0, q * 20) * (0.5 if moving else 1.0))
    return np.array(out_t), np.array(out_hr), np.array(out_q)


def beat_times(ppg, fs):
    """Pulse-foot-independent beat timing: systolic peaks with parabolic
    interpolation, for inter-beat intervals at low sample rates."""
    x = _bandpass(np.asarray(ppg, float), fs, 0.6, 5.0)
    f, p = _spectrum(x, fs)
    band = (f >= HR_MIN_BPM / 60) & (f <= HR_MAX_BPM / 60)
    f0 = f[np.argmax(np.where(band, p, 0))]
    peaks, _ = find_peaks(x, distance=max(1, int(0.6 * fs / f0)),
                          prominence=0.3 * x.std())
    peaks = peaks[(peaks > 0) & (peaks < len(x) - 1)]
    y0, y1, y2 = x[peaks - 1], x[peaks], x[peaks + 1]
    delta = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 + 1e-12)
    return (peaks + delta) / fs


def rmssd_ms(ppg, fs):
    ibi = np.diff(beat_times(ppg, fs)) * 1000.0
    med = np.median(ibi)
    ibi = ibi[(ibi > 0.7 * med) & (ibi < 1.3 * med)]   # drop missed/extra beats
    return float(np.sqrt(np.mean(np.diff(ibi) ** 2)))
