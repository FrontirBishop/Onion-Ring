# Firmware fault-injection results

| Scenario | Fault | Phone checks | Ring recovery log | Result |
|---|---|---|---|---|
| S11 | Off the dock from 15 s, skin sensor reads 44 C from 20 to 70 s (hot spot): warn, try to trip the protector, clear afterwards | PASS: 0 check(s) failed (25 ok) | all 4 expected messages | PASS |
| S6 | Battery thermistor reads 47.5 C from 20 to 40 s on the dock, then the ring leaves the dock at 60 s | PASS: 0 check(s) failed (25 ok) | all 3 expected messages | PASS |

0 scenario(s) failed
