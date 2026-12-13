# Rev E3 firmware evidence

| Check | Command | Result |
|---|---|---|
| Host tests | `python3 -m pytest -q tests` | 60 passed, 1 xfailed (before: 52 passed, 1 xfailed) |
| BabbleSim end to end | `firmware/bsim/run_e2e.sh` | PASS, 0 checks failed; charger enabled after checks, halo off for the motor (`e2e_power_lines.txt`) |
| BabbleSim faults S6 to S10 | `firmware/bsim/run_faults.sh S6 S7 S8 S9 S10` | 5 of 5 pass (`faults_S6_S10.md`) |
| Over-temperature alarm S11, S6 again | `firmware/bsim/run_faults.sh S11 S6` | 2 of 2 pass (`faults_S11_S6.md`) |
| Slow advertising + profile duty cycle S12 | `firmware/bsim/run_faults.sh S12` | pass (`faults_S12.md`) |
| Target build | `west build -b nrf54lm20dk/nrf54lm20b/cpuapp firmware/ring` | builds (`target_build_size.txt`) |

Simulated only. `docs/rev-e2/results/haptic_test.py` from the E2 review tested the old PWM
soft-start table and is historical: the motor is no longer PWM driven (see `../eco1/README.md`).
