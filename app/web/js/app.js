import * as P from "./proto.js";
import { Ring } from "./ring.js";
import { simBluetooth } from "./sim-bluetooth.js";
import { LineChart } from "./charts.js";

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const SIM_URL = params.get("sim") || "ws://127.0.0.1:8765";
// Days are model estimates for the 27 mAh cell (sim/power/power_model_results.txt), not measured.
const PROFILE_NOTE = ["Heart rate every beat, all day. About 5 days (estimate).",
                      "Heart rate one minute in five. About 6 days (estimate).",
                      "Heart rate one minute in ten. About 11 days (estimate)."];
const LIVE_WINDOW_S = 300;

let ring = null, beats = [], statusTimer = null, streamTimer = null;
const hhmm = (ms) => new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
const hhmmss = (ms) => new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });

const live = new LineChart($("liveChart"), $("liveTip"), {
  gap: 10000,
  ticks: (a, b) => [[a, hhmm(a)], [b, hhmm(b)]],
  fmtTip: (p) => `<b>${p.y} bpm</b> · ${hhmmss(p.x)}${p.q !== undefined ? ` · quality ${p.q}%` : ""}`,
});
const day = new LineChart($("dayChart"), $("dayTip"), {
  yPad: 4, gap: 5 * 60000,
  ticks: (a, b) => { const t = []; const h = 3 * 3600e3; for (let x = Math.ceil(a / h) * h; x <= b; x += h) t.push([x, hhmm(x)]); return t; },
  fmtTip: (p) => `<b>${p.y} bpm</b> · ${hhmm(p.x)}${p.r.asleep ? " · asleep" : ""}${p.r.rmssd ? ` · HRV ${p.r.rmssd} ms` : ""}${p.r.steps ? ` · ${p.r.steps} steps` : ""}`,
});

function setConn(state, text) { $("conn").dataset.state = state; $("connText").textContent = text; }
function showError(e) { $("connectError").textContent = e?.message || String(e); console.error(e); }

async function connect(bluetooth) {
  $("connectError").textContent = "";
  setConn("busy", "Connecting…");
  ring = new Ring(bluetooth);
  ring.addEventListener("beat", (e) => onBeat(e.detail));
  ring.addEventListener("disconnected", () => {
    setConn("off", "Disconnected"); clearInterval(statusTimer); clearInterval(streamTimer);
    $("dash").hidden = true; $("connectCard").hidden = false;
  });
  ring.addEventListener("syncprogress", (e) => { $("syncState").textContent = `Receiving… ${e.detail.received} records`; });
  try {
    const info = await ring.connect();
    window.__ring = ring;
    setConn("on", ring.device.name || "Onion Ring");
    $("connectCard").hidden = true; $("dash").hidden = false;
    live.draw();
    await ring.stream(P.STREAM.BEATS, 600);
    streamTimer = setInterval(() => ring.stream(P.STREAM.BEATS, 600).catch(() => {}), 500e3);
    await refreshStatus(info);
    statusTimer = setInterval(() => refreshStatus(info).catch(() => {}), 15000);
  } catch (e) {
    setConn("off", "Not connected"); showError(e);
  }
}

async function refreshStatus(info) {
  const s = await ring.status();
  $("battery").hidden = false; $("battery").textContent = `Battery ${s.battery}%`;
  document.querySelectorAll("#profile button").forEach((b) => b.setAttribute("aria-checked", String(+b.dataset.p === s.profile)));
  $("profileNote").textContent = PROFILE_NOTE[s.profile] ?? "";
  const caps = Object.entries(P.STREAM).filter(([, bit]) => info.caps & bit).map(([k]) => k.toLowerCase()).join(", ");
  const down = Object.entries(P.HEALTH).filter(([, bit]) => info.health & bit).map(([k]) => k).join(", ");
  $("ringInfo").innerHTML = `<dt>Protocol</dt><dd>v${info.version}</dd><dt>Streams</dt><dd>${caps}</dd>` +
    `<dt>Sensors</dt><dd>${down ? "not answering: " + down : "all answering"}</dd>` +
    `<dt>Stored</dt><dd>${s.pending} minutes</dd><dt>Worn</dt><dd>${s.worn ? "yes" : "no"}</dd>`;
}

