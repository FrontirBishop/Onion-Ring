> **Status: simulation-verified, revision E3.** DRC, ERC and schematic parity at zero violations. The fabrication outputs are a design-review package: read the release checks in FAB_NOTES before ordering.

# Onion Ring E3 fabrication review

**Engineering review only. Hold production pending the checks below.** Use the supplied Gerbers and per-span Excellon data with the drawing. The Edge.Cuts Gerber controls the outline. Confirm the reduced two-layer regions separately because the KiCad stack describes the full six-layer construction.

## Process requirements

The supplier must confirm 50 µm copper and spacing, 75 µm laser drills on 150 µm pads, 100 µm buried and through drills on 200 µm pads, sequential lamination and filled via-in-pad. Dimensions are metric. Nominal 2 mil and 3 mil capabilities alone do not guarantee 50 µm and 75 µm respectively. Request review of finished annular rings, registration, coverlay openings, solder mask dams, etch compensation and the 0.325 mm CSP escape.

## Stack-up (253 um over islands and under the cell, 104 um in hinges)

| Layer | um | Material |
|---|---|---|
| F.Mask | 20 | LPI flex solder mask |
| F.Cu | 20 | 12 um foil + plating |
| dielectric 1 | 25 | adhesiveless polyimide (laser build-up) |
| In1.Cu | 12 | |
| dielectric 2 | 25 | no-flow bond ply, removed in hinges |
| In2.Cu | 12 | GND plane, flex core |
| dielectric 3 | 25 | adhesiveless polyimide flex core |
| In3.Cu | 12 | V1V8 / VSYS plane and hinge signals, flex core |
| dielectric 4 | 25 | no-flow bond ply, removed in hinges |
| In4.Cu | 12 | |
| dielectric 5 | 25 | adhesiveless polyimide (laser build-up) |
| B.Cu | 20 | 12 um foil + plating |
| B.Mask | 20 | LPI flex solder mask |

Five inter-island hinges (0.8 mm each) and the 0.4 mm transition to the cell carry only In2/In3 under PI coverlay
(12.5 um film + 15 um adhesive each side). The board layout enforces this with rule areas, and
`flex_check.py` fails if any copper other than In2/In3, or any via, sits in a hinge.

For the five full hinges, islands are flat chords, so each hinge takes the whole 23-30 degree bend of one island pitch
in 0.8 mm, a local radius of 1.5-2.0 mm. Only the thin core survives that (radius/thickness
14.6-19.4, IPC-2223 rule of thumb 10 for install-once double-sided flex; outer-copper strain
1.2-1.6 %). The six-layer strip under the cell bends at the full ring radius (ratio 34-46,
rule of thumb 20 for multilayer).

The final half hinge spans x = 27.20 to 27.60 mm. At 104 µm core plus coverlay thickness, the 10× minimum radius is 1.04 mm. Over 0.40 mm this allows about 22° of local rotation. Verify that the assembly shares the bend with the curved cell region. The full-pitch flex calculation does not verify this local angle.

Prior bend FEA (mech/fea_bend.py, CalculiX, plastic copper and solder), ring sizes 7, 9 and 13: with the
optics on the flat islands and nothing under the cell, the solder joints stay elastic at every size
(island photodiode 95th percentile plastic strain 0.000 %). The hinge-edge sweep (`--edge`) shows
the distance from a part to the hinge edge does not matter for 0402 parts (<= 0.008 % at 0.05 mm),
but a bare silicon CSP 2 mm or longer yields its joints (0.47 % at 2.0 mm, 0.59-0.81 % for the
3.1 mm nRF54LM20B); with underfill it drops to 0.013-0.067 %.

## Underfill (assembly)

Underfill (capillary epoxy, ~8 GPa, e.g. Henkel Loctite Eccobond UF 3810 or equivalent) under every
silicon part 1.9 mm or longer: **U1 U2 U3 U4 U5 U6 U7 U11**. Dispense after reflow and X-ray, cure
before the strip is bent into the ring. `checks/guide_check.py` rule F11 fails if a part that needs
it is missing from this list.

The cell tab lands (x 27.7-30.5) allow vias: the soldered nickel tabs stiffen that patch.

## Fabricator review checklist

- 6-layer polyimide HDI flex, 1+4+1, adhesiveless cores, no-flow bond ply, no FR4, no stiffener.
- Flex zones per drawing: In2/In3 only, outer layers and bond ply removed, PI coverlay both sides.
- Min track/gap 50/50 um all layers. Laser vias 0.075 mm drill / 0.15 mm pad F-In1 and In4-B plus 0.100/0.200 mm F-In1. Buried
  In1-In4 and through vias 0.10/0.20 mm.
