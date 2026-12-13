# Ring antenna simulation (openEMS)

`ring_antenna.py` models the titanium shell as an inverted-F antenna over the flex
ground band on a three-layer finger phantom; `match.py` designs the two-part match and
scores total efficiency across the BLE band. Results from 10 December 2026 are in
`results/` (text summary plus the S11/Zin sweep for each run).

| Case | Radiation efficiency | Total after match (band avg) |
| --- | --- | --- |
| Free space, lossless resin (solver check) | -0.6 dB | |
| Free space, resin tan d 0.02 | -7.4 dB | |
| Finger, short 15 deg, tan d 0.02 (chosen) | -10.6 dB | -11.0 dB, C8 1.0 pF shunt, C9 0.8 pF series |
| Finger, short 30 / 60 / 100 deg, tan d 0.02 | -10.7 / -10.6 / -10.5 dB | -11.1 / -11.0 / -11.0 dB |
| Finger, short 15 deg, tan d 0.005 | -9.2 dB | -9.9 dB |

Pass is -15 dB total. The tissue absorbs most of the power; the short position only
changes the impedance, so it is picked for practical match values.

Set up openEMS from source (about 15 minutes on 4 cores):

```
sudo apt-get install build-essential cmake git libhdf5-dev libvtk9-dev libboost-all-dev \
  libcgal-dev libtinyxml-dev qtbase5-dev libvtk9-qt-dev python3-dev cython3 python3-h5py
git clone --recursive https://github.com/thliebig/openEMS-Project.git && cd openEMS-Project
./update_openEMS.sh /opt/openEMS --python
LD_LIBRARY_PATH=/opt/openEMS/lib /opt/openEMS/venv/bin/python sim/antenna/ring_antenna.py --phi 15
python3 sim/antenna/match.py /tmp/ring_antenna/finger_phi15_tand0.02/sweep.npz -10.6
```

Each run is about 2.5 million cells and 2 to 4 minutes on 4 cores.
