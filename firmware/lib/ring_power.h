/* Battery state and charge supervision for rev E3 (27 mAh 4.35 V cell, nPM1304).
 * Pure functions, host-testable. Numbers and their basis: sim/e3/power_safety.md. */
#ifndef RING_POWER_H
#define RING_POWER_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RING_CHARGE_UA          13500    /* 0.5 C */
#define RING_CHARGE_TERM_UV     4300000  /* 50 mV under the cell rating until the maker confirms it */
#define RING_CHARGE_COLD_DC     100      /* no charging below 10.0 C at the thermistor (Grepow public cell sheets: charge 10-45 C; was 5.0 C) */
#define RING_CHARGE_HOT_DC      450      /* no charging above 45.0 C */
#define RING_CHARGE_HYST_DC     20       /* 2 K before charging may resume */
#define RING_CHARGE_MAX_MV      4400     /* cell voltage that must never be seen while charging */
#define RING_CHARGE_MAX_MIN     240      /* safety timer: 4 h */
#define RING_TEMP_UNKNOWN       INT16_MIN

/* Over-temperature alarm (sim/e3/thermal_e3.md, part 3 and 4). Off the dock nothing in the ring
 * should be warmer than a finger; on the dock charging adds heat, so the limits are higher. */
#define RING_HOT_SKIN_CC        4200     /* skin sensor, 0.01 C, off the dock */
#define RING_HOT_NTC_DC         480      /* battery thermistor, 0.1 C, off the dock */
#define RING_HOT_DOCK_C         55       /* either sensor on the dock */
#define RING_HOT_CLEAR_K        3        /* alarm clears this far under the limit */
#define RING_TRIP_ATTEMPTS      3        /* protector trip attempts per alarm */
#define RING_TRIP_PULSE_MS      400      /* protector delay is 8 ms +-20 %; the motor needs 190 ms to start */
#define RING_TRIP_GAP_MS        10000

enum ring_charge_stop {
	RING_CHARGE_ALLOWED = 0,
	RING_CHARGE_STOP_NO_TEMP,    /* thermistor reading missing or implausible */
	RING_CHARGE_STOP_COLD,
	RING_CHARGE_STOP_HOT,
	RING_CHARGE_STOP_OVERVOLT,
	RING_CHARGE_STOP_TIMEOUT,
	RING_CHARGE_STOP_CONFIG,     /* charger setting read back differs from what was written */
};

/* State of charge in percent from the rested cell voltage (open-circuit table of a 4.35 V LiCoO2
 * cell; an estimate until a fuel gauge model exists). */
uint8_t ring_soc_from_mv(uint16_t vbat_mv);

/* Decide whether the charger may run. was_allowed gives hysteresis on the temperature limits;
 * minutes is the time charging has been enabled without reaching "complete". */
enum ring_charge_stop ring_charge_decide(int16_t temp_dc, uint16_t vbat_mv, uint32_t minutes,
					 uint8_t config_ok, uint8_t was_allowed);

/* Optical duty cycle by profile (docs/ble-protocol.md: 0 every beat, 1 balanced, 2 endurance).
 * Balanced measures 60 s in every 300 s, endurance 60 s in every 600 s; a live stream to the phone
 * keeps the optics on. Night-time rules need a clock schedule and are not implemented. */
#define RING_PPG_ON_S           60
#define RING_PPG_PERIOD_BAL_S   300
#define RING_PPG_PERIOD_END_S   600
uint8_t ring_ppg_should_run(uint8_t profile, uint32_t uptime_s, uint8_t streaming);

/* 1 while a sensor says the ring is hotter than it can be in normal use. skin_cc in 0.01 C or
 * INT16_MIN, ntc_dc in 0.1 C or RING_TEMP_UNKNOWN; missing readings are ignored (they cannot
 * raise the alarm, and the charge window handles a missing thermistor on its own). */
uint8_t ring_overtemp(int16_t skin_cc, int16_t ntc_dc, uint8_t docked, uint8_t was_alarm);

#ifdef __cplusplus
}
#endif
#endif