- VIPPO (copper-filled, planar-capped) on every via in a pad, ball-grid and passive parts alike;
  copper-filled buried vias. The staggered interconnects have separate drill centers.
- Teardrops are drawn in the data (copper zones named "teardrop"); do not add or remove them.
- Fiducials FID1-FID4: 0.5 mm copper dot, 1.0 mm mask opening, keep-out 1.2 mm.
- ENIG. LPI flex mask both sides. Silkscreen not required.
- Install-once bend, radius 8.7-11.6 mm. IPC-6013 class 2, 100 % electrical test (IPC-D-356 included).
- Assembly review (0201, 0.325 mm-pitch CSP,
  underfill on U1 U2 U3 U4 U5 U6 U7 U11).

## Release gates (rev E3)

1. Done in E3: D32-D34 and D54 use Nexperia's SOD962 lands (0.20 x 0.28 mm at 0.40 mm) with no via in a land, and
   Nexperia's stencil apertures (0.256 x 0.256 mm, 0.16 mm apart). Stencil 0.10 mm or thinner, type 4 paste or finer.
2. Open: the W25Q64JW WLCSP body size is not published ("contact Winbond"). The ball pattern matches the datasheet.
3. Open: a human layout review.
4. Open: the fabricator's DFM report. The 37.5 um nominal annular ring on the 75 um laser vias is the item most likely
   to be refused; fabricators' public tables list via + 150 um pads.
5. Open: assembly house review of the back-side parts in the cell tab zone (U14, C52, C53, and from ECO-4 U15, Q12, R17, R18, C54, beside the dock pads).

## Changes in rev E3 that the fabricator and assembler must know

- U14 TLV73330PDQNR (X2SON-4, 1.0 x 1.0 x 0.4 mm, exposed pad) with C52 and C53 on the back of the cell tab zone;
  Q50 and D50 are removed.
- Temperature cut-off (ECO-4), all on the back of the cell tab zone: U15 ABLIC S-5844A55DB-A4T2U3 (HSNT-4(1010), 1.0 x 1.0 x 0.4 mm,
  land pattern ABLIC PL004-A-L-SD, heat-sink land soldered with 40 % paste), Q12 TI CSD13380F3 (0.73 x 0.64 x 0.36 mm LGA, land pattern
  TI SLPS593A section 7.2, 0.35 mm pad pitch), R17 1 M, R18 10 k, C54 100 nF (0201). The cell "-" tab land is now net CELL_T; it reaches
  the rest of the board only through Q12. Two through vias sit in the gap between the two tab lands: keep solder off them when the tabs are soldered.
  No underfill on U15 or Q12 (both under 2 mm). Do not cover U15 with thick adhesive: it has to follow the tab temperature.
  Seven parts now sit on the back directly under or beside the "+" tab land (U14, C52, C53, U15, R18, C54, Q12 and R17 under the gap).
  Soldering the nickel tabs with a normal iron can re-melt their joints through the 0.25 mm board: support the back on a flat
  heat-sinking fixture, use low-temperature solder (Sn42Bi58, 138 C) for the tabs, and keep the iron on a land under 3 s. Inspect the
  back-side parts again after the tabs are on.
- C9 is now 0.5 pF, C8 2.2 pF, and C60 depends on the ring size (1.2 pF size 10, 1.1 pF size 11, 0.9 pF size 12, 0.8 pF size 13) (antenna feed and return are separate nets, SHELL and SHELL_RET). L2, C7, C9, C60 and
  C8 must stay reworkable: no underfill or coating over them until the antenna is tuned.
- L11 is two pads for a hand-wound wire coil. Its path is on board layer Coil.L11 (User.1, drawing only) and in assembly/coil_winding.png; winding instruction in docs/rev-e3/coil-dock-mech.md. C22 is fitted after the coil is measured: 560 pF size 10, 510 pF sizes 11-12, 470 pF size 13 as start values. Keep the Coil.L11 path free of adhesive beads and labels on the finger side.
- M1 is a wire-leaded motor: the two M1 pads are hand-solder pads, "+" at (58.45, 0.65), "-" at (58.45, 6.35).

## Drill and assembly reconciliation

Rev E3 board: 173 front and 101 back laser vias with 75 µm holes, 39 front laser vias with 100 µm holes, 292 buried and 130 through vias with 100 µm holes (E2: 173 / 95 / 39 / 285 / 128). Keep each span separate. The minimum nominal radial ring is 37.5 µm before manufacturing tolerances.

Use the SMT position file for assembly review. The separate contacts file lists electrical interfaces and off-board items excluded from automatic placement. Four DNP resistors are omitted from both position lists. Verify paste apertures, rotation conventions, sourcing and component polarity before assembly. The BOM includes generic components without approved order codes.
