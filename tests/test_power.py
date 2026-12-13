"""Battery level estimate and charge supervision (firmware/lib/ring_power.c, rev E3)."""
import pytest

from firmware.lib import ringlib

pytestmark = pytest.mark.skipif(not ringlib.available(), reason="no C compiler")
ALLOWED, NO_TEMP, COLD, HOT, OVERVOLT, TIMEOUT, CONFIG = range(7)
UNKNOWN = -32768


def L():
    return ringlib.lib()


def decide(t=250, mv=3900, minutes=0, cfg=1, was=1):
    return L().ring_charge_decide(t, mv, minutes, cfg, was)


def test_soc_table_is_monotonic_and_bounded():
    soc = [L().ring_soc_from_mv(mv) for mv in range(2500, 4500, 10)]
    assert soc[0] == 0 and soc[-1] == 100
    assert all(b >= a for a, b in zip(soc, soc[1:]))
    assert L().ring_soc_from_mv(3800) == 40 and L().ring_soc_from_mv(3450) == 5


def test_charge_window_with_hysteresis():
    assert decide(t=100) == ALLOWED and decide(t=99) == COLD
    assert decide(t=450) == ALLOWED and decide(t=451) == HOT
    # once stopped, 2 K of margin before charging resumes
    assert decide(t=110, was=0) == COLD and decide(t=120, was=0) == ALLOWED
    assert decide(t=440, was=0) == HOT and decide(t=430, was=0) == ALLOWED


def test_charge_refused_without_a_plausible_temperature():
    assert decide(t=UNKNOWN) == NO_TEMP
    assert decide(t=-500) == NO_TEMP and decide(t=1200) == NO_TEMP     # open or shorted thermistor


def test_charge_stops_on_overvoltage_timeout_and_config_mismatch():
    assert decide(mv=4401) == OVERVOLT and decide(mv=4400) == ALLOWED
    assert decide(minutes=241) == TIMEOUT and decide(minutes=240) == ALLOWED
    assert decide(cfg=0) == CONFIG


def test_overtemp_alarm():
    lib = L()
    none = -32768
    # off the dock: a finger never makes the skin sensor read 42 C
    assert lib.ring_overtemp(3700, 370, 0, 0) == 0
    assert lib.ring_overtemp(4199, 479, 0, 0) == 0
    assert lib.ring_overtemp(4200, 300, 0, 0) == 1
    assert lib.ring_overtemp(3500, 480, 0, 0) == 1
    # hysteresis: stays on until 3 K under the limit
    assert lib.ring_overtemp(4000, 300, 0, 1) == 1
    assert lib.ring_overtemp(3899, 300, 0, 1) == 0
    # on the dock charging heat is normal up to 55 C
    assert lib.ring_overtemp(4800, 480, 1, 0) == 0
    assert lib.ring_overtemp(5500, 300, 1, 0) == 1
    assert lib.ring_overtemp(3000, 550, 1, 0) == 1
    # missing or absurd readings do not raise it
    assert lib.ring_overtemp(none, none, 0, 0) == 0
    assert lib.ring_overtemp(20000, 300, 0, 0) == 0
    assert lib.ring_overtemp(none, 1200, 0, 0) == 0


def test_optical_duty_by_profile():
    run = L().ring_ppg_should_run
    assert all(run(0, t, 0) for t in range(0, 1300, 7))                 # every beat
    assert sum(run(1, t, 0) for t in range(3000)) == 600                # balanced: 60 s in 300 s
    assert sum(run(2, t, 0) for t in range(3000)) == 300                # endurance: 60 s in 600 s
    assert all(run(2, t, 1) for t in range(0, 1300, 7))                 # live stream keeps it on
    assert run(1, 0, 0) == 1 and run(1, 59, 0) == 1 and run(1, 60, 0) == 0 and run(1, 300, 0) == 1
