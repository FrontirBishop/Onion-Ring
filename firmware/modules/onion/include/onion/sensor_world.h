/* The simulated world the chip emulators observe: one wrist, one clock.
 * Fixture time equals simulated uptime, so the simulated phone can score
 * the ring against ground truth. */
#ifndef ONION_SENSOR_WORLD_H
#define ONION_SENSOR_WORLD_H
#include <stdbool.h>
#include <stdint.h>

#define WORLD_FS 25
/* PPG sample k (25 Hz) of the photodiode sum, 20-bit ADC code; false past the end */
bool world_ppg_code(uint32_t k, uint32_t *code);
/* accelerometer sample k in mg */
bool world_accel_mg(uint32_t k, int16_t mg[3]);
/* temperatures in 0.001 C at uptime t_ms */
int32_t world_skin_mc(int64_t t_ms);
int32_t world_ambient_mc(int64_t t_ms);
/* what the ring is showing, for test assertions */
void world_halo_set(int led, bool on);
uint8_t world_halo_mask(void);
/* battery as the PMIC sees it: cell mV, thermistor in 0.001 C (INT32_MIN = open), dock supply */
uint16_t world_battery_mv(int64_t t_ms);
int32_t world_ntc_mc(int64_t t_ms);
bool world_docked(int64_t t_ms);
void world_charger_set(bool on);   /* the charger enable bit the firmware wrote */
bool world_charger_on(void);
/* fault injection: true while the named fault in CONFIG_ONION_FAULTS is active */
bool world_fault(const char *name);
#endif
