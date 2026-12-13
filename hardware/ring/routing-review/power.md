| Scenario | Net | Worst drop | Limit | Over-current pieces | Result |
|---|---|---|---|---|---|
| Cell to PMIC, motor start + system | VBAT | 17.2 mV | 30 mV | 0 | PASS |
| NFC charger to cell | VBAT | 3.1 mV | 20 mV | 0 | PASS |
| PTX30W VDBAT to load switch | PTX_VDBAT | 3.9 mV | 20 mV | 0 | PASS |
| Cell negative to protection FET | CELL_N | 3.8 mV | 20 mV | 0 | PASS |
| Between protection FETs | PROT_D | 0.9 mV | 20 mV | 0 | PASS |
| VSYS: motor + LED A pulse + halo | VSYS | 16.3 mV | 60 mV | 0 | PASS |
| VSYS: LED B pulse | VSYS | 14.4 mV | 60 mV | 0 | PASS |
| V1V8 rail, all loads at peak | V1V8 | 2.8 mV | 36 mV | 0 | PASS |
| IMU switched rail | V_IMU | 0.3 mV | 18 mV | 0 | PASS |
| Dock input | VBUS_DOCK | 25.4 mV | 100 mV | 0 | PASS |
| Buck switch node | PMIC_SW1 | 0.8 mV | 20 mV | 0 | PASS |
| Motor low side | MOTOR_DRV | 44.2 mV | 50 mV | 0 | PASS |
| NFC coil lead A | COIL_A | 13.9 mV | 30 mV | 0 | PASS |
| NFC coil lead B | COIL_B | 13.3 mV | 30 mV | 0 | PASS |
| GND return | GND | 8.7 mV | 30 mV | 0 | PASS |
| LED cathode LEDA_G_K | LEDA_G_K | 7.1 mV | 99.3 mV | 0 | PASS |
| LED cathode LEDA_R_K | LEDA_R_K | 5.8 mV | 99.3 mV | 0 | PASS |
| LED cathode LEDA_IR_K | LEDA_IR_K | 5.1 mV | 99.3 mV | 0 | PASS |
| LED cathode LEDB_G_K | LEDB_G_K | 8.8 mV | 104.1 mV | 0 | PASS |
| LED cathode LEDB_R_K | LEDB_R_K | 7.5 mV | 104.1 mV | 0 | PASS |
| LED cathode LEDB_IR_K | LEDB_IR_K | 7.9 mV | 104.1 mV | 0 | PASS |
