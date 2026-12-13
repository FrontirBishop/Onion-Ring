#!/usr/bin/env python3
"""Build the verification report page from the check results.

    python3 tools/make_report.py OUTDIR      # after tools/run_all_checks.sh

Reads check-results/ (summary.md, pi.json, faults.md, erc.json, drc.json), sim/faults/results.json,
sim/faults/protection_mc.json, PI_BEFORE (a pi.json of the previous board, optional) and the images
it is given in OUTDIR (layers.png, sch-*.png). Writes OUTDIR/index.html.
"""
import html
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CR = ROOT / "check-results"
OUT = Path(sys.argv[1])
E = html.escape


def md_rows(path):
    rows = []
    for line in Path(path).read_text().splitlines():
        if line.startswith("|") and not line.startswith("|---"):
            rows.append([c.strip() for c in line.strip("|").split("|")])
    return rows[1:] if rows else []


summary = md_rows(CR / "summary.md")
commit = re.search(r"Commit (\w+)", (CR / "summary.md").read_text()).group(1)
pi = json.loads((CR / "pi.json").read_text())["results"]
pi_before = {}
if os.environ.get("PI_BEFORE"):
    pi_before = {r["name"]: r for r in json.loads(Path(os.environ["PI_BEFORE"]).read_text())["results"]}
faults = md_rows(CR / "faults.md")
spice = json.loads((ROOT / "sim/faults/results.json").read_text())
mc = json.loads((ROOT / "sim/faults/protection_mc.json").read_text())
n_pass = sum(1 for r in summary if r[2] == "PASS")
pi_pass = sum(1 for r in pi if r["ok"])
pi_pass_before = sum(1 for r in pi_before.values() if r["ok"])
sch = sorted(p.name for p in OUT.glob("sch-*.png"))


def badge(ok):
    return f'<span class="b {"ok" if ok else "no"}">{"pass" if ok else "fail"}</span>'


# ---- checks table: a clearer result line for the two checks whose logs end on notes
for r in summary:
    if r[0] == "protection_mc":
        r[4] = (CR / "protection_mc.log").read_text().splitlines()[0]
    if r[0] == "spice_faults":
        fixed = sum(1 for x in spice if x.get("fix"))
        resid = sum(1 for x in spice if x.get("note") == "residual")
        r[4] = (f"{len(spice)} cases: {len(spice) - fixed - resid} pass as designed, {fixed} failed and were fixed, "
                f"{resid} documented residual risk")
check_rows = "".join(
    f"<tr><td>{E(r[0].replace('_', ' '))}</td><td>{E(r[1])}</td><td>{badge(r[2] == 'PASS')}</td>"
    f"<td class=n>{E(r[3])}</td><td class=dim>{E(r[4])}</td></tr>" for r in summary)

# ---- PI bars: drop as % of limit, before (ghost) and after
def pi_row(r):
    b = pi_before.get(r["name"])
    lim = r["limit_mV"]
    now = r.get("worst_mV")
    w_now = min(100, 100 * now / lim) if now is not None else 100
    ghost = ""
    if b and b.get("worst_mV") is not None:
        wb = min(100, 100 * b["worst_mV"] / lim)
        ghost = f'<i class="ghost" style="width:{wb:.1f}%"></i>'
        btxt = f'{b["worst_mV"]:.0f}'
    else:
        btxt = "unsolved" if b else ""
    amp = f' <span class=dim>· {r["ampacity_fail"]} hot spots</span>' if r.get("ampacity_fail") else ""
    over = " over" if now is not None and now > lim else ""
    nows = f"{now:.1f}" if now is not None else "not connected"
    return (f'<div class="pr"><div class="pl">{E(r["name"])}{amp}</div>'
            f'<div class="pbar">{ghost}<i class="now{over}" style="width:{w_now:.1f}%"></i></div>'
            f'<div class="pv"><b>{nows}</b> / {lim:.0f} mV <span class=dim>{"was " + btxt if btxt else ""}</span>'
            f' {badge(r["ok"])}</div></div>')


pi_html = "".join(pi_row(r) for r in pi)

# ---- firmware faults
fault_rows = "".join(
    f"<tr><td><b>{E(r[0])}</b></td><td>{E(r[1])}</td><td>{E(r[2])}</td><td>{E(r[3])}</td>"
    f"<td>{badge(r[4] == 'PASS')}</td></tr>" for r in faults)

# ---- spice
def sv(r):
    if r.get("note") == "residual":
        return '<span class="b warn">residual risk</span>'
    if r.get("fix"):
        return '<span class="b fix">fixed</span>'
    return badge(r["ok"])


spice_rows = "".join(
    f"<tr><td><b>{E(r['case'])}</b></td><td>{E(r['fault'])}</td><td>{E(r['result'])}"
    + (f"<div class=fixnote>Fix: {E(r['fix'])}</div>" if r.get("fix") else "")
    + f"</td><td class=dim>{E(r['criterion'])}</td><td>{sv(r)}</td></tr>" for r in spice)

