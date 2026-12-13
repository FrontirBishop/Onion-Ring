#!/usr/bin/env python3
"""Generate the Onion Ring v2 core schematic for KiCad 9.

The schematic is netlist-driven: every component pin gets a net label at its
connection point, so connectivity is exact and reviewable as text. Pin tables
come from the datasheets listed in hardware/ring/README.md.

Run:  python3 hardware/ring/gen_schematic.py
Then: kicad-cli sch erc hardware/ring/onion_ring.kicad_sch
"""
from __future__ import annotations

import itertools
import math
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

OUT = Path(__file__).resolve().parent
PROJECT = "onion_ring"
LIB = "onion"
REPO_URL = "https://github.com/oniondas/Onion-Ring"
NS = uuid.UUID("6f6e696f-6e72-696e-6732-000000000000")


def uid(*parts: str) -> str:
    """Deterministic UUIDs so regenerating gives a clean diff."""
    return str(uuid.uuid5(NS, "/".join(parts)))


# ---------------------------------------------------------------------------
# Symbol library
# ---------------------------------------------------------------------------
G = 2.54  # pin pitch


@dataclass
class Pin:
    num: str
    name: str
    etype: str = "passive"  # KiCad electrical type


@dataclass
class Symbol:
    name: str
    ref: str
    left: list = field(default_factory=list)   # Pin or None (spacer)
    right: list = field(default_factory=list)
    kind: str = "box"  # box | two | one | three | four | flag
    description: str = ""

    def pins(self):
        return [p for p in self.left + self.right if p is not None]


def P(num, name, etype="passive"):
    return Pin(str(num), name, etype)


SYMBOLS: dict[str, Symbol] = {}


def defsym(s: Symbol):
    SYMBOLS[s.name] = s
    return s


PI, PO, IO, IN, OUT_, NC, PS, OC = ("power_in", "power_out", "bidirectional",
                                     "input", "output", "no_connect", "passive",
                                     "open_collector")

# nRF54LM20B, CSP61 (CAAA). Datasheet v1.0, Table 80.
defsym(Symbol("nRF54LM20B_CSP61", "U", description="nRF54LM20B SoC, CSP61", left=[
    P("A4", "VDD", PI), P("E10", "VDD", PI), P("A5", "DCC", PO), P("A6", "DECD", PO),
    P("A8", "DECA", PO), P("B2", "DECRF", PI), None,
    P("A2", "XC1", PS), P("A1", "XC2", PS), P("B6", "P1.20/XL1", IO), P("B7", "P1.21/XL2", IO), None,
    P("C1", "ANT", PS), None,
    P("E2", "nRESET", IN), P("E4", "SWDIO", IO), P("D5", "SWDCLK", IN), None,
    P("H9", "VBUS", PI), P("H8", "DECUSB", PO), P("H7", "D+", IO), P("H6", "D-", IO), P("G6", "TXRTUNE", PS), None,
    P("A7", "VSS", PI), P("D3", "VSS", PI), P("F10", "VSS", PI), P("E1", "VSS_PA", PI),
], right=[
    P("A9", "P2.01/SCK", IO), P("B10", "P2.02/SDO", IO), P("D10", "P2.04/SDI", IO), P("D9", "P2.05/CSN", IO),
    P("B9", "P2.03", IO), P("A10", "P2.00", IO), None,
    P("H10", "P1.00/AIN0", IO), P("E8", "P1.01/NFC1", IO), P("F8", "P1.02/NFC2", IO), P("G9", "P1.03/AIN7", IO),
    P("G8", "P1.04/AIN6", IO), P("F7", "P1.05/AIN5", IO), P("G7", "P1.06/AIN4", IO), P("H5", "P1.07", IO),
    P("F2", "P1.11", IO), P("F1", "P1.13", IO), P("F4", "P1.14", IO), P("B4", "P1.15", IO),
    P("B5", "P1.16", IO), P("E5", "P1.19", IO), P("D6", "P1.22", IO), P("E6", "P1.24", IO),
    P("D7", "P1.25", IO), P("B8", "P1.26", IO), P("E7", "P1.27", IO), P("D8", "P1.28", IO),
    P("E9", "P1.29/AIN3", IO), P("F9", "P1.30/AIN2", IO), P("G10", "P1.31/AIN1", IO), None,
    P("H4", "P0.03", IO), P("H2", "P0.04", IO), P("H1", "P0.06", IO), P("G2", "P0.07", IO), P("G1", "P0.08", IO), None,
    P("F6", "P3.01", IO), P("F5", "P3.03", IO), P("G5", "P3.04", IO), P("G4", "P3.05", IO),
]))

# nPM1304 PMIC, CSP35. Datasheet "Pin assignments", Table 2.
defsym(Symbol("nPM1304_CSP", "U", description="nPM1304 PMIC with charger, CSP", left=[
    P("B1", "VBUS", PI), P("B2", "VBUS", PI), P("C3", "VBUSOUT", PO), P("D5", "CC1", PS), P("B3", "CC2", PS), None,
    P("D1", "VBAT", PS), P("D2", "VBAT", PS), P("D3", "NTC", PS), None,
    P("C7", "PVDD", PI), P("E2", "VSET1", PS), P("E1", "VSET2", PS), P("D4", "SHPHLD", IN), None,
    P("E4", "VDDIO", PI), P("E3", "SCL", IN), P("E5", "SDA", IO), None,
    P("A6", "AVSS", PI), P("A7", "PVSS1", PI), P("E7", "PVSS2", PI),
], right=[
    P("C1", "VSYS", PO), P("C2", "VSYS", PS), None,
    P("B7", "SW1", PO), P("B6", "VOUT1", PO), P("D7", "SW2", PO), P("C6", "VOUT2", PS), None,
    P("B4", "LSIN1", PI), P("A4", "LSOUT1", PO), P("B5", "LSIN2", PI), P("A5", "LSOUT2", PO), None,
    P("A1", "LED0", OC), P("A2", "LED1", OC), P("A3", "LED2", OC), None,
    P("D6", "GPIO0", IO), P("E6", "GPIO1", IO), P("C5", "GPIO2", IO), P("C4", "GPIO3", IO),
]))

# PTX30W NFC wireless charging listener, WLCSP16. Renesas R35DS0090EU0102 Rev 1.02.
defsym(Symbol("PTX30W_WLCSP16", "U", description="PTX30W NFC wireless charging listener", left=[
    P("A4", "RF1", PS), P("B4", "RF2", PS), None,
    P("A1", "VDBAT", PS), P("B2", "NTC", PS), P("C1", "SM", IN), None,
    P("B3", "VS", PI),
], right=[
    P("A2", "VDDC", PO), P("A3", "VDBUFC", PO), P("B1", "VDMCU", PI), None,
    P("D1", "SCL", IN), P("D3", "SDA", IO), P("D2", "IRQ", OUT_), None,
    P("C2", "GPO_0", OC), P("C3", "GPO_1", OC), P("C4", "NC", NC), P("D4", "NC", NC),
]))

# BQ2970x single-cell protector, WSON-6 (DSE). TI SLUSBU9.
defsym(Symbol("BQ2970x_DSE", "U", description="Single-cell Li-ion protector", left=[
    P(5, "BAT", PS), P(4, "VSS", PS), P(6, "V-", PS),
], right=[
    P(2, "COUT", OUT_), P(3, "DOUT", OUT_), P(1, "NC", NC),
]))

# SLG59M1558V P-channel load switch, STDFN-4 1.0 x 1.0. Renesas datasheet rev 1.08.
defsym(Symbol("SLG59M1558V", "U", description="1 A P-channel load switch, active-high ON", left=[
    P(1, "ON", IN), P(2, "VIN", PS),
], right=[
    P(3, "VOUT", PS), P(4, "GND", PI),
]))

# TLV733P capacitor-free LDO, X2SON-4 1.0 x 1.0 (DQN). TI SBVS235 rev C: 1 OUT, 2 GND, 3 EN, 4 IN, thermal pad = GND.
defsym(Symbol("LDO_X2SON4", "U", description="300 mA LDO with enable, X2SON-4", left=[
    P(4, "IN", PI), P(3, "EN", IN), P(2, "GND", PI), P(5, "EP", PI),
], right=[
    P(1, "OUT", PO),
]))

# Common-drain dual N-MOSFET for the protector (drains joined inside).
defsym(Symbol("DualNMOS_CommonDrain", "Q", description="Common-drain dual N-MOSFET", left=[
    P("G1", "G1", IN), P("S1", "S1", PS),
], right=[
    P("G2", "G2", IN), P("S2", "S2", PS),
]))

# AS7058A vital-sign AFE, WLCSP 42. ams OSRAM DS001077 v2-00 Table 2.
defsym(Symbol("AS7058A", "U", description="AS7058A PPG/ECG/BioZ/EDA front end", left=[
    P("G4", "AVDD1", PI), P("F1", "AVDD2", PI), P("E6", "DVDD", PI), P("E5", "IOVDD", PI), P("C2", "VCSELS", PI),
    P("C1", "VCSELA", PS), None,
    P("C6", "SCL", IN), P("C5", "SDA_MOSI", IO), P("C4", "MISO", "tri_state"), P("B4", "CSXN", IN),
    P("D5", "INT", OUT_), P("B3", "EXTCLK_SYNC", IN), P("C3", "GPIO", IO), None,
    P("F6", "ECG_INP", PS), P("G6", "ECG_INN", PS), P("F5", "ECG_REF", PS), None,
    P("D2", "BIOZ1", PS), P("E2", "BIOZ2", PS), P("D1", "BIOZ3", PS), P("E1", "BIOZ4", PS), None,
    P("G5", "AGND1", PI), P("F2", "AGND2", PI), P("D6", "DGND", PI), P("B5", "PGND1", PI), P("B2", "PGND2", PI),
], right=[
    P("A6", "LED1", PS), P("B6", "LED2", PS), P("A5", "LED3", PS), P("A4", "LED4", PS),
    P("A1", "LED5", PS), P("B1", "LED6", PS), P("A2", "LED7", PS), P("A3", "LED8", PS), None,
    P("E4", "PD1", PS), P("G3", "PD2", PS), P("F4", "PD3", PS), P("D4", "PD4", PS),
    P("G2", "PD5", PS), P("D3", "PD6", PS), P("F3", "PD7", PS), P("E3", "PD8", PS), None,
    P("G1", "PDREF", PS),
]))

# LIS2DUX12 accelerometer, LGA-12. ST DS14071 Rev 9 Table 1.
defsym(Symbol("LIS2DUX12", "U", description="LIS2DUX12 always-on accelerometer", left=[
    P(9, "Vdd", PI), P(10, "Vdd_IO", PI), None,
    P(1, "SCL/SPC", IN), P(4, "SDA/SDI", IO), P(3, "SDO/SA0", IN), P(2, "CS", IN), None,
    P(6, "GND", PI), P(8, "GND", PI),
], right=[
    P(12, "INT1", OUT_), P(11, "INT2", IO), P(7, "RES/EXT_CLK", IN), P(5, "NC", NC),
]))

# BMI323 6-axis IMU, LGA-14. Bosch BST-BMI323-DS000-13 Table 56.
defsym(Symbol("BMI323", "U", description="BMI323 6-axis IMU", left=[
    P(8, "VDD", PI), P(5, "VDDIO", PI), None,
    P(13, "SCx", IN), P(14, "SDx", IO), P(1, "SDO", IN), P(12, "CSB", IN), None,
    P(7, "GND", PI), P(6, "GNDIO", PI),
], right=[
    P(4, "INT1", OUT_), P(9, "INT2", OUT_), None,
    P(2, "NC", NC), P(3, "NC", NC), P(10, "NC", NC), P(11, "NC", NC),
]))

# MAX30208 temperature sensor, 10-pin thin LGA. ADI 19-100550 Rev 1.
defsym(Symbol("MAX30208", "U", description="MAX30208 0.1 C temperature sensor", left=[
    P(1, "VDD", PI), P(2, "VDD", PI), P(3, "VDD", PI), None,
    P(4, "GND", PI), P(5, "GND", PI), P(6, "GND", PI),
], right=[
    P(9, "SCL", IN), P(8, "SDA", IO), None, P(10, "GPIO0", IO), P(7, "GPIO1", IO),
]))

