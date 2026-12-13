# Onion Ring web app

This is the companion app. It is a static page with no build step and no dependencies. It talks to the ring over Web Bluetooth, which works in Chrome and Edge on desktop and Android.

Features:
- Live heart rate, with the ring drawing pulsing at the reported beat interval.
- Battery profile selection.
- Halo light colour.
- Syncing the day's minute records. The app checks the record count and CRC, then frees the ring's memory.
- A 24-hour view: resting heart rate, night HRV, sleep, steps and peak heart rate, with hover read-outs and a table view.

## Try it without a ring

    pip install websockets
    python3 -m sim.ring.ws_ring                  # simulated ring on ws://127.0.0.1:8765
    python3 -m http.server 8080 -d app/web       # then open http://127.0.0.1:8080/?sim
    # click "Try the simulated ring"

The simulated ring is `sim/ring/ws_ring.py`. It behaves like the firmware's Bluetooth side:
- It validates commands with the firmware's own parser, `ring_cmd_parse`.
- It produces heart rate with the firmware's own C estimator, `ring_hr.c`, running on synthetic PPG with known ground truth.
- It answers in protocol v1 through `protocol/onion_proto.py`.

`js/sim-bluetooth.js` presents the simulated ring as `navigator.bluetooth`, so `js/ring.js` runs the same Web Bluetooth code path either way.

## Tests

    node app/web/test/proto.test.mjs     # js/proto.js against the Python reference protocol
    node app/web/test/e2e.mjs            # headless Chromium against the simulated ring

The e2e test checks:
- Connecting.
- The clock being set.
- Streamed heart rate against ground truth (MAE <= 5 bpm).
- Profile and halo commands reaching the ring.
- A full sync of 1,440 minutes with count and CRC verified.
- The ring freeing its memory after the acknowledgement.
- No page errors.

## Not yet covered

- Pairing UI: the browser's own chooser and pairing prompt handle bonding.
- ECG, PPG waveform and gesture views. The firmware does not stream those yet.
- Offline storage of synced days (IndexedDB).
- A bridge to the BabbleSim firmware itself. The simulated ring mirrors that firmware's behaviour but is not the firmware binary.
