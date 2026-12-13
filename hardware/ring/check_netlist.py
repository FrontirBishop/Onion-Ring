#!/usr/bin/env python3
"""Check that the KiCad netlist matches the connectivity the generator intended.

Run after gen_schematic.py:
  kicad-cli sch export netlist -o hardware/ring/onion_ring.net hardware/ring/onion_ring.kicad_sch
  python3 hardware/ring/check_netlist.py
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_schematic as g  # noqa: E402


def parse_netlist(path: Path) -> dict:
    txt = path.read_text()
    nets = {}
    for block in re.split(r"\n\s*\(net ", txt)[1:]:
        name = re.search(r'\(name "([^"]+)"\)', block).group(1).split("/")[-1]
        nodes = set(re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', block))
        nets.setdefault(name, set()).update(nodes)
    return nets


def main() -> int:
    got = parse_netlist(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "onion_ring.net")
    want = {}
    for parts in g.SHEETS.values():
        for p in parts:
            if p.ref.startswith("#"):
                continue
            for num, net in p.nets.items():
                if net:
                    want.setdefault(net, set()).add((p.ref, num))
    bad = 0
    for net, nodes in sorted(want.items()):
        if got.get(net) != nodes:
            bad += 1
            print(f"MISMATCH {net}: {sorted(nodes ^ got.get(net, set()))}")
    stray = [n for n, nodes in got.items() if n not in want and len(nodes) > 1]
    for n in stray:
        bad += 1
        print(f"UNEXPECTED NET {n}: {sorted(got[n])}")
    print(f"{len(want)} nets checked, {bad} problems")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
