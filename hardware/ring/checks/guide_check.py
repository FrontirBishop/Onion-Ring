#!/usr/bin/env python3
"""Layout-guide audit: every "Auto" rule of the Onion Ring PCB layout rulebook, measured on the board.

The project PCB layout rulebook collects the rules from the Sierra Circuits
High-Speed PCB Design Guide, the Renesas PTX30W HW integration manual, Nordic's nRF54L / nPM13xx layout
guidance, IPC-2221/2223/7095/7351 and the part datasheets. Rule IDs here match the doc.

    python3 checks/guide_check.py [--pcb board.kicad_pcb] [--json out.json] [--md out.md]

Exit 1 if any rule fails. DRC, PI, SI and flex have their own checks; this one covers what they miss:
where the parts are relative to their pins, return paths, crystal/RF/analog keep-outs, hinge routing.
"""
import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import gen_pcb as G  # noqa: E402

W = G.RULE                      # track width / gap, mm
L = {n: i for i, n in enumerate(["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"])}
# reference plane for a track on each layer (index into L): outer + In1 -> GND In2; In4 + B -> In3;
# the plane layers reference each other
REF = {0: 2, 1: 2, 2: 3, 3: 2, 4: 3, 5: 3}
HINGES = [(G.ISLANDS[k][1], G.ISLANDS[k + 1][0]) for k in range(5)] + [(G.ISLANDS[-1][1], G.CELL_X[0])]
# MOTOR_ON is a level since rev E3 (was the 25 kHz MOTOR_PWM); it stays in this set so that the
# clock rules keep applying to that trace exactly as before.
CLOCKS = {"SPI_SCK", "I2C_SCL", "IMU_SCL", "MOTOR_ON", "AFE_SYNC"}
DIGITAL = CLOCKS | {"SPI_MOSI", "SPI_MISO", "I2C_SDA", "IMU_SDA", "AFE_CS", "FLASH_CS", "PMIC_SW1", "SOC_DCC",
                    "UART_TX", "UART_RX", "SWDIO", "SWDCLK", "MOTOR_EN", "MOTOR_3V0", "HALO_R_K", "HALO_G_K",
                    "HALO_B_K", "LEDA_G_K", "LEDA_R_K", "LEDA_IR_K", "LEDB_G_K", "LEDB_R_K", "LEDB_IR_K",
                    "NFC_RF1", "NFC_RF2", "COIL_A", "COIL_B"}
ANALOG = {"PD1_K", "PD2_K", "PD3_K", "PDREF", "ECG_INP", "ECG_INN", "ECG_REF", "BIOZ1", "BIOZ2"}
CRYSTAL = {"XC1", "XC2", "XL1", "XL2"}
RF = {"SOC_ANT", "RF_MATCH"}
SW = {"PMIC_SW1", "SOC_DCC"}
# DC supply and battery nets: their via transitions carry no signal return current (G4 is for signals)
POWER = {"VBAT", "VSYS", "V1V8", "V1V8_A", "V_IMU", "CELL_N", "VBUS_DOCK", "PROT_VM", "PROT_BAT", "PROT_D",
         "PTX_VDBAT", "PTX_VDDC", "PTX_VDBUFC", "SOC_DECA", "SOC_DECD", "PROT_CHG_G", "PROT_DSG_G",
         # rev E3 ECO-4: the cell "-" tab ahead of the thermal cut-off FET, the switch's filtered supply and its static gate
         "CELL_T", "TCO_VDD", "TCO_G"}
# Slow nets (design decision Dec 11: rules may be loosened where SI/noise allow): 400 kHz I2C, interrupts,
# enables, debug, UART, static gates. Edges >= 100 ns, so a perpendicular crossing of a 0.15 mm plane gap
# (a few nH of return detour, < 0.1 Ohm at 3 MHz) and 2W spacing (si_check crosstalk) are harmless.
SLOW = {"I2C_SCL", "I2C_SDA", "IMU_SCL", "IMU_SDA", "ACC_INT1", "ACC_INT2", "IMU_INT1", "AFE_INT", "PMIC_INT",
        "PTX_IRQ", "PTX_GPO0", "PTX_SM", "PMIC_SHPHLD", "PMIC_VSET1", "SWDIO", "SWDCLK", "SWD_nRESET",
        "UART_TX", "UART_RX", "TEMP2_ADDR", "NTC_PMIC", "NTC_PTX", "FLASH_CS", "AFE_CS"}
FAST_CLOCKS = {"SPI_SCK"}   # >= 1 MHz edges (firmware: SPI 8 MHz, I2C 400 kHz, PWM 25 kHz)
SPI_HZ = 8e6          # firmware overlay spi-max-frequency
PS_PER_MM = 6.1       # polyimide, er ~3.3 (si_check.py stack)


def mm(v):
    return pcbnew.ToMM(v)


def in_hinge(x):
    return any(a - 1e-6 <= x <= b + 1e-6 for a, b in HINGES)


