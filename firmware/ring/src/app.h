#ifndef ONION_APP_H
#define ONION_APP_H

#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>

#include "ring_hr.h"
#include "ring_proto.h"

/* sensors_hw.c: AS7058A, LIS2DUX12, MAX30208 x2, nPM1304 LEDs */
int sensors_start(void);      /* health bits of parts that failed; the ring runs on regardless */
uint8_t sensors_health(void);  /* RING_HEALTH_* bits set while a part is not answering */
/* new PPG samples since the last call, each paired with the latest accelerometer reading
 * (zeros while the accelerometer is down); -EAGAIN after the AFE restarted, so the caller
 * restarts its heart-rate window and sample clock */
int sensors_poll(float *ppg, float acc_g[][3], int max);
void sensors_ppg_pause(bool pause);   /* profile duty cycle: optics off between measurement slots */
int sensors_temps(int16_t *skin_centi_c, int16_t *shell_centi_c);
void halo_set(uint8_t r, uint8_t g, uint8_t b);
/* haptic.c: -EINVAL unknown pattern, -EAGAIN refused by the battery gate or cool-down, -EBUSY running */
int haptic_play(uint8_t pattern, uint8_t strength);
bool haptic_busy(void);       /* a pattern is running: the halo stays off */
void haptic_trip_pulse(uint32_t ms);   /* motor on without the battery gate; over-temperature alarm only */
void halo_force(bool r, bool g, bool b);  /* halo without the motor interlock; over-temperature alarm only */

/* power.c: nPM1304 battery readings, dock detection and charge supervision */
int power_start(void);
void power_refresh(void);                    /* read the PMIC now */
uint16_t power_vbat_mv(uint32_t *age_ms);    /* 0 and UINT32_MAX when there is no reading */
int16_t power_temp_dc(void);                 /* battery thermistor, 0.1 C; INT16_MIN unknown */
bool power_charging(void);
bool power_overtemp(void);                   /* over-temperature alarm active */

/* store.c: one minute record per minute, 24 h in RAM */
void store_add_estimate(const struct ring_hr_out *o);
void store_tick_minute(uint32_t epoch_s, int16_t skin_centi_c);
size_t store_count(void);
const struct ring_minute *store_get(size_t i);
void store_ack(uint32_t up_to_epoch);

/* ble.c */
int ble_start(void);
bool ble_streaming(void);           /* a live stream to the phone is active */
void ble_send_beat(uint64_t t_ms, const struct ring_hr_out *o);

/* dfu.c */
void dfu_init(void);

/* power.c: VBUS present at the PMIC (pairing and update policy use it) */
bool app_on_dock(void);

/* main.c: time base */
uint64_t app_time_ms(void);       /* Unix ms once SET_TIME arrived, else ms since boot */
void app_set_time(uint32_t epoch_s);
uint8_t app_profile(void);
void app_set_profile(uint8_t p);

#endif