# W25Q64JW 1.8 V SPI NOR, 8-pin (USON/WSON standard SPI NOR pinout).
defsym(Symbol("W25Q64JW", "U", description="64 Mbit 1.8 V SPI NOR flash, 12-ball WLCSP (BY)", left=[
    P("B2", "VCC", PI), P("D3", "/WP(IO2)", IN), P("C2", "/HOLD(IO3)", IN), P("E3", "GND", PI),
], right=[
    P("B3", "/CS", IN), P("D2", "CLK", IN), P("E2", "DI(IO0)", IO), P("C3", "DO(IO1)", "tri_state"),
]))

# SFH 7016 multi-chip emitter. ams OSRAM datasheet v1.5 pin description.
defsym(Symbol("SFH7016", "D", description="Green/red/IR emitter, common anode", left=[
    P(2, "A", PS), P(5, "A", PS), P(6, "NC", NC),
], right=[
    P(3, "K_GREEN", PS), P(4, "K_RED", PS), P(1, "K_IR", PS),
]))

# Kingbright APGF1012GBRC-07 RGB, 1.0 x 1.0 x 0.25 mm, common anode. Pin numbers are the
# datasheet's: 1 anode, 2 green, 3 blue, 4 red. Alt Everlight EAST10105RGBA0 has its own pinout.
defsym(Symbol("RGB_LED_CA", "D", description="RGB LED, common anode", left=[
    P(1, "A", PS),
], right=[
    P(2, "K_G", PS), P(3, "K_B", PS), P(4, "K_R", PS),   # Kingbright APGF1012GBRC-07 pinout
]))

defsym(Symbol("NMOS", "Q", description="N-channel MOSFET", left=[P("1", "G", IN)],
              right=[P("3", "D", PS), P("2", "S", PS)]))

# TI CSD13380F3 FemtoFET, 0.73 x 0.64 mm LGA (SLPS593A): 1 gate, 2 source, 3 drain.
defsym(Symbol("NMOS_F3", "Q", description="N-channel MOSFET, F3 LGA", left=[P("1", "G", IN)],
              right=[P("3", "D", PS), P("2", "S", PS)]))

# ABLIC S-5844A temperature switch, HSNT-4(1010) (datasheet rev 2.7): 1 DET, 2 VSS, 3 TEST (to VSS), 4 VDD,
# heat-sink land = VSS or open.
defsym(Symbol("TempSwitch_HSNT4", "U", description="Temperature switch, open-drain, active low", left=[
    P(4, "VDD", PI), P(3, "TEST", IN), P(2, "VSS", PI), P(5, "EP", PS),
], right=[
    P(1, "DET", OC),
]))

# Two-pin parts: left pin 1, right pin 2.
for nm, ref, a, b, desc in [
    ("R", "R", "1", "2", "Resistor"), ("C", "C", "1", "2", "Capacitor"),
    ("L", "L", "1", "2", "Inductor"), ("FB", "FB", "1", "2", "Ferrite bead"),
    ("NTC", "TH", "1", "2", "NTC thermistor"), ("XTAL", "Y", "1", "2", "Crystal"),
    ("D_Schottky", "D", "A", "K", "Schottky diode"), ("TVS", "D", "1", "2", "TVS diode, bidirectional"),
    ("Photodiode", "PD", "A", "K", "Photodiode"), ("Motor", "M", "+", "-", "Coin vibration motor"),
    ("Coil", "L", "1", "2", "NFC flex coil"), ("Battery", "BT", "+", "-", "Li-Po cell"),
]:
    defsym(Symbol(nm, ref, kind="two", description=desc,
                  left=[P(a, a if nm in ("D_Schottky", "Photodiode", "Motor", "Battery") else "~", PS)],
                  right=[P(b, b if nm in ("D_Schottky", "Photodiode", "Motor", "Battery") else "~", PS)]))
SYMBOLS["Battery"].left[0].etype = PO  # the cell drives VBAT

for nm, ref, desc in [("TestPad", "TP", "Test pad"), ("Electrode", "E", "Skin electrode"),
                      ("PogoPad", "J", "Dock contact pad"), ("Antenna", "AE", "2.4 GHz antenna feed")]:
    defsym(Symbol(nm, ref, kind="one", description=desc, left=[P("1", "~", PS)]))

defsym(Symbol("PWR_FLAG", "#FLG", kind="flag", description="Marks a net as driven",
              left=[P("1", "pwr", PO)]))


def fmt(v: float) -> str:
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def font(hide=False, justify=None):
    j = f" (justify {justify})" if justify else ""
    h = " (hide yes)" if hide else ""
    return f"(effects (font (size 1.27 1.27)){j}{h})"


def geometry(s: Symbol):
    """Return body half-width, pin coordinates {num: (x, y, angle)} in symbol space (y up)."""
    coords = {}
    if s.kind == "box":
        maxname = max([len(p.name) for p in s.pins()] + [4])
        hw = max(7.62, round((maxname * 1.27 * 0.9 + 2.54) / G) * G)
        if s.left and s.right:
            hw = max(hw, round((maxname * 1.27 * 1.1) / G) * G)
        rows = max(len(s.left), len(s.right))
        top = (rows - 1) * G / 2
        top = round(top / G) * G
        for i, p in enumerate(s.left):
            if p:
                coords[p.num] = (-hw - G, top - i * G, 0)
        for i, p in enumerate(s.right):
            if p:
                coords[p.num] = (hw + G, top - i * G, 180)
        return hw, top, rows, coords
    if s.kind == "two":
        coords[s.left[0].num] = (-5.08, 0, 0)
        coords[s.right[0].num] = (5.08, 0, 180)
        return 2.54, 0, 1, coords
    if s.kind == "one":
        coords[s.left[0].num] = (-5.08, 0, 0)
        return 2.54, 0, 1, coords
    if s.kind == "flag":
        coords[s.left[0].num] = (0, 0, 90)
        return 0, 0, 1, coords
    raise ValueError(s.kind)


def sym_lib_entry(s: Symbol, prefix: str) -> str:
    hw, top, rows, coords = geometry(s)
    name = f"{prefix}{s.name}"
    out = [f'(symbol "{name}"']
    if s.kind == "flag":
        out.append("(power)")
    out.append("(pin_numbers (hide yes))" if s.kind in ("two", "one", "flag") else "")
    out.append("(pin_names (offset 1.016)" + (" (hide yes))" if s.kind in ("two", "one", "flag") else ")"))
    out.append("(exclude_from_sim no) (in_bom yes) (on_board yes)")
    ref_y = top + 2.54 if s.kind == "box" else 2.54
    val_y = -(top + (rows and 0) + 2.54) - (G if s.kind == "box" else 0)
    if s.kind == "box":
        val_y = top - (rows - 1) * G - 3.81
    out.append(f'(property "Reference" "{s.ref}" (at 0 {fmt(ref_y)} 0) {font()})')
    out.append(f'(property "Value" "{s.name}" (at 0 {fmt(val_y)} 0) {font()})')
    out.append(f'(property "Footprint" "" (at 0 0 0) {font(hide=True)})')
    out.append(f'(property "Datasheet" "" (at 0 0 0) {font(hide=True)})')
    out.append(f'(property "Description" "{s.description}" (at 0 0 0) {font(hide=True)})')
    # graphics
    g = []
    if s.kind == "box":
        bot = top - (rows - 1) * G
        g.append(f"(rectangle (start {fmt(-hw)} {fmt(top + G)}) (end {fmt(hw)} {fmt(bot - G)}) "
                 "(stroke (width 0.254) (type default)) (fill (type background)))")
    elif s.kind == "two":
        if s.name == "C":
            g.append("(polyline (pts (xy -0.508 -1.524) (xy -0.508 1.524)) (stroke (width 0.3048) (type default)) (fill (type none)))")
            g.append("(polyline (pts (xy 0.508 -1.524) (xy 0.508 1.524)) (stroke (width 0.3048) (type default)) (fill (type none)))")
            g.append("(polyline (pts (xy -2.54 0) (xy -0.508 0)) (stroke (width 0) (type default)) (fill (type none)))")
            g.append("(polyline (pts (xy 0.508 0) (xy 2.54 0)) (stroke (width 0) (type default)) (fill (type none)))")
        elif s.name in ("D_Schottky", "TVS", "Photodiode"):
            g.append("(polyline (pts (xy -1.27 1.27) (xy 1.27 0) (xy -1.27 -1.27) (xy -1.27 1.27)) (stroke (width 0.254) (type default)) (fill (type none)))")
            g.append("(polyline (pts (xy 1.27 1.27) (xy 1.27 -1.27)) (stroke (width 0.254) (type default)) (fill (type none)))")
            g.append("(polyline (pts (xy -2.54 0) (xy 2.54 0)) (stroke (width 0) (type default)) (fill (type none)))")
        else:
            g.append("(rectangle (start -2.54 1.016) (end 2.54 -1.016) (stroke (width 0.254) (type default)) (fill (type none)))")
    elif s.kind == "one":
        g.append("(circle (center 0 0) (radius 1.27) (stroke (width 0.254) (type default)) (fill (type none)))")
        g.append("(polyline (pts (xy -2.54 0) (xy -1.27 0)) (stroke (width 0) (type default)) (fill (type none)))")
    elif s.kind == "flag":
        g.append("(polyline (pts (xy 0 0) (xy 0 1.27) (xy -1.016 1.905) (xy 0 2.54) (xy 1.016 1.905) (xy 0 1.27)) "
                 "(stroke (width 0) (type default)) (fill (type none)))")
    out.append(f'(symbol "{s.name}_0_1" ' + " ".join(g) + ")")
    pins = []
    for p in s.pins():
        x, y, a = coords[p.num]
        length = 0 if s.kind == "flag" else (2.54 if s.kind == "box" else 2.54)
        hide = " (hide yes)" if s.kind == "flag" else ""
        pins.append(f'(pin {p.etype} line (at {fmt(x)} {fmt(y)} {a}) (length {fmt(length)}){hide} '
                    f'(name "{p.name}" {font()}) (number "{p.num}" {font()}))')
    out.append(f'(symbol "{s.name}_1_1" ' + " ".join(pins) + ")")
    out.append(")")
    return " ".join(x for x in out if x)


# ---------------------------------------------------------------------------
# Design: components and nets
# ---------------------------------------------------------------------------
@dataclass
class Part:
    ref: str
    sym: str
    value: str
    nets: dict            # pin number -> net name, or None for no-connect
    at: tuple = (0, 0)
    footprint: str = ""
    mpn: str = ""
    note: str = ""
    dnp: bool = False


SHEETS: dict[str, list] = {}
SHEET_TITLES = {
    "power": "Power: protection, PMIC, NFC charging",
    "soc": "SoC: nRF54LM20B, clocks, radio, debug",
    "sensors": "Sensors: optics, ECG, motion, temperature",
    "io": "Flash, haptics, halo, dock",
}

R0201 = "0201"
C0201 = "0201"
C0402 = "0402"


def R(ref, val, a, b, **kw):
    return Part(ref, "R", val, {"1": a, "2": b}, footprint=kw.pop("footprint", R0201), **kw)


def C(ref, val, a, b="GND", **kw):
    return Part(ref, "C", val, {"1": a, "2": b}, footprint=kw.pop("footprint", C0201), **kw)


def L(ref, val, a, b, **kw):
    return Part(ref, "L", val, {"1": a, "2": b}, **kw)


def flag(ref, net):
    return Part(ref, "PWR_FLAG", "PWR_FLAG", {"1": net})


