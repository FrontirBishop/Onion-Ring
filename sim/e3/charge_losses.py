#!/usr/bin/env python3
"""Heat sources in the ring while it charges, rev E3 (3.2 mm band, wound coil L11, ECO-4).

One place for the charging loss budget, used by sim/thermal/ring_thermal.py (2D), sim/e3/thermal_e3.py,
sim/e3/thermal_cutoff.py and mech/thermal_elmer.py (3D). Before 13 Dec 2026 those used the Dec 11
budget: the old two-turn printed coil (link efficiency 88 %, halved to 44 %), 27 mA into the cell and
the 2.55 mm layer stack. All three changed.

Wireless (PTX30W on the coil post, factory charge current 6 mA, +-50 % -> 9 mA worst case):
  - coil, board copper, cell foil and shell: the tank's circulating loss I^2 R at 3.5 V RMS across the
    winding, the antenna voltage that holds VDDC near its 4.8 V limiter level (sim/e3/coil_as_built.json,
    FastHenry, real wire path with board copper and cell, R includes their eddy loss and the shell's).
    All of it is put in the board layer (shell share 0). A FastHenry split run with the shell made
    non-conducting changed L from 229 to 384 nH and k from 0.16 to 0.43, so the shell's part of R
    cannot be separated; heat in the board sits nearer the cell and the finger, so 0 is the
    conservative choice for the cell and the inner face.
  - PTX30W: linear charger VDDC 4.8 V -> cell 3.0 V (worst headroom), rectifier at 85 %, its own core
    3 mA at VDDC (assumed; the datasheet gives no active figure), optional limiter shunt current.
  - cell I^2 R, aged cell 4 ohm.
Wired dock pads (nPM1304, 13.5 mA from 5.5 V pins into a 3.0 V cell): loss at the PMIC.
Every number not from a datasheet or a simulation in this repo is marked "assumed".

    python3 sim/e3/charge_losses.py      # prints the budget per size and mode
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
I_NFC, I_DOCK = 9e-3, 13.5e-3          # PTX30W 6 mA +50 % (datasheet tolerance <10 mA); firmware dock current
VDDC, V_CELL_MIN, V_DOCK = 4.8, 3.0, 5.5
RECT_EFF = 0.85                        # PTX30W "highly efficient active rectifier": 85 % assumed
PTX_CORE_A = 3e-3                      # assumed
R_CELL_AGED = 4.0                      # ohm, assumed aged cell (README section 5)


def _coil_row(size):
    rows = [r for r in json.loads((HERE / "coil_as_built.json").read_text())
            if r["model"] == "real path + board + cell"]
    have = sorted({r["size"] for r in rows})
    s = min(have, key=lambda h: (abs(h - size), -h))
    return next(r for r in rows if r["size"] == s)


def shell_fraction(size):
    """Share of the ring-side coil loss put in the titanium shell (see the module note: 0, conservative)."""
    return 0.0


def nfc(size, i_chg=I_NFC, v_cell=V_CELL_MIN, limiter_a=0.0, link_scale=1.0):
    """W per source for wireless charging. link_scale multiplies the coil loss (sensitivity)."""
    row = _coil_row(size)
    p_link = row["coil_loss_at_3V5_mW"] * 1e-3 * link_scale
    fs = shell_fraction(size)
    p_lin = i_chg * (VDDC - v_cell)
    p_core = PTX_CORE_A * VDDC
    p_rect = (i_chg + PTX_CORE_A) * VDDC * (1 / RECT_EFF - 1)
    p_lim = limiter_a * VDDC
    return dict(ptx=p_lin + p_core + p_rect + p_lim, coil=p_link * (1 - fs), shell=p_link * fs,
                cell=i_chg ** 2 * R_CELL_AGED, pmic=0.0,
                info=dict(size=size, coil_row_size=row["size"], eta_link_best=row["eta_max"],
                          coil_mA_rms=row["I_at_3V5_mA"], shell_frac=fs, i_chg=i_chg))


def dock(size, i_chg=I_DOCK, v_cell=V_CELL_MIN):
    return dict(ptx=0.0, coil=0.0, shell=0.0, pmic=i_chg * (V_DOCK - v_cell), cell=i_chg ** 2 * R_CELL_AGED,
                info=dict(size=size, i_chg=i_chg))


def both(size, **kw):
    a, b = nfc(size, **kw), dock(size)
    out = {k: a[k] + b[k] for k in ("ptx", "coil", "shell", "pmic")}
    i = a["info"]["i_chg"] + b["info"]["i_chg"]
    out["cell"] = i ** 2 * R_CELL_AGED
    out["info"] = dict(a["info"], i_chg=i)
    return out


def total(s):
    return sum(v for k, v in s.items() if k != "info")


if __name__ == "__main__":
    for size in (10, 13):
        for name, f in (("nfc", nfc), ("dock", dock), ("both", both)):
            s = f(size)
            print(f"size {size} {name:5s} " + ", ".join(f"{k} {v * 1e3:.1f} mW" for k, v in s.items() if k != "info")
                  + f", total {total(s) * 1e3:.1f} mW")
