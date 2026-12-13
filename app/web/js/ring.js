// Talks to an Onion Ring over Web Bluetooth (navigator.bluetooth).
// The same code runs against the simulated ring: sim-bluetooth.js provides a
// navigator.bluetooth look-alike backed by sim/ring/ws_ring.py.
import * as P from "./proto.js";

export class Ring extends EventTarget {
  constructor(bluetooth = navigator.bluetooth) {
    super();
    this.bt = bluetooth;
    this.ch = {};
    this.pending = null;        // control command waiting for its indication
    this.sync = null;           // sync in progress
    this.lastSeq = { live: null, sync: null };
    this.dropped = 0;
  }

  emit(type, detail) { this.dispatchEvent(new CustomEvent(type, { detail })); }

  async connect() {
    if (!this.bt) throw new Error("This browser has no Web Bluetooth. Use Chrome or Edge on desktop or Android.");
    this.device = await this.bt.requestDevice({
      filters: [{ services: [P.UUID.service] }, { namePrefix: "Onion" }],
      optionalServices: [P.UUID.service, P.UUID.hrs, P.UUID.bas, P.UUID.dis],
    });
    this.device.addEventListener("gattserverdisconnected", () => this.emit("disconnected"));
    const server = await this.device.gatt.connect();
    const svc = await server.getPrimaryService(P.UUID.service);
    for (const k of ["ctrl", "live", "sync", "status"]) this.ch[k] = await svc.getCharacteristic(P.UUID[k]);
    this.ch.ctrl.addEventListener("characteristicvaluechanged", (e) => this.onCtrl(e.target.value));
    this.ch.live.addEventListener("characteristicvaluechanged", (e) => this.onLive(e.target.value));
    this.ch.sync.addEventListener("characteristicvaluechanged", (e) => this.onSync(e.target.value));
    await this.ch.ctrl.startNotifications();     // indications
    await this.ch.live.startNotifications();
    await this.ch.sync.startNotifications();
    try {
      const bas = await server.getPrimaryService(P.UUID.bas);
      this.ch.battery = await bas.getCharacteristic(P.UUID.battery);
    } catch { /* optional */ }
    this.info = P.parseInfo(await this.command(P.cmd.getInfo()));
    if (this.info.version !== P.PROTOCOL_VERSION) throw new Error(`ring speaks protocol v${this.info.version}`);
    await this.command(P.cmd.setTime(Math.floor(Date.now() / 1000)));
    this.emit("connected", { name: this.device.name, info: this.info });
    return this.info;
  }

  disconnect() { this.device?.gatt?.disconnect(); }

  static bytes(dataView) { return new Uint8Array(dataView.buffer, dataView.byteOffset, dataView.byteLength); }

  // Writes a command and resolves with the response data when its indication arrives.
  async command(bytes, timeoutMs = 4000) {
    while (this.pending) await this.pending.done.catch(() => {});
    let resolve, reject;
    const done = new Promise((res, rej) => { resolve = res; reject = rej; });
    const timer = setTimeout(() => reject(new Error(`no response to command 0x${bytes[0].toString(16)}`)), timeoutMs);
    this.pending = { op: bytes[0], resolve, reject, done, timer };
    try {
      await this.ch.ctrl.writeValueWithResponse(bytes);
      return await done;
    } finally {
      clearTimeout(timer);
      this.pending = null;
    }
  }

  onCtrl(dv) {
    const b = Ring.bytes(dv), p = this.pending;
    if (!p || b[0] !== p.op) return;
    if (b[1] !== 0) p.reject(new Error(`ring refused command 0x${b[0].toString(16)}: ${P.STATUS_TEXT[b[1]] ?? b[1]}`));
    else p.resolve(b.slice(2));
  }

  checkSeq(kind, seq) {
    const last = this.lastSeq[kind];
    if (last !== null) this.dropped += (seq - last - 1 + 256) % 256;
    this.lastSeq[kind] = seq;
  }

  onLive(dv) {
    const f = P.parseFrame(Ring.bytes(dv));
    this.checkSeq("live", f.seq);
    if (f.type === P.T.BEAT) this.emit("beat", { tMs: f.tMs, ...P.parseBeat(f.payload) });
    else if (f.type === P.T.PPG) this.emit("ppg", { tMs: f.tMs, ...P.parsePpg(f.payload) });
    else if (f.type === P.T.ACCEL) this.emit("accel", { tMs: f.tMs, ...P.parseAccel(f.payload) });
  }

  onSync(dv) {
    const f = P.parseFrame(Ring.bytes(dv)), s = this.sync;
    this.checkSeq("sync", f.seq);
    if (!s) return;
    if (f.type === P.T.MINUTE) {
      s.crc = P.crc16(f.payload.subarray(1, 1 + f.payload[0] * P.MINUTE_SIZE), s.crc);
      s.records.push(...P.parseMinutes(f.payload));
      this.emit("syncprogress", { received: s.records.length });
    } else if (f.type === P.T.END) {
      const end = P.parseEnd(f.payload);
      if (end.count !== s.records.length) s.reject(new Error(`sync: ring sent ${end.count}, got ${s.records.length}`));
      else if (end.crc !== s.crc) s.reject(new Error(`sync: CRC mismatch (ring 0x${end.crc.toString(16)}, app 0x${s.crc.toString(16)})`));
      else s.resolve(s.records);
    }
  }

  // Downloads stored minute records, checks count and CRC, then lets the ring free them.
  async syncMinutes(fromEpoch = 0, { ack = true } = {}) {
    const records = [];
    const result = new Promise((resolve, reject) => { this.sync = { records, crc: 0xffff, resolve, reject }; });
    try {
      await this.command(P.cmd.sync(fromEpoch));
      const recs = await Promise.race([result, new Promise((_, rej) => setTimeout(() => rej(new Error("sync timed out")), 30000))]);
      if (ack && recs.length) await this.command(P.cmd.syncAck(recs[recs.length - 1].epoch));
      return recs;
    } finally {
      this.sync = null;
    }
  }

  async status() { return P.parseStatus(Ring.bytes(await this.ch.status.readValue())); }
  stream(bits, seconds) { return this.command(P.cmd.stream(bits, seconds)); }
  setProfile(p) { return this.command(P.cmd.setProfile(p)); }
  halo(r, g, b, ms = 3000, pattern = 1) { return this.command(P.cmd.halo(pattern, r, g, b, ms)); }
}