function onBeat(b) {
  $("hr").textContent = b.hr;
  $("quality").textContent = `quality ${b.quality}%`;
  beats.push({ x: b.tMs, y: b.hr, q: b.quality });
  const cut = b.tMs - LIVE_WINDOW_S * 1000;
  beats = beats.filter((p) => p.x >= cut);
  live.set(beats);
  $("liveRange").textContent = `last ${Math.round((beats.at(-1).x - beats[0].x) / 60000) || "<1"} min`;
  // pulse the ring at the reported beat interval
  const pulse = $("pulse");
  clearInterval(onBeat.t);
  const tick = () => { pulse.classList.remove("beat"); void pulse.getBBox(); pulse.classList.add("beat"); };
  tick(); onBeat.t = setInterval(tick, Math.max(300, b.ibiMs));
  $("dropped").textContent = ring.dropped ? `· ${ring.dropped} frames lost` : "";
}

async function doSync() {
  const btn = $("btnSync"); btn.disabled = true;
  $("syncState").textContent = "Syncing…";
  try {
    const t0 = performance.now();
    const recs = await ring.syncMinutes(0);
    $("syncState").textContent = `${recs.length} minute records received in ${((performance.now() - t0) / 1000).toFixed(1)} s, count and CRC verified, ring memory freed.`;
    if (recs.length) renderDay(recs);
    refreshStatus(ring.info).catch(() => {});
  } catch (e) {
    $("syncState").textContent = `Sync failed: ${e.message}`;
  } finally { btn.disabled = false; }
}

function renderDay(recs) {
  const pts = recs.map((r) => ({ x: r.epoch * 1000, y: r.hr, r }));
  const bands = []; let start = null;
  recs.forEach((r, i) => {
    if (r.asleep && start === null) start = r.epoch * 1000;
    if ((!r.asleep || i === recs.length - 1) && start !== null) { bands.push([start, r.epoch * 1000]); start = null; }
  });
  day.set(pts, bands);
  const sleep = recs.filter((r) => r.asleep && r.hr), awake = recs.filter((r) => !r.asleep && r.hr);
  const mean = (a) => a.reduce((s, v) => s + v, 0) / Math.max(1, a.length);
  const sorted = sleep.map((r) => r.hr).sort((a, b) => a - b);
  const resting = sorted.length ? sorted[Math.floor(sorted.length * 0.1)] : 0;
  const tiles = [
    [resting, "bpm", "Resting heart rate"],
    [Math.round(mean(sleep.map((r) => r.rmssd))), "ms", "Night HRV (RMSSD)"],
    [`${Math.floor(sleep.length / 60)}h ${String(sleep.length % 60).padStart(2, "0")}`, "", "Asleep"],
    [recs.reduce((s, r) => s + r.steps, 0).toLocaleString(), "", "Steps"],
    [Math.max(...awake.map((r) => r.hr), 0), "bpm", "Peak heart rate"],
  ];
  $("tiles").innerHTML = tiles.map(([v, u, k]) => `<div class="tile"><div class="v">${v}<small>${u}</small></div><div class="k">${k}</div></div>`).join("");
  $("tiles").hidden = false; $("dayWrap").hidden = false;
  day.draw();
  $("dayTable").innerHTML = "<tr><th>Time</th><th>HR</th><th>HRV ms</th><th>SpO2</th><th>Skin °C</th><th>Steps</th><th>Asleep</th></tr>" +
    recs.filter((_, i) => i % 15 === 0).map((r) => `<tr><td>${hhmm(r.epoch * 1000)}</td><td>${r.hr}</td><td>${r.rmssd}</td><td>${r.spo2 || "–"}</td><td>${r.skinC === null ? "–" : r.skinC.toFixed(1)}</td><td>${r.steps}</td><td>${r.asleep ? "yes" : ""}</td></tr>`).join("");
}

async function setHalo(hex) {
  const n = parseInt(hex.slice(1), 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255;
  document.documentElement.style.setProperty("--halo", hex);
  const viz = $("ringViz"); viz.classList.add("lit");
  clearTimeout(setHalo.t); setHalo.t = setTimeout(() => viz.classList.remove("lit"), 3000);
  try { await ring.halo(r, g, b, 3000); } catch (e) { showError(e); }
}

$("btnConnect").onclick = () => connect(navigator.bluetooth);
$("btnSim").onclick = () => connect(simBluetooth(SIM_URL));
$("btnSync").onclick = doSync;
document.querySelectorAll("#profile button").forEach((b) => (b.onclick = async () => {
  try { await ring.setProfile(+b.dataset.p); await refreshStatus(ring.info); } catch (e) { showError(e); }
}));
document.querySelectorAll("#swatches button").forEach((b) => { b.style.background = b.dataset.c; b.onclick = () => setHalo(b.dataset.c); });
$("haloPick").onchange = (e) => setHalo(e.target.value);
if (!navigator.bluetooth) $("btnConnect").title = "Web Bluetooth needs Chrome or Edge";
if (params.has("sim")) $("btnSim").classList.replace("ghost", "primary");
