#!/usr/bin/env python3
"""Read a KiCad 9 board file and write the geometry the render needs as JSON.

    python3 board_extract.py board.kicad_pcb board.json
No KiCad install needed: the file is parsed as an s-expression.
"""
import json
import math
import re
import sys

TOK = re.compile(r'"(?:\\.|[^"\\])*"|[()]|[^\s()]+')


def parse(text):
    stack, cur = [], []
    for t in TOK.findall(text):
        if t == "(":
            stack.append(cur)
            cur = []
        elif t == ")":
            done, cur = cur, stack.pop()
            cur.append(done)
        elif t[0] == '"':
            cur.append(t[1:-1])
        else:
            cur.append(t)
    return cur[0]


def kids(node, name):
    return [c for c in node if isinstance(c, list) and c and c[0] == name]


def kid(node, name):
    k = kids(node, name)
    return k[0] if k else None


def nums(node):
    return [float(v) for v in node[1:] if not isinstance(v, list) and re.match(r"^-?[\d.]+(e-?\d+)?$", v)]


def main(src, dst):
    root = parse(open(src).read())
    out = {"footprints": [], "segments": [], "vias": [], "fills": [], "edge": [], "arcs": []}
    for fp in kids(root, "footprint"):
        at = nums(kid(fp, "at"))
        props = {p[1]: p[2] for p in kids(fp, "property")}
        pads = []
        for p in kids(fp, "pad"):
            pat = nums(kid(p, "at"))
            rr = kid(p, "roundrect_rratio")
            pads.append(dict(n=p[1], kind=p[2], shape=p[3], x=pat[0], y=pat[1],
                             rot=pat[2] if len(pat) > 2 else 0.0, size=nums(kid(p, "size")),
                             layers=[v for v in kid(p, "layers")[1:]],
                             rr=float(rr[1]) if rr else 0.0,
                             net=(kid(p, "net") or [0, 0, ""])[2] if kid(p, "net") else ""))
        out["footprints"].append(dict(name=fp[1].split(":")[-1], ref=props.get("Reference", ""),
                                      value=props.get("Value", ""), x=at[0], y=at[1],
                                      rot=at[2] if len(at) > 2 else 0.0,
                                      layer=kid(fp, "layer")[1], pads=pads))
    for s in kids(root, "segment"):
        a, b = nums(kid(s, "start")), nums(kid(s, "end"))
        out["segments"].append(dict(a=a, b=b, w=float(kid(s, "width")[1]), layer=kid(s, "layer")[1]))
    for s in kids(root, "arc"):
        out["arcs"].append(dict(a=nums(kid(s, "start")), m=nums(kid(s, "mid")), b=nums(kid(s, "end")),
                                w=float(kid(s, "width")[1]), layer=kid(s, "layer")[1]))
    for v in kids(root, "via"):
        out["vias"].append(dict(p=nums(kid(v, "at")), size=float(kid(v, "size")[1]),
                                drill=float(kid(v, "drill")[1]), layers=kid(v, "layers")[1:]))
    for z in kids(root, "zone"):
        for f in kids(z, "filled_polygon"):
            pts = [nums(xy) for xy in kids(kid(f, "pts"), "xy")]
            out["fills"].append(dict(layer=kid(f, "layer")[1], pts=pts))
    for kind in ("gr_line", "gr_arc", "gr_poly", "gr_rect", "gr_circle"):
        for g in kids(root, kind):
            layer = kid(g, "layer")[1]
            e = dict(kind=kind, layer=layer)
            for key in ("start", "end", "mid", "center"):
                if kid(g, key):
                    e[key] = nums(kid(g, key))
            if kid(g, "pts"):
                e["pts"] = [nums(xy) for xy in kids(kid(g, "pts"), "xy")]
            out["edge"].append(e)
    json.dump(out, open(dst, "w"))
    print({k: len(v) for k, v in out.items()})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
