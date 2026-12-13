# Onion Ring E2 routing verification

**Ready for fabricator review. Hold the build until the release gates in [FAB_NOTES.md](../FAB_NOTES.md) are closed.** The [review archive](../fab/onion_ring_fab.zip) was exported from the [board](../onion_ring.kicad_pcb) in this revision. Keep the board with its matching KiCad project, sheets and local libraries. The saved KiCad files are authoritative. The original placement and schematic generators will overwrite manual work.

![Six copper layers](../layers.png)

## Results with KiCad 9.0.2

| Check | first routed E2 | E2 review revision |
|---|---|---|
| [Power](power.md) | 13/21 | 21/21, no modeled trace or via overloads |
| [Layout](guide.md) | 35/37 | 37/37 |
| G2 reference gaps | 5.70 mm | 0.00 mm sampled |
| G4 signal transitions lacking returns | 26/175 | 0/175 |
| [All-severity DRC](drc.txt) | 308 board warnings and 328 parity warnings | 0 violations, 0 opens, 0 parity issues |
| [ERC](erc.txt) and [schematic pin groups](connectivity.txt) | 92 multi-pin nets | Clean ERC and all 92 groups matched |
| [Signal integrity](si.txt) | Pass | Pass, SPI skew 4 ps, modeled RF feed return loss 27.8 dB |
| [Flex](flex.txt) and [thermal](thermal.txt) | Pass | Pass within model scope |

The original project limits and electrical checker sources are unchanged. Clearing and refilling all zones on a separate copy reproduced clean DRC, 37/37 and identical [power results](pi.json). All 126 footprint positions, orientations, sides, pad sizes, pad centers and connected pin assignments match first routed E2. The 58 additional net names identify individually unconnected schematic pins. Global labels align schematic and PCB names. The local footprint library records the actual lands used on the board. It does not establish manufacturer approval.

## Copper changes

- Widened VBAT, VSYS, PROT_D, motor, dock, coil and ground paths and moved neighboring traces and vias. Motor return has the smallest remaining relative voltage margin at 44.2 mV of 50 mV. Measure motor start, LED pulses and charging on a prototype.
- Rerouted signals at the optical hinge, moved a VSYS segment off In3, added grounded reference copper and stitching, and restored copper between clock and interrupt paths. The guide samples geometry and uses its existing antipad, hatch and slow-net allowances. It cannot verify AC return impedance across every power-to-ground transition.
- Replaced coincident via stacks with staggered transitions or single through vias. Removed floating copper and dangling stubs. Minimum track and zone fill settings are 50 µm. The 998 retained teardrops use the available joint clearance.
- Synchronized the four schematic DNP settings on R12, R13, R34 and R35. Checked the 720 plated holes by span against Excellon files. The review archive excludes the old STEP files and renders. Those historical files, DSN/SES and repository-wide reports are obsolete.

## Limits of this review

Obtain the flex vendor's written stack, registration, laser drill, fill, mask and coverlay review. Confirm D32–D34 and D54 lands and U7 body dimensions before tooling. Verify local curvature at the 0.40 mm cell transition separately. The flex calculation uses the five full 0.8 mm hinges for its angle model. The thermal model reuses the existing shell-loss simulation. It does not resolve trace hot spots. The RF estimate covers the feed alone. Validate assembled antenna tuning, charging, skin temperature and mechanical fit on hardware.

## Repeat from hardware/ring

Use KiCad 9, its Python bindings, NumPy and SciPy. Leave RING_OUT and routing overrides unset.

```sh
kicad-cli sch erc --severity-all --exit-code-violations -o /tmp/ring-erc.txt onion_ring.kicad_sch
kicad-cli sch export netlist --format kicadxml -o /tmp/ring.xml onion_ring.kicad_sch
python3 checks/pad_groups.py /tmp/ring.xml onion_ring.kicad_pcb
python3 check_netlist.py
kicad-cli pcb drc --severity-all --all-track-errors --schematic-parity --exit-code-violations -o /tmp/ring-drc.txt onion_ring.kicad_pcb
python3 checks/guide_check.py --pcb onion_ring.kicad_pcb
python3 checks/pi_check.py --pcb onion_ring.kicad_pcb
python3 checks/si_check.py --pcb onion_ring.kicad_pcb
python3 checks/flex_check.py --pcb onion_ring.kicad_pcb
python3 ../../sim/thermal/ring_thermal.py
```
