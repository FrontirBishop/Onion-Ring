"""Turn a simulated recording into protocol frames, as the ring would send them."""
import numpy as np
from protocol import onion_proto as op


def live_frames(rec, ppg_scale: float = 20000.0, per_frame: int = 25):
    """Yield (time_s, frame_bytes) for PPG and accelerometer live streams."""
    seq = 0
    fs = int(rec.cfg.fs_ppg)
    counts = np.round(rec.ppg * ppg_scale).astype(int)
    for i in range(0, len(counts), per_frame):
        chunk = counts[i:i + per_frame]
        yield i / fs, op.frame(op.T_PPG, seq, int(1000 * i / fs),
                               op.ppg_payload(0, fs, chunk.tolist()))
        seq += 1
    fa = int(rec.cfg.fs_accel)
    mg = np.round(rec.accel * 1000).astype(int)
    for i in range(0, len(mg), per_frame):
        yield i / fa, op.frame(op.T_ACCEL, seq, int(1000 * i / fa),
                               op.accel_payload(fa, mg[i:i + per_frame].tolist()))
        seq += 1
