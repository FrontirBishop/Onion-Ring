#!/usr/bin/env bash
# Every check in the repo, one command, one summary. Anyone can re-run it and compare.
#
#   tools/run_all_checks.sh            # everything (about 10 minutes)
#   QUICK=1 tools/run_all_checks.sh    # skip BabbleSim, SPICE, FEA and the coil runs
#
# Needs: KiCad 9 (kicad-cli + pcbnew python), ngspice, node + Playwright, Python 3 with numpy/scipy,
# and for the firmware runs the Zephyr setup in firmware/README.md (ZEPHYR_BASE, BSIM_OUT_PATH).
# Writes check-results/summary.md.
#   ZVENV=/path/to/venv   Python venv with west, activated only for the firmware runs
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${OUT:-$ROOT/check-results}
mkdir -p "$OUT"
cd "$ROOT"
declare -a ROWS
fails=0
step() {  # step "name" "what it proves" command...
  local name=$1 what=$2; shift 2
  local t0=$(date +%s)
  echo "=== $name"
  if "$@" > "$OUT/$name.log" 2>&1; then r=PASS; else r=FAIL; fails=$((fails+1)); fi
  local dt=$(( $(date +%s) - t0 ))
  local last=$(grep -v '^\s*$' "$OUT/$name.log" | tail -1 | cut -c1-110 | tr '|' '/')
  ROWS+=("| $name | $what | $r | ${dt} s | $last |")
  echo "    $r ($dt s) $last"
}

erc() {
  kicad-cli sch erc --severity-all --format json -o "$OUT/erc.json" hardware/ring/onion_ring.kicad_sch >/dev/null
  python3 -c "
import json,sys; d=json.load(open('$OUT/erc.json')); n=sum(len(s['violations']) for s in d['sheets'])
print(f'ERC violations (errors and warnings): {n}'); sys.exit(n>0)"
}
netlist() {
  kicad-cli sch export netlist -o "$OUT/current.net" hardware/ring/onion_ring.kicad_sch >/dev/null &&
  kicad-cli sch export netlist --format kicadxml -o "$OUT/current.xml" hardware/ring/onion_ring.kicad_sch >/dev/null &&
  python3 hardware/ring/check_netlist.py "$OUT/current.net" &&
  python3 hardware/ring/checks/pad_groups.py "$OUT/current.xml" hardware/ring/onion_ring.kicad_pcb
}
drc() {
  kicad-cli pcb drc --severity-all --schematic-parity --format json -o "$OUT/drc.json" hardware/ring/onion_ring.kicad_pcb >/dev/null
  python3 -c "
import json,sys; d=json.load(open('$OUT/drc.json'))
v,u=len(d['violations']),len(d['unconnected_items']); p=len(d.get('schematic_parity',[]))
print(f'DRC violations (all severities) {v}, unconnected {u}, schematic parity issues {p}'); sys.exit(v+u+p>0)"
}
guide() { (cd hardware/ring && python3 checks/guide_check.py --pcb onion_ring.kicad_pcb --json "$OUT/guide.json" --md "$OUT/guide.md"); }
pi() { (cd hardware/ring && python3 checks/pi_check.py --pcb onion_ring.kicad_pcb --json "$OUT/pi.json" --md "$OUT/pi.md" | tail -1); }
pytests() { python3 -m pytest -q tests; }
webproto() { node app/web/test/proto.test.mjs; }
webe2e() { node app/web/test/e2e.mjs; }
zenv() { [ -n "${ZVENV:-}" ] && . "$ZVENV/bin/activate"; true; }
bsim() { (zenv; cd firmware && BUILD=/tmp/onion_bsim bash bsim/run_e2e.sh); }
faults() { (zenv; cd firmware && OUT=/tmp/onion_faults bash bsim/run_faults.sh) && cp /tmp/onion_faults/summary.md "$OUT/faults.md"; }
spice() { python3 sim/faults/spice_faults.py && cp sim/faults/results.md "$OUT/spice.md"; }
protmc() { python3 sim/faults/protection_mc.py; }
flex() { (cd hardware/ring && python3 checks/flex_check.py --pcb onion_ring.kicad_pcb --json "$OUT/flex.json"); }
si() { (cd hardware/ring && python3 checks/si_check.py --pcb onion_ring.kicad_pcb --json "$OUT/si.json"); }
coil3d() { python3 sim/charging/shell_3d.py && cp sim/charging/shell_3d_results.md "$OUT/coil3d.md"; }
thermal() { python3 sim/thermal/ring_thermal.py; }
fitcheck() { python3 mech/ring_cad.py; }
feashell() { python3 mech/fea_shell.py; }
feabend() { python3 mech/fea_bend.py; }
elmer() { python3 mech/thermal_elmer.py; }
# rev E3 studies and checks
coillane() { (cd hardware/ring && python3 coil_lane.py check onion_ring.kicad_pcb 2>/dev/null); }
powersafety() { python3 sim/e3/power_safety.py | tail -3; }
mechstack() { python3 sim/e3/mech_stack.py | tail -3; }
thermale3() { python3 sim/e3/thermal_e3.py | tail -3; }
cutoff() { python3 sim/e3/thermal_cutoff.py | tail -3; }
coilbuilt() { python3 sim/e3/coil_as_built.py | tail -3; }