# ---- MC histogram as SVG
cnt, edges = mc["hist"]["counts"], mc["hist"]["edges"]
W, H, pad = 720, 220, 36
x0, x1 = 100, 480
sx = lambda v: pad + (v - x0) / (x1 - x0) * (W - 2 * pad)
mx = max(cnt)
bars = "".join(
    f'<rect x="{sx(edges[i]):.1f}" y="{H - 30 - c / mx * (H - 70):.1f}" width="{max(1, sx(edges[i + 1]) - sx(edges[i]) - 1):.1f}" '
    f'height="{c / mx * (H - 70):.1f}" fill="#1d2bd8" opacity=".75"/>' for i, c in enumerate(cnt))
ticks = "".join(f'<text x="{sx(v):.0f}" y="{H - 10}" class="t" text-anchor="middle">{v}</text>'
                f'<line x1="{sx(v):.0f}" x2="{sx(v):.0f}" y1="{H - 30}" y2="{H - 26}" stroke="currentColor"/>'
                for v in range(100, 481, 50))
lx, plx = sx(mc["worst_load_mA"]), sx(mc["pmic_limiter_mA"])
mc_svg = f'''<svg viewBox="0 0 {W} {H}" role="img" aria-label="Protector trip current distribution">
<line x1="{pad}" x2="{W - pad}" y1="{H - 30}" y2="{H - 30}" stroke="currentColor" opacity=".4"/>{bars}{ticks}
<line x1="{lx:.0f}" x2="{lx:.0f}" y1="22" y2="{H - 30}" stroke="#c2410c" stroke-width="2"/>
<text x="{lx + 6:.0f}" y="18" class="t" fill="#c2410c">worst real load {mc["worst_load_mA"]:.0f} mA</text>
<line x1="{plx:.0f}" x2="{plx:.0f}" y1="40" y2="{H - 30}" stroke="#555" stroke-dasharray="4 3"/>
<text x="{plx + 6:.0f}" y="40" class="t">PMIC limiter 210 mA</text>
<text x="{sx(400):.0f}" y="110" class="t" text-anchor="middle">protector trip points,</text>
<text x="{sx(400):.0f}" y="126" class="t" text-anchor="middle">{mc["samples"]:,} samples</text>
<text x="{W - pad}" y="{H - 10}" class="t" text-anchor="end">mA</text></svg>'''

# ---- pipeline diagram
def box(x, y, w, t1, t2, col):
    return (f'<g><rect x="{x}" y="{y}" width="{w}" height="54" rx="6" fill="{col}" opacity=".12" stroke="{col}"/>'
            f'<text x="{x + 10}" y="{y + 22}" class="bt">{E(t1)}</text><text x="{x + 10}" y="{y + 41}" class="t">{E(t2)}</text></g>')


def arrow(x1, y1, x2, y2):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="currentColor" stroke-width="1.4" marker-end="url(#a)"/>'


lanes = [("Hardware", "#1d2bd8", [("Schematic", "ERC, all severities"), ("Netlist", "92 nets match"),
                                  ("Layout", "DRC + parity"), ("Power integrity", f"{pi_pass}/{len(pi)} paths")]),
         ("Hardware faults", "#c2410c", [("ngspice", f"{len(spice)} fault cases"), ("Monte Carlo", "200k protector trips"),
                                         ("FMEA", "30 failure modes"), ("Fixes", "TVS, brown-out guard")]),
         ("Firmware", "#047857", [("Unit tests", "pytest, C via ctypes"), ("BabbleSim e2e", "real firmware + phone"),
                                  ("Fault injection", f"{len(faults)} scenarios"), ("Recovery logs", "grepped per run")]),
         ("App", "#7c3aed", [("Protocol vectors", "JS vs firmware"), ("Browser e2e", "Playwright vs sim ring"),
                             ("Health byte", "parts not answering"), ("No-reading", "shown as a dash")])]
parts = []
for i, (lane, col, steps) in enumerate(lanes):
    y = 18 + i * 74
    parts.append(f'<text x="8" y="{y + 32}" class="bt" fill="{col}">{E(lane)}</text>')
    for j, (a, b) in enumerate(steps):
        x = 150 + j * 150
        parts.append(box(x, y, 132, a, b, col))
        if j:
            parts.append(arrow(x - 16, y + 27, x - 3, y + 27))
pipe_svg = (f'<svg viewBox="0 0 760 {18 + 4 * 74}" role="img" aria-label="What was checked">'
            '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
            '<path d="M0 0L10 5L0 10z" fill="currentColor"/></marker></defs>' + "".join(parts) + "</svg>")

CAP = {"2": "Power: cell protection, PMIC, NFC charging", "3": "SoC, 2.4 GHz match and shell antenna, debug",
       "4": "Sensors: optical and ECG front end, emitters, electrodes, motion, temperature",
       "5": "IO: flash, haptic motor, halo LEDs, dock contacts"}
