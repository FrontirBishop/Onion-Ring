# ECO-2: stencil apertures for the SOD962 TVS diodes (D32, D33, D34, D54)

Source: Nexperia SOD962 / SOD962-2 package information, reflow soldering footprint (2021/2022), and
AN11046 rev 3 fig. 12. Vendor-published, not measured.

| Item | Nexperia | Board E2 / ECO-1 | After ECO-2 |
|---|---|---|---|
| Lands | 0.20 x 0.28 mm on 0.40 mm centres, NSMD | same (E2 review fix) | unchanged |
| Microvia in land | not allowed | none (E2 review fix) | unchanged |
| Stencil aperture | 0.256 x 0.256 mm, 0.16 mm gap | 0.20 x 0.28 (same as land) | 0.256 x 0.256, centres +-0.208 mm |
| Stencil | 0.1 mm or thinner, type 4 paste or finer | not stated | added to assembly notes |

Area ratio at 0.1 mm stencil: old 0.20 x 0.28 aperture = 0.58 (below Nexperia's 0.62 target), new 0.64.

Copper, mask, nets and placement do not change. The library footprint `onion:TVS` carries the same apertures.

Result on KiCad 9.0.9, zones refilled, all severities, schematic parity on: 0 violations,
0 unconnected, 0 parity (`drc_kicad909.json`); `checks/guide_check.py` 37 of 37.

Not changed: `gen_pcb.py` still builds TVS pads as generic chip parts. The board in the repo is
the hand-finished routed E2 board plus the ECO edits, not a fresh generator run.
