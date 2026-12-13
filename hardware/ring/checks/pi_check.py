#!/usr/bin/env python3
"""Post-layout power-integrity check for the ring board.

For each load scenario it builds a resistor network from the real copper of one net (tracks,
vias, pads and filled plane polygons), solves it, and reports:

  * IR drop from the source pad to every sink pad, against a limit per scenario;
  * current in every track and via, against the IPC-2221 ampacity for a 10 C rise.

Run from hardware/ring:  python3 checks/pi_check.py  [--json out.json] [--md out.md]
Exit status is 1 if any scenario fails, so it can gate CI.

Assumptions (stated in the report as well):
  * Finished copper: outer layers 20 um (12 um foil + plating), inner layers 12 um (1/3 oz flex).
  * Copper resistivity 2.0e-8 ohm m (about 60 C).
  * Microvia/buried via: 0.1 mm drill, 12 um wall plating, 0.1 mm per layer step.
  * Currents are the worst millisecond averages from sim/power (motor soft start 110 mA, see
    sim/power/motor_drive_results.txt) and datasheet maxima; each scenario lists its sources.
"""
from __future__ import annotations

import argparse
import json
import os
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pcbnew
import scipy.sparse as sp
import scipy.sparse.linalg as spla

HERE = Path(__file__).resolve().parent.parent
PCB = HERE / "onion_ring.kicad_pcb"

RHO = 2.0e-8                      # ohm m
T_OUTER, T_INNER = 20e-6, 12e-6   # m
VIA_PLATE, VIA_STEP = 12e-6, 0.1e-3
GRID = 0.05                       # mm, plane raster pitch
DT = 10.0                         # C allowed rise for ampacity