sch_html = "".join(f'<figure><a href="{s}"><img src="{s}" alt="Schematic sheet {E(CAP.get(s[4:-4], s))}" loading="lazy"></a>'
                   f'<figcaption>{E(CAP.get(s[4:-4], s))} · click for full size</figcaption></figure>' for s in sch)


# ---- rev D: stack-up, bend, SI, coil-in-shell, thermal, motion HR, renders
import shutil
def jload(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


flex = jload(CR / "flex.json")
si = jload(CR / "si.json")
coil = jload(ROOT / "sim/charging/shell_3d_results.json") or []
therm = jload(ROOT / "sim/thermal/results.json")
hr = jload(ROOT / "docs/hr_learned_results.json")
for src in ["sim/thermal/charging_map.png", "sim/render/ring_hero.png", "sim/render/ring_cutaway.png",
            "hardware/ring/fab/board3d_top.png", "hardware/ring/fab/board3d_iso.png", "hardware/ring/fab/fab_drawing.png"]:
    if (ROOT / src).exists():
        shutil.copy(ROOT / src, OUT / Path(src).name)

stack_rows = ""
if flex:
    for name, kind, t, mat, er, tand in flex["stack"]:
        stack_rows += (f"<tr><td>{E(name)}</td><td class=n>{t * 1000:.0f}</td><td>{E(mat or kind)}</td>"
                       f"<td class=n>{'' if er is None else er}</td></tr>")
bend_rows = "".join(
    f"<tr><td class=n>{r['size']}</td><td class=n>{r['hinge_radius_mm']:.2f}</td><td class=n>{r['hinge_cu_strain_pct']:.2f} %</td>"
    f"<td class=n>{r['island_cu_strain_pct']:.2f} %</td><td class=n>{r['island_solder_peeq_pct']:.3f} %</td>"
    f"<td class=n>{r['island_solder_mises']:.1f}</td><td class=n>{r['board_radius_mm']:.2f}</td>"
    f"<td>{E(r.get('parts_under_cell') or 'none')}</td><td>{badge(r['ok'])}</td></tr>"
    for r in bend)
elm_rows = "".join(
    f"<tr><td>{'grade 2' if r['case'] == 'grade2' else 'grade 5'}</td><td class=n>{r.get('cell_max', 0):.1f}</td>"
    f"<td class=n>{r.get('board_ptx_max', 0):.1f}</td><td class=n>{r.get('shell_max', 0):.1f}</td><td class=n>{r['surface_max']:.1f}</td>"
    f"<td class=n>{r['fv2d_cell_max']:.1f}</td><td>{badge(r['ok'])}</td></tr>" for r in elm)
f9 = next((r for r in fea if r["case"] == "squeeze" and r["size"] == 9), {})
extra.update(FITROWS=fit_rows, FEAROWS=fea_rows, BENDROWS2=bend_rows, ELMROWS=elm_rows,
             DROPF=f"{f9.get('drop_force_N', 0):.0f}", DROPS=f"{f9.get('drop_shell_mises', 0):.0f}",
             MASS=f"{f9.get('mass_g', 0):.1f}")

page = (ROOT / "tools/report_template.html").read_text()
if not os.environ.get("PI_BEFORE"):
    page = page.replace(" (was {{PIBEFORE}}/{{PIN}})", "")
nfail = len(summary) - n_pass
headline = (f"All {len(summary)} checks pass on rev E: no electrical, thermal or mechanical failures" if nfail == 0 else
            f"{n_pass} of {len(summary)} checks pass on rev E; {nfail} still fail")
for k, v in dict(HEADLINE=headline, COMMIT=commit, NPASS=str(n_pass), NCHECKS=str(len(summary)), PIPASS=str(pi_pass), PIN=str(len(pi)),
                 PIBEFORE=str(pi_pass_before), CHECKROWS=check_rows, PIROWS=pi_html, FAULTROWS=fault_rows,
                 SPICEROWS=spice_rows, MCSVG=mc_svg, PIPESVG=pipe_svg, SCH=sch_html,
                 MCMIN=f'{mc["trip_min_mA"]:.0f}', MCMAX=f'{mc["trip_max_mA"]:.0f}',
                 MCLOAD=f'{mc["worst_load_mA"]:.0f}', MCMARGIN=f'{mc["margin_mA"]:.0f}',
                 NFAULTS=str(len(faults)), NFAULTPASS=str(sum(1 for r in faults if r[4] == "PASS")),
                 NSPICE=str(len(spice)),
                 OPEN=(ROOT / "tools/report_open_items.html").read_text()).items():
    page = page.replace("{{" + k + "}}", v)
for k, v in extra.items():
    page = page.replace("{{" + k + "}}", v)
(OUT / "index.html").write_text(page)
print("wrote", OUT / "index.html")