# ---- Power ----------------------------------------------------------------
SHEETS["power"] = [
    Part("BT1", "Battery", "GRP1607030 27mAh 4.35V", {"+": "VBAT", "-": "CELL_T"}, mpn="Grepow GRP1607030",
         note="Curved Li-Po, 1.6 x 7.0 x 30.5 mm, 1C"),
    # Thermal cut-off at the cell tab (rev E3 ECO-4). The protector senses current only and trips at 170-452 mA,
    # so a resistive fault below that is never interrupted. This cut-off senses temperature at the tab and is
    # independent of U10 and of the firmware.
    Part("Q12", "NMOS_F3", "CSD13380F3", {"1": "TCO_G", "2": "CELL_T", "3": "CELL_N"}, mpn="TI CSD13380F3",
         note="Thermal cut-off switch in the cell '-' lead, source at the tab. 12 V, 63 mohm typ / 92 mohm max at Vgs 2.5 V, "
              "0.73 x 0.64 x 0.36 mm. Body diode passes charge current when the cut-off is open"),
    Part("U15", "TempSwitch_HSNT4", "S-5844A55DB",
         {"4": "TCO_VDD", "3": "CELL_T", "2": "CELL_T", "5": "CELL_T", "1": "TCO_G"}, mpn="ABLIC S-5844A55DB-A4T2U3",
         note="Pulls the gate of Q12 low at 55 C +-2.5 C, releases 10 C lower. 0.18 uA typ, 1.65-5.5 V, 1.0 x 1.0 x 0.4 mm. Same package with 50 C (S-5844A50DB) or 60 C (S-5844A60DB) if bench tests ask for it (sim/e3/thermal_cutoff.md). "
              "Heat-sink land soldered to the tab copper (thermal path to the cell)"),
    R("R17", "1M", "VBAT", "TCO_G", note="Gate pull-up: Q12 is on while U15 is cool; 4 uA only while tripped"),
    R("R18", "10k", "VBAT", "TCO_VDD", note="With C54: 1 ms supply filter for U15 (motor steps on the cell)"),
    C("C54", "100n", "TCO_VDD", "CELL_T", note="U15 supply, 0.1 uF per the datasheet"),
    Part("U10", "BQ2970x_DSE", "BQ29704DSER",
         {"5": "PROT_BAT", "4": "CELL_N", "6": "PROT_VM", "2": "PROT_CHG_G", "3": "PROT_DSG_G", "1": None},
         mpn="TI BQ29704DSER", note="OVP 4.425 V (cell 4.35 V), UVP 2.5 V, OCD 0.125 V / 8 ms, OCC -0.100 V, SCD 0.5 V"),
    R("R10", "330", "VBAT", "PROT_BAT"),
    C("C10", "100n", "PROT_BAT", "CELL_N"),
    R("R11", "2.2k", "PROT_VM", "GND"),
    Part("Q10", "NMOS", "CSD17483F4", {"1": "PROT_DSG_G", "2": "CELL_N", "3": "PROT_D"},
         mpn="TI CSD17483F4",
         note="Discharge FET; with Q11 back to back: 0.48 ohm total at Vgs 2.5 V, so OCD 0.125 V trips at 173-447 mA over tolerance (sim/faults/protection_mc.py)"),
    Part("Q11", "NMOS", "CSD17483F4", {"1": "PROT_CHG_G", "2": "GND", "3": "PROT_D"},
         mpn="TI CSD17483F4", note="Charge FET; 1.0 x 0.6 x 0.35 mm"),
    R("R12", "5.1M", "PROT_DSG_G", "CELL_N", dnp=True),
    R("R13", "5.1M", "PROT_CHG_G", "GND", dnp=True),

    Part("U11", "nPM1304_CSP", "nPM1304-CAAA",
         {"B1": "VBUS_DOCK", "B2": "VBUS_DOCK", "C3": None, "D5": None, "B3": None,
          "D1": "VBAT", "D2": "VBAT", "D3": "NTC_PMIC",
          "C7": "VSYS", "E2": "PMIC_VSET1", "E1": "GND", "D4": "PMIC_SHPHLD",
          "E4": "V1V8", "E3": "I2C_SCL", "E5": "I2C_SDA",
          "A6": "GND", "A7": "GND", "E7": "GND",
          "C1": "VSYS", "C2": "VSYS", "B7": "PMIC_SW1", "B6": "V1V8", "D7": None, "C6": "VSYS",
          "B4": "V1V8", "A4": "V_IMU", "B5": "V1V8", "A5": None,
          "A1": "HALO_R_K", "A2": "HALO_G_K", "A3": "HALO_B_K",
          "D6": "PMIC_INT", "E6": None, "C5": None, "C4": None},
         mpn="Nordic NPM1304-CAAA-R7",
         note="BUCK1 = 1.8 V by VSET1 47k; BUCK2 off: VSET2 to GND, SW2 open, VOUT2 to VSYS (Nordic configuration 2, biases the output against leakage); LOADSW1 gates the IMU"),
    R("R14", "47k", "PMIC_VSET1", "GND", note="VSET1 47k sets BUCK1 to 1.8 V at power-on"),
    L("L10", "2.2u", "PMIC_SW1", "V1V8", footprint="0603",
      note="DCR <= 400 mOhm, Isat > 350 mA"),
    C("C11", "1u 25V", "VBUS_DOCK", footprint=C0402),
    C("C12", "10u", "VSYS", footprint=C0402),
    C("C13", "10u", "VSYS", footprint=C0402, note="PVDD decoupling"),
    C("C14", "10u", "V1V8", footprint=C0402),
    C("C15", "10u", "VBAT", footprint=C0402),
    C("C16", "1u", "V_IMU"),
    C("C17", "100n", "V1V8", note="VDDIO"),
    Part("TH10", "NTC", "10k B3380 0201", {"1": "NTC_PMIC", "2": "GND"}, mpn="Murata NCP03XH103F05RL",
         footprint="0201", note="Bonded to the cell"),

    Part("U12", "PTX30W_WLCSP16", "PTX30WCC16D7",
         {"A4": "NFC_RF1", "B4": "NFC_RF2", "A1": "PTX_VDBAT", "B2": "NTC_PTX", "C1": "PTX_SM", "B3": "GND",
          "A2": "PTX_VDDC", "A3": "PTX_VDBUFC", "B1": "V1V8",
          "D1": "I2C_SCL", "D3": "I2C_SDA", "D2": "PTX_IRQ",
          "C2": "PTX_GPO0", "C3": None, "C4": None, "D4": None},
         mpn="Renesas PTX30WCC16D7", note="D7 variant: VDMCU takes the external 1.8 V I/O reference"),
    # Values from Renesas HW integration manual R35UH0013EE0100 fig. 7 (typical PTX30W schematic):
    # C13 22 uF on VDDC (required minimum), C12 1 uF on VDBUFC, C16 1 nF on NTC.
    C("C18", "22u", "PTX_VDDC", footprint="0603",
      note="Renesas C13, 22 uF minimum. 10 V X5R 0603 so DC bias at 5.2 V (charging) still leaves usable capacitance"),
    C("C19", "1u", "PTX_VDBUFC", footprint=C0402, note="Renesas C12, 1 uF 6.3 V"),
    R("R15", "1M", "PTX_SM", "VBAT", note="SM pull-up to VDBAT per datasheet"),
    # Startup circuit, Renesas app note R35AN0029EU0100: keep the cell off VDBAT until the PTX30W
    # has booted from the RF field and drives GPO_0 high, so a deeply discharged cell never sees
    # unregulated charge current. Pin 2 (VIN) on VDBAT, pin 3 (VOUT) on the cell, as in the note.
    Part("U13", "SLG59M1558V", "SLG59M1558V", {"1": "PTX_GPO0", "2": "PTX_VDBAT", "3": "VBAT", "4": "GND"},
         mpn="Renesas SLG59M1558VTR", note="PTX30W startup load switch (R35AN0029)"),
    R("R16", "1M", "PTX_GPO0", "GND", note="GPO_0 pull-down, keeps U13 off until the PTX30W boots"),
    C("C24", "22u", "PTX_VDBAT", footprint=C0402, note="VDBAT bulk, 22 uF 6.3 V per R35AN0029 (C7)"),
    Part("TH11", "NTC", "10k B3380 0201", {"1": "NTC_PTX", "2": "GND"}, mpn="Murata NCP03XH103F05RL",
         footprint="0201"),
    C("C25", "1n", "NTC_PTX", note="Renesas C16, stabilises the NTC node"),
    C("C20", "0R", "NFC_RF1", "COIL_A", footprint=C0402,
      note="Series-match position, fitted as 0R: Renesas recommends parallel matching below 50 mA charge"),
    C("C21", "0R", "NFC_RF2", "COIL_B", footprint=C0402, note="As C20"),
    C("C22", "560p C0G 50V", "COIL_A", "COIL_B", footprint=C0402,
      note="Parallel tuning of the wire coil to 14.0 MHz. With the board copper under the wire L is 229-260 nH: 560 pF size 10, 510 pF sizes 11-12, 470 pF size 13 (sim/e3/coil_as_built.md). Measure L in the closed shell before fitting"),
    Part("L11", "Coil", "Wire coil, 3 turns 0.15 mm, hand-wound", {"1": "COIL_A", "2": "COIL_B"},
         note="Enamelled wire on the finger side along the path in coil_lane.py (board layer Coil.L11), no ferrite: 229-260 nH, Q about 18, k 0.16-0.11 with the board copper (sim/e3/coil_as_built.md)"),
    flag("#FLG01", "GND"),
    flag("#FLG02", "VBUS_DOCK"),
    flag("#FLG03", "CELL_N"),
    flag("#FLG04", "PROT_BAT"),
    flag("#FLG06", "CELL_T"),
    flag("#FLG07", "TCO_VDD"),
]

# ---- SoC ------------------------------------------------------------------
SOC_PINS = {
    # power and radio
    "A4": "V1V8", "E10": "V1V8", "A5": "SOC_DCC", "A6": "SOC_DECD", "A8": "SOC_DECA", "B2": "SOC_DECA",
    "A2": "XC1", "A1": "XC2", "B6": "XL1", "B7": "XL2", "C1": "SOC_ANT",
    "E2": "SWD_nRESET", "E4": "SWDIO", "D5": "SWDCLK",
    "H9": None, "H8": None, "H7": None, "H6": None, "G6": None,   # USB unused: leave open (datasheet 8.27.3)
    "A7": "GND", "D3": "GND", "F10": "GND", "E1": "GND",
    # SPIM00 on port 2 (high-speed domain)
    "A9": "SPI_SCK", "B10": "SPI_MOSI", "D10": "SPI_MISO", "D9": None, "B9": "FLASH_CS", "A10": "AFE_CS",   # AFE_CS on corner ball P2.00 (D9 landlocked, rev E)
    # port 1
    "F1": "I2C_SCL",      # P1.13 clock pin, TWIM20
    "F2": "I2C_SDA",      # P1.11
    "F4": "IMU_SCL",      # P1.14 clock pin, TWIM21
    "G8": "IMU_SDA",      # P1.04, edge row (B4 is boxed in by the ball grid at 50 um rules)
    "H5": "AFE_INT",      # P1.07, bottom edge ball (B5 landlocked, rev E)
    "G10": "AFE_SYNC",    # edge ball toward the AFE (D6 is landlocked in the ball grid)
    "G9": "ACC_INT1",     # P1.03, edge row (was E5, landlocked)
    "D7": "ACC_INT2",     # P1.25
    "F9": "IMU_INT1",     # P1.30, next to the edge column (was B8, landlocked)
    "E7": "PMIC_INT",     # P1.27
    "H10": "PTX_IRQ",     # P1.00, corner ball toward the PTX30W (was D8, landlocked)
    "G7": "MOTOR_ON",     # P1.06, GPIO: high = motor LDO on (rev E3; was MOTOR_PWM)
    "B4": None, "E5": None, "B8": None, "D8": None, "E8": None, "F8": None, "F7": None, "E9": None,
    "B5": None, "E6": None, "D6": None,
    # port 0 (low-power domain): test UART on UARTE30
    "H2": "UART_TX", "H4": "UART_RX", "H1": None, "G2": None, "G1": None,
    # port 3 spare
    "F6": None, "F5": None, "G5": None, "G4": None,
}
SHEETS["soc"] = [
    Part("U1", "nRF54LM20B_CSP61", "nRF54LM20B-CAAA", SOC_PINS, mpn="Nordic NRF54LM20B-CAAA-R7",
         note="Fallback and simulation reference: nRF54L15"),
    C("C1", "4.7u", "V1V8", footprint=C0402, note="VDD bulk"),
    C("C2", "100n", "V1V8", note="VDD A4"),
    C("C3", "100n", "V1V8", note="VDD E10"),
    L("L1", "4.7u", "SOC_DCC", "SOC_DECD", footprint="0603",
      note="DC/DC inductor, 120 mA, 0.65 Ohm per Nordic BOM"),
    C("C4", "2.2u", "SOC_DECD", note="X6T 2.5 V per Nordic BOM"),
    C("C5", "2.2u", "SOC_DECA", note="DECA and DECRF tied per datasheet"),
    C("C6", "100n", "SOC_DECA"),
    Part("Y1", "XTAL", "32 MHz 2016 CL 8 pF", {"1": "XC1", "2": "XC2"}, note="+-40 ppm total; internal load caps"),
    Part("Y2", "XTAL", "32.768 kHz 2012 CL 9 pF", {"1": "XL1", "2": "XL2"}, note="+-20 ppm; internal load caps"),
    L("L2", "3.6n", "SOC_ANT", "RF_MATCH", footprint="0201",
      note="Start from the Nordic reference match; retune after HFSS"),
    C("C7", "1.2p", "RF_MATCH", note="Shunt, NP0 +-0.05 pF"),
    C("C9", "0.5p C0G", "RF_MATCH", "SHELL",
      note="Series match and DC block to the shell; +-0.05 pF; same value for all sizes (sim/e3/antenna_per_size.py); tune on the bench"),
    # Rev E3 (ECO-3): feed and return are separate nets. In E2 both shell contacts, the feed and the
    # 22 pF return capacitor were one net, with the 22 pF in line 0.9 mm from the feed contact: the
    # feed was RF-shorted to ground at the feed point (sim/e3/antenna_e3.md).
    C("C60", "1.2p C0G", "SHELL", note="Shunt match at the feed contact AE1, 0.9 mm away; +-0.05 pF. Value by ring size: 1.2 pF size 10, 1.1 pF size 11, 0.9 pF size 12, 0.8 pF size 13 (11 and 12 interpolated); tune on the bench"),
    C("C8", "2.2p C0G", "SHELL_RET", note="IFA return: shell contact E2 to ground. Series-resonates the 2.3 mm, 50 um trace (about 2 nH) at 2.44 GHz; DC open for ECG; +-0.1 pF; tune on the bench"),
    Part("AE1", "Antenna", "Titanium shell, IFA radiator over the flex ground band", {"1": "SHELL"},
         note="openEMS on a finger phantom: -10.6 dB radiation, -11.0 dB total after match (sim/antenna)"),
    Part("TP1", "TestPad", "SWDIO", {"1": "SWDIO"}),
    Part("TP2", "TestPad", "SWDCLK", {"1": "SWDCLK"}),
    Part("TP3", "TestPad", "nRESET", {"1": "SWD_nRESET"}),
    Part("TP4", "TestPad", "UART_TX", {"1": "UART_TX"}),
    Part("TP5", "TestPad", "UART_RX", {"1": "UART_RX"}),
    Part("TP6", "TestPad", "V1V8", {"1": "V1V8"}),
    Part("TP7", "TestPad", "GND", {"1": "GND"}),
]

