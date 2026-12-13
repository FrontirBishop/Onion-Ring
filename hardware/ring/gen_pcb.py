#!/usr/bin/env python3
"""Generate the Onion Ring rigid-flex feasibility layout (KiCad 9) from gen_schematic.py.

The ring board is laid out flat: a strip along the circumference (x) by the band width (y).
  x  0.0-27.3  six rigid islands (3.8 mm long) joined by 0.8 mm flex hinges, parts both sides
  x 27.6-58.0  flex under the cell (cell on top); optics, electrodes and the skin
               temperature sensor on the bottom (skin) side
  x 58.0-64.0  coin motor in a cut-out (the motor is 2.0 mm thick; the stack gives 1.95 mm)
Footprints are generated here from package drawings (see PKG). Parts marked approx=True have
land patterns from package size and pitch only; replace them with the vendor drawing before
fabrication. Not for fabrication: this layout exists to prove fit, escape routing and DRC.

Steps: python3 gen_pcb.py place   -> onion_ring.kicad_pcb (placed, unrouted) + onion_ring.dsn
       java -jar freerouting.jar -de onion_ring.dsn -do onion_ring.ses
       python3 gen_pcb.py import  -> routes merged into onion_ring.kicad_pcb
       kicad-cli pcb drc onion_ring.kicad_pcb
"""
import math
import os
import sys
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_schematic as g  # noqa: E402

OUT = Path(os.environ.get("RING_OUT", HERE))   # RING_OUT: write a trial board somewhere else
PCB = OUT / "onion_ring.kicad_pcb"
DSN = OUT / "onion_ring.dsn"
SES = OUT / "onion_ring.ses"

STRIP_L, STRIP_W = 64.0, 7.0
ISLAND_L, HINGE_L = 3.8, 0.8
ISLANDS = [(0.4 + k * (ISLAND_L + HINGE_L), 0.4 + k * (ISLAND_L + HINGE_L) + ISLAND_L) for k in range(6)]
CELL_X = (27.6, 58.0)
# Under the cell the board is flex and takes no vias, except in the last patch where the far
# temperature sensor and the coil tuning part are soldered: those parts stiffen it anyway, and
# without vias there every one of their nets has to squeeze through the two corners by the motor.
VIA_FREE_X = 53.6
# The cell tab lands (BT1, x 27.7-30.5) are soldered to the cell's nickel tabs, which stiffen that
# patch the same way: vias are allowed there, so the battery nets drop to In2/In3 right at the tab
# and cross the last hinge to the protection FETs (rev D: without them VBAT ran 25 mm out to
# x 54 on F and 32 mm back on In2, 104 mV drop at 140 mA).
TAB_PATCH_X = 30.6
# Keep the 1.8 V plane under the sensor island. VSYS reaches the emitters by trace.
PLANE_SPLIT_X = float(os.environ.get("RING_PLANE_SPLIT", "27.4"))   # In3 split in the cell hinge
MOTOR_C = (61.0, 3.5)
MOTOR_R = 3.1                     # 6.0 mm coin motor plus 0.1 mm all round
BOARD_END = 58.9                  # the board stops here; the motor sits in an end notch beyond it
NOTCH_DY = math.sqrt(MOTOR_R ** 2 - (MOTOR_C[0] - BOARD_END) ** 2)   # half-height of the notch mouth
# Courtyard-to-courtyard spacing used by the packer. 0.30 leaves room for a 0.2 mm microvia with
# 40 um clearance between any two parts; at 0.10 not even a 40 um track fits between 0201 pads.
GAP = float(os.environ.get("RING_GAP", "0.30"))
GAP_PASSIVE = float(os.environ.get("RING_GAP_PASSIVE", "0.20"))   # chip-to-chip spacing for 0201/0402 (HDI assembly)
# Share of an island's top side the packer fills before it moves to the bottom side.
TOP_CAP = float(os.environ.get("RING_TOPCAP", "0.50"))
# Minimum track and gap. 50 um (2 mil) is the finest that prototype rigid-flex fabs quote
# (PCBWay advanced rigid-flex 2/2 mil); rev A-C used 40 um, which needs an mSAP substrate line.
RULE = float(os.environ.get("RING_RULE", "0.05"))
# Copper that may cross a flex hinge. The hinges bend 27 degrees in 0.8 mm (local radius 1.7 mm),
# which only the thin two-layer flex core survives (checks/flex_check.py), so the outer build-up
# layers and In1/In4 stop at the island edges.
FLEX_LAYERS = ("In2.Cu", "In3.Cu")


def mm(v):
    return pcbnew.FromMM(v)


def V(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


# ---- Package library --------------------------------------------------------
# Each entry: body (w, h) mm and a list of pads (name, x, y, w, h, shape).
def chip(L, W, pw, ph, pitch):
    return dict(body=(L, W), pads=[("1", -pitch / 2, 0, pw, ph, "rr"), ("2", pitch / 2, 0, pw, ph, "rr")])


def grid(rows, ncols, px, py, ball, body, present=None, approx=False):
    pads = []
    for r, row in enumerate(rows):
        for c in range(1, ncols + 1):
            name = f"{row}{c}"
            if present is not None and name not in present:
                continue
            x = (c - (ncols + 1) / 2) * px
            y = (r - (len(rows) - 1) / 2) * py
            pads.append((name, x, y, ball, ball, "c"))
    return dict(body=body, pads=pads, approx=approx)



def csp61():
    """nRF54LM20B CSP61 land pattern, top view, origin at the package centre.

    From the Nordic datasheet figure: balls sit on a 9 x 7 grid, pitch e = 0.325 mm.
    Columns 1, 2, 4..10 are the 9 grid columns (no column 3 on the grid); rows A, B, D, E,
    F, G, H are the 7 grid rows (no row C on the grid). Two balls are off-grid: C1 sits in
    column 1, e3 = 0.39 mm above row E; D3 sits in row D, e2 = 0.07 mm from column 2 toward
    column 4. Grid centred in x (G = D2/2 = 1.3); row A is F = 1.005 mm above the package
    centre. Ball b = 0.2 mm nominal, copper 0.18 mm NSMD.
    """
    e = 0.325
    colx = {c: (i - 4) * e for i, c in enumerate([1, 2, 4, 5, 6, 7, 8, 9, 10])}
    rowy = {r: -1.005 + i * e for i, r in enumerate("ABDEFGH")}
    balls = {f"{r}{c}": (colx[c], rowy[r]) for r in "ABDEFGH" for c in colx}
    balls["C1"] = (colx[1], rowy["E"] - 0.39)
    balls["D3"] = (colx[2] + 0.07, rowy["D"])
    present = sym_pins("nRF54LM20B_CSP61")
    pads = [(n, x, y, 0.18, 0.18, "c") for n, (x, y) in sorted(balls.items()) if n in present]
    missing = set(present) - set(balls)
    assert not missing, missing
    return dict(body=(3.02, 2.43), pads=pads, approx=False)

def perimeter(n_side, pitch, pw, ph, body, names, approx=True):
    """Pads on all four sides (n_side = [bottom, right, top, left]) numbered counter-clockwise."""
    w, h = body
    pads, k = [], 0
    for side, n in enumerate(n_side):
        for i in range(n):
            off = (i - (n - 1) / 2) * pitch
            if side == 0:
                x, y, pw_, ph_ = off, h / 2 - ph / 2, pw, ph
            elif side == 1:
                x, y, pw_, ph_ = w / 2 - ph / 2, -off, ph, pw
            elif side == 2:
                x, y, pw_, ph_ = -off, -h / 2 + ph / 2, pw, ph
            else:
                x, y, pw_, ph_ = -w / 2 + ph / 2, off, ph, pw
            pads.append((names[k], x, y, pw_, ph_, "rr"))
            k += 1
    return dict(body=body, pads=pads, approx=approx)


def two_side(n, pitch, pw, ph, body, names, approx=True):
    w, h = body
    pads = []
    for i in range(n):
        y = (i - (n - 1) / 2) * pitch
        pads.append((names[i], -w / 2 + pw / 2, y, pw, ph, "rr"))
        pads.append((names[2 * n - 1 - i], w / 2 - pw / 2, y, pw, ph, "rr"))
    return dict(body=body, pads=pads, approx=approx)


def single(d, body=None, shape="c"):
    return dict(body=body or (d, d), pads=[("1", 0, 0, d, d, shape)])


def sym_pins(sym):
    s = g.SYMBOLS[sym]
    return {p.num for p in s.left + s.right if p}


KICAD_FP = "/usr/share/kicad/footprints"


def from_lib(lib, name, body):
    """A land pattern from the KiCad library (apt package kicad-footprints), in PKG form."""
    fp = pcbnew.FootprintLoad(f"{KICAD_FP}/{lib}.pretty", name)
    if fp is None:
        raise SystemExit(f"footprint {lib}:{name} not found; apt install kicad-footprints")
    pads = []
    for p in fp.Pads():
        shape = "c" if p.GetShape() == pcbnew.PAD_SHAPE_CIRCLE else "rr"
        w, h = pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y)
        if round(p.GetOrientationDegrees()) % 180 == 90:     # library pad drawn rotated
            w, h = h, w
        pads.append((p.GetNumber(), pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y),
                     w, h, shape))
    return dict(body=body, pads=pads, source=f"{lib}:{name}")