# ---------------------------------------------------------------------------------------------
# Scenarios. Each: name, net, sources (ref, pin), sinks [(ref, pin, mA)], limit_mV, why.
# Sources are tied together and held at 0 V; the sinks draw the current. On GND the "sinks"
# inject current and the source is where the return leaves the board (protection FET).
# ---------------------------------------------------------------------------------------------
SCEN = [
    dict(name="Cell to PMIC and motor regulator", net="VBAT", src=[("BT1", "+")],
         sinks=[("U11", "D1", 50), ("U11", "D2", 50), ("U14", "4", 150)], limit=30,
         why="rev E3: 100 mA into the PMIC (its VSYS maximum from the battery) plus 150 mA motor start into U14, "
             "which now sits on VBAT at the cell tab (was 140 mA into the PMIC only; same 30 mV limit)"),
    dict(name="NFC charger to cell", net="VBAT", src=[("U13", "3")], sinks=[("BT1", "+", 40)], limit=20,
         why="PTX30W charge set to 40 mA (1.5C); drop shifts CV termination"),
    dict(name="PTX30W VDBAT to load switch", net="PTX_VDBAT", src=[("U12", "A1")], sinks=[("U13", "2", 40)],
         limit=20, why="charge current"),
    dict(name="Cell negative: cut-off FET to protection FET", net="CELL_N", src=[("Q10", "2")], sinks=[("Q12", "3", 250)],
         limit=20, duty=0.33,
         why="rev E3 ECO-4: the path now starts at the drain of the thermal cut-off FET Q12. Drop at the 250 mA peak "
             "(PMIC 100 mA + motor start 150 mA, as on the positive side; was 140 mA, same 20 mV limit). Heating at "
             "144 mA RMS: 100 mA continuous plus 150 mA for the firmware's motor budget of 2 s in 10 s (was 140 mA)"),
    dict(name="Cell negative: tab to cut-off FET", net="CELL_T", src=[("Q12", "2")], sinks=[("BT1", "-", 250)],
         limit=20, duty=0.33, why="rev E3 ECO-4: new copper between the cell '-' tab land and the source of Q12, same 250 mA"),
    dict(name="Between protection FETs", net="PROT_D", src=[("Q11", "3")], sinks=[("Q10", "3", 250)], limit=20,
         duty=0.33, why="rev E3 ECO-4: 250 mA peak, 144 mA RMS as on the cell leads (was 140 mA; same 20 mV limit)"),
    dict(name="VSYS: LED A pulse + halo", net="VSYS", src=[("U11", "C1"), ("U11", "C2")],
         sinks=[("D30", "2", 60), ("D51", "1", 15), ("D52", "1", 15), ("D53", "1", 15),
                ("U11", "C7", 15)], limit=60,
         why="rev E3: the motor is no longer on VSYS (it has its own regulator on VBAT). One LED pulse 60 mA (AS7058 LED driver, worst SpO2 setting), halo 3 x 15 mA, buck input 15 mA. "
             "Limit: green LED Vf 3.0 V leaves about 0.3 V of driver headroom at VSYS 3.3 V"),
    dict(name="VSYS: LED B pulse", net="VSYS", src=[("U11", "C1"), ("U11", "C2")],
         sinks=[("D31", "2", 60)], limit=60, why="as above, other emitter"),
    dict(name="V1V8 rail, all loads at peak", net="V1V8", src=[("L10", "2")],
         sinks=[("U1", "A4", 8), ("U1", "E10", 8), ("U2", "E6", 3), ("U2", "E5", 1), ("FB1", "1", 5),
                ("U3", "9", 1), ("U5", "1", 1), ("U6", "1", 1), ("U7", "B2", 15), ("U12", "B1", 5),
                ("U11", "B4", 1)], limit=36,
         why="radio TX + CPU 16 mA, flash program 15 mA, AFE 9 mA, PTX MCU 5 mA. Limit 2 % of 1.8 V"),
    dict(name="IMU switched rail", net="V_IMU", src=[("U11", "A4")], sinks=[("U4", "8", 1)], limit=18,
         why="BMI323 1 mA"),
    dict(name="Dock input", net="VBUS_DOCK", src=[("J50", "1")], sinks=[("U11", "B1", 50), ("U11", "B2", 50)],
         limit=100, why="nPM1304 input limit 100 mA"),
    dict(name="Buck switch node", net="PMIC_SW1", src=[("U11", "B7")], sinks=[("L10", "1", 100)], limit=20,
         why="buck inductor current, 100 mA peak"),
    dict(name="Motor 3.0 V feed", net="MOTOR_3V0", src=[("U14", "1")], sinks=[("M1", "+", 150)], limit=50,
         why="rev E3: regulator output to the motor pad at the 150 mA start-current maximum (was 110 mA on the "
             "old low-side net; same 50 mV limit)"),
    dict(name="NFC coil lead A", net="COIL_A", src=[("C22", "1")], sinks=[("L11", "1", 150)], limit=30,
         why="13.56 MHz coil current about 150 mA rms while charging; lead resistance adds to coil loss"),
    dict(name="NFC coil lead B", net="COIL_B", src=[("C22", "2")], sinks=[("L11", "2", 150)], limit=30, why="as A"),
    dict(name="GND return", net="GND", src=[("Q11", "2")],
         sinks=[("M1", "-", -150), ("U2", "B5", -30), ("U2", "B2", -30), ("U11", "A7", -15), ("U11", "E7", -15),
                ("U1", "A7", -8), ("U1", "F10", -8), ("U7", "E3", -15)], limit=30,
         why="ground bounce at each return pin; negative = current into GND"),
]
LED = [("LEDA_G_K", "D30", "3", "A6"), ("LEDA_R_K", "D30", "4", "B6"), ("LEDA_IR_K", "D30", "1", "A5"),
       ("LEDB_G_K", "D31", "3", "A1"), ("LEDB_R_K", "D31", "4", "B1"), ("LEDB_IR_K", "D31", "1", "A2")]
for net, d, k, u in LED:
    SCEN.append(dict(name=f"LED cathode {net}", net=net, src=[(d, k)], sinks=[("U2", u, 60)], limit=50, duty=0.01,
                     led=d,
                     why="60 mA LED pulse (IR drop at peak); heating at RMS for 100 us pulses at 100 Hz (1 % duty). "
                         "The driver headroom is shared by the anode (VSYS) and cathode paths: 110 mV in total, so the "
                         "cathode may use 110 mV minus the VSYS drop to the same LED (at least 50 mV)"))
for sc in SCEN:
    if sc["net"] == "VSYS":
        sc["duty"] = 1.0


def ampacity(width_mm, t_m, inner):
    """IPC-2221 current (A) for DT rise. Area in square mils."""
    area = (width_mm / 0.0254) * (t_m / 25.4e-6)
    k = 0.024 if inner else 0.048
    return k * DT ** 0.44 * area ** 0.725


class Net:
    def __init__(self, board, net):
        self.b = board
        self.net = net
        self.cu = [l for l in board.GetEnabledLayers().CuStack()]
        self.lidx = {l: i for i, l in enumerate(self.cu)}
        self.nodes = {}
        self.edges = []          # (a, b, R, kind, info)
        self.n = 0

    def node(self, li, x, y):
        k = (li, int(math.floor(x * 500 + 0.5)), int(math.floor(y * 500 + 0.5)))   # 2 um merge
        if k not in self.nodes:
            self.nodes[k] = self.n
            self.n += 1
        return self.nodes[k]

    def thick(self, li):
        return T_OUTER if li in (0, len(self.cu) - 1) else T_INNER