# ---- Sensors ----------------------------------------------------------------
SHEETS["sensors"] = [
    Part("U2", "AS7058A", "AS7058A-BWLM",
         {"G4": "V1V8_A", "F1": "V1V8_A", "E6": "V1V8", "E5": "V1V8", "C2": "VSYS", "C1": None,
          "C6": "SPI_SCK", "C5": "SPI_MOSI", "C4": "SPI_MISO", "B4": "AFE_CS",
          "D5": "AFE_INT", "B3": "AFE_SYNC", "C3": None,
          "F6": "ECG_INP", "G6": "ECG_INN", "F5": "ECG_REF",
          "D2": "BIOZ1", "E2": "BIOZ2", "D1": None, "E1": None,
          "G5": "GND", "F2": "GND", "D6": "GND", "B5": "GND", "B2": "GND",
          "A6": "LEDA_G_K", "B6": "LEDA_R_K", "A5": "LEDA_IR_K", "A4": None,
          "A1": "LEDB_G_K", "B1": "LEDB_R_K", "A2": "LEDB_IR_K", "A3": None,
          "E4": "PD1_K", "G3": "PD2_K", "F4": "PD3_K", "D4": None, "G2": None, "D3": None, "F3": None, "E3": None,
          "G1": "PDREF"},
         mpn="ams OSRAM AS7058A-BWLM", note="VLED (VCSELS) from VSYS, 2.7-5.5 V; AVDD max 1.98 V"),
    Part("FB1", "FB", "120R@100MHz", {"1": "V1V8", "2": "V1V8_A"}, footprint="0201",
         note="Quiet analog rail for AVDD1/2"),
    C("C30", "1u", "V1V8_A", note="AVDD1"),
    C("C31", "100n", "V1V8_A", note="AVDD2"),
    C("C32", "100n", "V1V8", note="DVDD"),
    C("C33", "100n", "V1V8", note="IOVDD"),
    C("C34", "10u", "VSYS", footprint=C0402, note="VLED reservoir for LED pulses"),
    C("C35", "100n", "VSYS"),
    R("R30", "100k", "AFE_CS", "V1V8", note="Hold CS high while the SoC boots"),
    Part("D30", "SFH7016", "SFH 7016", {"2": "VSYS", "5": "VSYS", "6": None,
                                        "3": "LEDA_G_K", "4": "LEDA_R_K", "1": "LEDA_IR_K"},
         mpn="ams OSRAM SFH 7016", note="Emitter A, one side of the photodiode row"),
    Part("D31", "SFH7016", "SFH 7016", {"2": "VSYS", "5": "VSYS", "6": None,
                                        "3": "LEDB_G_K", "4": "LEDB_R_K", "1": "LEDB_IR_K"},
         mpn="ams OSRAM SFH 7016", note="Emitter B, opposite side"),
    Part("PD1", "Photodiode", "SFH 2704", {"A": "PDREF", "K": "PD1_K"}, mpn="ams OSRAM SFH 2704"),
    Part("PD2", "Photodiode", "SFH 2704", {"A": "PDREF", "K": "PD2_K"}, mpn="ams OSRAM SFH 2704"),
    Part("PD3", "Photodiode", "SFH 2704", {"A": "PDREF", "K": "PD3_K"}, mpn="ams OSRAM SFH 2704"),
    # ECG electrodes: inner E1 (worn finger), outer E2 (touched by the other hand), inner E3 (reference).
    Part("E1", "Electrode", "Inner electrode (ECG+)", {"1": "ELEC_IN"}),
    Part("E2", "Electrode", "Outer electrode (ECG-) = titanium shell contact", {"1": "SHELL_RET"}),
    L("L12", "47n", "SHELL_RET", "ELEC_OUT", footprint="0201",
      note="RF choke, SRF >= 3 GHz: keeps the ECG TVS and resistor off the antenna (720 ohm at 2.44 GHz)"),
    Part("E3", "Electrode", "Inner electrode (ECG ref)", {"1": "ELEC_REF"}),
    Part("D32", "TVS", "PESD5V0H1BSF", {"1": "ELEC_IN", "2": "GND"}),
    Part("D33", "TVS", "PESD5V0H1BSF", {"1": "ELEC_OUT", "2": "GND"}),
    Part("D34", "TVS", "PESD5V0H1BSF", {"1": "ELEC_REF", "2": "GND"}),
    R("R31", "10k", "ELEC_IN", "ECG_INP", note="Series protection"),
    R("R32", "10k", "ELEC_OUT", "ECG_INN"),
    R("R33", "10k", "ELEC_REF", "ECG_REF"),
    R("R34", "0", "ECG_INP", "BIOZ1", dnp=True, note="Option: BioZ/EDA on the ECG electrodes"),
    R("R35", "0", "ECG_INN", "BIOZ2", dnp=True),

    Part("U3", "LIS2DUX12", "LIS2DUX12TR",
         {"9": "V1V8", "10": "V1V8", "1": "I2C_SCL", "4": "I2C_SDA", "3": "GND", "2": "V1V8",
          "6": "GND", "8": "GND", "12": "ACC_INT1", "11": "ACC_INT2", "7": "GND", "5": None},
         mpn="ST LIS2DUX12TR", note="I2C address 0x18 (SA0 low); double tap enters controller mode"),
    C("C36", "100n", "V1V8", note="LIS2DUX12 Vdd"),
    C("C37", "100n", "V1V8", note="LIS2DUX12 Vdd_IO"),

    Part("U4", "BMI323", "BMI323",
         {"8": "V_IMU", "5": "V_IMU", "13": "IMU_SCL", "14": "IMU_SDA", "1": "GND", "12": "V_IMU",
          "7": "GND", "6": "GND", "4": "IMU_INT1", "9": None, "2": None, "3": None, "10": None, "11": None},
         mpn="Bosch BMI323", note="Own I2C bus so the unpowered IMU never loads the main bus; address 0x68"),
    C("C38", "100n", "V_IMU", note="BMI323 VDD"),
    C("C39", "100n", "V_IMU", note="BMI323 VDDIO"),
    R("R36", "4.7k", "IMU_SCL", "V_IMU"),
    R("R37", "4.7k", "IMU_SDA", "V_IMU"),

    Part("U5", "MAX30208", "MAX30208CLB+T",
         {"1": "V1V8", "2": "V1V8", "3": "V1V8", "4": "GND", "5": "GND", "6": "GND",
          "9": "I2C_SCL", "8": "I2C_SDA", "10": None, "7": None},
         mpn="ADI MAX30208CLB+T", note="Skin side; address 0x50 (GPIO1, GPIO0 internal pull-downs)"),
    C("C40", "100n", "V1V8"),
    Part("U6", "MAX30208", "MAX30208CLB+T",
         {"1": "V1V8", "2": "V1V8", "3": "V1V8", "4": "GND", "5": "GND", "6": "GND",
          "9": "I2C_SCL", "8": "I2C_SDA", "10": None, "7": "TEMP2_ADDR"},
         mpn="ADI MAX30208CLB+T", note="Ambient side; address 0x52 (GPIO1 pulled high)"),
    C("C41", "100n", "V1V8"),
    R("R38", "10k", "TEMP2_ADDR", "V1V8", note="Address strap; a resistor so GPIO1 can never short the rail"),
    R("R39", "4.7k", "I2C_SCL", "V1V8", note="Main I2C pull-up on the always-on rail"),
    R("R40", "4.7k", "I2C_SDA", "V1V8"),
    flag("#FLG05", "V1V8_A"),
]