def rot90(pk):
    """Rotate a land pattern by 90 degrees (so a long part lies across the strip)."""
    return dict(pk, body=(pk["body"][1], pk["body"][0]),
                pads=[(n, y, -x, h, w, s) for n, x, y, w, h, s in pk["pads"]])


CHIP = {"0201": chip(0.6, 0.3, 0.30, 0.30, 0.50), "0402": chip(1.0, 0.5, 0.50, 0.55, 0.95),
        "0603": chip(1.6, 0.8, 0.80, 0.90, 1.60)}

PKG = {
    # nRF54LM20B CSP61 (CAAA), 3.017 x 2.431: nRF54LM20A/B datasheet, "CSP61 (CAAA) package"
    # figure and table. 9 x 7 ball grid at 0.325 mm, with C1 and D3 off-grid (see csp61()).
    "nRF54LM20B_CSP61": csp61(),
    # nPM1304 CSP35, 3.0775 x 2.3775, pitch 0.419 (columns) x 0.44 (rows): Nordic PS table 2.
    "nPM1304_CSP": grid("ABCDE", 7, 0.419, 0.44, 0.22, (3.08, 2.38)),
    # AS7058A WLCSP42 2.82 x 2.55, 0.4 mm pitch (7 rows x 6 columns).
    "AS7058A": grid("ABCDEFG", 6, 0.40, 0.40, 0.22, (2.55, 2.82)),
    # SLG59M1558V STDFN-4 1.0 x 1.0: Renesas datasheet rev 1.08 package drawing (top view).
    # Pins 1 ON, 4 GND: 0.4 x 0.2 bars at y -0.2. Pins 2 VIN, 3 VOUT: same bars at y +0.2 plus a
    # 0.2 mm leg down to the package edge (S 0.2), modelled as a second pad with the same number.
    "SLG59M1558V": dict(body=(1.0, 1.0), pads=[
        ("1", -0.3, -0.2, 0.4, 0.2, "rr"), ("4", 0.3, -0.2, 0.4, 0.2, "rr"),
        ("2", -0.3, 0.2, 0.4, 0.2, "rr"), ("2", -0.2, 0.35, 0.2, 0.3, "rr"),
        ("3", 0.3, 0.2, 0.4, 0.2, "rr"), ("3", 0.2, 0.35, 0.2, 0.3, "rr")]),
    "PTX30W_WLCSP16": grid("ABCD", 4, 0.40, 0.40, 0.22, (1.78, 1.78)),
    # BMI323 LGA-14 3.0 x 2.5: Bosch datasheet BST-BMI323-DS000-13 fig. 46 landing pattern
    "BMI323": dict(body=(3.0, 2.5), pads=(
        [(str(n), -1.1625, y, 0.475, 0.25, "rr") for n, y in zip((1, 2, 3, 4), (-0.75, -0.25, 0.25, 0.75))]
        + [(str(n), x, 0.9125, 0.25, 0.475, "rr") for n, x in zip((5, 6, 7), (-0.5, 0.0, 0.5))]
        + [(str(n), 1.1625, y, 0.475, 0.25, "rr") for n, y in zip((8, 9, 10, 11), (0.75, 0.25, -0.25, -0.75))]
        + [(str(n), x, -0.9125, 0.25, 0.475, "rr") for n, x in zip((12, 13, 14), (0.5, 0.0, -0.5))])),
    # LIS2DUX12 LGA-12 2 x 2: ST pin order (DS14071 fig. 2) = KiCad generic LGA-12 2x2 P0.5
    "LIS2DUX12": from_lib("Package_LGA", "LGA-12_2x2mm_P0.5mm", (2.0, 2.0)),
    # MAX30208 thin LGA-10, 2 x 2 x 0.75: ADI package outline 21-100265 rev B and datasheet
    # pin configuration (top view). Corner pads 0.5 x 0.4 at x +-0.6 (E1 1.2), y pitch 0.65;
    # centre pads 0.2 x 0.3 at pitch 0.5. Copper +0.05 on the nominal terminal size. ADI land
    # pattern 90-100181 not read.
    "MAX30208": dict(body=(2.0, 2.0), approx=False, pads=[
        (str(n), x, y, 0.55, 0.45, "rr") for n, x, y in
        [(1, -0.6, -0.65), (2, -0.6, 0), (3, -0.6, 0.65), (4, 0.6, 0.65), (5, 0.6, 0), (6, 0.6, -0.65)]
    ] + [(str(n), 0, y, 0.22, 0.32, "rr") for n, y in [(7, -0.75), (8, -0.25), (9, 0.25), (10, 0.75)]]),
    # W25Q64JW 12-ball WLCSP (package code BY): Winbond W25Q64JW_DTR datasheet rev B, 3.6 and
    # 10.7 (top view). Centre 2 x 4 balls at 0.5 pitch (cols 2-3, rows B-E); NC corner balls A1,
    # A4, F1, F4 at 0.40 outside (E1 1.3, D1 2.3). Ball 0.30, copper 0.25 NSMD. Body length is not
    # given (Winbond: "contact for details"); 2.03 x 2.6 used for the courtyard until confirmed.
    "W25Q64JW": dict(body=(2.03, 2.6), pads=[
        (f"{r}{c}", {1: -0.65, 2: -0.25, 3: 0.25, 4: 0.65}[c], y, 0.25, 0.25, "c")
        for r, y, cols in (("A", -1.15, (1, 4)), ("B", -0.75, (2, 3)), ("C", -0.25, (2, 3)),
                           ("D", 0.25, (2, 3)), ("E", 0.75, (2, 3)), ("F", 1.15, (1, 4)))
        for c in cols]),
    # BQ29704 DSE (WSON-6 1.5 x 1.5, P0.5)
    "BQ2970x_DSE": from_lib("Package_SON", "WSON-6_1.5x1.5mm_P0.5mm", (1.5, 1.5)),
    # SFH 7016, ams OSRAM datasheet v1.5 dimensional drawing and recommended pads (top view):
    # 0.4 mm square pads, 0.25 mm gaps, rows 0.75 mm apart. 5-3-1 across the top, 6-4-2 below.
    "SFH7016": dict(body=(1.85, 1.65), pads=[(n, x, y, 0.4, 0.4, "rr") for n, x, y in (
        ("5", -0.65, -0.575), ("3", 0.0, -0.575), ("1", 0.65, -0.575),
        ("6", -0.65, 0.575), ("4", 0.0, 0.575), ("2", 0.65, 0.575))]),
    # Kingbright APGF1012GBRC-07 recommended soldering pattern: 0.4 mm pads, 0.25 mm gaps.
    # Top view: 1 (anode, polarity mark) top-left, 4 top-right, 2 bottom-left, 3 bottom-right.
    "RGB_LED_CA": dict(body=(1.0, 1.0), pads=[(n, x, y, 0.4, 0.4, "rr") for n, x, y in
                                              (("1", -0.325, -0.325), ("4", 0.325, -0.325),
                                               ("2", -0.325, 0.325), ("3", 0.325, 0.325))]),
    # ams OSRAM SFH 2704, datasheet v1.5 (2025-10-13): body 2.0 x 1.8, terminals along the long
    # edges. Recommended solder pad 1.9 x 0.4 with a 1.0 gap; cathode on the marked side.
    "Photodiode": dict(body=(2.0, 1.8),
                       pads=[("K", 0, -0.7, 1.9, 0.4, "rr"), ("A", 0, 0.7, 1.9, 0.4, "rr")]),
    # TI CSD17483F4 FemtoFET, SLPS447F 7.2 land pattern: 1 gate, 2 source, 3 drain
    "NMOS": dict(body=(1.0, 0.6), pads=[("1", -0.325, -0.175, 0.25, 0.15, "rr"),
                                         ("2", -0.325, 0.175, 0.25, 0.15, "rr"),
                                         ("3", 0.325, 0.0, 0.25, 0.5, "rr")]),
    "XTAL_2016": dict(body=(2.0, 1.6), pads=[("1", -0.7, 0.55, 0.6, 0.5, "rr"), ("2", 0.7, -0.55, 0.6, 0.5, "rr"),
                                              ("", 0.7, 0.55, 0.6, 0.5, "rr"), ("", -0.7, -0.55, 0.6, 0.5, "rr")]),
    "XTAL_2012": chip(2.0, 1.2, 0.6, 1.0, 1.3),
    # rev E3 ECO-4 (thermal cut-off at the cell tab): bodies for the checks; the land patterns are the library footprints
    "NMOS_F3": dict(body=(0.73, 0.64), pads=[("1", -0.175, -0.175, 0.25, 0.15, "rr"), ("2", -0.175, 0.175, 0.25, 0.15, "rr"),
                                             ("3", 0.225, 0.0, 0.15, 0.5, "rr")]),
    "TempSwitch_HSNT4": dict(body=(1.0, 1.0), pads=[("1", -0.325, 0.515, 0.3, 0.37, "r"), ("2", 0.325, 0.515, 0.3, 0.37, "r"),
                                                    ("3", 0.325, -0.515, 0.3, 0.37, "r"), ("4", -0.325, -0.515, 0.3, 0.37, "r"),
                                                    ("5", 0.0, 0.0, 0.4, 0.4, "r")]),
    # TI TLV733P in X2SON-4 (DQN), 1.0 x 1.0 mm. The exact land pattern (chamfered corner pads and a
    # diamond thermal pad) is lib/onion.pretty/LDO_X2SON4.kicad_mod, taken from KiCad's
    # Package_SON:Texas_X2SON-4_1x1mm_P0.65mm; these rectangles are its bounding boxes.
    "LDO_X2SON4": dict(body=(1.0, 1.0), pads=[("1", -0.43, -0.325, 0.46, 0.31, "rr"), ("2", -0.43, 0.325, 0.46, 0.31, "rr"),
                                               ("3", 0.43, 0.325, 0.46, 0.31, "rr"), ("4", 0.43, -0.325, 0.46, 0.31, "rr"),
                                               ("5", 0, 0, 0.41, 0.41, "rr")]),
    "D_Schottky": dict(body=(0.6, 0.3), pads=[("A", -0.25, 0, 0.3, 0.3, "rr"), ("K", 0.25, 0, 0.3, 0.3, "rr")]),
    # INEED C0620BLDCL27 coin motor, 6 x 2.0 mm, flying leads (drawing not yet seen). The body sits
    # in the end notch; the lead pads are in the two board corners beside it.
    "Motor": dict(body=(6.2, 6.2), pads=[("+", -2.55, -2.85, 0.6, 0.7, "rr"), ("-", -2.55, 2.85, 0.6, 0.7, "rr")]),
    "Battery": dict(body=(2.6, 6.0), pads=[("+", 0, -1.4, 1.6, 2.0, "rr"), ("-", 0, 1.4, 1.6, 2.0, "rr")]),
    "Coil": dict(body=(1.2, 0.6), pads=[("1", -0.35, 0, 0.4, 0.5, "rr"), ("2", 0.35, 0, 0.4, 0.5, "rr")]),
    "Electrode": single(1.5),
    "PogoPad": single(1.2),
    "TestPad": single(0.5),
    "Antenna": single(0.8, shape="rr"),
}


