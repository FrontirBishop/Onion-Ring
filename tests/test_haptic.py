"""Coin-motor on/off schedule and start gate (firmware/lib/ring_haptic.c, rev E3)."""
import pytest

from firmware.lib import ringlib

pytestmark = pytest.mark.skipif(not ringlib.available(), reason="no C compiler")
OK, PATTERN, NO_READING, LOW, COLD, BUDGET = range(6)
UNKNOWN = -32768


def L():
    return ringlib.lib()


def test_lengths_and_on_time():
    assert [L().ring_haptic_length_ms(p) for p in (0, 1, 2, 3, 9)] == [0, 300, 650, 800, 0]
    assert [L().ring_haptic_on_ms(p) for p in (0, 1, 2, 3, 9)] == [0, 300, 500, 800, 0]


def test_schedule_is_on_off_only():
    on = [L().ring_haptic_on(2, t) for t in range(0, 700, 5)]
    assert set(on) == {0, 1}
    assert on[0] == 1 and on[49] == 1 and on[50] == 0          # 0-250 on
    assert on[79] == 0 and on[80] == 1 and on[129] == 1 and on[130] == 0   # 400-650 on
    assert sum(on) * 5 == L().ring_haptic_on_ms(2)


def test_start_window_covers_the_motor_response_time_of_every_segment():
    # INEED: response time 190 ms maximum; loads are held off for 200 ms after each switch-on
    assert all(L().ring_haptic_starting(3, t) for t in range(0, 200, 5))
    assert not L().ring_haptic_starting(3, 200)
    assert L().ring_haptic_starting(2, 400) and L().ring_haptic_starting(2, 595)
    assert not L().ring_haptic_starting(2, 300)                # gap: motor off, nothing held


def test_gate_needs_a_fresh_reading():
    assert L().ring_haptic_check(1, 3900, 0, 250, 0) == OK
    assert L().ring_haptic_check(1, 0, 0, 250, 0) == NO_READING
    assert L().ring_haptic_check(1, 3900, 5001, 250, 0) == NO_READING
    assert L().ring_haptic_check(9, 3900, 0, 250, 0) == PATTERN


def test_gate_voltage_and_cold():
    assert L().ring_haptic_check(1, 3699, 0, 250, 0) == LOW
    assert L().ring_haptic_check(1, 3700, 0, 250, 0) == OK
    assert L().ring_haptic_check(1, 3899, 0, 99, 0) == COLD     # below 10 C the gate is 3.90 V
    assert L().ring_haptic_check(1, 3900, 0, 99, 0) == OK
    assert L().ring_haptic_check(1, 3899, 0, UNKNOWN, 0) == COLD   # no thermistor reading = cold
    assert L().ring_haptic_check(1, 3899, 0, 100, 0) == OK


def test_on_time_budget():
    # 2 s of motor per 10 s: two long alerts fit, the third is refused
    assert L().ring_haptic_check(3, 4000, 0, 250, 0) == OK
    assert L().ring_haptic_check(3, 4000, 0, 250, 800) == OK
    assert L().ring_haptic_check(3, 4000, 0, 250, 1600) == BUDGET
    assert L().ring_haptic_check(1, 4000, 0, 250, 1700) == OK