# ---- Flash, haptics, halo, dock --------------------------------------------
SHEETS["io"] = [
    Part("U7", "W25Q64JW", "W25Q64JWBYIQ",
         {"B2": "V1V8", "D3": "V1V8", "C2": "V1V8", "E3": "GND",
          "B3": "FLASH_CS", "D2": "SPI_SCK", "E2": "SPI_MOSI", "C3": "SPI_MISO"},
         mpn="Winbond W25Q64JWBYIQ", note="12-ball WLCSP (BY); single SPI, so WP and HOLD tied high"),
    C("C50", "100n", "V1V8"),
    R("R50", "100k", "FLASH_CS", "V1V8", note="Hold CS high while the SoC boots"),

    # Rev E3 (ECO-1). The C0620BLDCL27 is a brushless coin motor with its own driver IC: rated 3.0 V,
    # operating 2.7-3.3 V, "do not apply more than DC 3.8 V" (INEED spec IND20221128S001A, section 9).
    # Rev E2 hung it on VSYS (cell up to 4.35 V, 5.0-5.5 V on the dock) behind a low-side PWM FET, which
    # exceeds that limit and PWM-chops the supply of an IC. It now runs from a 3.0 V LDO that the SoC
    # switches on and off; the LDO's current limit also bounds a stalled or shorted motor.
    # The LDO input is the cell (VBAT), not VSYS: the nPM1304 allows 100 mA DC on VSYS from the
    # battery and resets when its discharge limiter (210 mA typ, "not accurate") acts, while the
    # motor may draw 150 mA for up to 190 ms at start. VBAT also never sees the dock voltage.
    Part("M1", "Motor", "C0620BLDCL27 6x2.0 mm", {"+": "MOTOR_3V0", "-": "GND"}, mpn="INEED C0620BLDCL27",
         note="BLDC with driver IC: 3.0 V rated, 2.7-3.3 V, 3.8 V abs max, 80 mA run, 150 mA start (<= 190 ms). Red lead on the + pad"),
    Part("U14", "LDO_X2SON4", "TLV73330PDQN", {"4": "VBAT", "3": "MOTOR_EN", "2": "GND", "5": "GND", "1": "MOTOR_3V0"},
         mpn="TI TLV73330PDQNR",
         note="3.0 V +-1.4 %, VIN <= 5.5 V, dropout <= 260 mV at 300 mA, limit 360 mA min, shorted output 170 mA, off 0.1 uA, active discharge"),
    R("R51", "100", "MOTOR_ON", "MOTOR_EN", note="EN threshold 0.9 V: 1.8 V logic"),
    R("R52", "100k", "MOTOR_EN", "GND", note="Motor stays off while the SoC is in reset"),
    C("C52", "1u", "MOTOR_3V0", note="LDO output; 6.3 V X5R (the LDO is stable without it, the motor IC wants a stiff rail)"),
    C("C53", "1u", "VBAT", note="LDO input, next to U14 at the cell tab"),
    C("C51", "10u", "VSYS", footprint=C0402, note="VSYS bulk for LED and halo pulses (was the motor reservoir in rev E2)"),

    *[x for k, ref in enumerate(("D51", "D52", "D53"), start=1) for x in (
        Part(ref, "RGB_LED_CA", "APGF1012GBRC-07",
             {"1": "VSYS", "2": f"HALO{k}_G", "3": f"HALO{k}_B", "4": f"HALO{k}_R"},
             mpn="Kingbright APGF1012GBRC-07",
             note=("Halo; nPM1304 LED sinks through 220 R ballasts (sim/halo/current_share.py). "
                   "Alt Everlight EAST10105RGBA0") if k == 1 else ""),
        R(f"R{50 + 3 * k}", "220", f"HALO{k}_R", "HALO_R_K",
          note="Ballast: 3 parallel LEDs share within 1.3x at p95 (5x without)" if k == 1 else ""),
        R(f"R{51 + 3 * k}", "220", f"HALO{k}_G", "HALO_G_K"),
        R(f"R{52 + 3 * k}", "220", f"HALO{k}_B", "HALO_B_K"),
    )],

    Part("J50", "PogoPad", "Dock +5 V pad", {"1": "VBUS_DOCK"}),
    Part("J51", "PogoPad", "Dock GND pad", {"1": "GND"}),
    Part("D54", "TVS", "PESD15VV1BSF", {"1": "VBUS_DOCK", "2": "GND"}, note="ESD on the dock pad, Nexperia 15 V stand-off, 0201 (DSN0603-2); 15 V so a 12 V adapter does not burn it (PMIC VBUS takes 22 V, OVP 5.5 V; sim/faults F3)"),
    Part("TP50", "TestPad", "SHPHLD", {"1": "PMIC_SHPHLD"}, note="Ship-mode exit; the dock pulls it low"),
]

SHEET_ORDER = ["power", "soc", "sensors", "io"]

# KiCad footprint of every part (library hardware/ring/lib/onion.pretty), written to the Footprint field
# so the schematic, the netlist and the board agree without a manual assignment step.
_FP_SIZE = {"0201": "300x300", "0402": "500x550", "0603": "800x900"}
_FP_SYM = {"Battery": "Battery", "Coil": "Coil", "NMOS": "NMOS_250x150", "BQ2970x_DSE": "BQ2970x_DSE",
           "nPM1304_CSP": "nPM1304_CSP", "PTX30W_WLCSP16": "PTX30W_WLCSP16", "SLG59M1558V": "SLG59M1558V",
           "Antenna": "Antenna", "TestPad": "TestPad", "nRF54LM20B_CSP61": "nRF54LM20B_CSP61", "SFH7016": "SFH7016",
           "TVS": "TVS", "FB": "FB", "Photodiode": "Photodiode", "AS7058A": "AS7058A", "LIS2DUX12": "LIS2DUX12",
           "BMI323": "BMI323", "MAX30208": "MAX30208", "D_Schottky": "D_Schottky", "RGB_LED_CA": "RGB_LED_CA",
           "PogoPad": "PogoPad", "Motor": "Motor", "W25Q64JW": "W25Q64JW", "LDO_X2SON4": "LDO_X2SON4",
           "NMOS_F3": "NMOS_F3", "TempSwitch_HSNT4": "HSNT4_1010"}


def kicad_footprint(p) -> str:
    if p.sym == "PWR_FLAG":
        return ""
    if p.sym in ("R", "C", "L", "NTC"):
        return f"onion:{p.sym}_{_FP_SIZE[p.footprint or '0201']}"
    if p.sym == "XTAL":
        return "onion:XTAL_600x500" if "32 MHz" in p.value else "onion:XTAL_600x1000"
    if p.sym == "Electrode":
        return f"onion:Electrode_1500x1500_{p.ref}"
    return "onion:" + _FP_SYM[p.sym]


# ---------------------------------------------------------------------------
# Placement and emission
# ---------------------------------------------------------------------------
def pin_world(part: Part, pnum: str):
    s = SYMBOLS[part.sym]
    _, _, _, coords = geometry(s)
    x, y, a = coords[pnum]
    return part.at[0] + x, part.at[1] - y, a


RAIL_NETS = ["VBAT", "VSYS", "V1V8", "V1V8_A", "V_IMU", "VBUS_DOCK"]
PWR_NETS = set(RAIL_NETS) | {"GND"}

BLOCKS = {
    "power": [
        ("Cell and protection", "BQ29704 opens Q10/Q11 on over/under-voltage and over-current. "
         "Discharge trip 173-447 mA over part spread and temperature, above the 147 mA worst sustained load (sim/faults/protection_mc.py).",
         ["U10", "R10", "C10", "R11", "Q10", "Q11", "R12", "R13", "#FLG03", "#FLG04"]),
        ("Cell and thermal cut-off", "U15 opens Q12 in the cell '-' lead when the tab reaches 55 C (+-2.5 C) and closes it again "
         "10 C lower. Independent of the protector and of the firmware; charge current still passes through the body diode of Q12.",
         ["BT1", "Q12", "U15", "R17", "R18", "C54", "#FLG06", "#FLG07"]),
        ("PMIC: charger, 1.8 V buck, load switch", "nPM1304 allows 100 mA on VSYS from the cell, so the motor "
         "regulator (U14) is fed from VBAT. BUCK2 unused, VOUT2 tied to VSYS.",
         ["U11", "R14", "L10", "C11", "C12", "C13", "C14", "C15", "C16", "C17", "TH10", "#FLG01", "#FLG02"]),
        ("NFC wireless charging", "PTX30W stays in ship mode (100 nA) between charges. U13 joins it to the "
         "cell only while GPO_0 is high (Renesas R35AN0029). Caps per HW integration manual fig. 7.",
         ["U12", "C18", "C19", "R15", "U13", "R16", "C24", "TH11", "C25", "C20", "C21", "C22", "L11"]),
    ],
    "soc": [
        ("nRF54LM20B SoC", "DC/DC on (L1). 32 MHz and 32.768 kHz crystals. USB unused.",
         ["U1", "C1", "C2", "C3", "L1", "C4", "C5", "C6", "Y1", "Y2"]),
        ("2.4 GHz match and shell antenna", "The titanium shell is an IFA radiator. C9/C8 block DC so the "
         "shell stays the outer ECG electrode.", ["L2", "C7", "C9", "C8", "C60", "AE1"]),
        ("Debug and test pads", "", ["TP1", "TP2", "TP3", "TP4", "TP5", "TP6", "TP7"]),
    ],
    "sensors": [
        ("Optical and ECG front end", "AS7058A: PPG, ECG and bio-impedance. Analog supply filtered by FB1.",
         ["U2", "FB1", "C30", "C31", "C32", "C33", "C34", "C35", "R30", "#FLG05"]),
        ("Emitters and photodiodes", "Two SFH 7016 (green/red/IR) and three SFH 2704 photodiodes on the skin side.",
         ["D30", "D31", "PD1", "PD2", "PD3"]),
        ("ECG electrodes and ESD", "10k series resistors and sub-pF TVS on every electrode. "
         "L12 lets the shell be both antenna and ECG electrode.",
         ["E1", "E2", "E3", "L12", "D32", "D33", "D34", "R31", "R32", "R33", "R34", "R35"]),
        ("Motion", "LIS2DUX12 always on (double tap wakes the IMU). BMI323 powered only when needed.",
         ["U3", "C36", "C37", "U4", "C38", "C39", "R36", "R37"]),
        ("Skin temperature", "Two MAX30208, one at each end of the strip, for a gradient.",
         ["U5", "C40", "U6", "C41", "R38", "R39", "R40"]),
    ],
    "io": [
        ("Flash", "", ["U7", "C50", "R50"]),
        ("Haptic motor", "BLDC coin motor on its own 3.0 V LDO from the cell (3.8 V limit). GPIO on/off.",
         ["U14", "M1", "R51", "R52", "C51", "C52", "C53"]),
        ("Halo LEDs", "Three RGB LEDs share cathode lines through 220R ballasts.",
         ["D51", "R53", "R54", "R55", "D52", "R56", "R57", "R58", "D53", "R59", "R60", "R61"]),
        ("Dock contacts and test", "", ["J50", "J51", "D54", "TP50"]),
    ],
}


def snap(v, q=1.27):
    return round(v / q) * q


def text_w(s, size=1.27):
    return len(s) * size * 0.96 + 0.4


class Drawing:
    def __init__(self):
        self.syms = []      # (part, x, y, rot, fields: list of (name, x, y, justify, hide))
        self.wires = []
        self.wnet = []      # net of each wire, for the crossing check
        self.juncs = []
        self.labels = []    # (net, x, y, angle)
        self.powers = []    # (net, x, y, rot, value_xy, justify)
        self.ncs = []
        self.texts = []     # (text, x, y, size, bold)
        self.rects = []     # collision boxes (x0, y0, x1, y1)
        self.boxes = []     # dashed block boxes

    def extend(self, o, dx=0.0, dy=0.0):
        sh = lambda x, y: (x + dx, y + dy)
        for p, x, y, r, f in o.syms:
            self.syms.append((p, x + dx, y + dy, r, [(n, fx + dx, fy + dy, j, h) for n, fx, fy, j, h in f]))
        self.wires += [(a + dx, b + dy, c + dx, d + dy) for a, b, c, d in o.wires]
        self.wnet += list(o.wnet) + [None] * (len(o.wires) - len(o.wnet))
        self.juncs += [sh(x, y) for x, y in o.juncs]
        self.labels += [(n, x + dx, y + dy, a) for n, x, y, a in o.labels]
        self.powers += [(n, x + dx, y + dy, r, (vx + dx, vy + dy), j) for n, x, y, r, (vx, vy), j in o.powers]
        self.ncs += [sh(x, y) for x, y in o.ncs]
        self.texts += [(t, x + dx, y + dy, s, b) for t, x, y, s, b in o.texts]
        self.rects += [(a + dx, b + dy, c + dx, d + dy) for a, b, c, d in o.rects]
        self.boxes += [(a + dx, b + dy, c + dx, d + dy) for a, b, c, d in o.boxes]

    def bbox(self):
        xs = [r[0] for r in self.rects] + [r[2] for r in self.rects]
        ys = [r[1] for r in self.rects] + [r[3] for r in self.rects]
        return min(xs), min(ys), max(xs), max(ys)


def two_rot(part, num, direction):
    """Rotation putting pin `num` of a two-pin part at the attach point, body going `direction`
    ("down", "up", "left", "right")."""
    first = SYMBOLS[part.sym].left[0].num == num   # attached pin is the lib's left pin (-5.08, 0)
    if direction == "right":
        return 0 if first else 180
    if direction == "left":
        return 180 if first else 0
    if direction == "down":
        return 270 if first else 90
    return 90 if first else 270