def package_for(p):
    if p.sym in ("R", "C", "L", "FB", "TVS", "NTC"):
        return CHIP.get(p.footprint or "0201", CHIP["0201"])
    if p.sym == "XTAL":
        return PKG["XTAL_2016"] if "2016" in p.value else PKG["XTAL_2012"]
    return PKG[p.sym]


# ---- Placement plan ----------------------------------------------------------
# (ref or prefix group) -> (zone, side). Zones: island index 0-5, "cell" (bottom side under the cell),
# fixed coordinates for mechanical parts.
FIXED = {
    "BT1": ((CELL_X[0] + 1.5, 3.5), "F"),
    "M1": (MOTOR_C, "F"),
    "AE1": ((1.2, 0.9), "F"),
    "E2": ((2.4, 6.1), "F"),
    # Rev E: the optics sit on the skin side of the two flat islands next to the AFE (bend FEA:
    # 1.85-2.0 mm parts on the bent strip under the cell yield their solder at assembly). Island 5:
    # PD1 / LED A / PD2 in a column; island 4: LED B / PD3. LED-PD paths 2.3-4.9 mm.
    "PD1": ((25.3, 1.15), "B"), "D30": ((25.3, 3.5), "B"), "PD2": ((25.3, 5.85), "B"),
    "D31": ((20.7, 3.4), "B"), "PD3": ((20.7, 5.85), "B"),   # lower half: PTX30W caps go under it
    # Skin temperature sensor (2 x 2 mm rigid LGA) moves off the bent strip too: island 3, skin side
    "U5": ((16.1, 5.1), "B"),
    # Dock pogo pads move to the cell tab patch (vias allowed there), skin side
    "J50": ((28.45, 6.1), "B"), "J51": ((29.85, 6.1), "B"),
    "E1": ((40.0, 3.5), "B"), "E3": ((52.0, 3.5), "B"),
    # Rev E: the motor switch (Q50, D50, R51, R52) no longer sits beside the motor under the cell
    # (bend FEA); it goes to an island and MOTOR_DRV runs to the motor pads on In2/In3.
    # Rev E3: the switch is now a 3.0 V LDO (U14 + C52) on the same site and the net is MOTOR_3V0.
}


NETCLASSES = {
    "Power": (0.10, ["VBAT", "VSYS", "CELL_N", "PROT_D", "VBUS_DOCK", "MOTOR_3V0", "COIL_A", "COIL_B",
                     "NFC_RF1", "NFC_RF2", "PTX_VDBAT", "PMIC_SW1"]),
    "LED": (0.08, ["LEDA_G_K", "LEDA_R_K", "LEDA_IR_K", "LEDB_G_K", "LEDB_R_K", "LEDB_IR_K"]),
}
# Rev E: small parts that belong under the cell (skin side, in the two via patches), so the
# islands keep their decoupling caps next to the ICs: the ECG/BIOZ input protection and series
# resistors sit between the electrodes (under the cell) and the AFE; the cell NTC and the PTX30W
# strap resistors are slow DC parts.
UNDER_CELL = {"tab": set(), "far": set()}
# mech/fea_bend.py (rev E): any soldered part on the strip under the cell yields its joints at
# assembly, even an 0201 (the B-side surface stretches 1.4 % at size 6). So nothing is soldered
# under the cell except the cell tabs: only the electrodes and dock pads (bare copper) sit there.
UNDER_CELL_ALLOWED = os.environ.get("RING_UNDER_CELL", "0") == "1"
PMIC_GROUP = {"U11", "L10", "R14", "C11", "C12", "C13", "C14", "TH10"}
MOTION_GROUP = {"U3", "U4", "U6"}


PASSIVE = ("R", "C", "L", "FB", "TVS", "NTC")
RAILS = {"GND", "V1V8", "VSYS", "VBAT", "VBUS"}


def sheet_zone(p):
    """Island by function: 0 SoC (antenna end), 1 motion, 2 flash/halo, 3 PMIC, 4 cell protection and
    NFC charging (with the coil terminals), 5 AFE beside the optics. Power sits next to the cell so
    the battery, dock and coil currents travel millimetres, not the length of the strip (rev B
    floorplan, after pi_check.py found 100 mV drops on VBAT and CELL_N)."""
    sheet = next(k for k, v in g.SHEETS.items() if p in v)
    if sheet == "soc":
        return 0
    if sheet == "power":
        return 3 if p.ref in PMIC_GROUP else 4
    if sheet == "sensors":
        return 1 if p.ref in MOTION_GROUP else 5
    return 2


def fixed_zone(ref):
    x = FIXED[ref][0][0]
    for k, (x0, x1) in enumerate(ISLANDS):
        if x0 <= x <= x1:
            return k
    return None


_ZONE = {}


def zone_of(p):
    """A passive goes to the island of the IC it serves (shared signal nets), not to the island
    of the schematic sheet it happens to be drawn on. Everything else follows its sheet."""
    if p.ref in _ZONE:
        return _ZONE[p.ref]
    for zz, refs in UNDER_CELL.items():
        if p.ref in refs:
            _ZONE[p.ref] = zz
            return zz
    z = sheet_zone(p)
    if p.sym in PASSIVE:
        mine = {n for n in p.nets.values() if n and n not in RAILS}
        score = {}
        for q in (q for parts in g.SHEETS.values() for q in parts):
            if q.sym in PASSIVE or q.ref.startswith("#") or q is p:
                continue
            shared = len(mine & {n for n in q.nets.values() if n})
            if not shared:
                continue
            qz = fixed_zone(q.ref) if q.ref in FIXED else sheet_zone(q)
            if qz is None:
                continue
            score[qz] = score.get(qz, 0) + shared * (0.5 if q.ref == "U1" else 1.0)
        if score and z not in [k for k, v in score.items() if v == max(score.values())]:
            z = max(score, key=lambda k: (score[k], -abs(k - z)))
    _ZONE[p.ref] = z
    return z


