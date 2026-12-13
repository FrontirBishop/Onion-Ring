"""Compare schematic and PCB pin groups without relying on sheet-local net names."""
import argparse
from collections import defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

import pcbnew


def compare(xml_path, board_path):
    groups = {}
    for net in ET.parse(xml_path).findall("./nets/net"):
        pins = frozenset((p.attrib["ref"], p.attrib["pin"]) for p in net.findall("node"))
        if pins:
            groups[pins] = net.attrib["name"]

    board = pcbnew.LoadBoard(str(board_path))
    copper = defaultdict(set)
    pads = set()
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            pin = fp.GetReference(), pad.GetNumber()
            pads.add(pin)
            if pad.GetNetname():
                copper[pad.GetNetname()].add(pin)
    actual = {frozenset(pins): name for name, pins in copper.items()}
    failures = []
    for pins, name in groups.items():
        if pins - pads:
            failures.append(f"Missing pads on {name} {sorted(pins - pads)}")
        elif len(pins) > 1 and pins not in actual:
            failures.append(f"Schematic group differs on {name} {sorted(pins)}")
    for pins, name in actual.items():
        if pins not in groups:
            failures.append(f"Unexpected board group on {name} {sorted(pins)}")
    for error in failures:
        print(error)
    print(f"{sum(len(p) > 1 for p in groups)} multi-pin schematic nets, "
          f"{len(actual)} named PCB nets, {len(failures)} differences")
    return bool(failures) or not groups or not actual


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml", type=Path, help="KiCad schematic netlist exported with --format kicadxml")
    parser.add_argument("pcb", type=Path)
    args = parser.parse_args()
    raise SystemExit(compare(args.xml, args.pcb))
