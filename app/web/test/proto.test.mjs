// Conformance of js/proto.js against protocol/onion_proto.py.  node app/web/test/proto.test.mjs
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
import * as P from "../js/proto.js";

const here = fileURLToPath(new URL(".", import.meta.url));
const v = JSON.parse(execFileSync("python3", [`${here}vectors.py`]).toString());
const hex = (s) => Uint8Array.from(s.match(/../g).map((h) => parseInt(h, 16)));
const tohex = (u8) => Buffer.from(u8).toString("hex");
let n = 0;
const t = (name, fn) => { fn(); n++; console.log(`ok ${n} ${name}`); };

t("beat frame", () => {
  const f = P.parseFrame(hex(v.beat));
  assert.equal(f.type, P.T.BEAT); assert.equal(f.seq, 7); assert.equal(f.tMs, 1796000000123);
  assert.deepEqual(P.parseBeat(f.payload), { hr: 72, ibiMs: 833, quality: 91 });
});
t("ppg int24 and 48-bit time", () => {
  const f = P.parseFrame(hex(v.ppg));
  assert.equal(f.seq, 255); assert.equal(f.tMs, 2 ** 47 + 5);
  assert.deepEqual(P.parsePpg(f.payload), { channel: 2, fs: 25, samples: [0, -1, 8388607, -8388608, 1234] });
});
t("accel", () => {
  const f = P.parseFrame(hex(v.accel));
  assert.deepEqual(P.parseAccel(f.payload), { fs: 25, xyz: [[1, -2, 1000], [-32768, 32767, 0]] });
});
t("minute records", () => {
  const recs = P.parseMinutes(P.parseFrame(hex(v.minutes)).payload);
  assert.equal(recs.length, 5);
  recs.forEach((r, i) => {
    const e = v.minutes_expect[i];
    assert.deepEqual([r.epoch, r.hr, r.rmssd, r.spo2, r.skinC, r.steps, r.worn, r.asleep, r.moving, r.charging],
      [e.epoch, e.hr_bpm, e.rmssd_ms, e.spo2, e.skin_temp_c, e.steps, e.worn, e.asleep, e.moving, e.charging]);
  });
});
t("missing skin temperature and the GET_INFO health byte", () => {
  const b = new Uint8Array(12); const dv = new DataView(b.buffer);
  dv.setUint32(0, 1796000000, true); b[4] = 60; dv.setInt16(7, -32768, true);
  assert.equal(P.parseMinute(b).skinC, null);
  dv.setInt16(7, 3322, true);
  assert.equal(P.parseMinute(b).skinC, 33.22);
  assert.deepEqual(P.parseInfo(Uint8Array.of(1, 0x23, 0, 0, 0, 0x08)), { version: 1, caps: 0x23, health: 8 });
  assert.deepEqual(P.parseInfo(Uint8Array.of(1, 0x23, 0, 0, 0)), { version: 1, caps: 0x23, health: 0 });
});
t("crc and END", () => {
  const p = P.parseFrame(hex(v.minutes)).payload;
  assert.equal(P.crc16(p.subarray(1)), v.crc);
  assert.deepEqual(P.parseEnd(P.parseFrame(hex(v.end)).payload), { count: 5, crc: v.crc });
});
t("frame round trip", () => {
  const f = P.parseFrame(hex(v.ppg));
  assert.equal(tohex(P.frame(f.type, f.seq, f.tMs, f.payload)), v.ppg);
});
t("commands", () => {
  assert.equal(tohex(P.cmd.stream(0x21, 600)), v.cmd_stream);
  assert.equal(tohex(P.cmd.sync(1796000000)), v.cmd_sync);
  assert.equal(tohex(P.cmd.setTime(1796000001)), v.cmd_set_time);
});
console.log(`${n} passed`);