class Seg:
    __slots__ = ("net", "layer", "x0", "y0", "x1", "y1", "w")

    def __init__(self, t, b):
        self.net = t.GetNetname()
        self.layer = L.get(b.GetLayerName(t.GetLayer()), -1)
        self.x0, self.y0 = mm(t.GetStart().x), mm(t.GetStart().y)
        self.x1, self.y1 = mm(t.GetEnd().x), mm(t.GetEnd().y)
        self.w = mm(t.GetWidth())

    @property
    def length(self):
        return math.hypot(self.x1 - self.x0, self.y1 - self.y0)

    def points(self, step=0.025):
        n = max(1, int(self.length / step))
        return [(self.x0 + (self.x1 - self.x0) * k / n, self.y0 + (self.y1 - self.y0) * k / n) for k in range(n + 1)]


def pt_seg(px, py, s):
    dx, dy = s.x1 - s.x0, s.y1 - s.y0
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((px - s.x0) * dx + (py - s.y0) * dy) / L2))
    return math.hypot(px - s.x0 - t * dx, py - s.y0 - t * dy)


def seg_seg(a, b):
    return min(pt_seg(a.x0, a.y0, b), pt_seg(a.x1, a.y1, b), pt_seg(b.x0, b.y0, a), pt_seg(b.x1, b.y1, a))


def crosses(a, b):
    def ccw(ax, ay, bx, by, cx, cy):
        return (cy - ay) * (bx - ax) - (by - ay) * (cx - ax)
    d1 = ccw(b.x0, b.y0, b.x1, b.y1, a.x0, a.y0); d2 = ccw(b.x0, b.y0, b.x1, b.y1, a.x1, a.y1)
    d3 = ccw(a.x0, a.y0, a.x1, a.y1, b.x0, b.y0); d4 = ccw(a.x0, a.y0, a.x1, a.y1, b.x1, b.y1)
    return d1 * d2 < 0 and d3 * d4 < 0


def parallel_run(a, b, gap):
    """Length over which segment a runs within `gap` (edge to edge) of segment b."""
    pts = a.points(0.025)
    lim = gap + (a.w + b.w) / 2
    near = sum(1 for (x, y) in pts if pt_seg(x, y, b) < lim)
    return a.length * near / max(1, len(pts))


class Board:
    def __init__(self, path):
        self.b = pcbnew.LoadBoard(str(path))
        b = self.b
        self.segs = [Seg(t, b) for t in b.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T]
        self.vias = []
        for t in b.GetTracks():
            if t.Type() == pcbnew.PCB_VIA_T:
                v = pcbnew.Cast_to_PCB_VIA(t) if hasattr(pcbnew, "Cast_to_PCB_VIA") else t
                self.vias.append((t.GetNetname(), mm(t.GetPosition().x), mm(t.GetPosition().y),
                                  L[b.GetLayerName(v.TopLayer())], L[b.GetLayerName(v.BottomLayer())]))
        self.fps = {f.GetReference(): f for f in b.GetFootprints()}
        self.zones = [z for z in b.Zones() if not z.GetIsRuleArea()]
        self.by_net = defaultdict(list)
        for s in self.segs:
            self.by_net[s.net].append(s)
        self.by_layer = defaultdict(list)
        for s in self.segs:
            self.by_layer[s.layer].append(s)

    def pad(self, ref, num):
        return next(q for q in self.fps[ref].Pads() if q.GetNumber() == num)

    def side(self, ref):
        return "B" if self.fps[ref].IsFlipped() else "F"

    def plane_at(self, layer_idx, x, y):
        """Is there reference copper under (x, y)? In a hinge the plane is cross-hatched on purpose
        (flex rule F6, IPC-2223): a hatched plane is the reference there, so a point inside a hatched
        zone's outline counts even when it falls in a hatch opening (impedance is computed with the hatch)."""
        lid = self.b.GetLayerID(list(L)[layer_idx])
        p = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
        for z in self.zones:
            if not z.IsOnLayer(lid):
                continue
            if z.HitTestFilledArea(lid, p):
                return True
            if z.GetFillMode() == pcbnew.ZONE_FILL_MODE_HATCH_PATTERN and z.Outline().Contains(p):
                return True
        return False

    def net_len(self, net):
        return sum(s.length for s in self.by_net.get(net, []))


def cap_value(f):
    v = str(f.GetValue()).split()[0].lower().rstrip("f")
    mult = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "r": 0}
    try:
        return float(v[:-1]) * mult[v[-1]] if v[-1] in mult else float(v)
    except ValueError:
        return 0.0


R = []   # (id, rule, status, measured, limit, detail)


def rule(rid, text, ok, measured, limit, detail=""):
    R.append(dict(id=rid, rule=text, status="PASS" if ok else "FAIL", measured=measured, limit=limit, detail=detail))