RF_MATCH = {"C7", "C8", "C9", "C60", "L12", "L2"}


def pack_rank(p):
    """Packing priority inside an island: the antenna match and the decoupling caps (a cap between
    a supply rail and GND) are placed first, so when an island is full it is the pull-ups, series
    resistors and protection parts that move to the next island, not the parts that must sit at
    their IC's pins."""
    if p.ref in RF_MATCH:
        return 0
    nets = {n for n in p.nets.values() if n}
    if p.sym == "C" and "GND" in nets and nets & (RAILS | {"V1V8_A", "V_IMU", "PTX_VDDC", "PTX_VDBAT"}):
        return 1
    if p.sym not in PASSIVE or p.sym == "L":     # ICs, and switcher / RF inductors
        return 1
    return 2


# ---- Pin-anchored placement (layout guides) ----------------------------------------------------
# Each decoupling cap, switcher inductor, crystal and RF match part is placed at the pin it serves,
# before anything else can take the room: Nordic nRF54L/nPM13xx reference layouts, Renesas PTX30W
# HW integration manual 5.1 ("decoupling caps as close to the PTX30W as possible"), Sierra Circuits
# high-speed guide 2.3.7/2.3.8 ("place decoupling capacitors close to the pins"), ams AS7058A and
# ST/Bosch sensor datasheets (100 nF at each supply pin). part -> (target ref, target pad).
# Smallest caps first: the 100 nF HF caps get the spot nearest the pin, the bulk caps the next one.
ANCHOR = {
    # nRF54LM20B (U1, CSP61): DC/DC inductor first (hot loop), then the HF caps, the crystals, the RF
    # match and the bulk cap
    "Y1": ("U1", "A2"), "Y2": ("U1", "B7"), "C2": ("U1", "A4"), "C6": ("U1", "B2"),
    "L2": ("U1", "C1"), "C7": ("L2", "2"), "C9": ("L2", "2"), "L1": ("U1", "A5"),
    "C4": ("U1", "A6"), "C3": ("U1", "E10"), "C5": ("U1", "A8"),
    "C1": ("U1", "A4"),
    # nPM1304 (U11): BUCK1 loop (SW1 inductor, VOUT cap, PVDD cap), then the rest
    "L10": ("U11", "B7"), "C16": ("U11", "A4"), "C13": ("U11", "C7"), "C14": ("U11", "B6"),
    "C11": ("U11", "B1"), "C12": ("U11", "C1"), "C15": ("U11", "D1"), "R14": ("U11", "E2"),
    # PTX30W (U12)
    "C19": ("U12", "A3"), "C17": ("U12", "B1"), "C25": ("U12", "B2"), "C18": ("U12", "A2"),
    "C24": ("U12", "A1"), "C20": ("U12", "A4"), "C21": ("U12", "B4"),
    # AS7058A (U2)
    "C31": ("U2", "G4"), "C32": ("U2", "E5"), "C33": ("U2", "E6"), "C35": ("U2", "C2"),
    "C30": ("U2", "F1"), "C34": ("U2", "C2"), "FB1": ("U2", "F1"),
    # sensors, flash, protector
    "C36": ("U3", "10"), "C37": ("U3", "9"), "C38": ("U4", "5"), "C39": ("U4", "8"),
    "C40": ("U5", "1"), "C41": ("U6", "1"), "C50": ("U7", "C2"),
    "C10": ("U10", "5"), "R10": ("U10", "5"),
    # ECG / BIOZ front end: series resistors at the AFE pins, TVS where each electrode line enters
    # the islands (rulebook A5, E1). ("@", x, y, net): a point on the board instead of a pin.
    "R31": ("U2", "F6"), "R33": ("U2", "F5"), "R32": ("U2", "G6"), "R34": ("U2", "D2"), "R35": ("U2", "E2"),
    "D32": ("@", 27.0, 3.0, "ELEC_IN"), "D34": ("@", 27.0, 4.0, "ELEC_REF"), "L12": ("E2", "1"), "D33": ("L12", "2"),
}
# Hand floorplan for the ICs that own most pin-tied parts: each sits where its caps, inductor and
# crystal can surround it on the same side or right under it (rulebook P1, D1).
IC_ROT = {k: float(v) for k, v in (e.split(':') for e in os.environ.get('RING_IC_ROT', '').split(',') if e)}
IC_POS = {
    "U1": (2.57, 3.40),     # 0.6 mm column left of the CSP for the RF match at ball C1 (top layer)
    "U11": (16.10, 2.05),   # PMIC on top of island 3; L10 and the BUCK caps under it, U5 lower down
    "U12": (21.60, 1.20),   # PTX30W at the right edge: its supply balls (column 1) face the cap column
    "U10": (19.9, 5.3),
    "U13": (21.75, 4.70),
    "U2": (25.75, 1.65),    # right side: a column left of it for the VLED and AVDD caps
}
ANCHOR_R = float(os.environ.get("RING_ANCHOR_R", "3.5"))   # search radius around the pin, mm
SAME_SIDE = {"L2", "C7", "C9"}   # the RF match stays on the SoC's layer: no vias in the 2.4 GHz path
OPPOSITE_COST = 0.2         # a part on the other side needs a via stack: prefer the IC's side


