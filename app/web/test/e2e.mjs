// The web app, in headless Chromium, against the simulated ring.
//   node app/web/test/e2e.mjs [--shots DIR]
// Starts sim/ring/ws_ring.py at 10x speed and a static server, then drives the
// app through ring.js's Web Bluetooth code path (via sim-bluetooth.js).
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";
import path from "node:path";
import assert from "node:assert/strict";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const root = path.resolve(fileURLToPath(new URL(".", import.meta.url)), "../../..");
const shots = process.argv.includes("--shots") ? process.argv[process.argv.indexOf("--shots") + 1] : null;
const WS = 18765, HTTP = 18080;
const procs = [];
const start = (cmd, args, cwd, ready) => new Promise((res, rej) => {
  const p = spawn(cmd, args, { cwd, stdio: ["ignore", "pipe", "pipe"] });
  procs.push(p);
  const on = (d) => { if (d.toString().includes(ready)) res(p); };
  p.stdout.on("data", on); p.stderr.on("data", on);
  p.on("exit", (c) => rej(new Error(`${cmd} exited ${c}`)));
  setTimeout(() => rej(new Error(`${cmd} did not start`)), 60000);
});
let failed = 0;
const check = (name, ok, detail = "") => { console.log(`${ok ? "ok" : "FAIL"}: ${name}${detail ? ` (${detail})` : ""}`); if (!ok) failed++; };

try {
  await start("python3", ["-m", "sim.ring.ws_ring", "--port", String(WS), "--speed", "10"], root, "simulated Onion Ring");
  await start("python3", ["-m", "http.server", String(HTTP), "--bind", "127.0.0.1"], path.join(root, "app/web"), "Serving");
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1100, height: 1300 }, deviceScaleFactor: shots ? 2 : 1 });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto(`http://127.0.0.1:${HTTP}/?sim=ws://127.0.0.1:${WS}`);
  if (shots) await page.screenshot({ path: `${shots}/connect.png` });
  await page.click("#btnSim");
  await page.waitForSelector("#dash:not([hidden])", { timeout: 15000 });
  check("connected through the Web Bluetooth code path", true);
  const dbg = () => page.evaluate(() => window.__ring.device.debug());
  const d0 = await dbg();
  check("ring clock set by the app", d0.time_set && Math.abs(d0.now_ms - Date.now()) < 5000);

  // live heart rate: 60 s of ring time at 10x
  await page.waitForTimeout(6000);
  const shown = Number(await page.textContent("#hr"));
  const d1 = await dbg();
  const beats = d1.sent_beats.filter(([, t]) => t !== null);
  const mae = beats.reduce((s, [h, t]) => s + Math.abs(h - t), 0) / beats.length;
  check("live beats received and shown", Number.isFinite(shown) && shown > 30, `${beats.length} beats, showing ${shown} bpm`);
  check("streamed HR matches ground truth (MAE <= 5 bpm)", mae <= 5, `MAE ${mae.toFixed(2)} bpm`);
  check("shown value is the last beat sent", shown === d1.sent_beats.at(-1)[0]);

  // profile
  await page.click('#profile button[data-p="2"]');
  await page.waitForTimeout(300);
  check("profile set on the ring", (await dbg()).profile === 2);

  // halo
  await page.click('#swatches button[data-c="#0a84ff"]');
  await page.waitForTimeout(300);
  const h = (await dbg()).halo;
  check("halo colour sent", h[0] === 10 && h[1] === 132 && h[2] === 255, JSON.stringify(h));
  if (shots) await page.screenshot({ path: `${shots}/live.png` });

  // sync
  const before = (await dbg()).stored;
  await page.click("#btnSync");
  await page.waitForFunction(() => /verified|failed/.test(document.querySelector("#syncState").textContent), null, { timeout: 30000 });
  const syncText = await page.textContent("#syncState");
  check("sync verified by count and CRC", /verified/.test(syncText), syncText);
  check("all stored minutes received", syncText.startsWith(`${before} minute`), `ring had ${before}`);
  await page.waitForTimeout(300);
  check("ring memory freed after SYNC_ACK", (await dbg()).stored === 0);
  const tiles = await page.$$eval(".tile .v", (els) => els.map((e) => e.textContent));
  check("day summary tiles rendered", tiles.length === 5, tiles.join(" | "));
  if (shots) {
    await page.hover("#dayChart", { position: { x: 600, y: 100 } });
    await page.screenshot({ path: `${shots}/day.png`, fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(300);
    await page.screenshot({ path: `${shots}/phone.png`, fullPage: true });
  }
  check("no page errors", errors.length === 0, errors.join("; "));
  await browser.close();
} catch (e) {
  console.error(e); failed++;
} finally {
  procs.forEach((p) => p.kill());
}
console.log(failed ? `FAIL: ${failed} check(s)` : "PASS");
process.exit(failed ? 1 : 0);