def mm(v):
    return pcbnew.ToMM(v)


def point_in_poly(px, py, poly):
    """Even-odd test, vectorised over points."""
    inside = np.zeros(px.shape, bool)
    x0, y0 = poly[-1]
    for x1, y1 in poly:
        cond = ((y1 > py) != (y0 > py)) & (px < (x0 - x1) * (py - y1) / (y0 - y1 + 1e-30) + x1)
        inside ^= cond
        x0, y0 = x1, y1
    return inside


def build(board, netname):
    N = Net(board, netname)
    tracks, vias, pads = [], [], []
    for t in board.GetTracks():
        if t.GetNetname() != netname:
            continue
        if t.GetClass() == "PCB_VIA":
            p = t.GetPosition()
            vias.append((mm(p.x), mm(p.y), N.lidx[t.TopLayer()], N.lidx[t.BottomLayer()], mm(t.GetDrill()), t))
        else:
            s, e = t.GetStart(), t.GetEnd()
            tracks.append([N.lidx[t.GetLayer()], mm(s.x), mm(s.y), mm(e.x), mm(e.y), mm(t.GetWidth()), t])
    padnode = {}
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() != netname:
                continue
            bb = pad.GetBoundingBox()
            box = (mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom()))
            c = pad.GetPosition()
            lays = [N.lidx[l] for l in N.cu if pad.IsOnLayer(l)]
            pads.append((fp.GetReference(), pad.GetNumber(), mm(c.x), mm(c.y), lays, box))
    # points of interest per layer: track ends, vias, pad centres
    pts = defaultdict(list)
    for tr in tracks:
        pts[tr[0]] += [(tr[1], tr[2]), (tr[3], tr[4])]
    for x, y, a, b_, d, _ in vias:
        for li in range(min(a, b_), max(a, b_) + 1):
            pts[li].append((x, y))
    for ref, num, x, y, lays, box in pads:
        for li in lays:
            pts[li].append((x, y))
    # tracks, split at any point lying on them (T-junctions)
    for li, x1, y1, x2, y2, w, t in tracks:
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        cuts = [0.0, 1.0]
        if L2 > 1e-12:
            for (px, py) in pts[li]:
                u = ((px - x1) * dx + (py - y1) * dy) / L2
                if 1e-6 < u < 1 - 1e-6:
                    qx, qy = x1 + u * dx, y1 + u * dy
                    if (qx - px) ** 2 + (qy - py) ** 2 <= (w / 2) ** 2:
                        cuts.append(u)
        cuts = sorted(set(cuts))
        prev = N.node(li, x1, y1)
        for (px, py) in pts[li]:          # endpoints of others landing off-centre inside the width
            pass
        for k in range(1, len(cuts)):
            u = cuts[k]
            qx, qy = x1 + u * dx, y1 + u * dy
            nxt = N.node(li, qx, qy)
            Lm = math.sqrt(L2) * (cuts[k] - cuts[k - 1]) * 1e-3
            R = RHO * max(Lm, 1e-6) / (w * 1e-3 * N.thick(li))
            N.edges.append((prev, nxt, R, "track", dict(layer=li, w=w, t=N.thick(li), len=Lm * 1e3,
                                                         x=(x1 + qx) / 2, y=(y1 + qy) / 2)))
            prev = nxt
        # snap points within the width but not on the centre line (off-centre stubs)
        for (px, py) in pts[li]:
            if L2 < 1e-12:
                continue
            u = min(1, max(0, ((px - x1) * dx + (py - y1) * dy) / L2))
            qx, qy = x1 + u * dx, y1 + u * dy
            dd = (qx - px) ** 2 + (qy - py) ** 2
            if 1e-8 < dd <= (w / 2) ** 2:
                # connect to nearest existing split node on this track
                best = min(cuts, key=lambda c: abs(c - u))
                N.edges.append((N.node(li, px, py), N.node(li, x1 + best * dx, y1 + best * dy), 1e-6, "join", {}))
    # vias
    for x, y, a, b_, d, t in vias:
        lo, hi = min(a, b_), max(a, b_)
        for li in range(lo, hi):
            R = RHO * VIA_STEP / (math.pi * d * 1e-3 * VIA_PLATE)
            N.edges.append((N.node(li, x, y), N.node(li + 1, x, y), R, "via",
                            dict(x=x, y=y, d=d, layers=(li, li + 1))))
    # pads: centre joined to every point inside the pad on that layer
    for ref, num, x, y, lays, box in pads:
        padnode[(ref, num)] = N.node(lays[0], x, y)
        for li in lays:
            c = N.node(li, x, y)
            if li != lays[0]:
                N.edges.append((padnode[(ref, num)], c, 1e-6, "pad", {}))
            for (px, py) in pts[li]:
                if box[0] - 1e-3 <= px <= box[2] + 1e-3 and box[1] - 1e-3 <= py <= box[3] + 1e-3:
                    N.edges.append((c, N.node(li, px, py), 1e-6, "pad", {}))
    # planes: raster cells
    owner = {}                     # (layer, j, i) -> (zone number, node): to join fills that touch
    zn = 0
    for z in board.Zones():
        if z.GetIsRuleArea() or z.GetNetname() != netname:
            continue
        for l in z.GetLayerSet().Seq():
            li = N.lidx[l]
            sps = z.GetFilledPolysList(l)
            xs = np.arange(0, 60, GRID) + GRID / 2
            ys = np.arange(0, 7.2, GRID) + GRID / 2
            X, Y = np.meshgrid(xs, ys)
            inside = np.zeros(X.shape, bool)
            for oi in range(sps.OutlineCount()):
                ol = sps.Outline(oi)
                poly = [(mm(ol.CPoint(k).x), mm(ol.CPoint(k).y)) for k in range(ol.PointCount())]
                part = point_in_poly(X, Y, poly)
                for hi in range(sps.HoleCount(oi)):
                    h = sps.Hole(oi, hi)
                    hp = [(mm(h.CPoint(k).x), mm(h.CPoint(k).y)) for k in range(h.PointCount())]
                    part &= ~point_in_poly(X, Y, hp)
                inside |= part
            Rsq = RHO / N.thick(li)
            J, I = np.nonzero(inside)
            idx = {}
            for j, i in zip(J, I):
                idx[(j, i)] = N.node(li, X[j, i], Y[j, i])
                owner.setdefault((li, j, i), (zn, idx[(j, i)]))
            zn += 1
            for (j, i), a in idx.items():
                for dj, di in ((0, 1), (1, 0)):
                    bnode = idx.get((j + dj, i + di))
                    if bnode is not None:
                        N.edges.append((a, bnode, Rsq, "plane", dict(layer=li)))
            for (px, py) in pts[li]:
                i, j = int(px // GRID), int(py // GRID)
                if (j, i) in idx:
                    N.edges.append((N.node(li, px, py), idx[(j, i)], Rsq * 0.5, "plane", dict(layer=li)))
    # Rev E3 model correction: two zone fills of the same net on the same layer that touch (island
    # plane and hatched hinge plane meet edge to edge with no gap, KiCad clips the lower priority
    # one at the other's outline) are one piece of copper on the film. Until now each fill was a
    # separate mesh, so current could cross a hinge only through tracks. Neighbouring raster cells
    # of different fills are joined with the same sheet resistance as cells inside a fill.
    # PI_JOIN_FILLS=0 gives the old behaviour for comparison.
    if os.environ.get("PI_JOIN_FILLS", "1") != "0":
        for (li, j, i), (za, a) in owner.items():
            for dj, di in ((0, 1), (1, 0)):
                o = owner.get((li, j + dj, i + di))
                if o is not None and o[0] != za:
                    N.edges.append((a, o[1], RHO / N.thick(li), "plane", dict(layer=li)))
    return N, padnode


def solve(N, padnode, scen):
    n = N.n
    a = np.array([e[0] for e in N.edges]); b = np.array([e[1] for e in N.edges])
    g = 1.0 / np.array([e[2] for e in N.edges])
    G = sp.coo_matrix((np.concatenate([g, g, -g, -g]),
                       (np.concatenate([a, b, a, b]), np.concatenate([a, b, b, a]))), shape=(n, n)).tocsr()
    src = []
    for ref, pin in scen["src"]:
        if (ref, pin) not in padnode:
            raise KeyError(f"{scen['net']}: no pad {ref}.{pin}")
        src.append(padnode[(ref, pin)])
    I = np.zeros(n)
    for ref, pin, ma in scen["sinks"]:
        if (ref, pin) not in padnode:
            raise KeyError(f"{scen['net']}: no pad {ref}.{pin}")
        I[padnode[(ref, pin)]] -= ma / 1000.0
    # connected component of the sources only (floating copper ignored)
    ncomp, lab = sp.csgraph.connected_components(G, directed=False)
    comp = set(lab[src])
    for ref, pin, ma in scen["sinks"]:
        if lab[padnode[(ref, pin)]] not in comp:
            return None, f"{ref}.{pin} not connected to source"
    keep = np.isin(lab, list(comp))
    fixed = np.zeros(n, bool); fixed[src] = True
    free = keep & ~fixed
    fi = np.nonzero(free)[0]
    V = np.zeros(n)
    Gff = G[fi][:, fi]
    V[fi] = spla.spsolve(Gff.tocsc(), I[fi])
    cur = (V[a] - V[b]) * g
    return (V, cur), None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcb", default=str(PCB))
    ap.add_argument("--json")
    ap.add_argument("--md")
    args = ap.parse_args()
    board = pcbnew.LoadBoard(args.pcb)
    cache = {}
    results = []
    worst_amp = []
    for sc in SCEN:
        if sc["net"] not in cache:
            cache[sc["net"]] = build(board, sc["net"])
        N, padnode = cache[sc["net"]]
        res, err = solve(N, padnode, sc)
        r = dict(name=sc["name"], net=sc["net"], limit_mV=sc["limit"], why=sc["why"])
        if err:
            r.update(ok=False, error=err)
            results.append(r)
            continue
        V, cur = res
        drops = []
        for ref, pin, ma in sc["sinks"]:
            v = V[padnode[(ref, pin)]] * 1000
            drops.append(dict(pad=f"{ref}.{pin}", mA=ma, mV=round(float(abs(v)), 2)))
        worst = max(d["mV"] for d in drops)
        over = []
        rms = math.sqrt(sc.get("duty", 1.0))      # heating follows RMS current
        for (e, i) in zip(N.edges, cur * rms):
            kind, info = e[3], e[4]
            if kind == "track":
                lim = ampacity(info["w"], info["t"], info["layer"] not in (0, len(N.cu) - 1))
                if abs(i) > lim:
                    over.append(dict(kind="track", x=round(info["x"], 2), y=round(info["y"], 2),
                                     layer=board.GetLayerName(N.cu[info["layer"]]), w_um=round(info["w"] * 1000),
                                     mA=round(abs(i) * 1000, 1), limit_mA=round(lim * 1000, 1)))
            elif kind == "via":
                w_eq = math.pi * info["d"]
                lim = ampacity(w_eq, VIA_PLATE, True)
                if abs(i) > lim:
                    over.append(dict(kind="via", x=round(info["x"], 2), y=round(info["y"], 2),
                                     mA=round(abs(i) * 1000, 1), limit_mA=round(lim * 1000, 1)))
        # merge consecutive over-limit pieces of the same track width for the report
        r.update(ok=bool(worst <= sc["limit"] and not over), worst_mV=float(worst), drops=drops,
                 ampacity_fail=len(over), ampacity_examples=sorted(over, key=lambda o: -o["mA"] / o["limit_mA"])[:5])
        results.append(r)
    # LED headroom: anode (VSYS) and cathode drops share one 110 mV budget
    vs = {d["pad"]: d["mV"] for r in results if r["net"] == "VSYS" and "drops" in r for d in r["drops"]}
    for sc, r in zip(SCEN, results):
        if "led" in sc and "worst_mV" in r:
            anode = vs.get(f"{sc['led']}.2")
            if anode is not None:
                r["limit_mV"] = round(max(50.0, 110.0 - anode), 1)
                r["anode_mV"] = anode
                r["ok"] = bool(r["worst_mV"] <= r["limit_mV"] and not r["ampacity_fail"])
    nfail = sum(1 for r in results if not r["ok"])
    lines = ["| Scenario | Net | Worst drop | Limit | Over-current pieces | Result |", "|---|---|---|---|---|---|"]
    for r in results:
        if "error" in r:
            lines.append(f"| {r['name']} | {r['net']} | - | {r['limit_mV']} mV | - | FAIL: {r['error']} |")
            continue
        lines.append(f"| {r['name']} | {r['net']} | {r['worst_mV']:.1f} mV | {r['limit_mV']} mV | "
                     f"{r['ampacity_fail']} | {'PASS' if r['ok'] else 'FAIL'} |")
    print("\n".join(lines))
    print(f"\n{len(results) - nfail} of {len(results)} scenarios pass")
    if args.json:
        Path(args.json).write_text(json.dumps(dict(assumptions=dict(rho=RHO, t_outer_um=T_OUTER * 1e6,
                                   t_inner_um=T_INNER * 1e6, dT=DT), results=results), indent=1))
    if args.md:
        Path(args.md).write_text("\n".join(lines) + "\n")
    return 1 if nfail else 0


if __name__ == "__main__":
    sys.exit(main())
