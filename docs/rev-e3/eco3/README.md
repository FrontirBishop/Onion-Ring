# ECO-3: antenna feed and return on separate nets

## What was wrong in E2

One net, SHELL, joined all of these:

- AE1, the feed spring contact to the titanium shell, at (1.2, 0.9)
- E2, the second shell contact (outer ECG electrode), at (2.4, 6.1)
- C9 (0.8 pF series from the radio match), C8 (1.0 pF to ground)
- C60 (22 pF to ground), placed 0.9 mm from AE1
- L12 (47 nH to the ECG input)

The antenna simulation behind E2 (`sim/antenna/ring_antenna.py`) assumed an
inverted-F: feed at one contact, and a separate short to ground 15 degrees
round the ring through C60. On the board the "short" capacitor was on the
feed node itself. 22 pF at 2.44 GHz is 3 ohm, so the feed was shunted to
ground at the feed point, and the second contact was just a second tap of the
same node through a 5 mm, 50 um trace. The E2 design review flagged the C8 branch
and the two impedance results as unexplained. This is the explanation.

## Change

No part added, removed or moved. Net split and three values.

| Net | Members after ECO-3 |
|---|---|
| SHELL (feed) | AE1, C9 pin 2, C60 pin 1 |
| SHELL_RET (return, new) | E2, C8 pin 1, L12 pin 1 |

| Part | E2 | E3 | Role |
|---|---|---|---|
| C60 | 22 pF | 1.0 pF C0G | shunt matching capacitor at the feed |
| C9 | 0.8 pF | 0.8 pF C0G | series match and DC block |
| C8 | 1.0 pF | 2.2 pF C0G | return from the second shell contact to ground. DC open, so the shell stays the ECG electrode through L12 |

Copper: five F.Cu segments of the old SHELL trace between the two contacts
and their teardrops are deleted; the remaining copper at the E2 contact, C8
and L12 moves to SHELL_RET.

The ECG path is unchanged in function: shell, E2 contact, L12, ELEC_OUT.
AE1 is now DC-isolated from everything (C9 and C60 are capacitors), which is
what the bring-up procedure checks.

The same commit aligns two part values with the coil study, with no copper
change: C22 680 pF to 330 pF, and the L11 description.

## Checks on the board after the change (KiCad 9.0.9)

| Check | Result | File |
|---|---|---|
| DRC, zones refilled, all severities, schematic parity | 0 violations, 0 unconnected, 0 parity | `drc.json` |
| ERC | 0 | `erc.json` |
| Netlist rules | 93 nets, 0 problems | `netlist.log` |
| Schematic nets against board pads | 0 differences | `pad_groups.log` |
| Layout rules | 37 of 37 | `guide.log` |
| Power integrity | 21 of 21 | `pi.log` |
| Signal integrity | pass | `si.log` |
| Flex | pass | `flex.log` |

## Field simulation

`sim/e3/antenna_e3.py` (openEMS). Results and limits of the model are in
`sim/e3/antenna_e3.md`. The capacitor values above are start values. The
match must be tuned on the bench before potting (`../first-power.md` step 8).