def place_two(d, part, num, x, y, direction):
    r = two_rot(part, num, direction)
    dx, dy = {"right": (5.08, 0), "left": (-5.08, 0), "down": (0, 5.08), "up": (0, -5.08)}[direction]
    cx, cy = x + dx, y + dy
    if direction in ("down", "up"):
        tw = max(text_w(part.ref), text_w(part.value))
        f = [("Reference", cx + 1.9, cy - 1.0, "left", False), ("Value", cx + 1.9, cy + 1.3, "left", False)]
        d.rects.append((cx - 1.9, cy - 3.6, cx + 2.2 + tw, cy + 3.6))
    else:
        f = [("Reference", cx, cy - 2.2, None, False), ("Value", cx, cy + 2.4, None, False)]
        tw = max(text_w(part.ref), text_w(part.value), 7.0)
        d.rects.append((cx - tw / 2, cy - 3.2, cx + tw / 2, cy + 3.4))
    d.syms.append((part, cx, cy, r, f))
    return x + 2 * dx, y + 2 * dy


def draw_power(d, net, x, y, direction):
    """Power or ground symbol whose pin is at (x, y), pointing `direction`."""
    if net == "GND":
        rot = {"down": 0, "left": 270, "right": 90, "up": 180}[direction]
    else:
        rot = {"up": 0, "left": 90, "right": 270, "down": 180}[direction]
    tw = text_w(net)
    if direction == "up":
        v, j, r = (x, y - 3.4), None, (x - tw / 2, y - 4.4, x + tw / 2, y)
    elif direction == "down":
        v, j, r = (x, y + 3.8), None, (x - 1.6, y, x + 1.6, y + 2.6)
    elif direction == "left":
        v, j, r = (x - 3.2, y), "right", (x - 3.2 - (tw if net != "GND" else 0), y - 0.95, x, y + 0.95)
    else:
        v, j, r = (x + 3.2, y), "left", (x, y - 0.95, x + 3.2 + (tw if net != "GND" else 0), y + 0.95)
    d.powers.append((net, x, y, rot, v, j))
    d.rects.append(r)


def draw_label(d, net, x, y, direction):
    ang = {"left": 180, "right": 0, "up": 90, "down": 270}[direction]
    d.labels.append((net, x, y, ang))
    tw = label_w(net)
    d.rects.append({"left": (x - tw, y - 0.95, x, y + 0.95), "right": (x, y - 0.95, x + tw, y + 0.95),
                    "up": (x - 1.0, y - tw, x + 1.0, y), "down": (x - 1.0, y, x + 1.0, y + tw)}[direction])


# ---------------------------------------------------------------------------
# Layout. Every sheet is drawn the same, strict way so nothing has to be searched for:
#   * an IC shows one short stub per pin ending in a net label, a power symbol or a no-connect mark;
#   * capacitors and other parts to ground hang from one bus per net ("banks");
#   * series parts are rows of label - part - label, with aligned columns;
#   * pads, electrodes and the antenna feed are rows of label - pad.
# All coordinates are on the 1.27 mm grid, units never share a row or column, and the blocks are
# packed onto the smallest sheet that holds them and then stretched to fill it.
# ---------------------------------------------------------------------------
def snap_up(v, q=2.54):
    return math.ceil(v / q - 1e-6) * q


def label_w(s):
    return text_w(s) + 3.4


def wire(d, net, x1, y1, x2, y2):
    if (x1, y1) == (x2, y2):
        return
    d.wires.append((x1, y1, x2, y2))
    d.wnet.append(net)
    d.rects.append((min(x1, x2) - 0.2, min(y1, y2) - 0.2, max(x1, x2) + 0.2, max(y1, y2) + 0.2))


def draw_end(d, net, x, y, direction):
    """What a stub ends in: a power symbol for rails and ground, a net label for everything else."""
    if net in PWR_NETS:
        draw_power(d, net, x, y, direction)
    else:
        draw_label(d, net, x, y, direction)


class Unit:
    def __init__(self, d, kind):
        self.d, self.kind = d, kind
        self.l, self.t, self.r, self.b = d.bbox()

    @property
    def w(self):
        return self.r - self.l

    @property
    def h(self):
        return self.b - self.t


def unit_ic(ic):
    d = Drawing()
    s = SYMBOLS[ic.sym]
    hw, top, rows, coords = geometry(s)
    bot = top - (rows - 1) * G
    tw = max(text_w(ic.ref), text_w(ic.value)) / 2
    d.syms.append((ic, 0, 0, 0, [("Reference", 0, -(top + G) - 1.5, None, False),
                                 ("Value", 0, -(bot - G) + 1.8, None, False)]))
    d.rects.append((-max(hw, tw), -(top + G) - 2.7, max(hw, tw), -(bot - G) + 3.0))
    for side, sx in ((s.left, -1), (s.right, 1)):
        hor = "left" if sx < 0 else "right"
        seq = [(pn, ic.nets[pn.num]) if pn else None for pn in side]
        i = 0
        while i < len(seq):
            if seq[i] is None:
                i += 1
                continue
            pn, net = seq[i]
            x, y = coords[pn.num][0], -coords[pn.num][1]
            x1 = x + sx * 3.81     # clear of three-character pin numbers
            if net is None:
                d.ncs.append((x, y))
                i += 1
            elif net in PWR_NETS:
                # neighbouring pins on the same rail share one symbol
                j = i
                while j + 1 < len(seq) and seq[j + 1] is not None and seq[j + 1][1] == net:
                    j += 1
                ys = [-coords[seq[k][0].num][1] for k in range(i, j + 1)]
                for yy in ys:
                    wire(d, net, x, yy, x1, yy)
                for a, b in zip(ys, ys[1:]):
                    wire(d, net, x1, a, x1, b)
                x2 = x1
                if len(ys) > 1:
                    x2 = x1 + sx * 2.54
                    wire(d, net, x1, ys[0], x2, ys[0])
                    d.juncs += [(x1, yy) for yy in ys[:-1]]
                draw_power(d, net, x2, ys[0], hor)
                i = j + 1
            else:
                wire(d, net, x, y, x1, y)
                draw_label(d, net, x1, y, hor)
                i += 1
    return Unit(d, "ic")


def unit_bank(net, hung, flags):
    """One bus for `net` with every part that goes from it to ground hanging below."""
    d = Drawing()
    taps = []
    if net == "GND" and not hung:
        draw_power(d, net, 0, 0, "down")
        wire(d, net, 0, -2.54, 0, 0)
        for k, f in enumerate(flags):
            d.syms.append((f, 0, -2.54, 0, []))
            d.rects.append((-1.2, -5.4, 1.2, 0))
        return Unit(d, "bank")
    elif net in PWR_NETS:
        draw_power(d, net, 0, 0, "up")
        x = 0.0
    else:
        draw_label(d, net, 0, 0, "left")
        x = 2.54
    for p, num in hung:
        taps.append(x)
        ex, ey = place_two(d, p, num, x, 0, "down")
        draw_power(d, "GND", ex, ey, "down")
        x += max(7.62, snap_up(max(text_w(p.ref), text_w(p.value)) + 4.0))
    if flags and not hung and net in PWR_NETS and net != "GND":
        x = max(x, snap_up(text_w(net) / 2 + 2.0))
    for f in flags:
        taps.append(x)
        d.syms.append((f, x, 0, 0, []))
        d.rects.append((x - 1.2, -2.8, x + 1.2, 0))
        x += 5.08
    stops = sorted(set([0.0] + taps))
    for a, b in zip(stops, stops[1:]):
        wire(d, net, a, 0, b, 0)
    for tp in stops[:-1]:
        if tp in taps and (tp > 0 or net in PWR_NETS):
            d.juncs.append((tp, 0))
    return Unit(d, "bank")


def unit_rows(rows):
    """Series parts as a table: left net, part, right net."""
    d = Drawing()
    for k, p in enumerate(rows):
        s = SYMBOLS[p.sym]
        a, b = s.left[0].num, s.right[0].num
        y = k * 7.62
        draw_end(d, p.nets[a], 0, y, "left")
        wire(d, p.nets[a], 0, y, 2.54, y)
        ex, _ = place_two(d, p, a, 2.54, y, "right")
        wire(d, p.nets[b], ex, y, ex + 2.54, y)
        draw_end(d, p.nets[b], ex + 2.54, y, "right")
    return Unit(d, "rows")


def unit_terms(terms):
    """One-pin parts (pads, electrodes, antenna feed) as a table: net, pad, reference, description."""
    d = Drawing()
    rw = max(text_w(p.ref) for p in terms)
    for k, p in enumerate(terms):
        y = k * 5.08
        net = p.nets["1"]
        draw_end(d, net, 0, y, "left")
        wire(d, net, 0, y, 2.54, y)
        cx = 7.62
        vx = cx + 2.8 + rw + 1.6
        d.syms.append((p, cx, y, 0, [("Reference", cx + 2.8, y, "left", False), ("Value", vx, y, "left", False)]))
        d.rects.append((2.54, y - 1.4, vx + text_w(p.value), y + 1.4))
    return Unit(d, "terms")


def chunks(items, most):
    if not items:
        return []
    n = math.ceil(len(items) / most)
    per = math.ceil(len(items) / n)
    return [items[i:i + per] for i in range(0, len(items), per)]


def block_units(avail):
    ics = [p for p in avail if SYMBOLS[p.sym].kind == "box"]
    two = [p for p in avail if SYMBOLS[p.sym].kind == "two"]
    one = [p for p in avail if SYMBOLS[p.sym].kind == "one"]
    banks, rows = {}, []
    for p in two:
        (a, na), (b, nb) = p.nets.items()
        if (na == "GND") != (nb == "GND"):
            banks.setdefault(nb if na == "GND" else na, ([], []))[0].append((p, b if na == "GND" else a))
        else:
            rows.append(p)
    for f in (p for p in avail if SYMBOLS[p.sym].kind == "flag"):
        banks.setdefault(f.nets["1"], ([], []))[1].append(f)
    order = sorted(banks, key=lambda n: (0, RAIL_NETS.index(n)) if n in RAIL_NETS else (2, 0) if n == "GND" else (1, 0))
    passive = [unit_bank(n, *banks[n]) for n in order]
    passive += [unit_rows(c) for c in chunks(rows, 4)]
    passive += [unit_terms(c) for c in chunks(one, 8)]
    return [unit_ic(p) for p in ics], passive


def flow(units, width, W=None, gx=7.62, gy=7.62):
    """Shelf-pack units left to right, wrapping at `width`. Banks on one shelf share their bus line.
    With W, the units of each shelf are spread evenly over that width."""
    out = Drawing()
    shelves, shelf, x = [], [], 0.0
    for u in units:
        if shelf and x + u.w > width:
            shelves.append(shelf)
            shelf, x = [], 0.0
        shelf.append((u, x))
        x += snap_up(u.w + gx)
    if shelf:
        shelves.append(shelf)
    y = 0.0
    for shelf in shelves:
        asc = max((-u.t for u, _ in shelf if u.kind == "bank"), default=0.0)
        hmax = 0.0
        used = shelf[-1][1] + shelf[-1][0].w
        more = min(max((W or 0) - used, 0) / len(shelf), SPREAD)
        for k, (u, ux) in enumerate(shelf):
            oy = y + asc if u.kind == "bank" else y - u.t
            out.extend(u.d, snap_up(ux - u.l + more * (k + 0.5)), snap_up(oy))
            hmax = max(hmax, (asc + u.b) if u.kind == "bank" else u.h)
        y += snap_up(hmax + gy)
    return out


SPREAD = 28.0          # most extra space put between two neighbours when a block has room to spare
WIDTHS = [50, 70, 90, 110, 130, 150, 180, 210, 240, 280, 330, 380]


def arrange(ics, passive, mode, w, W=None, H=None):
    """One arrangement of a block: parts under the ICs ("V") or beside them ("H1", "H2").
    W and H are the room available; spare room is shared out between the units."""
    if not (ics and passive):
        return flow(ics or passive, w, W)
    d = Drawing()
    if mode == "V":
        top = flow(ics, w, W)
        tl, tt, tr, tb = top.bbox()
        low = flow(passive, max(w, tr - tl), W)
        ll, lt, lr, lb = low.bbox()
        spare = max((H or 0) - (tb - tt) - 7.62 - (lb - lt), 0)
        d.extend(top, snap(((lr - ll) - (tr - tl)) / 2 if lr - ll > tr - tl else 0, 2.54), 0)
        tl = d.bbox()[0]
        d.extend(low, snap(tl + ((tr - tl) - (lr - ll)) / 2 - ll if tr - tl > lr - ll else d.bbox()[0] - ll - (d.bbox()[0] - tl), 2.54),
                 snap_up(tb + 7.62 + min(spare / 3, SPREAD) - lt))
        return d
    left = flow(ics, 1e9 if mode == "H1" else 2 * w)
    tl, tt, tr, tb = left.bbox()
    probe = flow(passive, w)
    pl, _, pr, _ = probe.bbox()
    spare = max((W or 0) - (tr - tl) - 10.16 - (pr - pl), 0)
    right = flow(passive, w, (pr - pl) + spare * 0.5 if W else None)
    rl, rt, rr, rb = right.bbox()
    d.extend(left)
    drop = max(((tb - tt) - (rb - rt)) / 2, 0) if H else 0
    d.extend(right, snap_up(tr + 10.16 + min(spare * 0.25, SPREAD) - rl), snap_up(tt + drop - rt))
    return d


