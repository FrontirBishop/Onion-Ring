# Rev E3 antenna feed and return (openEMS, simulation only)

Run: `LD_LIBRARY_PATH=/opt/openEMS/lib /opt/openEMS/venv/bin/python sim/e3/antenna_e3.py`. Pass mark: -15 dB total, band average.

| Case | Zin at 2.44 GHz ohm | Radiation eff. dB | Total with first-guess values (C60 1.0 pF, C9 0.8 pF) dB | Worst S11 dB | Best total dB | Best values |
|---|---|---|---|---|---|---|
| e2_model_size9 | 8.9 +36.9j | -10.9 | -11.4 | -6.2 | -11.2 | C60 1.1 pF shunt, C9 1.0 pF series |
| e3_eco3_size9 | 2.8 +40.3j | -9.2 | -10.7 | -3.7 | -9.8 | C60 1.2 pF shunt, C9 0.5 pF series |
| e2_board_no_return_size9 | 120.5 +158.4j | -10.5 | -70.7 | -0.0 | -65.1 | C9 29.8 pF (no value rescues it) |
| e3_eco3_size13 | 3.8 +50.3j | -8.9 | -12.2 | -2.3 | -9.8 | C60 0.9 pF shunt, C9 0.4 pF series |
| e3_eco3_size9_tand0.005 | 2.2 +40.7j | -7.9 | -9.8 | -3.0 | -8.9 | C60 1.2 pF shunt, C9 0.5 pF series |

## One capacitor pair for all sizes (`sim/e3/antenna_common.py`)

Fitted values: C60 0.9 pF shunt at the feed, C9 0.7 pF series.

| Case | Total dB | Worst in-band S11 dB |
|---|---|---|
| e3_eco3_size13 | -11.0 | -3.5 |
| e3_eco3_size9 | -11.0 | -2.6 |

With both parts off by +-0.05 pF the total stays between -10.4 and -11.6 dB.

## Reading

- `e2_model_size9` reproduces the earlier E2 result (-11 dB), which assumed a feed and a separate
  return that the routed E2 board did not have.
- `e2_board_no_return_size9` is the E2 board as routed: 22 pF at the feed node. The exact figure
  depends on the assumed 0.2 nH via inductance (it series-resonates with 22 pF near 2.4 GHz); with
  an ideal capacitor it is still worse than -40 dB. The E2 radio would not have worked.
- ECO-3 with the real contact positions is inside the -15 dB limit at sizes 9 and 13 by about 4 dB.
  A low-loss resin gains about 1 dB.

## Limits of the model

- Metals are perfect conductors, the two spring contacts are ideal. The feed-point resistance is
  only about 3 ohm, so each 1 ohm of contact or titanium resistance costs roughly 1 dB or more.
- The return is a direct post. On the board it is C8 (2.2 pF) in series with about 2 nH of trace,
  chosen to resonate near 2.44 GHz. C8 is a tuning part.
- The match is narrow (worst in-band S11 about -3 dB with one pair for all sizes).
- One finger phantom, no hand, no dock. The bench measurement decides.

## 3.2 mm band (decided 12 Dec 2026), `sim/e3/antenna_band32.py`

Same model with the shell 0.2 mm further out, fitted pair C60 0.9 pF and C9 0.7 pF.

| Case | Zin at 2.44 GHz ohm | Radiation eff. dB | Total with fitted values dB | Worst S11 dB | Best total dB | Best values |
|---|---|---|---|---|---|---|
| size 10 | 3.2 +40.3j | -7.4 | -9.1 | -3.6 | -8.0 | C60 1.2 pF shunt, C9 0.4 pF series |
| size 13 | 2.2 +51.5j | -6.4 | -10.4 | -2.1 | -7.9 | C60 0.9 pF shunt, C9 0.4 pF series |

The thicker band improves the radiation efficiency by 2 to 2.5 dB. The fitted values stay; the
per-size best values show there are about 1 to 2.5 dB to gain by tuning on the bench.

## Retuned per size on the existing pads (`sim/e3/antenna_per_size.py`)

Rings are built per size, so C60 may differ by size; C9 is the same for all. Chosen for the best worst
case with both parts off by +-0.05 pF.

| Size | C60 pF | C9 pF | Total dB | Worst in-band S11 dB | Total, worst +-0.05 pF corner dB |
|---|---|---|---|---|---|
| 10 | 1.2 | 0.5 | -8.1 | -4.4 | -8.7 |
| 11 | 1.1 | 0.5 | -9.3 | -4.1 | -10.1 |
| 12 | 0.9 | 0.5 | -8.6 | -3.8 | -9.4 |
| 13 | 0.8 | 0.5 | -8.4 | -3.3 | -8.9 |

Sizes 11 and 12 are field runs of their own (`antenna_band32_mid.py`); the values interpolated earlier turned out to be the best ones. Against the -15 dB limit the worst corner (size 11, -10.1 dB) leaves about 5 dB. C9 0.4 pF gives 0.1 to 0.5 dB more at nominal but is
more sensitive to its tolerance. Only capacitors can go on these pads: an inductor at C60 would short
the shell (the ECG electrode) to ground at DC.
