# 3D models

`add_3d.py` assigns these to the board.

## From the official KiCad 3D library (`kicad/`)

These are the standard JEDEC/EIA outlines, the same models KiCad ships:

| Model | Parts |
|---|---|
| C_0201 / C_0402 / C_0603 | capacitors |
| R_0201 | resistors and NTCs |
| L_0201 / L_0603 | inductors and the ferrite bead |
| LGA-12 2x2 | LIS2DUX12 |
| Bosch LGA-14 3x2.5 | BMI323 |
| WSON-6 1.5x1.5 | BQ29704 |
| Crystal SMD 2016 | 32 MHz crystal |

## Built here from the datasheet outline

Each of these has a body at the datasheet outline and height. The ball-grid parts get solder balls at the real pad positions, and the optical parts get a clear lens.

No public vendor model was found for any of them:

| Part | Package | Where the official model is |
|---|---|---|
| nRF54LM20B | CSP61 | Not published. A Nordic DevZone request for the CSP61 package files was still open in Dec 2026. |
| nPM1304 | CSP | nordicsemi.com (Cloudflare check; needs a browser) |
| AS7058A | WLCSP / LGA | ams-osram.com product page, CAD data (login) |
| SFH 7016, SFH 2704 | | ams-osram.com product page, CAD data (login) |
| MAX30208 | | analog.com, SamacSys / Ultra Librarian (login) |
| W25Q64JWBYIQ | WLCSP-12 | Winbond, via SamacSys (login) |
| PTX30W, SLG59M1558V | | renesas.com, Ultra Librarian or SamacSys (login) |
| CSD17483F4 | FemtoFET | ti.com, Ultra Librarian (login) |
| APGF1012GBRC-07 | | Kingbright, SamacSys (login) |
| 0201 TVS (SOD962) and 0201 Schottky | | Nexperia, product page |
| 32.768 kHz crystal | 2012 | vendor-specific |

To use a vendor STEP, drop it in this folder and point that footprint at it in `add_3d.py`. Each vendor model has its own origin, so check the offset and rotation in KiCad's 3D viewer.
