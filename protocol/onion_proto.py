"""Reference implementation of the Onion Ring Bluetooth protocol, version 1.

See docs/ble-protocol.md. Firmware and app implementations must round-trip
against this module.
"""
import struct
from dataclasses import dataclass

PROTOCOL_VERSION = 1
MAX_PAYLOAD = 236

T_PPG, T_ECG, T_ACCEL, T_TEMP, T_EDA, T_BEAT, T_GESTURE = 1, 2, 3, 4, 5, 6, 7
T_MINUTE, T_EVENT, T_END = 0x20, 0x21, 0x2F

OP_GET_INFO, OP_SET_TIME, OP_STREAM, OP_SYNC, OP_SYNC_ACK = 0x01, 0x02, 0x10, 0x20, 0x21
OP_SET_PROFILE, OP_HALO, OP_HAPTIC, OP_CONTROLLER = 0x30, 0x40, 0x41, 0x50

STREAM_PPG, STREAM_ECG, STREAM_ACCEL, STREAM_TEMP = 1, 2, 4, 8
STREAM_EDA, STREAM_BEATS, STREAM_GESTURES = 16, 32, 64


def frame(ftype: int, seq: int, t_ms: int, payload: bytes) -> bytes:
    if len(payload) > MAX_PAYLOAD:
        raise ValueError(f"payload {len(payload)} > {MAX_PAYLOAD}")
    t = int(t_ms) & 0xFFFFFFFFFFFF          # 48-bit Unix time in milliseconds
    return struct.pack("<BB", ftype, seq & 0xFF) + t.to_bytes(6, "little") + payload


def parse_frame(data: bytes):
    ftype, seq = struct.unpack_from("<BB", data)
    return ftype, seq, int.from_bytes(data[2:8], "little"), data[8:]


def _i24(v: int) -> bytes:
    v = max(-(1 << 23), min((1 << 23) - 1, int(v)))
    return (v & 0xFFFFFF).to_bytes(3, "little")


def _from_i24(b: bytes) -> int:
    v = int.from_bytes(b, "little")
    return v - (1 << 24) if v & 0x800000 else v


def ppg_payload(channel: int, fs: int, samples) -> bytes:
    return struct.pack("<BBB", channel, fs, len(samples)) + b"".join(_i24(s) for s in samples)


def parse_ppg(p: bytes):
    ch, fs, n = struct.unpack_from("<BBB", p)
    return ch, fs, [_from_i24(p[3 + 3 * i:6 + 3 * i]) for i in range(n)]


def ecg_payload(fs: int, samples_uv) -> bytes:
    s = [max(-32768, min(32767, int(v))) for v in samples_uv]
    return struct.pack("<HB", fs, len(s)) + struct.pack(f"<{len(s)}h", *s)


def parse_ecg(p: bytes):
    fs, n = struct.unpack_from("<HB", p)
    return fs, list(struct.unpack_from(f"<{n}h", p, 3))


def accel_payload(fs: int, xyz_mg) -> bytes:
    flat = [max(-32768, min(32767, int(v))) for row in xyz_mg for v in row]
    return struct.pack("<BB", fs, len(xyz_mg)) + struct.pack(f"<{len(flat)}h", *flat)


def parse_accel(p: bytes):
    fs, n = struct.unpack_from("<BB", p)
    flat = struct.unpack_from(f"<{3 * n}h", p, 2)
    return fs, [tuple(flat[3 * i:3 * i + 3]) for i in range(n)]


def beat_payload(hr_bpm: int, ibi_ms: int, quality: int) -> bytes:
    return struct.pack("<BHB", hr_bpm, ibi_ms, quality)


def parse_beat(p: bytes):
    return struct.unpack_from("<BHB", p)


@dataclass
class MinuteRecord:
    epoch: int
    hr_bpm: int = 0
    rmssd_ms: int = 0
    spo2: int = 0
    skin_temp_c: float = 0.0
    steps: int = 0
    worn: bool = False
    asleep: bool = False
    moving: bool = False
    charging: bool = False

    SIZE = 12

    def pack(self) -> bytes:
        flags = self.worn | self.asleep << 1 | self.moving << 2 | self.charging << 3
        return struct.pack("<IBBBhHB", self.epoch, self.hr_bpm, min(self.rmssd_ms, 255),
                           self.spo2, round(self.skin_temp_c * 100), self.steps, flags)

    @classmethod
    def unpack(cls, b: bytes) -> "MinuteRecord":
        e, hr, rm, sp, t, st, fl = struct.unpack("<IBBBhHB", b)
        return cls(e, hr, rm, sp, t / 100.0, st, bool(fl & 1), bool(fl & 2),
                   bool(fl & 4), bool(fl & 8))


def minute_payload(records) -> bytes:
    return bytes([len(records)]) + b"".join(r.pack() for r in records)


def parse_minutes(p: bytes):
    n = p[0]
    return [MinuteRecord.unpack(p[1 + 12 * i:13 + 12 * i]) for i in range(n)]


def crc16_ccitt(data: bytes, crc: int = 0xFFFF) -> int:
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def end_payload(count: int, crc: int) -> bytes:
    return struct.pack("<HH", count, crc)


def cmd_stream(bits: int, duration_s: int) -> bytes:
    return struct.pack("<BBH", OP_STREAM, bits, duration_s)


def cmd_sync(from_epoch: int) -> bytes:
    return struct.pack("<BI", OP_SYNC, from_epoch)


def cmd_set_time(epoch: int) -> bytes:
    return struct.pack("<BI", OP_SET_TIME, epoch)


def response(opcode: int, status: int = 0, data: bytes = b"") -> bytes:
    return bytes([opcode, status]) + data
