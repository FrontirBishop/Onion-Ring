# Firmware fault-injection results

| Scenario | Fault | Phone checks | Ring recovery log | Result |
|---|---|---|---|---|
| S6 | Battery thermistor reads 47.5 C from 20 to 40 s on the dock, then the ring leaves the dock at 60 s | PASS: 0 check(s) failed (25 ok) | all 3 expected messages | PASS |
| S7 | Cell at 3.45 V: a haptic alert must be refused (motor start could trip the protector or reset the ring) | PASS: 0 check(s) failed (25 ok) | all 1 expected messages | PASS |
| S8 | Battery thermistor open from 20 to 40 s, then the charge-current register reads back wrong from 50 s | PASS: 0 check(s) failed (25 ok) | all 2 expected messages | PASS |
| S9 | Cell reads 4.42 V on the dock from 20 s (charger or gauge fault): charging must stop | PASS: 0 check(s) failed (25 ok) | all 1 expected messages | PASS |
| S10 | PMIC stops answering from 1.5 s: no battery reading, so the charger stays as is and haptics are refused | PASS: 0 check(s) failed (25 ok) | all 2 expected messages | PASS |

0 scenario(s) failed
