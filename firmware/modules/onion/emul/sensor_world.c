#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <zephyr/kernel.h>
#include <onion/sensor_world.h>
#include "fixture.h"

#define ADC_MID (1u << 19)

bool world_ppg_code(uint32_t k, uint32_t *code)
{
	if (k >= FIXTURE_N) {
		return false;
	}
	*code = (uint32_t)((int32_t)ADC_MID + 8 * (int32_t)fixture_ppg[k]);
	return true;
}

bool world_accel_mg(uint32_t k, int16_t mg[3])
{
	if (k >= FIXTURE_N) {
		k = FIXTURE_N - 1;   /* hold the last sample */
	}
	for (int a = 0; a < 3; a++) {
		mg[a] = fixture_acc_mg[k][a];
	}
	return true;
}

int32_t world_skin_mc(int64_t t_ms)
{
	if (world_fault("skin_hot")) {
		return 44000;
	}
	/* 33.1 C with a slow 0.3 C swing and a 0.4 C rise once walking starts */
	double t = t_ms / 1000.0;
	double v = 33.1 + 0.3 * sin(2 * 3.14159265 * t / 600.0) + (t > 60.0 ? 0.4 * (1 - exp(-(t - 60) / 30)) : 0);

	return (int32_t)(v * 1000);
}

int32_t world_ambient_mc(int64_t t_ms)
{
	return 24000;
}

bool world_fault(const char *name)
{
	const char *plan = CONFIG_ONION_FAULTS;
	size_t n = strlen(name);
	double t = k_uptime_get() / 1000.0;

	while (plan && *plan) {
		if (!strncmp(plan, name, n) && plan[n] == ':') {
			char *e;
			double a = strtod(plan + n + 1, &e);
			double b = 1e12;

			if (*e == '-' && e[1] != ',' && e[1] != 0) {
				b = strtod(e + 1, &e);
			}
			if (t >= a && t < b) {
				return true;
			}
		}
		plan = strchr(plan, ',');
		plan = plan ? plan + 1 : NULL;
	}
	return false;
}

static uint8_t halo;

void world_halo_set(int led, bool on)
{
	halo = on ? (halo | (1u << led)) : (halo & ~(1u << led));
}

uint8_t world_halo_mask(void)
{
	return halo;
}

/* Battery, thermistor and dock as the PMIC sees them. Defaults: a rested 3.95 V cell at 27 C,
 * ring on the dock (pairing needs it). Faults move one of them. */
static bool charger;

uint16_t world_battery_mv(int64_t t_ms)
{
	if (world_fault("batt_low")) {
		return 3450;
	}
	if (world_fault("batt_over")) {
		return 4420;
	}
	return 3950;
}

int32_t world_ntc_mc(int64_t t_ms)
{
	if (world_fault("ntc_open")) {
		return INT32_MIN;
	}
	if (world_fault("batt_cold")) {
		return 2000;
	}
	if (world_fault("batt_hot")) {
		return 47500;
	}
	return 27000;
}

bool world_docked(int64_t t_ms)
{
	return !world_fault("off_dock");
}

void world_charger_set(bool on)
{
	charger = on;
}

bool world_charger_on(void)
{
	return charger;
}
