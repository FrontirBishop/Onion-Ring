# Firmware fault-injection results

| Scenario | Fault | Phone checks | Ring recovery log | Result |
|---|---|---|---|---|
| S1 | Bus glitches: accelerometer NAKs 30-40 s, skin sensor NAKs 90-110 s, one 100 ms AFE SPI failure at 70 s | PASS: 0 check(s) failed (25 ok) | all 6 expected messages | PASS |
| S2 | Optical front end silent for 3 s (80-83 s): driver must restart it and heart rate must come back | PASS: 0 check(s) failed (25 ok) | all 2 expected messages | PASS |
| S3 | Shell temperature sensor dead from boot: ring must boot, report it in GET_INFO, and keep everything else working | PASS: 0 check(s) failed (26 ok) | all 2 expected messages | PASS |
| S4 | Bluetooth link dropped at 25 kB of a 51 kB firmware update: phone reconnects and resumes from the ring's offset | PASS: 0 check(s) failed (30 ok) | all 1 expected messages | PASS |
| S5 | One bit flipped in the firmware image during upload: ring must detect it and refuse to install | PASS: 0 check(s) failed (25 ok) | all 1 expected messages | PASS |
| S6 | Battery thermistor reads 47.5 C from 20 to 40 s on the dock, then the ring leaves the dock at 60 s | PASS: 0 check(s) failed (25 ok) | all 3 expected messages | PASS |
| S7 | Cell at 3.45 V: a haptic alert must be refused (motor start could trip the protector or reset the ring) | PASS: 0 check(s) failed (25 ok) | all 1 expected messages | PASS |
| S8 | Battery thermistor open from 20 to 40 s, then the charge-current register reads back wrong from 50 s | PASS: 0 check(s) failed (25 ok) | all 2 expected messages | PASS |
| S9 | Cell reads 4.42 V on the dock from 20 s (charger or gauge fault): charging must stop | PASS: 0 check(s) failed (25 ok) | all 1 expected messages | PASS |
| S10 | PMIC stops answering from 1.5 s: no battery reading, so the charger stays as is and haptics are refused | PASS: 0 check(s) failed (25 ok) | all 2 expected messages | PASS |
| S11 | Off the dock from 15 s, skin sensor reads 44 C from 20 to 70 s (hot spot): warn, try to trip the protector, clear afterwards | PASS: 0 check(s) failed (25 ok) | all 4 expected messages | PASS |
| S12 | Phone starts scanning 70 s after the ring boots: ring must be on 2 s advertising with the optics paused by the balanced profile, then connect and restart the optics for the live stream | PASS: 0 check(s) failed (25 ok) | all 4 expected messages | PASS |

0 scenario(s) failed