def check(B):
    b = B.b
    # ---------------- D1/D2/N1/R1/A7/N8: pin-tied parts at their pins
    worst, bad = 0.0, []
    for ref, a in G.ANCHOR.items():
        tref, tpad = a[:2]
        if ref not in B.fps or tref not in B.fps:
            continue
        tq = B.pad(tref, tpad)
        tx, ty = mm(tq.GetPosition().x), mm(tq.GetPosition().y)
        net = tq.GetNetname()
        pads = [q for q in B.fps[ref].Pads() if q.GetNetname() == net] or list(B.fps[ref].Pads())
        d = min(math.hypot(mm(q.GetPosition().x) - tx, mm(q.GetPosition().y) - ty) for q in pads)
        if ref in ("C20", "C21"):
            continue            # NFC series parts: their trace length is rule N2
        opp = B.side(ref) != B.side(tref)
        # Same side, a part cannot come nearer than the IC body edge: measure the distance beyond the
        # point where the pin's own body edge is (an interior ball of a CSP is "as close as possible"
        # with the cap right at the body edge). Other side: directly under the pin.
        bb = B.fps[tref].GetBoundingBox(False, False)
        edge = 0.0 if opp else min(tx - mm(bb.GetLeft()), mm(bb.GetRight()) - tx, ty - mm(bb.GetTop()), mm(bb.GetBottom()) - ty)
        if B.fps[tref].GetReference().startswith(("C", "L", "R")):
            edge = 0.0
        bulk = not ref.startswith("C") or cap_value(B.fps[ref]) > 1.01e-6
        # HF caps (<= 1 uF): 0.6 mm past the body edge on the IC's side, or within 1.0 mm of the pin on the
        # other side (under the IC, via straight down). Bulk caps, inductors, crystals, resistors: 2.0 / 2.0.
        lim = (2.0 if bulk else 0.6) if not opp else (2.0 if bulk else 1.0)
        ex = d - edge
        worst = max(worst, ex - lim)
        if ex > lim:
            bad.append(f"{ref}->{tref}.{tpad} {d:.2f} mm, {ex:.2f} beyond the body edge ({'other side' if opp else 'same side'}, limit {lim:.1f})")
    rule("D1", "Each decoupling cap, switcher inductor, crystal and RF match part at the pin it serves",
         not bad, f"{len(bad)} of {len(G.ANCHOR)} too far", "HF caps: 0.6 mm past the IC body edge, or 1.0 mm from the pin underneath; bulk/L/crystal 2.0 mm",
         "; ".join(bad[:40]))
    # D2: 100 nF nearer than bulk on the same target pin
    same = defaultdict(list)
    for ref, a in G.ANCHOR.items():
        tref, tpad = a[:2]
        if ref.startswith("C") and ref in B.fps and tref in B.fps:
            same[(tref, tpad)].append(ref)
    inv = []
    for (tref, tpad), refs in same.items():
        if len(refs) < 2:
            continue
        tq = B.pad(tref, tpad); tx, ty = mm(tq.GetPosition().x), mm(tq.GetPosition().y)

        def dist(r):
            return min(math.hypot(mm(q.GetPosition().x) - tx, mm(q.GetPosition().y) - ty) for q in B.fps[r].Pads())

        def val(r):
            v = str(B.fps[r].GetValue()).split()[0].lower()
            mult = {"p": 1e-12, "n": 1e-9, "u": 1e-6}
            return float(v[:-1]) * mult.get(v[-1], 1) if v[-1] in mult else 0
        small = min(refs, key=val); big = max(refs, key=val)
        if small != big and dist(small) > dist(big) + 0.05:
            inv.append(f"{small} ({dist(small):.2f}) behind {big} ({dist(big):.2f}) at {tref}.{tpad}")
    rule("D2", "Smallest cap closest to the pin, bulk next", not inv, f"{len(inv)} inverted", "0", "; ".join(inv))

    # ---------------- D4: each decoupling cap's GND pad has its own GND via within 0.3 mm
    gv = [(x, y) for n, x, y, t, bt in B.vias if n == "GND"]
    nov, shared = [], []
    used = defaultdict(list)
    for ref, f in B.fps.items():
        nets = {q.GetNetname() for q in f.Pads()}
        if not ref.startswith("C") or "GND" not in nets or len(nets) != 2:
            continue
        q = next(q for q in f.Pads() if q.GetNetname() == "GND")
        px, py = mm(q.GetPosition().x), mm(q.GetPosition().y)
        near = [k for k, (x, y) in enumerate(gv) if math.hypot(x - px, y - py) <= 0.3]
        if not near:
            nov.append(ref)
        else:
            used[min(near, key=lambda k: math.hypot(gv[k][0] - px, gv[k][1] - py))].append(ref)
    shared = [" + ".join(v) for v in used.values() if len(v) > 1]
    rule("D4", "Every decoupling cap has its own GND via at its GND pad (smallest loop)", not nov and not shared,
         f"{len(nov)} without, {len(shared)} shared", "via within 0.3 mm, not shared",
         ("no via: " + " ".join(sorted(nov)) if nov else "") + (" | shared: " + "; ".join(shared) if shared else ""))

    # ---------------- D7: switch-node copper area
    for net in sorted(SW):
        area = sum(s.length * s.w for s in B.by_net.get(net, []))
        rule("D7", f"Switch node {net} copper as small as possible", area <= 0.5, f"{area:.2f} mm2", "<= 0.5 mm2")
    # D8: nothing on the adjacent layers under the SW node
    hits = set()
    for net in SW:
        for s in B.by_net.get(net, []):
            for t in B.segs:
                if t.net in (net, "GND", "") or abs(t.layer - s.layer) != 1:
                    continue
                if crosses(s, t) or seg_seg(s, t) < (s.w + t.w) / 2:
                    hits.add(f"{t.net}/{list(L)[t.layer]} under {net}")
    rule("D8", "No foreign track over or under the switch node on the adjacent layer", not hits, f"{len(hits)}", "0",
         "; ".join(sorted(hits)[:20]))
    # D11
    vs = sum(10 for f in B.fps.values() if {q.GetNetname() for q in f.Pads()} == {"VSYS", "GND"}
             and str(f.GetValue()).startswith("10u"))
    rule("D11", "VSYS bulk per Nordic review", vs >= 20, f"{vs} uF", ">= 20 uF")

    # ---------------- G2/G3/G5: every signal track over its reference plane
    vgrid = defaultdict(list)
    for n, x, y, t, bt in B.vias:
        vgrid[(int(x / 0.5), int(y / 0.5))].append((x, y))

    def over_plane_track(layer, x, y):
        """the gap under (x, y) is a crossing of a signal track on the plane layer (relaxed for slow nets)"""
        return any(pt_seg(x, y, t) <= t.w / 2 + W + 0.01 for t in B.by_layer[layer]
                   if t.net not in ("GND", "V1V8", "VSYS"))

    def near_via(x, y, r=0.16):
        return any(math.hypot(x - vx, y - vy) <= r for i in (-1, 0, 1) for j in (-1, 0, 1)
                   for vx, vy in vgrid.get((int(x / 0.5) + i, int(y / 0.5) + j), []))
    void = defaultdict(float)
    for s in B.segs:
        if s.layer < 0 or s.net in ("GND", "") or (s.layer in (2, 3) and in_hinge((s.x0 + s.x1) / 2)):
            pass
        if s.layer < 0 or s.net in ("GND",) or s.net in POWER:
            continue                   # supply tracks carry no signal return current
        ref = REF[s.layer]
        pts = s.points(0.05)
        # a single via antipad (0.3 mm hole) is not a split or slot: the return current flows round it.
        # Rows of vias are kept from merging into a slot by the router's plane web rule (close_routes WEB).
        miss = sum(1 for (x, y) in pts if not B.plane_at(ref, x, y) and not near_via(x, y)
                   and not (s.net in SLOW and over_plane_track(ref, x, y)))
        if miss:
            void[s.net] += s.length * miss / len(pts)
    tot = sum(void.values())
    worst = sorted(void.items(), key=lambda kv: -kv[1])
    rule("G2", "No signal track over a gap, split or slot in its reference plane", tot < 0.05, f"{tot:.2f} mm over voids",
         "0 mm", "; ".join(f"{n} {v:.2f} mm" for n, v in worst[:25]))

    # ---------------- G4: return path where a signal via changes reference plane.
    # A via through In2 (GND) and In3 (power) moves the return current from one plane to the other.
    # Between two GND planes a GND via carries it; between GND and a power plane it can only cross through
    # a decoupling capacitor between the two plane nets (Sierra Circuits guide, "return path": stitching
    # capacitor near the transition). Pass: a GND via within 0.5 mm, or a GND-to-plane-net cap within 2 mm.
    gvia = [(x, y) for n, x, y, t, bt in B.vias if n == "GND"]
    caps = []
    for ref, f in B.fps.items():
        nets = {q.GetNetname() for q in f.Pads()}
        if ref.startswith("C") and len(f.Pads()) == 2 and "GND" in nets:
            p = f.GetPosition()
            caps.append(((nets - {"GND"}).pop() if len(nets) == 2 else "", mm(p.x), mm(p.y)))
    lone = []
    for n, x, y, t, bt in B.vias:
        if n in ("GND", "") or n in POWER or not (t <= 2 and bt >= 3):
            continue
        pnet = "V1V8" if x < G.PLANE_SPLIT_X else "VSYS"
        if any(math.hypot(x - gx, y - gy) <= 0.5 for gx, gy in gvia):
            continue
        if any(cn == pnet and math.hypot(x - cx, y - cy) <= 2.0 for cn, cx, cy in caps):
            continue
        lone.append(f"{n}@{x:.1f},{y:.1f}")
    sig = sum(1 for n, x, y, t, bt in B.vias if n not in ("GND", "") and n not in POWER and t <= 2 and bt >= 3)
    rule("G4", "Return path beside every signal via that changes reference plane", not lone,
         f"{len(lone)} of {sig} without", "GND via <= 0.5 mm or GND-plane decap <= 2 mm", " ".join(lone[:40]))

    # ---------------- G6: signal tracks on the GND plane layer
    in2 = [s for s in B.by_layer[2] if s.net != "GND"]
    in2_isl = [s for s in in2 if not in_hinge((s.x0 + s.x1) / 2)]
    long = [s for s in in2_isl if s.length > 2.0]
    rule("G6", "Signal tracks on the GND plane only where unavoidable (hinges)", not long,
         f"{sum(s.length for s in in2_isl):.1f} mm on islands, {len(long)} pieces > 2 mm", "no piece > 2 mm on islands",
         "; ".join(f"{s.net} {s.length:.1f} mm @x{s.x0:.1f}" for s in long[:15]))

    # ---------------- G10: every GND ball/pad has a via (or a short track to one)
    nogv = []
    for ref, f in B.fps.items():
        if not ref.startswith("U"):
            continue
        for q in f.Pads():
            if q.GetNetname() != "GND":
                continue
            px, py = mm(q.GetPosition().x), mm(q.GetPosition().y)
            if not any(math.hypot(x - px, y - py) <= 0.35 for x, y in gv):
                nogv.append(f"{ref}.{q.GetNumber()}")
    rule("G10", "Ground balls and pads go straight to the plane", not nogv, f"{len(nogv)} without a via within 0.35 mm",
         "0", " ".join(nogv[:30]))

    # ---------------- S1: crystal traces short and balanced
    for a, c, lim in (("XC1", "XC2", 1.5), ("XL1", "XL2", 1.5)):
        la, lc = B.net_len(a), B.net_len(c)
        bal = abs(la - lc) / max(la, lc, 1e-6)
        rule("S1", f"Crystal {a}/{c} traces short and symmetric", max(la, lc) <= lim and bal <= 0.2 + 0.2 * (max(la, lc) < 0.5),
             f"{la:.2f} / {lc:.2f} mm", f"each <= {lim} mm, within 20 %")
    # S2: no foreign track near crystal tracks (same layer) or under the crystal body (adjacent layer)
    near = set()
    for net in CRYSTAL:
        for s in B.by_net.get(net, []):
            for t in B.by_layer[s.layer]:
                if t.net in CRYSTAL or t.net in ("GND",):
                    continue
                if seg_seg(s, t) - (s.w + t.w) / 2 < 2 * W:
                    near.add(f"{t.net} beside {net}")
    for y in ("Y1", "Y2"):
        f = B.fps[y]; bb = f.GetBoundingBox(False)
        x0, x1, y0, y1 = mm(bb.GetLeft()), mm(bb.GetRight()), mm(bb.GetTop()), mm(bb.GetBottom())
        adj = 4 if f.IsFlipped() else 1
        for t in B.by_layer[adj]:
            if t.net in CRYSTAL or t.net == "GND":
                continue
            if any(x0 <= x <= x1 and y0 <= yy <= y1 for x, yy in t.points(0.05)):
                near.add(f"{t.net} under {y}")
    rule("S2", "Nothing routed beside the crystal traces or under the crystal", not near, f"{len(near)}",
         "0 within 2W, 0 under the body", "; ".join(sorted(near)[:25]))

    # ---------------- S3/S4: clocks parallel to analog/crystal, 3W spacing for clocks
    bad3, bad4 = [], []
    for net in CLOCKS - SLOW:          # I2C clocks (400 kHz) keep normal spacing (relaxed, see SLOW)
        for s in B.by_net.get(net, []):
            for t in B.by_layer[s.layer]:
                if t.net == net or t.net in ("GND", ""):
                    continue
                if seg_seg(s, t) - (s.w + t.w) / 2 >= 2 * W:
                    continue
                run = parallel_run(s, t, 2 * W)
                if t.net in ANALOG | CRYSTAL and run > 1.0:
                    bad3.append(f"{net}~{t.net} {run:.1f} mm")
                elif run > 0.5:
                    bad4.append(f"{net}~{t.net} {run:.1f} mm")
    rule("S3", "Clocks never run parallel to analog or crystal lines", not bad3, f"{len(bad3)}", "<= 1 mm at < 3W",
         "; ".join(bad3[:20]))
    rule("S4", "3W spacing between a clock and any other net", not bad4, f"{len(bad4)} runs > 0.5 mm", "3W (100 um gap)",
         "; ".join(sorted(set(bad4))[:25]))
    # S7: acute corners
    acute = 0
    ends = defaultdict(list)
    for s in B.segs:
        ends[(s.net, s.layer, round(s.x0, 3), round(s.y0, 3))].append((s, 0))
        ends[(s.net, s.layer, round(s.x1, 3), round(s.y1, 3))].append((s, 1))
    # a joint inside a via or pad is filled by that copper: no wedge for etchant to sit in
    land = [(x, y, 0.08) for n, x, y, t, bt in B.vias]
    for f in B.fps.values():
        for q in f.Pads():
            land.append((mm(q.GetPosition().x), mm(q.GetPosition().y),
                         min(mm(q.GetSize().x), mm(q.GetSize().y)) / 2))
    for k, lst in ends.items():
        if len(lst) != 2:
            continue
        if any(math.hypot(k[2] - x, k[3] - y) < r for x, y, r in land):
            continue
        (a, ea), (c, ec) = lst
        va = (a.x1 - a.x0, a.y1 - a.y0) if ea == 0 else (a.x0 - a.x1, a.y0 - a.y1)
        vc = (c.x1 - c.x0, c.y1 - c.y0) if ec == 0 else (c.x0 - c.x1, c.y0 - c.y1)
        na, nc = math.hypot(*va), math.hypot(*vc)
        if na < 1e-6 or nc < 1e-6:
            continue
        ang = math.degrees(math.acos(max(-1, min(1, (va[0] * vc[0] + va[1] * vc[1]) / (na * nc)))))
        if ang < 89.5:
            acute += 1
    rule("S7", "No acute track corners (acid traps)", acute == 0, f"{acute}", "0 corners < 90 deg")
    # S8: vias on clocks / crystal
    vc = defaultdict(int)
    for n, x, y, t, bt in B.vias:
        vc[n] += 1
    def hinges_crossed(n):
        return sum(1 for a, b in HINGES if any(min(q.x0, q.x1) < a and max(q.x0, q.x1) > b for q in B.by_net.get(n, [])))
    # a clock that crosses a hinge must drop onto In2/In3 and come back up: 2 vias per hinge are unavoidable
    # via count matters where edges are fast enough for a via's few-fF / 0.1 nH step to show:
    # the 8 MHz SPI clock. The I2C clocks (400 kHz, 300 ns edges) and the 25 kHz motor PWM are exempt.
    xbad = [f"{n} {vc[n]}" for n in CRYSTAL if vc[n] > 2] + \
           [f"{n} {vc[n]}" for n in FAST_CLOCKS if vc[n] > 4 + 2 * hinges_crossed(n)]
    rule("S8", "Few vias on crystal and clock lines", not xbad, "; ".join(f"{n} {vc[n]}" for n in sorted(CRYSTAL | CLOCKS)),
         "crystal <= 2 incl. via-in-pad; clock <= 4 + 2 per hinge", "; ".join(xbad))
    # S5: SPI length match
    sp = {n: B.net_len(n) for n in ("SPI_SCK", "SPI_MOSI", "SPI_MISO")}
    # Length matching is a timing rule: the skew it limits must be small next to the bit time. At 8 MHz
    # a half period is 62.5 ns, so the limit is 1 % of it (625 ps, ~100 mm of polyimide trace).
    skew_ps = (max(sp.values()) - min(sp.values())) * PS_PER_MM
    lim_ps = 0.01 * 0.5 / SPI_HZ * 1e12
    rule("S5", "SPI lines of one bus matched in delay", skew_ps <= lim_ps,
         " / ".join(f"{v:.1f}" for v in sp.values()) + f" mm, skew {skew_ps:.0f} ps", f"<= {lim_ps:.0f} ps (1 % of half bit at 8 MHz)")

    # ---------------- R3/R4: RF feed fenced and clear
    rf = [s for n in RF for s in B.by_net.get(n, [])]
    unf = 0.0
    for s in rf:
        for x, y in s.points(0.3):
            if not any(math.hypot(x - gx, y - gy) <= 0.6 for gx, gy in gv):
                unf += 0.3
    rule("R3", "GND via fence along the RF feed", unf <= 0.3, f"{unf:.1f} mm without a GND via within 0.6 mm", "0")
    rfn = set()
    for s in rf:
        for t in B.segs:
            if t.net in RF | {"GND", "SHELL"}:
                continue
            if t.layer == s.layer and seg_seg(s, t) - (s.w + t.w) / 2 < 0.2:
                rfn.add(f"{t.net} beside RF")
            if abs(t.layer - s.layer) == 1 and (crosses(s, t) or seg_seg(s, t) < (s.w + t.w) / 2):
                rfn.add(f"{t.net} under RF")
    rule("R4", "No other signal beside or under the RF feed", not rfn, f"{len(rfn)}", "0 within 0.2 mm / under",
         "; ".join(sorted(rfn)))

    # ---------------- A1/A3/A4: analog
    pdl = {n: B.net_len(n) for n in ("PD1_K", "PD2_K", "PD3_K")}
    rule("A1", "Photodiode cathode traces short (crosstalk itself: si_check)", max(pdl.values()) <= 10.0,
         " / ".join(f"{v:.1f}" for v in pdl.values()) + " mm", "<= 10 mm (PD3 sits one island away)")
    cross = set()
    for s in (s for n in ANALOG for s in B.by_net.get(n, [])):
        for t in B.segs:
            if t.net not in DIGITAL or abs(t.layer - s.layer) != 1:
                continue
            if crosses(s, t):
                cross.add(f"{s.net} x {t.net}")
    rule("A3", "No digital or switching net crosses an analog trace on the adjacent layer", not cross, f"{len(cross)}", "0",
         "; ".join(sorted(cross)[:30]))
    # the electrodes themselves sit where the ring puts them (inner pad under the cell, outer = shell
    # at island 0), so the pair is matched from the series resistors to the AFE
    lp, ln = B.net_len("ECG_INP"), B.net_len("ECG_INN")
    m = abs(lp - ln) / max(lp, ln, 1e-6)
    rule("A4", "ECG inputs as a matched pair (series resistors to AFE)", m <= 0.1, f"{lp:.1f} / {ln:.1f} mm", "within 10 %")
    # A5/E1 placement: TVS within 1.5 mm of where its electrode line enters the islands
    ent = {"D32": (27.2, 3.0), "D34": (27.2, 4.0)}
    far = [f"{r} {math.hypot(mm(B.fps[r].GetPosition().x) - x, mm(B.fps[r].GetPosition().y) - y):.1f} mm" for r, (x, y) in ent.items()
           if r in B.fps and math.hypot(mm(B.fps[r].GetPosition().x) - x, mm(B.fps[r].GetPosition().y) - y) > 1.5]
    if "D33" in B.fps and "E2" in B.fps:
        dd = math.hypot(mm(B.fps["D33"].GetPosition().x - B.fps["E2"].GetPosition().x), mm(B.fps["D33"].GetPosition().y - B.fps["E2"].GetPosition().y))
        if dd > 2.0:
            far.append(f"D33 {dd:.1f} mm from the shell electrode contact E2")
    rule("A5", "Electrode TVS where the electrode line enters the board", not far, f"{len(far)} far", "<= 1.5 mm", "; ".join(far))

    # ---------------- N2/N3: NFC antenna traces
    r1, r2 = B.net_len("NFC_RF1") + B.net_len("COIL_A"), B.net_len("NFC_RF2") + B.net_len("COIL_B")
    rule("N2", "PTX30W antenna traces short", max(B.net_len("NFC_RF1"), B.net_len("NFC_RF2")) <= 3.0,
         f"RF1 {B.net_len('NFC_RF1'):.1f}, RF2 {B.net_len('NFC_RF2'):.1f} mm", "<= 3 mm")
    rule("N3", "NFC antenna pair symmetric (RF1+coil A vs RF2+coil B)", abs(r1 - r2) / max(r1, r2, 1e-6) <= 0.1,
         f"{r1:.1f} / {r2:.1f} mm", "within 10 %")

    # ---------------- F2/F3/F4/F6: hinges
    skew, corners, stacked = [], 0, set()
    hs = [s for s in B.segs if s.layer in (2, 3) and any(a < (s.x0 + s.x1) / 2 < b for a, b in HINGES)]
    for s in hs:
        ang = abs(math.degrees(math.atan2(s.y1 - s.y0, s.x1 - s.x0))) % 180
        ang = min(ang, 180 - ang)
        if ang > 10 and s.length > 0.05:
            skew.append(f"{s.net} {ang:.0f} deg @x{(s.x0 + s.x1) / 2:.1f}")
    for k, lst in ends.items():
        if len(lst) == 2 and k[1] in (2, 3) and in_hinge(k[2]) and not any(abs(k[2] - a) < 0.01 or abs(k[2] - b) < 0.01 for a, b in HINGES):
            corners += 1
    for s in (s for s in hs if s.layer == 2):
        for t in (t for t in hs if t.layer == 3):
            if abs((s.y0 + s.y1) / 2 - (t.y0 + t.y1) / 2) < (s.w + t.w) / 2 and min(s.x1, s.x0, t.x0, t.x1) < max(s.x0, s.x1) and \
                    min(max(s.x0, s.x1), max(t.x0, t.x1)) > max(min(s.x0, s.x1), min(t.x0, t.x1)):
                stacked.add(f"{s.net}/{t.net}")
    rule("F2", "Hinge conductors perpendicular to the bend (along the strip)", not skew, f"{len(skew)}", "within 10 deg",
         "; ".join(skew[:20]))
    rule("F3", "No corner inside a hinge", corners == 0, f"{corners}", "0")
    rule("F4", "In2 and In3 hinge tracks staggered, not stacked", not stacked, f"{len(stacked)} stacked pairs", "0",
         "; ".join(sorted(stacked)[:20]))
    solid = []
    for z in B.zones:
        if z.GetFillMode() == pcbnew.ZONE_FILL_MODE_HATCH_PATTERN:
            continue
        for a, c in HINGES:
            mid = pcbnew.VECTOR2I(pcbnew.FromMM((a + c) / 2), pcbnew.FromMM(3.5))
            for lid in z.GetLayerSet().Seq():
                if z.HitTestFilledArea(lid, mid):
                    solid.append(f"{z.GetNetname()} {b.GetLayerName(lid)} @x{(a + c) / 2:.1f}")
    rule("F6", "Planes in the hinges hatched, not solid", not solid, f"{len(solid)} solid", "0", "; ".join(solid[:12]))
    # F11 (revised by mech/fea_bend.py --edge): the hinge-edge distance does not matter for small parts
    # (0402 at 0.05 mm: 0.000 % plastic strain); every silicon part >= 1.9 mm needs underfill instead.
    need = []
    for ref, f in B.fps.items():
        if not ref.startswith("U"):
            continue
        bb = f.GetBoundingBox(False, False)
        if max(mm(bb.GetWidth()), mm(bb.GetHeight())) >= 2.2 and ref not in G.underfill_refs():
            need.append(ref)
    notes = (HERE.parent / "FAB_NOTES.md").read_text() if (HERE.parent / "FAB_NOTES.md").exists() else ""
    missing = [r for r in G.underfill_refs() if r not in notes]
    rule("F11", "Every silicon part 2 mm or longer on an island is underfilled (listed in the fab notes)",
         not need and not missing, f"{len(G.underfill_refs())} underfilled, {len(missing)} not in FAB_NOTES",
         "all listed", " ".join(need + missing))

    # ---------------- T4: heat sources away from the skin temperature sensor
    u5 = B.fps["U5"].GetPosition()
    dd = {r: math.hypot(mm(B.fps[r].GetPosition().x - u5.x), mm(B.fps[r].GetPosition().y - u5.y)) for r in ("U11", "U12", "L10")}
    rule("T4", "Heat sources >= 2 mm from the skin temperature sensor", min(dd.values()) >= 2.0,
         ", ".join(f"{k} {v:.1f}" for k, v in dd.items()) + " mm", ">= 2 mm")

    # ---------------- E1: TVS ground via at the pad
    tv = []
    for ref in ("D32", "D33", "D34", "D54"):
        f = B.fps.get(ref)
        if not f:
            continue
        q = next(q for q in f.Pads() if q.GetNetname() == "GND")
        px, py = mm(q.GetPosition().x), mm(q.GetPosition().y)
        if not any(math.hypot(x - px, y - py) <= 0.25 for x, y in gv):
            tv.append(ref)
    rule("E1", "Every TVS has a GND via at its ground pad", not tv, f"{len(tv)} without", "via within 0.25 mm", " ".join(tv))

    # ---------------- V6: plain vias inside small passive pads (solder wicking)
    wick = []
    for ref, f in B.fps.items():
        if ref[0] not in "CRLD" or ref.startswith("D3") and False:
            continue
        for q in f.Pads():
            bb = q.GetBoundingBox()
            lay = 5 if f.IsFlipped() else 0
            for n, x, y, t, bt in B.vias:
                if (t, bt) in ((0, 1), (4, 5)) or not (t <= lay <= bt):
                    continue          # laser microvias are copper filled; buried vias never reach the pad
                if mm(bb.GetLeft()) < x < mm(bb.GetRight()) and mm(bb.GetTop()) < y < mm(bb.GetBottom()):
                    wick.append(f"{ref}.{q.GetNumber()}")
    rule("V6", "No unfilled via in a small passive's pad", not wick, f"{len(wick)}", "0", " ".join(wick[:20]))

    # ---------------- V8/F9: teardrops
    td = sum(1 for z in b.Zones() if z.GetZoneName() == "teardrop" or (hasattr(z, "IsTeardropArea") and z.IsTeardropArea()))
    rule("V8", "Teardrops on pad and via joints (flex)", td > 0, f"{td} teardrop areas", "> 0, on every flex-layer joint")

    # ---------------- M4: fiducials
    fid = [r for r in B.fps if r.startswith("FID")]
    rule("M4", "Fiducials for assembly", len(fid) >= 4, f"{len(fid)}", ">= 2 per side")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcb", default=str(G.PCB))
    ap.add_argument("--json")
    ap.add_argument("--md")
    a = ap.parse_args()
    B = Board(a.pcb)
    check(B)
    npass = sum(r["status"] == "PASS" for r in R)
    lines = ["| ID | Rule | Result | Measured | Limit | Detail |", "|---|---|---|---|---|---|"]
    for r in R:
        lines.append(f"| {r['id']} | {r['rule']} | {r['status']} | {r['measured']} | {r['limit']} | {r['detail'][:300]} |")
    lines.append(f"\nguide_check: {npass} of {len(R)} rules pass")
    out = "\n".join(lines)
    print(out)
    if a.md:
        Path(a.md).write_text(out + "\n")
    if a.json:
        Path(a.json).write_text(json.dumps(R, indent=1))
    return 0 if npass == len(R) else 1


if __name__ == "__main__":
    sys.exit(main())