def pad_offsets(fp, rot, flip):
    """Pad positions (mm) of fp relative to its origin for a rotation and side."""
    fp.SetPosition(V(0, 0)); fp.SetOrientationDegrees(0)
    if fp.IsFlipped():
        fp.Flip(V(0, 0), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
    fp.SetOrientationDegrees(rot)
    if flip:
        fp.Flip(V(0, 0), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
    return {q.GetNumber(): pcbnew.ToMM(q.GetPosition()) for q in fp.Pads()}, \
        {q.GetNumber(): q.GetNetname() for q in fp.Pads()}


# Crystals: both signal pads at their own balls, equal and short (rulebook S1). Pad -> (IC, ball).
# The balls drop straight to the crystal through a filled through via in the ball (THROUGH_VIP),
# so each crystal line has one via (S8).
CRYSTAL_PAIR = {"Y1": {"1": ("U1", "A2"), "2": ("U1", "A1")},
                "Y2": {"1": ("U1", "B6"), "2": ("U1", "B7")}}


def anchor_place(fps, p, obstacles, report):
    tref, tpad = ANCHOR[p.ref][:2]
    pair = None
    if p.ref in CRYSTAL_PAIR:
        pair = {}
        for k, (ic, ball) in CRYSTAL_PAIR[p.ref].items():
            q = next(q for q in fps[ic][0].Pads() if q.GetNumber() == ball)
            pair[k] = pcbnew.ToMM(q.GetPosition())
    if tref == "@":
        _, tx, ty, tnet = ANCHOR[p.ref]
        tside, tfp = "F", None
    else:
        tfp, _ = fps[tref]
        tq = next(q for q in tfp.Pads() if q.GetNumber() == tpad)
        tx, ty = pcbnew.ToMM(tq.GetPosition())
        tnet = tq.GetNetname()
        tside = "B" if tfp.IsFlipped() else "F"
    island = next(((a, b) for a, b in ISLANDS if a - 0.01 <= tx <= b + 0.01), None)
    if island is None:
        return False
    # same metric as checks/guide_check.py D1: on the IC's side, distance beyond the IC body edge
    tb = tfp.GetBoundingBox(False, False) if tfp else None
    edge = 0.0 if tref[0] in "CLR@" else min(tx - pcbnew.ToMM(tb.GetLeft()), pcbnew.ToMM(tb.GetRight()) - tx,
                                              ty - pcbnew.ToMM(tb.GetTop()), pcbnew.ToMM(tb.GetBottom()) - ty)
    fp, pk = fps[p.ref]
    ew, eh = extent(pk)
    # through vias in ball pads come out on the far side: no foreign pad may land on one
    tvias = []
    for ic, ball in THROUGH_VIP:
        if ic in fps:
            q = next(q for q in fps[ic][0].Pads() if q.GetNumber() == ball)
            tvias.append((*pcbnew.ToMM(q.GetPosition()), q.GetNetname()))
    psz = {q.GetNumber(): max(pcbnew.ToMM(q.GetSize().x), pcbnew.ToMM(q.GetSize().y)) / 2 for q in fp.Pads()}
    best = None
    for rot in (0, 90, 180, 270):
        for side in (("F", "B") if p.ref not in SAME_SIDE else (tside,)):
            offs, nets = pad_offsets(fp, rot, side == "B")
            # the pad that joins the target's net (the cap's rail pad); else the nearest pad
            mine = [k for k, n in nets.items() if n == tnet] or list(offs)
            w, h = (ew, eh) if rot in (0, 180) else (eh, ew)
            g = GAP_PASSIVE
            for i in range(-int(ANCHOR_R / 0.05), int(ANCHOR_R / 0.05) + 1):
                cx = round(tx + i * 0.05, 3)
                if cx - w / 2 - g / 2 < island[0] + 0.05 or cx + w / 2 + g / 2 > island[1] - 0.05:
                    continue
                for j in range(-int(ANCHOR_R / 0.05), int(ANCHOR_R / 0.05) + 1):
                    cy = round(ty + j * 0.05, 3)
                    if cy - h / 2 - g / 2 < 0.15 or cy + h / 2 + g / 2 > STRIP_W - 0.15:
                        continue
                    if pair:
                        ds = [math.hypot(cx + offs[k][0] - bx, cy + offs[k][1] - by) for k, (bx, by) in pair.items()]
                        d = max(ds)
                        cost = d + abs(ds[0] - ds[1])
                    else:
                        d = min(math.hypot(cx + offs[k][0] - tx, cy + offs[k][1] - ty) for k in mine)
                        cost = (d + OPPOSITE_COST) if side != tside else max(0.0, d - edge)
                    if best and cost >= best[0]:
                        continue
                    r = (cx - w / 2 - g / 2, cy - h / 2 - g / 2, cx + w / 2 + g / 2, cy + h / 2 + g / 2)
                    if overlaps(r, obstacles[side]):
                        continue
                    if side == "B" and any(nets[k] != vn and math.hypot(cx + offs[k][0] - vx, cy + offs[k][1] - vy) < psz[k] + 0.1 + RULE + 0.05
                                           for vx, vy, vn in tvias for k in offs):
                        continue
                    best = (cost, d, cx, cy, rot, side, r)
    if best is None:
        return False
    cost, d, cx, cy, rot, side, r = best
    fp.SetPosition(V(0, 0)); fp.SetOrientationDegrees(0)
    if fp.IsFlipped():
        fp.Flip(V(0, 0), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
    fp.SetOrientationDegrees(rot)
    if side == "B":
        fp.Flip(V(0, 0), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
    fp.SetPosition(V(cx, cy))
    obstacles[side].append(r)
    report.append((f"anchor {p.ref}->{tref}.{tpad}", side, round(d, 2), rot))
    return True


def build():
    board = pcbnew.CreateEmptyBoard()
    board.SetCopperLayerCount(6)
    if os.environ.get("RING_PLANES_ONLY", "0") == "1":
        # In2/In3 are planes, not routing layers: signal tracks there cut the planes up and
        # leave the 12 um plane copper carrying track current (pi_check.py, rev B).
        board.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)
        board.SetLayerType(pcbnew.In3_Cu, pcbnew.LT_POWER)
    ds = board.GetDesignSettings()
    ds.m_TrackMinWidth = mm(RULE)
    ds.m_MinClearance = mm(RULE)
    ds.m_ViasMinSize = mm(0.2)
    ds.m_MinThroughDrill = mm(0.1)
    ds.m_MicroViasMinSize = mm(0.15)     # laser vias 3 mil drill / 6 mil pad: one 50 um track
    ds.m_MicroViasMinDrill = mm(0.075)   # fits between two via-in-pads on the 0.325 mm CSP grid
    ds.m_HoleToHoleMin = mm(0.10)       # laser microvias
    ds.m_HoleClearance = mm(0.05)
    ds.m_ViasMinAnnularWidth = mm(0.035)
    ds.m_CopperEdgeClearance = mm(0.1)
    ds.m_SolderMaskExpansion = mm(0.0)
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(mm(RULE))
    nc.SetTrackWidth(mm(RULE))
    nc.SetViaDiameter(mm(0.2))
    nc.SetViaDrill(mm(0.1))
    nc.SetuViaDiameter(mm(0.15))
    nc.SetuViaDrill(mm(0.075))
    # Wider tracks for nets that carry current, so the autorouter plans room for them.
    ns = ds.m_NetSettings
    for name, (w, members) in NETCLASSES.items():
        c = pcbnew.NETCLASS(name)
        c.SetClearance(mm(RULE)); c.SetTrackWidth(mm(w))
        c.SetViaDiameter(mm(0.2)); c.SetViaDrill(mm(0.1)); c.SetuViaDiameter(mm(0.15)); c.SetuViaDrill(mm(0.075))
        ns.SetNetclass(name, c)
        for n in members:
            ns.SetNetclassPatternAssignment(n, name)

    # Outline: a strip that ends in a concave notch for the coin motor. The motor is not on the
    # board (a full hole would leave two 0.4 mm rails and run past the strip end); its two leads
    # solder to pads in the corners beside the notch.
    edge = pcbnew.Edge_Cuts
    y0, y1 = MOTOR_C[1] - NOTCH_DY, MOTOR_C[1] + NOTCH_DY
    pts = [(BOARD_END, y1), (BOARD_END, STRIP_W), (0, STRIP_W), (0, 0), (BOARD_END, 0), (BOARD_END, y0)]
    for a, b in zip(pts, pts[1:]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(V(*a)); s.SetEnd(V(*b)); s.SetLayer(edge); s.SetWidth(mm(0.05))
        board.Add(s)
    arc = pcbnew.PCB_SHAPE(board)
    arc.SetShape(pcbnew.SHAPE_T_ARC)
    arc.SetArcGeometry(V(BOARD_END, y0), V(MOTOR_C[0] - MOTOR_R, MOTOR_C[1]), V(BOARD_END, y1))
    arc.SetLayer(edge); arc.SetWidth(mm(0.05))
    board.Add(arc)

    # Flex hinges: no vias, no footprints (rule areas)
    hinges = [(ISLANDS[k][1], ISLANDS[k + 1][0]) for k in range(len(ISLANDS) - 1)] + [(ISLANDS[-1][1], CELL_X[0])]
    for x0, x1 in hinges:
        add_rule_area(board, x0, x1, f"flex {x0:.1f}-{x1:.1f}", footprints=True)
        add_rule_area(board, x0, x1, f"flex {x0:.1f}-{x1:.1f} outer", footprints=True, flex_only=True)
    add_rule_area(board, TAB_PATCH_X, VIA_FREE_X, "flex under cell", footprints=False)
    if os.environ.get("RING_IN3_KEEPOUT", "0") == "1":   # tried in rev C: 10 opens, not used
        # In3 right of the split is a solid VSYS plane: no signal tracks there, so the plane
        # stays one piece from the PMIC to the motor and LEDs (pi_check.py, rev C)
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetZoneName("VSYS plane keep-clear")
        z.SetDoNotAllowVias(False)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        z.SetDoNotAllowCopperPour(False)
        ls = pcbnew.LSET(); ls.AddLayer(pcbnew.In3_Cu)
        z.SetLayerSet(ls)
        ol = z.Outline(); ol.NewOutline()
        for x, y in ((PLANE_SPLIT_X, 0), (BOARD_END, 0), (BOARD_END, STRIP_W), (PLANE_SPLIT_X, STRIP_W)):
            ol.Append(mm(x), mm(y))
        board.Add(z)

    plane_keepouts(board)

    # Nets
    nets = {}
    for parts in g.SHEETS.values():
        for p in parts:
            for n in p.nets.values():
                if n and n not in nets:
                    ni = pcbnew.NETINFO_ITEM(board, n)
                    board.Add(ni)
                    nets[n] = ni

    parts = [p for parts in g.SHEETS.values() for p in parts if not p.ref.startswith("#")]
    approx = []
    fps = {}
    for p in parts:
        pk = package_for(p)
        if pk.get("approx"):
            approx.append(p.ref)
        fp = make_fp(board, p, pk, nets)
        fps[p.ref] = (fp, pk)

    # Fixed parts, recorded as obstacles for the packer
    obstacles = {"F": [], "B": []}
    for ref, (pos, side) in FIXED.items():
        fp, pk = fps[ref]
        fp.SetPosition(V(*pos))
        if side == "B":
            fp.Flip(V(*pos), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
        w, h = extent(pk)
        gf = 0.15        # body-to-body 0.25 mm with the neighbour's own half gap (HDI assembly)
        obstacles[side].append((pos[0] - w / 2 - gf, pos[1] - h / 2 - gf, pos[0] + w / 2 + gf, pos[1] + h / 2 + gf))
    # Optics clusters also need the AFE-side LEDs; halo LEDs go to the bottom edge of island 4
    # Packer for the rest
    free = [p for p in parts if p.ref not in FIXED]
    by_zone = {}
    for p in free:
        by_zone.setdefault(zone_of(p), []).append(p)
    report = []
    overflow = []
    # 1. ICs and other non-passives, island by island; 2. pin-anchored parts at their pins;
    # 3. everything else in the room that is left.
    def ic_first(p):
        # ICs, transistors, LEDs and the like; test points and passives come after the pin-tied parts
        return (p.sym not in PASSIVE and p.ref not in ANCHOR and not p.ref.startswith("TP")
                and (p.ref in FIXED or len(package_for(p)["pads"]) >= 6))
    for ref, pos in IC_POS.items():
        fp, pk = fps[ref]
        fp.SetPosition(V(*pos))
        w, h = extent(pk)
        rot = IC_ROT.get(ref, 0)
        if rot:
            fp.SetOrientationDegrees(fp.GetOrientationDegrees() + rot)
            if rot % 180:
                w, h = h, w
        g2 = 0.15        # pin-tied passives sit 0.25 mm from the IC body (0.15 + half their own gap)
        obstacles["F"].append((pos[0] - w / 2 - g2, pos[1] - h / 2 - g2, pos[0] + w / 2 + g2, pos[1] + h / 2 + g2))
    for z in range(6):
        plist = sorted([p for p in by_zone.get(z, []) if ic_first(p) and p.ref not in IC_POS] + overflow,
                       key=lambda p: -area(package_for(p)))
        overflow = pack(board, fps, plist, ISLANDS[z], z, report, obstacles)
    if overflow:
        raise SystemExit(f"ICs did not fit: {[p.ref for p in overflow]}")
    anchored = [p for p in free if p.ref in ANCHOR]
    order = list(ANCHOR)
    for p in sorted(anchored, key=lambda p: order.index(p.ref)):
        if not anchor_place(fps, p, obstacles, report):
            if os.environ.get("RING_ANCHOR_SOFT") == "1":
                print("NO ROOM", p.ref, ANCHOR[p.ref]); overflow.append(p); continue
            raise SystemExit(f"no room at the pin for {p.ref} -> {ANCHOR[p.ref]}")
    for z in range(6):
        plist = sorted([p for p in by_zone.get(z, []) if not ic_first(p) and p.ref not in ANCHOR] + overflow,
                       key=lambda p: (pack_rank(p), -area(package_for(p))))
        overflow = pack(board, fps, plist, ISLANDS[z], z, report, obstacles)
    # Rev E: parts that no longer fit on the islands go to the skin side of the two via patches
    # under the cell (tab lands and far end). Small chips only (no rigid part over 1.0 mm there);
    # the top side under the cell is the cell itself.
    # Second chance: whatever overflowed goes to the nearest island that still has room
    if overflow:
        left = []
        for p in sorted(overflow, key=lambda p: -area(package_for(p))):
            home = zone_of(p) if isinstance(zone_of(p), int) else 5
            for k in sorted(range(6), key=lambda k: abs(k - home)):
                if not pack(board, fps, [p], ISLANDS[k], f"{k}+", report, obstacles):
                    break
            else:
                left.append(p)
        overflow = left
    zones = (("tab", (CELL_X[0] + 0.15, TAB_PATCH_X - 0.05)), ("far", (VIA_FREE_X + 0.05, BOARD_END - 0.1)))
    for z, (xa, xb) in (zones if UNDER_CELL_ALLOWED else ()):
        overflow = overflow + by_zone.get(z, [])
        if not overflow:
            continue
        big = [p for p in overflow if max(package_for(p)["body"]) > 1.05]
        obs = {"F": [(xa, 0, xb, STRIP_W)], "B": list(obstacles["B"])}
        if z == "far":   # motor notch
            obs["B"].append((MOTOR_C[0] - MOTOR_R - 0.15, MOTOR_C[1] - NOTCH_DY - 0.15, BOARD_END, MOTOR_C[1] + NOTCH_DY + 0.15))
        small = [p for p in overflow if p not in big]
        overflow = big + pack(board, fps, small, (xa, xb), z, report, obs)
    if overflow:
        raise SystemExit(f"did not fit: {[p.ref for p in overflow]}")
    fiducials(board, obstacles)
    fanout(board, fps)
    gnd_vias(board)
    edge_keepouts(board)
    planes(board, nets)
    board.Save(str(PCB))
    return board, report, approx


# Ball pads whose via-in-pad goes straight through: XL2 (U1.B7) sits right above the crystal's
# pad 2 on the B side, and a stacked laser/buried/laser path has no room in the ball grid.
THROUGH_VIP = {("U1", "A1"), ("U1", "A2"), ("U1", "B6"), ("U1", "B7")}   # crystal balls (CRYSTAL_PAIR)


def fanout(board, fps):
    """Via-in-pad escape for ball-grid parts (filled, capped laser microvias).

    At 0.325-0.4 mm pitch a 40 um track does not fit between two balls with
    40 um clearance each side, so every netted ball drops straight to the first
    inner layer and the router takes it from there. This is the standard HDI
    escape for wafer-level CSPs and needs via-fill and capping (VIPPO) at fab.
    """
    for ref, (fp, pk) in fps.items():
        balls = [q for q in pk["pads"] if q[5] == "c"]
        if len(balls) < 9:
            continue
        top = not fp.IsFlipped()
        outer, inner = (pcbnew.F_Cu, pcbnew.In1_Cu) if top else (pcbnew.B_Cu, pcbnew.In4_Cu)
        for pad in fp.Pads():
            if not pad.GetNetCode():
                continue
            v = pcbnew.PCB_VIA(board)
            if (ref, pad.GetNumber()) in THROUGH_VIP:
                v.SetViaType(pcbnew.VIATYPE_THROUGH)
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            else:
                v.SetViaType(pcbnew.VIATYPE_MICROVIA)
                v.SetLayerPair(outer, inner)
            v.SetPosition(pad.GetPosition())
            v.SetWidth(mm(0.2))
            v.SetDrill(mm(0.1))
            v.SetNet(pad.GetNet())
            v.SetIsFree(False)
            board.Add(v)


# Silicon parts 2 mm and longer yield their joints when an island flexes unless underfilled
# (mech/fea_bend.py: nRF54 CSP 0.79 % plastic strain bare, 0.013 % underfilled; 2.0 mm CSP 0.47 % bare).
UNDERFILL_MIN = 1.9


def underfill_refs():
    out = []
    for parts in g.SHEETS.values():
        for p in parts:
            if p.ref.startswith("U") and max(package_for(p)["body"][:2]) >= UNDERFILL_MIN:
                out.append(p.ref)
    return sorted(out, key=lambda r: int(r[1:]))


HATCH = (0.10, 0.15)      # hinge plane hatch: line, gap (IPC-2223: hatched copper in bend areas)


def gnd_vias(board):
    """Each decoupling cap, TVS and IC ground pad gets its own way down to the GND plane, in the pad:
    a filled laser via to the first inner layer stacked on a filled buried via (In1-In4) that meets
    the In2 plane (rulebook D4, E1, G10; Sierra Circuits 2.3.8: smallest decoupling loop)."""
    have = [(v.GetPosition(), v) for v in board.GetTracks() if v.Type() == pcbnew.PCB_VIA_T]
    n = 0
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        nets = {q.GetNetname() for q in fp.Pads()}
        two = len(fp.Pads()) == 2 and "GND" in nets and len(nets) == 2 and ref[0] in "CD"
        if not (two or ref.startswith("U")):
            continue
        for pad in fp.Pads():
            if pad.GetNetname() != "GND":
                continue
            pos = pad.GetPosition()
            if any((pos - q).EuclideanNorm() < mm(0.05) for q, _ in have):
                continue
            top = not fp.IsFlipped()
            # the buried via (0.2 mm on In1-In4) must clear every other-net via; if the pad centre is
            # taken, it moves up to 0.3 mm off the pad and a short inner track joins it to the laser via
            def clear(c):
                return all(o is None or o.GetNetname() == "GND" or
                           (c - q).EuclideanNorm() >= mm(0.1 + o.GetWidth(pcbnew.In1_Cu) / 2e6 + RULE) for q, o in have)
            spot = pos if clear(pos) else None
            if spot is None:
                for r in (0.2, 0.25, 0.3):
                    for k in range(12):
                        c = pos + V(r * math.cos(k * math.pi / 6), r * math.sin(k * math.pi / 6))
                        if clear(c):
                            spot = c; break
                    if spot is not None:
                        break
            if spot is None:
                continue
            inner = pcbnew.In1_Cu if top else pcbnew.In4_Cu
            for vt, pair, d, dr, at in ((pcbnew.VIATYPE_MICROVIA, (pcbnew.F_Cu, pcbnew.In1_Cu) if top else (pcbnew.In4_Cu, pcbnew.B_Cu), 0.15, 0.075, pos),
                                        (pcbnew.VIATYPE_BLIND_BURIED, (pcbnew.In1_Cu, pcbnew.In4_Cu), 0.2, 0.1, spot)):
                v = pcbnew.PCB_VIA(board)
                v.SetViaType(vt); v.SetLayerPair(*pair); v.SetPosition(at)
                v.SetWidth(mm(d)); v.SetDrill(mm(dr)); v.SetNet(pad.GetNet()); v.SetIsFree(False)
                board.Add(v)
                have.append((at, v))
            if spot != pos:
                t = pcbnew.PCB_TRACK(board)
                t.SetStart(pos); t.SetEnd(spot); t.SetWidth(mm(0.1)); t.SetLayer(inner); t.SetNet(pad.GetNet())
                board.Add(t)
            have.append((pos, None))
            n += 1
    return n


def planes(board, nets, inset=0.15):
    """Inner-layer planes: GND on In2 (the reference for every signal layer next to it)
    and the 1.8 V rail on In3. The router drops vias onto them instead of routing
    these nets as tracks. Solid over the islands and under the cell, cross-hatched in the hinges
    (rulebook F6), overlapping 0.05 mm so each net stays one plane."""
    # In3 is split at the cell edge: 1.8 V over the islands, VSYS under the cell, where the
    # optics anodes and the motor draw their current (pi_check.py: 152 mV on tracks alone).
    hinges = [(ISLANDS[k][1], ISLANDS[k + 1][0]) for k in range(len(ISLANDS) - 1)] + [(ISLANDS[-1][1], CELL_X[0])]
    for layer, net, x0, x1 in ((pcbnew.In2_Cu, "GND", inset, BOARD_END - inset),
                               (pcbnew.In3_Cu, "V1V8", inset, PLANE_SPLIT_X - 0.05),
                               (pcbnew.In3_Cu, "GND", PLANE_SPLIT_X + 0.05, BOARD_END - inset)):
        cuts = sorted([x0, x1] + [x for h in hinges for x in h if x0 < x < x1])
        for a, b in zip(cuts, cuts[1:]):
            hatched = any(h0 - 1e-6 <= (a + b) / 2 <= h1 + 1e-6 for h0, h1 in hinges)
            z = pcbnew.ZONE(board)
            z.SetLayer(layer)
            z.SetNet(nets[net])
            z.SetZoneName(f"{net} plane{' hinge' if hatched else ''}")
            z.SetMinThickness(mm(0.04))
            z.SetLocalClearance(mm(RULE))
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER)
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
            if hatched:
                z.SetAssignedPriority(1)
                z.SetFillMode(pcbnew.ZONE_FILL_MODE_HATCH_PATTERN)
                z.SetHatchThickness(mm(HATCH[0]))
                z.SetHatchGap(mm(HATCH[1]))
                z.SetHatchOrientation(pcbnew.EDA_ANGLE(45, pcbnew.DEGREES_T))
            ol = z.Outline()
            ol.NewOutline()
            xa, xb = max(x0, a - 0.05), min(x1, b + 0.05)
            for x, y in ((xa, inset), (xb, inset), (xb, STRIP_W - inset), (xa, STRIP_W - inset)):
                ol.Append(mm(x), mm(y))
            board.Add(z)


def fiducials(board, obstacles, n_per_side=2):
    """Assembly fiducials (rulebook M4): 0.5 mm copper dot, 1.0 mm mask opening, board-only parts,
    as far apart as the free room allows (first and last free spot along the strip, each side)."""
    d, keep = 0.5, 0.55
    k = 1
    for side in ("F", "B"):
        spots = []
        for x0, x1 in ISLANDS:
            x = x0 + keep
            while x <= x1 - keep:
                for y in (keep + 0.05, STRIP_W - keep - 0.05):
                    r = (x - keep, y - keep, x + keep, y + keep)
                    if not overlaps(r, obstacles[side]):
                        spots.append((x, y, r))
                x += 0.05
        if not spots:
            continue
        pick = [spots[0], spots[-1]][:n_per_side]
        for x, y, r in pick:
            fp = pcbnew.FOOTPRINT(board)
            fp.SetReference(f"FID{k}"); k += 1
            fp.SetValue("Fiducial")
            fp.SetFPID(pcbnew.LIB_ID("onion", "Fiducial"))
            fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
            fp.SetAttributes(pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
            pad = pcbnew.PAD(fp)
            pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
            pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
            pad.SetSize(V(d, d))
            pad.SetLayerSet(pad.SMDMask())
            pad.SetLocalSolderMaskMargin(mm(0.25))
            pad.SetNumber("")
            fp.Add(pad)
            board.Add(fp)
            fp.SetPosition(V(x, y))
            if side == "B":
                fp.Flip(V(x, y), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
            obstacles[side].append(r)
    fiducial_keepouts(board)


def fiducial_keepouts(board, r=0.6):
    """Nothing else inside a fiducial's 1.0 mm mask opening: no track, via or pour within r on its side."""
    for z in [z for z in board.Zones() if z.GetZoneName() == "fiducial keepout"]:
        board.Delete(z)
    for f in board.GetFootprints():
        if not f.GetReference().startswith("FID"):
            continue
        c = f.GetPosition()
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetZoneName("fiducial keepout")
        z.SetDoNotAllowCopperPour(True); z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
        z.SetLayer(pcbnew.B_Cu if f.IsFlipped() else pcbnew.F_Cu)
        ol = z.Outline(); ol.NewOutline()
        for k in range(16):
            a = k * math.pi / 8
            ol.Append(c.x + mm(r * math.cos(a)), c.y + mm(r * math.sin(a)))
        board.Add(z)


def edge_keepouts(board, w=0.12):
    """No tracks or vias within w of the outline or the motor cut-out."""
    def area(name, pts):
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetZoneName(name)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        z.SetDoNotAllowCopperPour(True)
        z.SetLayerSet(pcbnew.LSET.AllCuMask())
        ol = z.Outline()
        ol.NewOutline()
        for x, y in pts:
            ol.Append(mm(x), mm(y))
        board.Add(z)
    L, W = BOARD_END, STRIP_W
    area("edge top", [(0, 0), (L, 0), (L, w), (0, w)])
    area("edge bottom", [(0, W - w), (L, W - w), (L, W), (0, W)])
    area("edge left", [(0, 0), (w, 0), (w, W), (0, W)])
    area("edge right", [(L - w, 0), (L, 0), (L, W), (L - w, W)])
    r = MOTOR_R + w
    area("motor cut-out", [(MOTOR_C[0] + r * math.cos(t), MOTOR_C[1] + r * math.sin(t))
                           for t in [2 * math.pi * k / 48 for k in range(48)]])


PLANE_KEEP = os.environ.get("RING_PLANE_KEEP", "1") == "1"
PLANE_BAND = 0.6    # at each island end In2/In3 may carry the short jog into the hinge


LANE = float(os.environ.get("RING_LANE", "2.0"))   # In3 express lanes: this far in from each long edge


def plane_keepouts(board):
    """Rulebook G6/G2: on the islands and under the cell the GND plane (In2) stays solid: no signal
    track on it except in a PLANE_BAND strip at each island end, where a hinge crossing drops onto it.
    The power plane (In3) is solid in the middle of the strip, where the ICs sit; signals may run along
    it only in "express lanes" within LANE of the long edges, so a net that spans several islands does
    not need two vias per island. In4 and B, which use In3 as reference, may not cross a lane track
    (close_routes guard), so no track sits over a gap in its reference plane."""
    if not PLANE_KEEP:
        return
    for z in [z for z in board.Zones() if z.GetZoneName().startswith("plane keep-clear")]:
        board.Delete(z)
    # Allow transitions to spread out on the rigid ends of the optical hinge.
    # The central keep-clear areas and the two-layer hinge itself are retained.
    spans = [(a + (1.45 if k == 5 else PLANE_BAND),
              b - (1.35 if k == 4 else PLANE_BAND))
             for k, (a, b) in enumerate(ISLANDS)]
    spans.append((CELL_X[0] + PLANE_BAND, BOARD_END))
    # the hinge that holds the In3 split (V1V8 | VSYS): an In2 track there would cross the split in its
    # reference plane (G2), so that hinge is crossed on In3 only, which references the solid GND hatch
    hinges = [(ISLANDS[k][1], ISLANDS[k + 1][0]) for k in range(len(ISLANDS) - 1)] + [(ISLANDS[-1][1], CELL_X[0])]
    split_h = [(a - 0.05, b + 0.05) for a, b in hinges if a <= PLANE_SPLIT_X <= b]
    for layer, y0, y1, sp in ((pcbnew.In2_Cu, 0, STRIP_W, spans + split_h), (pcbnew.In3_Cu, LANE, STRIP_W - LANE, spans)):
        for x0, x1 in sp:
            z = pcbnew.ZONE(board)
            z.SetIsRuleArea(True)
            z.SetZoneName(f"plane keep-clear {x0:.1f}")
            z.SetDoNotAllowVias(False)
            z.SetDoNotAllowTracks(True)
            z.SetDoNotAllowPads(False)
            z.SetDoNotAllowFootprints(False)
            z.SetDoNotAllowCopperPour(False)
            z.SetLayer(layer)
            ol = z.Outline(); ol.NewOutline()
            for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                ol.Append(mm(x), mm(y))
            board.Add(z)


def add_rule_area(board, x0, x1, name, footprints, flex_only=False):
    """flex_only: forbid tracks and pours on every copper layer except FLEX_LAYERS."""
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetZoneName(name)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowFootprints(footprints)
    z.SetDoNotAllowTracks(flex_only)
    z.SetDoNotAllowPads(footprints)
    z.SetDoNotAllowCopperPour(flex_only)
    ls = pcbnew.LSET.AllCuMask()
    if flex_only:
        for n in FLEX_LAYERS:
            ls.RemoveLayer(board.GetLayerID(n))
    z.SetLayerSet(ls)
    ol = z.Outline()
    ol.NewOutline()
    for x, y in ((x0, 0), (x1, 0), (x1, STRIP_W), (x0, STRIP_W)):
        ol.Append(mm(x), mm(y))
    board.Add(z)


def extent(pk):
    """Width and height of the union of body and pads, centred on the origin."""
    bw, bh = pk["body"]
    xs = [bw / 2] + [abs(x) + w / 2 for _, x, y, w, h, _ in pk["pads"]]
    ys = [bh / 2] + [abs(y) + h / 2 for _, x, y, w, h, _ in pk["pads"]]
    return 2 * max(xs), 2 * max(ys)


def area(pk):
    w, h = extent(pk)
    return w * h


def make_fp(board, p, pk, nets):
    fp = pcbnew.FOOTPRINT(board)
    fp.SetReference(p.ref)
    fp.SetValue(p.value[:30])
    fp.SetFPID(pcbnew.LIB_ID("onion", p.sym))
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    for name, x, y, w, h, shape in pk["pads"]:
        pad = pcbnew.PAD(fp)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        if shape == "c":
            pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
        else:
            pad.SetShape(pcbnew.PAD_SHAPE_ROUNDRECT)
            pad.SetRoundRectRadiusRatio(0.25)
        pad.SetSize(V(w, h))
        pad.SetLayerSet(pad.SMDMask())
        pad.SetNumber(name)
        pad.SetFPRelativePosition(V(x, y))
        net = p.nets.get(name)
        if net:
            pad.SetNet(nets[net])
        fp.Add(pad)
    bw, bh = extent(pk)
    cy = pcbnew.PCB_SHAPE(fp)
    cy.SetShape(pcbnew.SHAPE_T_RECT)
    cy.SetStart(V(-bw / 2 - 0.05, -bh / 2 - 0.05))
    cy.SetEnd(V(bw / 2 + 0.05, bh / 2 + 0.05))
    cy.SetLayer(pcbnew.F_CrtYd)
    cy.SetWidth(mm(0.02))
    fp.Add(cy)
    board.Add(fp)
    return fp


def overlaps(r, rects):
    x0, y0, x1, y1 = r
    return any(not (x1 <= a0 or a1 <= x0 or y1 <= b0 or b1 <= y0) for a0, b0, a1, b1 in rects)


def pack(board, fps, plist, island, z, report, obstacles):
    """Shelf packing on top, then bottom, around fixed parts. Returns parts that did not fit."""
    x0, x1 = island
    used = {"F": 0.0, "B": 0.0}
    cap = (x1 - x0) * STRIP_W
    queue = list(plist)
    keep = obstacles          # placed parts become obstacles for later passes (second-chance packing)
    # Top up to TOP_CAP, then bottom, then whatever is left back on top without the cap.
    for side, top_cap in (("F", TOP_CAP), ("B", 0), ("F", 0)):
        rects = keep[side]
        cx, cy, shelf_h = x0 + 0.1, 0.2, 0.0
        rest = []
        for p in queue:
            ew, eh = extent(package_for(p))
            gp = GAP_PASSIVE if p.sym in PASSIVE else GAP
            w, h = ew + gp, eh + gp
            placed = False
            while not (side == "F" and top_cap and used["F"] / cap > top_cap and p.sym in PASSIVE):
                if cx + w > x1 - 0.05:
                    cx, cy, shelf_h = x0 + 0.1, cy + max(shelf_h, 0.1), 0.0
                if cy + h > STRIP_W - 0.2 or w > x1 - x0 - 0.1:
                    break
                r = (cx, cy, cx + w, cy + h)
                if overlaps(r, rects):
                    cx += 0.1
                    continue
                placed = True
                break
            if not placed:
                rest.append(p)
                continue
            fp, _ = fps[p.ref]
            pos = V(cx + w / 2, cy + h / 2)
            fp.SetPosition(pos)
            if side == "B":
                fp.Flip(pos, pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
            rects.append((cx, cy, cx + w, cy + h))
            used[side] += w * h
            cx += w
            shelf_h = max(shelf_h, h)
        queue = rest
    report.append((z, len(plist) - len(queue), used["F"] / cap, used["B"] / cap))
    return queue


VIA_STACKS = {  # Specctra padstacks for the HDI via set: laser 0.15/0.075 on each outer pair, buried and through 0.2/0.1
    "Via[0-1]_150:75_um": (("F.Cu", "In1.Cu"), 150),
    "Via[4-5]_150:75_um": (("In4.Cu", "B.Cu"), 150),
    "Via[1-4]_200:100_um": (("In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu"), 200),
    "Via[0-5]_200:100_um": (("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"), 200),
}


def patch_dsn(path):
    """KiCad's Specctra export offers the autorouter only the through via (and a 0.2 mm F-In1 via),
    and each net class names only the through via. Offer the whole HDI via set to every class."""
    import re
    s = Path(path).read_text()
    lib = s.index("(library")
    for name, (layers, d) in VIA_STACKS.items():
        if f'(padstack "{name}"' in s:
            continue
        shapes = "".join(f"\n      (shape (circle {l} {d}))" for l in layers)
        block = f'\n    (padstack "{name}"{shapes}\n      (attach off)\n    )'
        net = s.index("\n  (network")
        end = s.rindex("\n  )", lib, net)
        s = s[:end] + block + s[end:]
    names = " ".join(f'"{n}"' for n in VIA_STACKS)
    s = re.sub(r'\(via "Via\[[^)]*\)\n(\s*)\(rule', lambda m: f"(via {names})\n{m.group(1)}(rule", s, count=1)
    s = re.sub(r'\(use_via [^)]*\)', f"(use_via {names})", s)
    # placed fan-out vias F-In1 become laser vias too (KiCad's SES import crashes on a padstack
    # that the router's library_out no longer lists)
    s = s.replace('(via "Via[0-1]_200:100_um" ', '(via "Via[0-1]_150:75_um" ')
    Path(path).write_text(s)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "place"
    if cmd == "place":
        board, report, approx = build()
        for z, n, f, b in report:
            if isinstance(z, str) and z.startswith("anchor"):
                print(f"{z}: {n} side, {f:.2f} mm from the pin")
            else:
                print(f"island {z}: {n} parts, top {f:.0%}, bottom {b:.0%} of the island area")
        print("approximate land patterns (replace before fab):", ", ".join(sorted(set(approx))))
        board = pcbnew.LoadBoard(str(PCB))
        ok = pcbnew.ExportSpecctraDSN(board, str(DSN))
        patch_dsn(DSN)
        print("DSN export", "ok" if ok else "FAILED", DSN)
    elif cmd == "continue":
        # Re-export the routed board, wiring included, for another autorouter pass
        board = pcbnew.LoadBoard(str(PCB))
        ok = pcbnew.ExportSpecctraDSN(board, str(DSN))
        patch_dsn(DSN)
        print("DSN export (with existing wiring)", "ok" if ok else "FAILED", DSN)
    elif cmd == "import":
        board = pcbnew.LoadBoard(str(PCB))
        ok = pcbnew.ImportSpecctraSES(board, str(SES))
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        board.Save(str(PCB))
        print("SES import", "ok" if ok else "FAILED")


if __name__ == "__main__":
    main()
