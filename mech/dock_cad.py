#!/usr/bin/env python3
"""Rev E3 charging dock, designed from scratch (CadQuery). One post per ring size.

What the ring gives the dock (board rev E3):
  - two contact pads on the finger side of the board, J50 +5 V at board (28.45, 6.1) and J51 GND at
    (29.85, 6.1): 1.2 mm pads, 1.4 mm apart around the ring, 2.6 mm off the band centre, sitting at
    the bottom of 0.85 mm deep wells in the inner resin;
  - the NFC winding (sim/e3/coil_design.md, lane_wire): 3 turns, 1.0 mm off the band centre on the
    same side as the pads, 0.6 mm outside the inner surface.
Dock:
  - post, outer diameter = ring inner diameter - 0.30 mm (slip fit), 9 mm tall, on a 30 x 30 x 6 base;
  - a 1.0 mm wide key rib on the post and a matching notch is NOT possible on a finished ring, so the
    ring is aligned by eye to a mark on the base and held by the two spring pins; the pins are the
    detent. Wrong way up or rotated: pins touch resin only, nothing connects (fail safe), and the
    NFC winding still faces the post winding (it spans 6 mm of the post height);
  - two radial bores for spring pins (1.0 mm barrel) at the pad positions, 1.4 mm apart;
  - a helical groove for the poller winding: 4 turns of 0.5 mm wire, 2 mm pitch, on a 7.8 mm radius
    for sizes 9 to 11 and 8.9 mm for sizes 12 and 13 (keeps the gap to the ring winding under 2.2 mm).
Electronics for the first build: Renesas PTX130W evaluation board driving the post winding, and a
bench supply (5.0 V, limit 50 mA) on the two pins. A dock circuit board is not part of the fab run.

    python3 mech/dock_cad.py [--out mech/out]     writes dock_size{9..13}.step and dock_fit.csv
"""
import argparse
import csv
import math
from pathlib import Path

import cadquery as cq

SIZES = {9: 18.9, 10: 19.8, 11: 20.6, 12: 21.4, 13: 22.2}
SLIP = 0.30
POST_H, BASE, BASE_T = 9.0, 30.0, 6.0
BAND_W = 8.0
PAD_OFF, PAD_PITCH, WELL = 2.6, 1.4, 0.85
PIN_D, PIN_TRAVEL = 1.0, 0.6
WIRE, TURNS, PITCH = 0.5, 4, 2.0


def dock(size):
    rid = SIZES[size]
    r_post = (rid - SLIP) / 2
    r_coil = 7.8 if size <= 11 else 8.9
    assert r_coil + WIRE / 2 + 0.4 <= r_post, (size, r_coil, r_post)       # 0.4 mm wall over the winding
    body = cq.Workplane("XY").box(BASE, BASE, BASE_T, centered=(True, True, False))
    body = body.faces(">Z").workplane().circle(r_post).extrude(POST_H)
    z_band = BASE_T + 0.5 + BAND_W / 2                                      # ring rests on a 0.5 mm step
    body = body.union(cq.Workplane("XY").workplane(offset=BASE_T).circle(r_post + 2.0).circle(r_post).extrude(0.5))
    # winding groove: 4 rings, 2 mm pitch, centred on the band (helix simplified to rings)
    for k in range(TURNS):
        z = z_band + (k - (TURNS - 1) / 2) * PITCH
        ring = cq.Workplane("XY").workplane(offset=z - WIRE / 2 - 0.05).circle(r_post + 0.01).circle(r_coil - WIRE / 2).extrude(WIRE + 0.1)
        body = body.cut(ring)
    # spring pin bores, radial, at the pad height, 1.4 mm apart on the ring's inner surface
    z_pad = z_band + PAD_OFF
    half = PAD_PITCH / 2 / (rid / 2)
    for a in (-half, half):
        bore = (cq.Workplane("YZ").workplane(offset=0).center(0, z_pad).circle(PIN_D / 2 + 0.03).extrude(r_post + 1)
                .rotate((0, 0, 0), (0, 0, 1), math.degrees(a)))
        body = body.cut(bore)
    info = dict(size=size, ring_id=rid, post_od=round(2 * r_post, 2), coil_radius=r_coil,
                gap_to_ring_winding=round(rid / 2 + 0.6 - r_coil, 2), wall_over_winding=round(r_post - r_coil - WIRE / 2, 2),
                pin_angle_deg=round(math.degrees(2 * half), 2), pin_reach_from_post=round(SLIP / 2 + WELL, 2),
                pin_height_over_base=round(z_pad - BASE_T, 2))
    return body, info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "out"))
    out = Path(ap.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for s in SIZES:
        body, info = dock(s)
        cq.exporters.export(body, str(out / f"dock_size{s}.step"))
        rows.append(info)
        print(info)
    with open(out / "dock_fit.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
