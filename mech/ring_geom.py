"""Shared gmsh geometry of the assembled ring for the FEA (CalculiX) and thermal (Elmer) runs.

Radial build, inside out, same numbers as mech/ring_cad.py: resin window from the finger to the
board, the board (0.253 mm, 7 mm wide), a potted parts layer with the cell over its arc, and the
titanium shell (0.30 mm outer wall, 0.30 mm side lips that close the band at the finger).
Every region is a separate physical volume, meshed conformally (shared nodes = bonded).
"""
import math
import sys
from pathlib import Path

import gmsh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mech"))
import ring_cad as RC  # noqa: E402

PTX_X = (19.0, 21.0)
PMIC_X = (15.0, 17.2)
MOTOR_X = (RC.MOTOR_C - RC.MOTOR_D / 2, RC.MOTOR_C + RC.MOTOR_D / 2)   # 58.3 to 64.3 mm along the strip


_PARTS = None


def radii(size, cell="GRP1607030"):
    global _PARTS
    if _PARTS is None:
        _PARTS = RC.parts(ROOT / "hardware/ring/onion_ring.kicad_pcb")
    return RC.layout(size, _PARTS, cell)


def sector(r0, r1, z0, z1, a0, a1):
    """Annular sector volume, angles in rad."""
    occ = gmsh.model.occ
    full = abs(a1 - a0 - 2 * math.pi) < 1e-9
    ang = 2 * math.pi if full else a1 - a0
    o = occ.addCylinder(0, 0, z0, 0, 0, z1 - z0, r1, angle=ang)
    i = occ.addCylinder(0, 0, z0, 0, 0, z1 - z0, r0, angle=ang)
    v, _ = occ.cut([(3, o)], [(3, i)])
    if not full and a0:
        occ.rotate(v, 0, 0, 0, 0, 0, 1, a0)
    return v


def build(L, lc=0.25, lc_thin=None):
    """Create the model in the current gmsh session. Returns {name: [volume tags]}."""
    occ = gmsh.model.occ
    R = L["R_in"]
    hw, lip = RC.BAND_W / 2, RC.LIP_T
    r_b0, r_b1, r_s0 = L["r_b0"], L["r_b1"], L["r_s0"]
    c = RC.CELLS[L["cell"]]
    rm = L["r_mid"]
    a = lambda x: x / rm                                        # strip x (mm) -> angle
    two = 2 * math.pi
    pieces = {
        "shell": sector(r_s0, r_s0 + RC.SHELL_T, -hw, hw, 0, two)
        + sector(R, r_s0, -hw, -hw + lip, 0, two) + sector(R, r_s0, hw - lip, hw, 0, two),
        "window": sector(R, r_b0, -hw + lip, hw - lip, 0, two),
        "board_ptx": sector(r_b0, r_b1, -RC.STRIP_W / 2, RC.STRIP_W / 2, a(PTX_X[0]), a(PTX_X[1])),
        "board_pmic": sector(r_b0, r_b1, -RC.STRIP_W / 2, RC.STRIP_W / 2, a(PMIC_X[0]), a(PMIC_X[1])),
        "board": sector(r_b0, r_b1, -RC.STRIP_W / 2, RC.STRIP_W / 2, a(PTX_X[1]), a(RC.BOARD_END))
        + sector(r_b0, r_b1, -RC.STRIP_W / 2, RC.STRIP_W / 2, a(PMIC_X[1]), a(PTX_X[0]))
        + sector(r_b0, r_b1, -RC.STRIP_W / 2, RC.STRIP_W / 2, 0, a(PMIC_X[0])),
        # cell bonded straight to the board and the shell (the 30 um adhesive and the 37 um spare
        # would be slivers far thinner than any element)
        "cell": sector(r_b1, r_s0, -c["W"] / 2, c["W"] / 2, a(RC.CELL_X0), a(RC.CELL_X0 + c["L"])),
        "motor": sector(R + 0.3, R + 0.3 + RC.MOTOR_T, -3.0, 3.0, a(MOTOR_X[0]), a(MOTOR_X[1])),
    }
    # potting fills everything else inside the shell
    fill = sector(r_b0, r_s0, -hw + lip, hw - lip, 0, two)
    tools = [t for k in ("board_ptx", "board_pmic", "board", "cell", "motor") for t in pieces[k]]
    fill_cut, _ = occ.cut(fill, tools, removeTool=False)
    pieces["fill"] = fill_cut
    allv = [t for v in pieces.values() for t in v]
    out, mp = occ.fragment(allv, [])
    occ.synchronize()
    groups = {}
    for (name, vols), children in zip([(k, v) for k, v in pieces.items() for _ in v], mp):
        groups.setdefault(name, set()).update(t for d, t in children if d == 3)
    # a fragment child can appear under two parents (overlap); keep the first owner
    seen = set()
    for name in ["shell", "window", "board_ptx", "board_pmic", "board", "cell", "motor", "fill"]:
        groups[name] = sorted(groups[name] - seen)
        seen |= set(groups[name])
    for i, (name, tags) in enumerate(groups.items(), start=1):
        gmsh.model.addPhysicalGroup(3, tags, i, name=name)
    gmsh.option.setNumber("Mesh.MeshSizeMax", lc)
    gmsh.option.setNumber("Mesh.MeshSizeMin", lc_thin or lc / 4)
    gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 24)
    return groups
