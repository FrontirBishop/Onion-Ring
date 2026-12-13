// A navigator.bluetooth look-alike backed by the simulated ring (sim/ring/ws_ring.py).
// Open the app with ?sim=ws://127.0.0.1:8765 to use it. Only the subset of Web
// Bluetooth the app uses is implemented, with the same names and semantics.
import { UUID } from "./proto.js";

const NAMES = new Map([[UUID.ctrl, "ctrl"], [UUID.live, "live"], [UUID.sync, "sync"], [UUID.status, "status"],
                       [UUID.battery, "bas"], [UUID.hrm, "hrs"]]);
const hex = (u8) => Array.from(u8, (b) => b.toString(16).padStart(2, "0")).join("");
const unhex = (s) => new Uint8Array((s.match(/../g) || []).map((h) => parseInt(h, 16)));

class SimCharacteristic extends EventTarget {
  constructor(link, uuid) { super(); this.link = link; this.uuid = uuid; this.name = NAMES.get(uuid); }
  async readValue() { const d = unhex(await this.link.call({ op: "read", char: this.name })); return new DataView(d.buffer); }
  async writeValueWithResponse(bytes) { await this.link.call({ op: "write", char: this.name, data: hex(bytes) }); }
  writeValue(bytes) { return this.writeValueWithResponse(bytes); }
  async startNotifications() { await this.link.call({ op: "subscribe", char: this.name, on: true }); this.link.subs.set(this.name, this); return this; }
  async stopNotifications() { await this.link.call({ op: "subscribe", char: this.name, on: false }); this.link.subs.delete(this.name); return this; }
  deliver(u8) {
    const ev = new Event("characteristicvaluechanged");
    Object.defineProperty(ev, "target", { value: { value: new DataView(u8.buffer) } });
    this.dispatchEvent(ev);
  }
}

class SimService {
  constructor(link, uuid) { this.link = link; this.uuid = uuid; }
  async getCharacteristic(uuid) {
    if (!NAMES.has(uuid)) throw new DOMException("No characteristic matching UUID", "NotFoundError");
    return new SimCharacteristic(this.link, uuid);
  }
}

class SimLink {
  constructor(url) { this.url = url; this.subs = new Map(); this.next = 1; this.waiting = new Map(); }
  open() {
    return new Promise((resolve, reject) => {
      this.ws = new WebSocket(this.url);
      this.ws.onopen = () => resolve();
      this.ws.onerror = () => reject(new DOMException(`Simulated ring not reachable at ${this.url}`, "NetworkError"));
      this.ws.onclose = () => this.onclose?.();
      this.ws.onmessage = (e) => {
        const m = JSON.parse(e.data);
        if (m.op === "notify") return this.subs.get(m.char)?.deliver(unhex(m.data));
        const w = this.waiting.get(m.id);
        if (!w) return;
        this.waiting.delete(m.id);
        m.ok ? w.resolve(m.data) : w.reject(new DOMException(m.error, "NotSupportedError"));
      };
    });
  }
  call(msg) {
    const id = this.next++;
    return new Promise((resolve, reject) => {
      this.waiting.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, ...msg }));
    });
  }
  close() { this.ws?.close(); }
}

class SimDevice extends EventTarget {
  constructor(url) {
    super();
    this.name = "Onion Ring (simulated)";
    this.id = "sim";
    const dev = this;
    this.gatt = {
      connected: false,
      async connect() {
        dev.link = new SimLink(url);
        dev.link.onclose = () => { this.connected = false; dev.dispatchEvent(new Event("gattserverdisconnected")); };
        await dev.link.open();
        this.connected = true;
        return this;
      },
      disconnect() { dev.link?.close(); },
      async getPrimaryService(uuid) { return new SimService(dev.link, uuid); },
    };
  }
  debug() { return this.link.call({ op: "debug" }); }
}

export function simBluetooth(url) {
  return {
    simulated: true,
    async getAvailability() { return true; },
    async requestDevice() { const d = new SimDevice(url); this.lastDevice = d; return d; },
  };
}
