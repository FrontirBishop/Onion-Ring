"""Test vectors from the reference protocol implementation, for proto.test.mjs."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]))
from protocol import onion_proto as op  # noqa: E402

recs = [op.MinuteRecord(1796000000 + 60 * i, 60 + i, 40 + i, 97, 33.25 - i, 12 * i, True, i % 2 == 0, i == 3, False)
        for i in range(5)]
mp = op.minute_payload(recs)
v = {
    "beat": op.frame(op.T_BEAT, 7, 1796000000123, op.beat_payload(72, 833, 91)).hex(),
    "ppg": op.frame(op.T_PPG, 255, 2 ** 47 + 5, op.ppg_payload(2, 25, [0, -1, 8388607, -8388608, 1234])).hex(),
    "accel": op.frame(op.T_ACCEL, 1, 0, op.accel_payload(25, [(1, -2, 1000), (-32768, 32767, 0)])).hex(),
    "minutes": op.frame(op.T_MINUTE, 3, 5, mp).hex(),
    "minutes_expect": [r.__dict__ for r in recs],
    "crc": op.crc16_ccitt(mp[1:]),
    "end": op.frame(op.T_END, 4, 5, op.end_payload(5, op.crc16_ccitt(mp[1:]))).hex(),
    "cmd_stream": op.cmd_stream(0x21, 600).hex(),
    "cmd_sync": op.cmd_sync(1796000000).hex(),
    "cmd_set_time": op.cmd_set_time(1796000001).hex(),
}
print(json.dumps(v))
