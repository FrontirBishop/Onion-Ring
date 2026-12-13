# Rev E3: charging coil, dock and mechanical fit

Everything here is simulation or published vendor data. Nothing was measured.

## 1. Charging coil

Finding: the E2 board has no charging coil. COIL_A and COIL_B end at the two L11 pads; the two
circumferential turns the E2 models assumed are not in the artwork, and the strip does not close on
itself. The radial stack has no room for a separate flex coil plus ferrite.

Options simulated (`sim/e3/coil_design.py`, FastHenry, grade 5 shell with both side lips):

| Option | Result |
|---|---|
| Wire in the 0.2 mm gap beside a shell lip | Does not work: Q 4 to 5, k 0.02 to 0.03. The lip is a closed titanium ring next to the winding. |
| Wire on the finger side of the board, ideal circle, board copper left out (first study) | 341 to 401 nH, Q about 53, k 0.26 to 0.17. Too optimistic, see below. |
| The same 3 turns on the real path, with the board copper and the cell (`sim/e3/coil_as_built.py`) | Works: 229 to 260 nH, Q about 18, k 0.16 (size 10) to 0.11 (size 13; 0.15 with the 8.9 mm dock post), best link efficiency 60 to 65 %. |

What changed between the two rows (size 10): the real path has to leave the lane in three places and
runs near the titanium lip there (Q 50 to 34, k 0.22 to 0.17); the board planes 0.2 mm under the wire
carry image currents (L 371 to 230 nH, Q 34 to 18). The cell foil changes nothing measurable. A finer
mesh of the board copper gives the same numbers (229 and 232 nH). Renesas asks for 200 to 300 nH on
the listener side, so 3 turns stay.

The wire path is defined once, in `hardware/ring/coil_lane.py`, checked against every part on the
finger side of the routed board, and drawn on the board layer `Coil.L11` (User.1, drawing only, no
copper changed). Winding drawing: `coil_winding.png` in this folder.

Build instruction for the first rings:

1. Wire: 0.15 mm enamelled copper, 3 turns. "Flat" = 3 wires side by side (0.45 x 0.15 mm), "stacked"
   = 2 wires with the third on top (0.30 x 0.30 mm).
2. Path, in board millimetres on the finger side, starting at x 27.4:
   - x 27.4 to 54.5 at y 4.63 to 4.60, flat: past the dock pads and beside the electrodes E1 and E3
     (0.07 mm from their edge).
   - x 54.5 to 57.5 over to the edge lane y 6.80, stacked, then across the gap to the board start.
   - x 0 to 4.35 at y 6.80, stacked: outside TP5, D33 and the inductor L1. The lane y 4.3 to 4.8 is
     blocked here by TP2, L1, TP3 and C3. The debug pads stay free.
   - x 4.35 to 5.15 back to y 4.60, then flat to x 13.3.
   - x 13.3 to 18.4 round U5 on the edge side at y 6.60, flat.
   - x 18.4 to 26.37 at y 4.60 to 4.63, stacked: between the LEDs D31/D30 and the photodiodes
     PD3/PD2 (0.13 to 0.17 mm each side).
   - x 26.37 to 27.4 flat, over the TVS D32. D32 is 0.30 mm high; with the wire on top that is 0.45 mm
     of the 0.75 mm inner layer. It is the only part the wire crosses.
3. Leads: both ends leave at x 27.4, go round the board edge at the hinge x 27.2 to 27.6 (no parts
   there on either side), then on the shell side at y 5.14 between D34 and Q11 to the L11 pads
   (24.8, 4.75) and (25.5, 4.75). The edge wrap needs 0.15 mm of the 0.20 mm gap between board and
   shell lip: check it in the dry fit.
4. Tack with UV adhesive before potting. Keep the wire flat on the board: the inductance depends on
   the distance to the board copper.
5. Tuning: C20 and C21 stay 0 ohm (parallel match, as Renesas recommends below 50 mA). C22 for
   resonance at 14.0 MHz (Renesas: tune the listener high): 560 pF at size 10, 510 pF at sizes 11
   and 12, 470 pF at size 13 (C0G, 2 %, 50 V, 0402). These assume 8 to 20 pF of chip and track
   capacitance (not measured) and give 13.6 to 14.4 MHz over those tolerances.
6. Measure L, Q and the resonance with a network analyser before fitting C22 and before potting. If
   the board copper acts less than the solid sheet in the model, L is higher (up to 370 nH) and C22
   comes down towards 330 pF. Renesas' flow needs this measurement anyway.
7. Check optical crosstalk after winding: the wire runs in the gap between emitters and photodiodes.

Limits: at 3.5 V RMS across the winding the coil current is 150 to 180 mA and the coil loss about
30 mW; the PTX30W allows 300 mA RMS at its RF input. The PTX30W charge current stays at its factory
default (6 mA +-50 %). Charging through the two dock pads does not depend on the coil at all.

## 2. Dock (`mech/dock_cad.py`, STEP files in `mech/out/`)

- One post per ring size, post diameter = ring inner diameter - 0.30 mm, with a groove for the
  poller winding: 4 turns of 0.5 mm wire at 2 mm pitch, radius 7.8 mm (sizes 9 to 11) or 8.9 mm
  (12 and 13; not yet simulated at that radius).
- Two spring pins, 1.4 mm apart, reach 1.0 mm from the post into the resin wells over the dock pads
  J50 (+5 V) and J51 (GND). The ring must be put on with the pads at the pins; any other position
  connects nothing.
- Electronics for the first build: a Renesas PTX130W evaluation board on the post winding, and a
  bench supply (5.0 V, 50 mA limit) on the pins. A dock circuit board is not in this fab run.
- Open: wells in the resin over the pads (sealing, corrosion on skin), pin part choice, foreign
  object detection, dock surface temperature.

## 3. Mechanical fit (`mech/ring_cad.py`, `sim/e3/mech_stack.py`)

- The motor has wire leads (INEED specification), so its position is set by the shell, not by the
  board. The assembly drawing places it at x 61.3 mm (0.3 mm beyond the E2 position); the E2
  position overlapped the cell end by 0.1 mm.
- This board (64 mm strip) fits ring sizes 9 to 13 with the 27 mAh cell. Sizes 7 and 8 need a
  shorter board and are not served by this fab run.
- Nominal fit at size 9 leaves 83 um around the ring and 37 um through the band. With assumed part
  tolerances the 3.0 mm band takes the 27 mAh cell in only 41 % of builds (12 % once the cell
  swells). A 3.2 mm band fits 100 % fresh and 97 % with swelling at size 10 and larger.
  The board does not depend on band thickness.
- Decided on 12 Dec 2026: 3.2 mm band, 27 mAh cell, prototype sizes 10 and larger, grade 5
  shell. CAD (`mech/ring_cad.py`), the coil study and the antenna check now use 3.2 mm. Nominal
  radial reserve is 237 um (was 37 um) and the arc reserve at size 10 is 2.9 mm.
- Public cell data (Grepow product table): GRP1607030 27 mAh, 4.35 V, 1C, 1.6 x 7 x 30.5 mm;
  GRP1507025 19 mAh, 4.35 V, 3C, 1.5 x 7 x 25.27 mm; minimum inner arc radius 8.0 mm.
  Thickness tolerance, swelling, impedance and temperature limits are not public.