def block_variants(avail):
    """Every arrangement of one block as (w, h, mode, flow width, ics, passive), smallest first."""
    ics, passive = block_units(avail)
    out = {}
    for w in WIDTHS:
        for mode in (("V", "H1", "H2") if ics and passive else ("V",)):
            l, t, r, b = arrange(ics, passive, mode, w).bbox()
            out.setdefault((round(r - l), round(b - t)), (r - l, b - t, mode, w, ics, passive))
    return list(out.values())


def slim(vs):
    """The few arrangements worth trying when packing a sheet: none both wider and taller than another."""
    keep = [v for v in vs if not any((o[0] <= v[0] and o[1] <= v[1]) and (o[0] < v[0] or o[1] < v[1]) for o in vs)]
    keep.sort(key=lambda v: v[0])
    while len(keep) > 6:
        gaps = [(keep[i + 1][0] - keep[i - 1][0], i) for i in range(1, len(keep) - 1)]
        keep.pop(min(gaps)[1])
    return keep


PAPERS = [("A4", 297.0, 210.0), ("A3", 420.0, 297.0), ("A2", 594.0, 420.0), ("A1", 841.0, 594.0)]
EDGE = 13.0            # sheet edge to the first block (the drawing frame takes 10)
GAP = 5.0              # between blocks
PAD = 6.0              # block box to its content
HEAD = 9.0             # room for the block title
TITLE_W, TITLE_H = 110.0, 36.0   # title block of onion_ring.kicad_wks, bottom right


def wrap(note, width):
    lines, line = [], ""
    for w in note.split():
        if line and text_w(line + " " + w) > width:
            lines.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    return lines + [line] if line else lines


def box_size(note, w, h):
    bw = max(w + 2 * PAD, 60.0)
    return bw, h + HEAD + 2 * PAD + (2.6 * len(wrap(note, bw - 6)) + 2 if note else 0)


def partitions(n):
    for mask in range(1 << (n - 1)):
        groups, cur = [], [0]
        for i in range(1, n):
            if mask >> (i - 1) & 1:
                groups.append(cur)
                cur = [i]
            else:
                cur.append(i)
        yield groups + [cur]


def pack_sheet(sizes, pw, ph):
    """Arrange block boxes (in order) as rows or as columns on a pw x ph sheet. Returns the best
    (score, boxes) where boxes are final rectangles stretched to fill the sheet, or None."""
    best = None
    for major in ("rows", "cols"):
        W, H = (pw, ph) if major == "rows" else (ph, pw)          # W is along a group
        tw, th = (TITLE_W, TITLE_H) if major == "rows" else (TITLE_H, TITLE_W)
        sz = sizes if major == "rows" else [(h, w) for w, h in sizes]
        for groups in partitions(len(sz)):
            for cut in (("strip", "notch", "step") if major == "rows" else ("notch", "step")):
                # "strip": nothing beside the title block; "notch": the last group is shortened;
                # "step": only the boxes of the last group that would touch the title block end above it
                across = H - 2 * EDGE - (th if cut == "strip" else 0)
                lens = [W - 2 * EDGE - (tw + GAP - (EDGE - 10) if cut == "notch" and g is groups[-1] else 0) for g in groups]
                need = [sum(sz[i][0] for i in g) + GAP * (len(g) - 1) for g in groups]
                deep = [max(sz[i][1] for i in g) for g in groups]
                tot = sum(deep) + GAP * (len(groups) - 1)
                if tot > across or any(n > l for n, l in zip(need, lens)):
                    continue
                free = across - GAP * (len(groups) - 1)
                dvs = [dp * free / sum(deep) for dp in deep]
                if cut == "notch" and dvs[-1] < th + 6:      # the last group must at least span the title block
                    rest = free - (th + 6)
                    if len(groups) < 2 or rest < sum(deep[:-1]):
                        continue
                    dvs = [dp * rest / sum(deep[:-1]) for dp in deep[:-1]] + [th + 6]
                boxes, v = [None] * len(sz), EDGE
                ok = True
                for g, n, l, dv in zip(groups, need, lens, dvs):
                    u, fl = EDGE, l - GAP * (len(g) - 1)
                    for i in g:
                        du = sz[i][0] * fl / (n - GAP * (len(g) - 1))
                        dq = dv
                        if cut == "step" and g is groups[-1] and u + du > W - 10 - tw - GAP:
                            dq = dv - (th + GAP - (EDGE - 10))      # this box stops short of the title block
                            ok = ok and dq >= sz[i][1]
                        boxes[i] = (u, v, u + du, v + dq) if major == "rows" else (v, u, v + dq, u + du)
                        u += du + GAP
                    v += dv + GAP
                if not ok:
                    continue
                # a box stretched far beyond what its block needs is what makes a sheet look empty
                grow = [(b[2] - b[0]) * (b[3] - b[1]) / (w * h) for b, (w, h) in zip(boxes, sizes)]
                # ... and so does sheet area that no box covers
                bare = 1 - sum((b[2] - b[0]) * (b[3] - b[1]) for b in boxes) / ((pw - 2 * EDGE) * (ph - 2 * EDGE))
                score = (max(grow) * (1 + 3 * bare), sum(grow))
                if best is None or score < best[0]:
                    best = (score, boxes)
    return best


def layout_sheet(sh, net_pins):
    parts = {p.ref: p for p in SHEETS[sh]}
    listed = [r for _, _, refs in BLOCKS[sh] for r in refs]
    assert sorted(listed) == sorted(parts), (sh, set(parts) ^ set(listed))
    variants = [block_variants([parts[r] for r in refs]) for _, _, refs in BLOCKS[sh]]
    notes = [note for _, note, _ in BLOCKS[sh]]
    chosen = None
    for paper, pw, ph in PAPERS:
        for combo in itertools.product(*[slim(v) for v in variants]):
            got = pack_sheet([box_size(n, v[0], v[1]) for n, v in zip(notes, combo)], pw, ph)
            if got and (chosen is None or got[0] < chosen[0]):
                chosen = (got[0], got[1], paper)
        if chosen:
            break
    assert chosen, f"{sh}: does not fit any sheet"
    _, boxes, paper = chosen
    sheet = Drawing()
    for (title, note, _), vs, (x0, y0, x1, y1) in zip(BLOCKS[sh], variants, boxes):
        x0, y0, x1, y1 = (round(v, 2) for v in (x0, y0, x1, y1))
        lines = wrap(note, x1 - x0 - 6)
        foot = 2.6 * len(lines) + 2 if lines else 0
        aw, ah = x1 - x0 - 2 * PAD, y1 - y0 - HEAD - foot - 2 * PAD
        # the arrangement that uses the box best, then spread over the room that is left
        fits = []
        for v in vs:
            for room in ((aw, ah), (None, None)):
                d = arrange(v[4], v[5], v[2], v[3], *room)
                l, t, r, b = d.bbox()
                if r - l <= aw + 0.1 and b - t <= ah + 0.1:
                    fits.append((min((r - l) / aw, (b - t) / ah), id(d), d))
        assert fits, (sh, title)
        d = max(fits)[2]
        l, t, r, b = d.bbox()
        dx = snap(x0 + (x1 - x0 - (r - l)) / 2 - l, 2.54)
        dy = snap(y0 + HEAD + PAD + (ah - (b - t)) / 2 - t, 2.54)
        sheet.extend(d, dx, dy)
        sheet.boxes.append((x0, y0, x1, y1))
        sheet.texts.append((title, x0 + 3, y0 + 5.5, 2.0, True))
        for k, ln in enumerate(lines):
            sheet.texts.append((ln, x0 + 3, y1 - 2.5 - 2.6 * (len(lines) - 1 - k), 1.27, False))
    print(f"  {sh}: {paper}, largest box {chosen[0][0]:.2f} x its content")
    return sheet, paper


def field_angle(rot):
    """Field angle that keeps text horizontal on a rotated symbol (KiCad adds the symbol rotation)."""
    return 90 if rot % 180 else 0


def field_justify(rot, j):
    """KiCad mirrors the justification of fields on symbols turned 90 or 180 degrees."""
    if j in ("left", "right") and rot in (90, 180):
        return "right" if j == "left" else "left"
    return j


def power_lib(net, prefix=""):
    """Power port symbol. GND draws downward, rails upward; the hidden pin carries the net name."""
    name = f"{prefix}PWR_{net}"
    if net == "GND":
        g = ("(polyline (pts (xy 0 0) (xy 0 -1.27)) (stroke (width 0) (type default)) (fill (type none))) "
             "(polyline (pts (xy -1.27 -1.27) (xy 1.27 -1.27)) (stroke (width 0.254) (type default)) (fill (type none))) "
             "(polyline (pts (xy -0.762 -1.778) (xy 0.762 -1.778)) (stroke (width 0.254) (type default)) (fill (type none))) "
             "(polyline (pts (xy -0.254 -2.286) (xy 0.254 -2.286)) (stroke (width 0.254) (type default)) (fill (type none)))")
    else:
        g = ("(polyline (pts (xy 0 0) (xy 0 1.27)) (stroke (width 0) (type default)) (fill (type none))) "
             "(polyline (pts (xy -1.27 1.27) (xy 1.27 1.27)) (stroke (width 0.254) (type default)) (fill (type none)))")
    return (f'(symbol "{name}" (power) (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes)) '
            f'(exclude_from_sim no) (in_bom no) (on_board no) '
            f'(property "Reference" "#PWR" (at 0 -3.81 0) {font(hide=True)}) '
            f'(property "Value" "{net}" (at 0 3.0 0) {font()}) '
            f'(property "Footprint" "" (at 0 0 0) {font(hide=True)}) (property "Datasheet" "" (at 0 0 0) {font(hide=True)}) '
            f'(property "Description" "Power port {net}" (at 0 0 0) {font(hide=True)}) '
            f'(symbol "PWR_{net}_0_1" {g}) '
            f'(symbol "PWR_{net}_1_1" (pin power_in line (at 0 0 90) (length 0) (hide yes) '
            f'(name "{net}" {font()}) (number "1" {font()}))))')


