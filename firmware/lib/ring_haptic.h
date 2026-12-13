/* Coin-motor alerts for rev E3 hardware.
 *
 * M1 (INEED C0620BLDCL27) is a brushless motor with its own driver IC. It runs from U14, a 3.0 V
 * regulator on the cell, and firmware only switches the regulator on and off (MOTOR_ON, P1.06).
 * There is no PWM and no strength control: chopping the supply of the motor's IC is not allowed.
 *
 * The motor may draw 150 mA for up to 190 ms each time it starts. That is close to the lowest
 * current at which the battery protector can trip (sim/e3/power_safety.md), and it pulls a weak
 * or cold cell down towards the PMIC's power-fail level. So a pattern is only started when a
 * fresh battery reading allows it, other large loads are held off while the motor starts, and
 * the total on-time is budgeted. Host-testable: no Zephyr dependency. */
#ifndef RING_HAPTIC_H
#define RING_HAPTIC_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RING_HAPTIC_STEP_MS       5      /* scheduler period */
#define RING_HAPTIC_START_MS      200    /* motor start: 190 ms maximum response time + margin */
#define RING_HAPTIC_MIN_MV        3700   /* rested cell voltage below which the motor is not started (aged 4 ohm cell keeps VSYS >= 2.9 V, sim/faults F7/F8) */
#define RING_HAPTIC_MIN_COLD_MV   3900   /* same, when the cell is colder than RING_HAPTIC_COLD_DC */
#define RING_HAPTIC_COLD_DC       100    /* 10.0 C, in 0.1 C */
#define RING_HAPTIC_MAX_AGE_MS    5000   /* the battery reading must be newer than this */
#define RING_HAPTIC_BUDGET_MS     2000   /* motor on-time allowed per RING_HAPTIC_WINDOW_MS */
#define RING_HAPTIC_WINDOW_MS     10000
#define RING_HAPTIC_TEMP_UNKNOWN  INT16_MIN

enum ring_haptic_pattern { RING_HAPTIC_TAP = 1, RING_HAPTIC_DOUBLE = 2, RING_HAPTIC_LONG = 3 };

enum ring_haptic_deny {
	RING_HAPTIC_OK = 0,
	RING_HAPTIC_DENY_PATTERN,   /* unknown pattern */
	RING_HAPTIC_DENY_NO_READING,/* no battery reading, or older than RING_HAPTIC_MAX_AGE_MS */
	RING_HAPTIC_DENY_LOW,       /* cell voltage under the gate */
	RING_HAPTIC_DENY_COLD,      /* cold cell and voltage under the cold gate, or temperature unknown and under it */
	RING_HAPTIC_DENY_BUDGET,    /* on-time budget used up: cool-down */
};

/* Total length of a pattern in ms, 0 for an unknown pattern. */
uint32_t ring_haptic_length_ms(uint8_t pattern);
/* Motor on-time of a pattern in ms. */
uint32_t ring_haptic_on_ms(uint8_t pattern);
/* 1 if the motor is on at t_ms into the pattern. */
uint8_t ring_haptic_on(uint8_t pattern, uint32_t t_ms);
/* 1 while the motor is starting (first RING_HAPTIC_START_MS of every on-segment): the halo and
 * other loads above a few mA must be off during this time. */
uint8_t ring_haptic_starting(uint8_t pattern, uint32_t t_ms);
/* May this pattern start now? vbat_mv and its age come from the PMIC ADC, temp_dc is the battery
 * thermistor in 0.1 C (RING_HAPTIC_TEMP_UNKNOWN if not available), used_ms is the motor on-time
 * already spent in the current window. */
enum ring_haptic_deny ring_haptic_check(uint8_t pattern, uint16_t vbat_mv, uint32_t age_ms, int16_t temp_dc,
					uint32_t used_ms);

#ifdef __cplusplus
}
#endif
#endif
