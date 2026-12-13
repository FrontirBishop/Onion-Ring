// Small canvas line charts: one series, recessive grid, crosshair + tooltip on hover.
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export class LineChart {
  // opts: { yPad, fmtX(x), fmtTip(point), bands: [[x0,x1]] }
  constructor(canvas, tip, opts = {}) {
    this.c = canvas; this.tip = tip; this.o = opts; this.pts = []; this.bands = [];
    this.hover = null;
    canvas.style.height = `${canvas.getAttribute("height")}px`;   // fixed CSS height; backing store follows DPR
    canvas.addEventListener("pointermove", (e) => { this.hover = e.offsetX; this.draw(); });
    canvas.addEventListener("pointerleave", () => { this.hover = null; this.draw(); });
    new ResizeObserver(() => this.draw()).observe(canvas);
  }
  set(points, bands = []) { this.pts = points; this.bands = bands; this.draw(); }

  draw() {
    const c = this.c, dpr = window.devicePixelRatio || 1;
    const W = c.clientWidth, H = c.clientHeight || +c.getAttribute("height");
    if (!W) return;
    c.width = W * dpr; c.height = H * dpr;
    const g = c.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, W, H);
    const pts = this.pts.filter((p) => p.y > 0);
    const L = 34, R = 8, T = 8, B = 20;
    if (pts.length < 2) {
      g.fillStyle = css("--text-secondary"); g.font = "13px system-ui";
      g.fillText("Waiting for data", L, H / 2);
      if (this.tip) this.tip.hidden = true;
      return;
    }
    const x0 = this.o.xMin ?? pts[0].x, x1 = this.o.xMax ?? pts[pts.length - 1].x;
    let lo = Math.min(...pts.map((p) => p.y)), hi = Math.max(...pts.map((p) => p.y));
    const pad = this.o.yPad ?? 5; lo = Math.floor((lo - pad) / 10) * 10; hi = Math.ceil((hi + pad) / 10) * 10;
    const X = (x) => L + (x - x0) / Math.max(1e-9, x1 - x0) * (W - L - R);
    const Y = (y) => T + (hi - y) / (hi - lo) * (H - T - B);
    // bands (e.g. asleep)
    g.fillStyle = css("--sleep");
    for (const [a, b] of this.bands) g.fillRect(X(a), T, Math.max(1, X(b) - X(a)), H - T - B);
    // grid + y labels
    g.strokeStyle = css("--line"); g.lineWidth = 1; g.fillStyle = css("--text-secondary"); g.font = "11px system-ui";
    const step = hi - lo > 60 ? 20 : 10;
    for (let v = lo; v <= hi; v += step) {
      g.beginPath(); g.moveTo(L, Y(v) + .5); g.lineTo(W - R, Y(v) + .5); g.stroke();
      g.fillText(String(v), 4, Y(v) + 4);
    }
    // x labels
    if (this.o.ticks) for (const [x, label] of this.o.ticks(x0, x1)) {
      const w = g.measureText(label).width;
      g.fillText(label, Math.min(W - R - w, Math.max(L, X(x) - w / 2)), H - 5);
    }
    // line, broken at gaps
    g.strokeStyle = css("--series-1"); g.lineWidth = 2; g.lineJoin = "round"; g.lineCap = "round";
    const gap = this.o.gap ?? Infinity;
    g.beginPath();
    pts.forEach((p, i) => (i && p.x - pts[i - 1].x <= gap ? g.lineTo(X(p.x), Y(p.y)) : g.moveTo(X(p.x), Y(p.y))));
    g.stroke();
    // crosshair + tooltip
    if (this.hover !== null && this.tip) {
      const xv = x0 + (this.hover - L) / (W - L - R) * (x1 - x0);
      let best = pts[0];
      for (const p of pts) if (Math.abs(p.x - xv) < Math.abs(best.x - xv)) best = p;
      g.strokeStyle = css("--text-secondary"); g.lineWidth = 1;
      g.beginPath(); g.moveTo(X(best.x) + .5, T); g.lineTo(X(best.x) + .5, H - B); g.stroke();
      g.fillStyle = css("--series-1"); g.strokeStyle = css("--surface-1"); g.lineWidth = 2;
      g.beginPath(); g.arc(X(best.x), Y(best.y), 4.5, 0, 2 * Math.PI); g.fill(); g.stroke();
      this.tip.hidden = false;
      this.tip.innerHTML = this.o.fmtTip(best);
      const tx = Math.min(W - this.tip.offsetWidth - 4, Math.max(0, X(best.x) + 10));
      this.tip.style.left = `${tx}px`; this.tip.style.top = `${Math.max(0, Y(best.y) - 10)}px`;
    } else if (this.tip) this.tip.hidden = true;
  }
}
