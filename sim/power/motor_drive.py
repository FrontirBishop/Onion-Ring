"""Coin-motor drive vs the nPM1304 VSYS budget (pre-layout check 10).

nPM1304 datasheet: VSYS delivers at most 100 mA DC from the battery, and the battery
discharge limiter (IBATLIM, ~210 mA typ, Nordic DevZone) resets the PMIC through POF
if the load pulls VSYS below VSYS_POF (2.7 V default). The INEED C0620BLDCL27 coin
motor is rated 3.0 V and draws 80-150 mA, on a 27 mAh cell.

Circuit modelled: cell OCV + source resistance (cell, protector FETs, PMIC BATFET)
feeding the VSYS capacitors; the motor from VSYS through a low-side NMOS with a
Schottky flyback to VSYS; a fixed system load. The motor is a DC machine with
back-EMF and a viscous load (eccentric mass).

Assumptions (not from a datasheet; check on the first board): motor R 20 ohm, L 100 uH,
run current 70 mA at 3.0 V, 12000 rpm, mechanical time constant 50 ms; cell + path
resistance 2 ohm; effective VSYS capacitance 16 uF after DC-bias derating.

Drive strategies compared:
  direct      gate high for the whole alert
  pwm         25 kHz PWM, duty set so the average motor voltage is 3.0 V
  pwm_soft    same, with the duty ramped from 0 over T_RAMP (soft start)
  firmware    duty from the firmware's own table, ring_haptic_duty() in
              firmware/lib/ring_haptic.c, updated every RING_HAPTIC_STEP_MS
              (tap at full strength)
Pass: 1 ms average battery current <= 100 mA and VSYS min > 2.9 V (200 mV above POF).
"""
import numpy as np

R_M, L_M = 20.0, 100e-6
I_RUN, V_RATED, W_RATED, TAU_M = 0.070, 3.0, 12000 * 2 * np.pi / 60, 0.050
KE = (V_RATED - I_RUN * R_M) / W_RATED
B = KE * I_RUN / W_RATED
J = TAU_M * (B + KE ** 2 / R_M)
R_SRC, C_SYS, I_SYS = 2.0, 16e-6, 3e-3
F_PWM, T_SIM, DT = 25e3, 0.35, 0.25e-6
VF_D, POF = 0.3, 2.7
T_RAMP = 0.150  # soft-start ramp; firmware uses the same value


def run(ocv, mode):
    n = int(T_SIM / DT)
    fw = None
    if mode == "firmware":
        import pathlib
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
        from firmware.lib import ringlib
        L = ringlib.lib()
        step = 5
        fw = [L.ring_haptic_duty(1, 255, ms, int(ocv * 1000)) / 1000.0
              for ms in range(0, int(T_SIM * 1000) + step, step)]
    v, i, w = ocv - I_SYS * R_SRC, 0.0, 0.0
    i_bat = np.empty(n)
    vmin = v
    duty_target = min(1.0, V_RATED / ocv)
    for k in range(n):
        t = k * DT
        if mode == "direct":
            on = True
        else:
            if fw is not None:
                d = fw[int(t * 1000) // 5]
            else:
                d = duty_target if mode == "pwm" else duty_target * min(1.0, t / T_RAMP)
            on = (t * F_PWM) % 1.0 < d
        e = KE * w
        if on:
            di = (v - e - i * R_M) / L_M
            i_load = i
        else:
            # freewheel through the Schottky back to VSYS: motor sees -(VF) and returns current to VSYS
            di = (-VF_D - e - i * R_M) / L_M if i > 0 else 0.0
            i_load = 0.0
        i = max(0.0, i + di * DT)
        w += (KE * i - B * w) / J * DT
        ib = (ocv - v) / R_SRC
        v += (ib - I_SYS - i_load) / C_SYS * DT
        i_bat[k] = ib
        vmin = min(vmin, v)
    win = int(1e-3 / DT)
    avg = i_bat[: n // win * win].reshape(-1, win).mean(axis=1)
    return avg.max() * 1e3, i_bat.max() * 1e3, vmin, w / W_RATED


def main():
    print("Coin motor on VSYS (pass: 1 ms avg <= 100 mA, VSYS min > 2.9 V)")
    print(f"{'cell OCV':>8} {'drive':>9} {'1ms avg mA':>11} {'peak mA':>8} {'VSYS min':>9} {'speed':>6}  verdict")
    for ocv in (4.30, 3.70, 3.50):
        for mode in ("direct", "pwm", "pwm_soft", "firmware"):
            a, p, vmin, spd = run(ocv, mode)
            ok = a <= 100 and vmin > POF + 0.2
            print(f"{ocv:8.2f} {mode:>9} {a:11.1f} {p:8.1f} {vmin:9.2f} {spd:6.0%}  {'PASS' if ok else 'FAIL'}")


if __name__ == "__main__":
    main()