step schematic_erc "schematic electrical rules, all severities" erc
step netlist "schematic matches the netlist the board was built from" netlist
step pcb_drc "board design rules, every net connected, board matches schematic" drc
step layout_guide "routing, return paths, RF, decoupling and flex layout" guide
step power_integrity "DC drop and current density on every supply path (22 cases)" pi
step flex_bend "stack-up, hinge and under-cell bend for ring sizes 6-13, hinge copper rules" flex
step signal_integrity "impedance, antenna feed return loss, crosstalk onto sensor and crystal nets" si
step thermal "charging (wound coil, wireless/wired/both) and stalled-motor temperatures, 3.2 mm band, sizes 10 and 13 (finite-volume model)" thermal
step unit_tests "protocol, HR algorithm, haptic table, store, power model (pytest)" pytests
step web_protocol "web app decodes exactly what the firmware encodes" webproto
step web_e2e "web app against the simulated ring in a real browser" webe2e
step protection_mc "battery protector trips on faults but never on the worst real load" protmc
step coil_lane "the hand-wound coil's wire path is clear of every part on the finger side" coillane
step power_safety "rev E3: battery, motor and charging margins over tolerance (reports the open sub-threshold gap)" powersafety
step mech_stack "rev E3: tolerance stack of cell, board and shell (Monte Carlo)" mechstack
if [ "${QUICK:-0}" != 1 ]; then
  step firmware_e2e "real firmware + phone over simulated Bluetooth (BabbleSim)" bsim
  step firmware_faults "5 injected faults: firmware must recover (BabbleSim)" faults
  step spice_faults "ESD, wrong charger, shorts, stall, brown-out (ngspice)" spice
  step ring_fit "board, cell, coil and motor fit inside the 3.2 mm shell, offered sizes 10-13, no 3D clashes (CadQuery)" fitcheck
  step shell_fea "titanium shell: 100 N pinch, edge squeeze, 1.5 m drop (CalculiX, sizes 10/13, 3.2 mm band)" feashell
  step bend_fea "solder and copper strain: optics on a flat island, hinges, nothing soldered under the cell (CalculiX)" feabend
  step thermal_3d "3D charging temperatures, wound coil, sizes 10/13, wireless and wired (Elmer)" elmer
  step thermal_e3 "rev E3: thermistor-to-cell offset, cold dock, resistive fault hot spot (simulation)" thermale3
  step thermal_cutoff "rev E3 ECO-4: temperature cut-off at the cell tab, what it covers and what it does not (simulation)" cutoff
  step coil_as_built "rev E3: wire coil on its real path with the board copper (FastHenry)" coilbuilt
fi

{
  echo "# Onion Ring v2 check run"
  echo
  echo "Commit $(git rev-parse --short HEAD), $(date -u '+%Y-%m-%d %H:%M UTC')"
  echo
  echo "| Check | What it proves | Result | Time | Last line |"
  echo "|---|---|---|---|---|"
  printf '%s\n' "${ROWS[@]}"
  echo
  echo "$fails check(s) failed. Logs: one file per check next to this summary."
} > "$OUT/summary.md"
cat "$OUT/summary.md"
exit $((fails > 0))