# KiCad's default drawing sheet with one change: no date field.
DRAWING_SHEET = """(kicad_wks (version 20231118) (generator "pl_editor") (generator_version "9.0")
  (setup (textsize 1.5 1.5) (linewidth 0.15) (textlinewidth 0.15)
    (left_margin 10) (right_margin 10) (top_margin 10) (bottom_margin 10))
  (rect (name "") (start 110 34) (end 2 2) (comment "rect around the title block"))
  (rect (name "") (start 0 0 ltcorner) (end 0 0) (repeat 2) (incrx 2) (incry 2))
  (line (name "") (start 50 2 ltcorner) (end 50 0 ltcorner) (repeat 30) (incrx 50))
  (tbtext "1" (name "") (pos 25 1 ltcorner) (font (size 1.3 1.3)) (repeat 100) (incrx 50))
  (line (name "") (start 50 2 lbcorner) (end 50 0 lbcorner) (repeat 30) (incrx 50))
  (tbtext "1" (name "") (pos 25 1 lbcorner) (font (size 1.3 1.3)) (repeat 100) (incrx 50))
  (line (name "") (start 0 50 ltcorner) (end 2 50 ltcorner) (repeat 30) (incry 50))
  (tbtext "A" (name "") (pos 1 25 ltcorner) (font (size 1.3 1.3)) (justify center) (repeat 100) (incry 50))
  (line (name "") (start 0 50 rtcorner) (end 2 50 rtcorner) (repeat 30) (incry 50))
  (tbtext "A" (name "") (pos 1 25 rtcorner) (font (size 1.3 1.3)) (justify center) (repeat 100) (incry 50))
  (line (name "") (start 110 5.5) (end 2 5.5))
  (tbtext "${KICAD_VERSION}" (name "") (pos 109 4.1) (comment "Kicad version"))
  (line (name "") (start 110 8.5) (end 2 8.5))
  (tbtext "Rev: ${REVISION}" (name "") (pos 24 6.9) (font bold))
  (tbtext "Size: ${PAPER}" (name "") (pos 109 6.9) (comment "Paper format name"))
  (tbtext "Id: ${#}/${##}" (name "") (pos 24 4.1) (comment "Sheet id"))
  (line (name "") (start 110 12.5) (end 2 12.5))
  (tbtext "Title: ${TITLE}" (name "") (pos 109 10.7) (font (size 2 2) bold italic))
  (tbtext "File: ${FILENAME}" (name "") (pos 109 14.3))
  (line (name "") (start 110 18.5) (end 2 18.5))
  (tbtext "Sheet: ${SHEETPATH}" (name "") (pos 109 17))
  (tbtext "${COMPANY}" (name "") (pos 109 20) (font bold) (comment "Company name"))
  (tbtext "${COMMENT1}" (name "") (pos 109 23) (comment "Comment 0"))
  (tbtext "${COMMENT2}" (name "") (pos 109 26) (comment "Comment 1"))
  (tbtext "${COMMENT3}" (name "") (pos 109 29) (comment "Comment 2"))
  (tbtext "${COMMENT4}" (name "") (pos 109 32) (comment "Comment 3"))
  (line (name "") (start 26 8.5) (end 26 2))
)
"""


def build():
    # net -> sheets for global/local decision; also sanity-check pins.
    net_sheets = defaultdict(set)
    net_pins = defaultdict(list)
    for sh, parts in SHEETS.items():
        for p in parts:
            s = SYMBOLS[p.sym]
            nums = {q.num for q in s.pins()}
            missing = nums - set(p.nets)
            extra = set(p.nets) - nums
            assert not missing and not extra, (p.ref, missing, extra)
            for num, net in p.nets.items():
                if net:
                    net_sheets[net].add(sh)
                    net_pins[net].append((p.ref, num))
    lonely = [n for n, pins in net_pins.items() if len(pins) < 2]
    assert not lonely, f"nets with one pin: {lonely}"

    root_uuid = uid("root")
    sheet_uuid = {sh: uid("sheetblock", sh) for sh in SHEET_ORDER}
    used = sorted({p.sym for parts in SHEETS.values() for p in parts})

    # library file
    lib = ["(kicad_symbol_lib (version 20241209) (generator \"onion_gen\") (generator_version \"9.0\")"]
    for nm in sorted(SYMBOLS):
        lib.append(sym_lib_entry(SYMBOLS[nm], ""))
    for n in sorted(PWR_NETS):
        lib.append(power_lib(n))
    lib.append(")")
    (OUT / "lib").mkdir(exist_ok=True)
    (OUT / "lib" / "onion.kicad_sym").write_text("\n".join(lib) + "\n")

    pnets = sorted(PWR_NETS)
    lib_symbols = ("(lib_symbols " + " ".join(sym_lib_entry(SYMBOLS[n], f"{LIB}:") for n in used) + " " +
                   " ".join(power_lib(n, f"{LIB}:") for n in pnets) + ")")

    for page, sh in enumerate(SHEET_ORDER, start=2):
        drawing, paper = layout_sheet(sh, net_pins)
        items = []
        path = f"/{root_uuid}/{sheet_uuid[sh]}"
        for p, x, y, rot, fields in drawing.syms:
            s = SYMBOLS[p.sym]
            is_flag = s.kind == "flag"
            fmap = {n: (fx, fy, j, hd) for n, fx, fy, j, hd in fields}

            def prop(name, value, hide=False):
                fx, fy, j, hd = fmap.get(name, (x, y, None, True))
                return (f'(property "{name}" "{value}" (at {fmt(fx)} {fmt(fy)} {field_angle(rot)}) '
                        f'{font(hide=hide or hd or is_flag, justify=field_justify(rot, j))})')
            props = [prop("Reference", p.ref), prop("Value", p.value),
                     prop("Footprint", kicad_footprint(p), True), prop("Package", p.footprint, True), prop("Datasheet", "", True)]
            if p.mpn:
                props.append(prop("MPN", p.mpn, True))
            if p.note:
                props.append(prop("Note", p.note, True))
            pins = " ".join(f'(pin "{q.num}" (uuid "{uid(sh, p.ref, "pin", q.num)}"))' for q in s.pins())
            items.append(
                f'(symbol (lib_id "{LIB}:{p.sym}") (at {fmt(x)} {fmt(y)} {rot}) (unit 1) '
                f'(exclude_from_sim no) (in_bom {"no" if is_flag else "yes"}) (on_board {"no" if is_flag else "yes"}) '
                f'(dnp {"yes" if p.dnp else "no"}) (uuid "{uid(sh, p.ref)}") ' + " ".join(props) + " " + pins +
                f' (instances (project "{PROJECT}" (path "{path}" (reference "{p.ref}") (unit 1)))))')
        for k, (net, x, y, rot, (vx, vy), j) in enumerate(drawing.powers):
            ref = f"#PWR{page}{k:03d}"
            items.append(
                f'(symbol (lib_id "{LIB}:PWR_{net}") (at {fmt(x)} {fmt(y)} {rot}) (unit 1) (exclude_from_sim no) '
                f'(in_bom no) (on_board no) (dnp no) (uuid "{uid(sh, "pwr", str(k))}") '
                f'(property "Reference" "{ref}" (at {fmt(x)} {fmt(y)} 0) {font(hide=True)}) '
                f'(property "Value" "{net}" (at {fmt(vx)} {fmt(vy)} {field_angle(rot)}) {font(hide=net == "GND", justify=field_justify(rot, j))}) '
                f'(property "Footprint" "" (at {fmt(x)} {fmt(y)} 0) {font(hide=True)}) '
                f'(property "Datasheet" "" (at {fmt(x)} {fmt(y)} 0) {font(hide=True)}) '
                f'(pin "1" (uuid "{uid(sh, "pwrpin", str(k))}")) '
                f'(instances (project "{PROJECT}" (path "{path}" (reference "{ref}") (unit 1)))))')
        for k, (x1, y1, x2, y2) in enumerate(drawing.wires):
            items.append(f'(wire (pts (xy {fmt(x1)} {fmt(y1)}) (xy {fmt(x2)} {fmt(y2)})) '
                         f'(stroke (width 0) (type default)) (uuid "{uid(sh, "wire", str(k))}"))')
        for k, (x, y) in enumerate(drawing.juncs):
            items.append(f'(junction (at {fmt(x)} {fmt(y)}) (diameter 0) (color 0 0 0 0) (uuid "{uid(sh, "junc", str(k))}"))')
        for k, (x, y) in enumerate(drawing.ncs):
            items.append(f'(no_connect (at {fmt(x)} {fmt(y)}) (uuid "{uid(sh, "nc", str(k))}"))')
        for k, (net, x, y, ang) in enumerate(drawing.labels):
            lid = uid(sh, "lbl", str(k))
            just = {0: "left", 180: "right", 90: "left", 270: "right"}[ang]
            # Every net label is global: the routed board uses bare net names ("CELL_N", not
            # "/power/CELL_N"), and KiCad's schematic-parity check compares the names literally.
            if True or len(net_sheets[net]) > 1:
                items.append(
                    f'(global_label "{net}" (shape bidirectional) (at {fmt(x)} {fmt(y)} {ang}) '
                    f'(fields_autoplaced yes) (effects (font (size 1.27 1.27)) (justify {just})) (uuid "{lid}") '
                    f'(property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at {fmt(x)} {fmt(y)} 0) {font(hide=True)}))')
            else:
                items.append(f'(label "{net}" (at {fmt(x)} {fmt(y)} {ang}) (fields_autoplaced yes) '
                             f'(effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid "{lid}"))')
        for k, (x0, y0, x1, y1) in enumerate(drawing.boxes):
            items.append(f'(rectangle (start {fmt(x0)} {fmt(y0)}) (end {fmt(x1)} {fmt(y1)}) '
                         f'(stroke (width 0.3) (type dash) (color 72 72 160 1)) (fill (type none)) (uuid "{uid(sh, "box", str(k))}"))')
        for k, (t, x, y, sz, bold) in enumerate(drawing.texts):
            b = " (bold yes)" if bold else ""
            t = t.replace('"', "'")
            items.append(f'(text "{t}" (exclude_from_sim no) (at {fmt(x)} {fmt(y)} 0) '
                         f'(effects (font (size {sz} {sz}){b}) (justify left bottom)) (uuid "{uid(sh, "text", str(k))}"))')
        doc = (f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") '
               f'(uuid "{uid("sheetfile", sh)}") (paper "{paper}") '
               f'(title_block (title "Onion Ring v2: {SHEET_TITLES[sh]}") (rev "E3") (comment 1 "{REPO_URL}")) '
               f'{lib_symbols} ' + "\n".join(items) + ")")
        (OUT / f"{sh}.kicad_sch").write_text(doc + "\n")

    # root sheet with one block per sub-sheet
    blocks = []
    for i, sh in enumerate(SHEET_ORDER):
        x, y = 20 + (i % 2) * 132, 22 + (i // 2) * 72
        blocks.append(
            f'(sheet (at {x} {y}) (size 125 62) (fields_autoplaced yes) (stroke (width 0.1524) (type solid)) '
            f'(fill (color 0 0 0 0.0)) (uuid "{sheet_uuid[sh]}") '
            f'(property "Sheetname" "{sh}" (at {x} {y - 0.7} 0) (effects (font (size 1.27 1.27)) (justify left bottom))) '
            f'(property "Sheetfile" "{sh}.kicad_sch" (at {x} {y + 62.6} 0) (effects (font (size 1.27 1.27)) (justify left top))) '
            f'(instances (project "{PROJECT}" (path "/{root_uuid}" (page "{i + 2}")))))')
        blocks.append(f'(text "{SHEET_TITLES[sh]}" (exclude_from_sim no) (at {x + 62.5} {y + 31} 0) '
                      f'(effects (font (size 2.2 2.2) (bold yes))) (uuid "{uid("blocktext", sh)}"))')
    root = (f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") (uuid "{root_uuid}") '
            f'(paper "A4") (title_block (title "Onion Ring v2 core schematic") (rev "E3") (comment 1 "{REPO_URL}")) '
            f'(lib_symbols) ' + " ".join(blocks) +
            ' (sheet_instances (path "/" (page "1"))))')
    (OUT / f"{PROJECT}.kicad_sch").write_text(root + "\n")

    # Drawing sheet: the KiCad default without the date.
    (OUT / f"{PROJECT}.kicad_wks").write_text(DRAWING_SHEET)
    pro = OUT / f"{PROJECT}.kicad_pro"
    if not pro.exists():
        pro.write_text('{"meta": {"filename": "onion_ring.kicad_pro", "version": 1}, "schematic": {}}\n')
    txt = pro.read_text()
    key = f'"page_layout_descr_file": "{PROJECT}.kicad_wks"'
    if key not in txt:      # point the schematic at the drawing sheet, leave every other setting alone
        head, sep, tail = txt.partition('"schematic": {')
        assert sep, "no schematic section in the project file"
        pro.write_text(head + sep + "\n    " + key + ("," if tail.strip()[:1] != "}" else "") + tail)
    (OUT / "sym-lib-table").write_text(
        '(sym_lib_table (version 7) (lib (name "onion") (type "KiCad") (uri "${KIPRJMOD}/lib/onion.kicad_sym") '
        '(options "") (descr "Onion Ring parts generated from datasheet pin tables")))\n')

    n_parts = sum(1 for parts in SHEETS.values() for p in parts if SYMBOLS[p.sym].kind != "flag")
    print(f"wrote {len(SHEET_ORDER)} sheets, {n_parts} parts, {len(net_pins)} nets")


if __name__ == "__main__":
    build()
