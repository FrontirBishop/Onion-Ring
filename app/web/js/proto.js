// Onion Ring Bluetooth protocol v1 (docs/ble-protocol.md), browser side.
// Conformance: test/proto.test.mjs checks every function against vectors made by
// protocol/onion_proto.py, the reference implementation.

export const PROTOCOL_VERSION = 1;
export const MAX_PAYLOAD = 236;
export const HDR = 8;

export const T = { PPG: 1, ECG: 2, ACCEL: 3, TEMP: 4, EDA: 5, BEAT: 6, GESTURE: 7,
                   MINUTE: 0x20, EVENT: 0x21, END: 0x2f };
export const HEALTH = { "optical sensor": 1, accelerometer: 2, "skin temperature": 4, "shell temperature": 8, PMIC: 16 };
export const OP = { GET_INFO: 0x01, SET_TIME: 0x02, STREAM: 0x10, SYNC: 0x20, SYNC_ACK: 0x21,
                    SET_PROFILE: 0x30, HALO: 0x40, HAPTIC: 0x41, CONTROLLER: 0x50 };
export const STREAM = { PPG: 1, ECG: 2, ACCEL: 4, TEMP: 8, EDA: 16, BEATS: 32, GESTURES: 64 };
// enum ring_status in firmware/lib/ring_proto.h
export const STATUS_TEXT = { 0: "ok", 1: "bad length", 2: "unknown command", 3: "bad argument", 4: "refused for now" };

const RING = (n) => `${n}-6f6e-696f-6e72-696e67763200`;
export const UUID = {
  service: RING("0a1f0001"), ctrl: RING("0a1f0002"), live: RING("0a1f0003"),
  sync: RING("0a1f0004"), status: RING("0a1f0005"),
  hrs: 0x180d, hrm: 0x2a37, bas: 0x180f, battery: 0x2a19, dis: 0x180a,
};

const dv = (u8) => new DataView(u8.buffer, u8.byteOffset, u8.byteLength);

export function parseFrame(u8) {
  if (u8.length < HDR) throw new Error(`frame too short: ${u8.length}`);
  let t = 0;
  for (let i = 7; i >= 2; i--) t = t * 256 + u8[i];          // 48-bit LE, exact in a double
  return { type: u8[0], seq: u8[1], tMs: t, payload: u8.subarray(HDR) };
}

export function frame(type, seq, tMs, payload) {
  if (payload.length > MAX_PAYLOAD) throw new Error("payload too long");
  const out = new Uint8Array(HDR + payload.length);
  out[0] = type; out[1] = seq & 0xff;
  let t = Math.floor(tMs);
  for (let i = 2; i < 8; i++) { out[i] = t % 256; t = Math.floor(t / 256); }
  out.set(payload, HDR);
  return out;
}

export function parseBeat(p) {
  const v = dv(p);
  return { hr: v.getUint8(0), ibiMs: v.getUint16(1, true), quality: v.getUint8(3) };
}

export function parsePpg(p) {
  const n = p[2], s = [];
  for (let i = 0; i < n; i++) {
    let x = p[3 + 3 * i] | (p[4 + 3 * i] << 8) | (p[5 + 3 * i] << 16);
    if (x & 0x800000) x -= 0x1000000;
    s.push(x);
  }
  return { channel: p[0], fs: p[1], samples: s };
}

export function parseAccel(p) {
  const v = dv(p), n = p[1], xyz = [];
  for (let i = 0; i < n; i++) xyz.push([0, 1, 2].map((k) => v.getInt16(2 + 6 * i + 2 * k, true)));
  return { fs: p[0], xyz };
}

export const MINUTE_SIZE = 12;

export function parseMinute(b) {
  const v = dv(b), fl = b[11];
  return { epoch: v.getUint32(0, true), hr: b[4], rmssd: b[5], spo2: b[6],
           skinC: v.getInt16(7, true) === -32768 ? null : v.getInt16(7, true) / 100, steps: v.getUint16(9, true),
           worn: !!(fl & 1), asleep: !!(fl & 2), moving: !!(fl & 4), charging: !!(fl & 8) };
}

export function parseMinutes(p) {
  const n = p[0], recs = [];
  if (p.length < 1 + n * MINUTE_SIZE) throw new Error("minute frame truncated");
  for (let i = 0; i < n; i++) recs.push(parseMinute(p.subarray(1 + MINUTE_SIZE * i, 1 + MINUTE_SIZE * (i + 1))));
  return recs;
}

export function parseEnd(p) {
  const v = dv(p);
  return { count: v.getUint16(0, true), crc: v.getUint16(2, true) };
}

export function crc16(u8, crc = 0xffff) {
  for (const byte of u8) {
    crc ^= byte << 8;
    for (let k = 0; k < 8; k++) crc = crc & 0x8000 ? ((crc << 1) ^ 0x1021) & 0xffff : (crc << 1) & 0xffff;
  }
  return crc;
}

export function parseStatus(u8) {
  const v = dv(u8), f = u8[1];
  return { battery: u8[0], worn: !!(f & 1), charging: !!(f & 2), controller: !!(f & 4),
           streaming: !!(f & 8), profile: u8[2], lastError: u8[3], pending: v.getUint32(4, true) };
}

export function parseInfo(data) {
  // health (byte 5, newer rings): bit set = part not answering (1 optical, 2 accelerometer,
  // 4 skin temperature, 8 shell temperature, 16 PMIC)
  return { version: data[0], caps: dv(data).getUint32(1, true), health: data.length > 5 ? data[5] : 0 };
}

// Standard Heart Rate Measurement (0x2A37): flags, then uint8 or uint16 bpm.
export function parseHrm(u8) {
  return u8[0] & 1 ? dv(u8).getUint16(1, true) : u8[1];
}

const u32 = (x) => [x & 0xff, (x >>> 8) & 0xff, (x >>> 16) & 0xff, (x >>> 24) & 0xff];
const u16 = (x) => [x & 0xff, (x >>> 8) & 0xff];

export const cmd = {
  getInfo: () => Uint8Array.of(OP.GET_INFO),
  setTime: (epoch) => Uint8Array.of(OP.SET_TIME, ...u32(epoch)),
  stream: (bits, seconds) => Uint8Array.of(OP.STREAM, bits, ...u16(seconds)),
  sync: (fromEpoch) => Uint8Array.of(OP.SYNC, ...u32(fromEpoch)),
  syncAck: (upTo) => Uint8Array.of(OP.SYNC_ACK, ...u32(upTo)),
  setProfile: (p) => Uint8Array.of(OP.SET_PROFILE, p),
  halo: (pattern, r, g, b, ms) => Uint8Array.of(OP.HALO, pattern, r, g, b, ...u16(ms)),
  haptic: (pattern, strength) => Uint8Array.of(OP.HAPTIC, pattern, strength),
  controller: (on) => Uint8Array.of(OP.CONTROLLER, on ? 1 : 0),
};
