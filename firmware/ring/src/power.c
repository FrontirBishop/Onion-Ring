/* Battery, dock and charge supervision on the nPM1304 (rev E3).
 *
 * - Reads cell voltage, battery thermistor and dock presence from the PMIC.
 * - Publishes the battery level (estimate from the rested cell voltage).
 * - The charger is off after reset (no "charging-enable" in the devicetree). It is switched on
 *   only on the dock, with a plausible thermistor reading inside the charge window, after the
 *   charge current and termination voltage in the chip were read back and match this build.
 *   It is switched off again as soon as any of that stops being true (lib/ring_power.c).
 * Limits and their basis: sim/e3/power_safety.md. The thermistor sits next to the PMIC, 13 mm
 * from the cell, so the window is narrower than the cell's own. */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/drivers/sensor/npm13xx_charger.h>
#include <zephyr/drivers/mfd/npm13xx.h>
#include <zephyr/bluetooth/services/bas.h>
#include <zephyr/logging/log.h>

#include "app.h"
#include "ring_power.h"

LOG_MODULE_REGISTER(power, LOG_LEVEL_INF);

#define CHG_NODE DT_NODELABEL(charger)
#define PERIOD_DOCK_MS 2000
#define PERIOD_IDLE_MS 30000

#if DT_NODE_EXISTS(CHG_NODE)
static const struct device *const chg = DEVICE_DT_GET(CHG_NODE);
static const struct device *const mfd = DEVICE_DT_GET(DT_PARENT(CHG_NODE));

BUILD_ASSERT(DT_PROP(CHG_NODE, current_microamp) == RING_CHARGE_UA, "charge current differs from ring_power.h");
BUILD_ASSERT(DT_PROP(CHG_NODE, term_microvolt) == RING_CHARGE_TERM_UV, "termination voltage differs from ring_power.h");
BUILD_ASSERT(!DT_PROP(CHG_NODE, charging_enable), "the charger must stay off until firmware allows it");

static uint16_t vbat_mv;
static int16_t temp_dc = RING_TEMP_UNKNOWN;
static int64_t read_at = -1;
static bool docked, charging, was_allowed = true;
static bool hot;                      /* over-temperature alarm */
static int64_t charge_since;
static enum ring_charge_stop last_stop = RING_CHARGE_ALLOWED;
static K_MUTEX_DEFINE(lock);

/* nPM1304 charger registers (base 0x03): ISET 0x08, VTERM 0x0C. Encodings as in Zephyr's
 * npm13xx charger driver for the nPM1304: ISET = 8 + (uA - 4000) / 500 in one byte;
 * VTERM = 2 + (uV - 4000000) / 50000. */
static bool config_matches(void)
{
	uint8_t iset, vterm;

	if (mfd_npm13xx_reg_read(mfd, 0x03, 0x08, &iset) || mfd_npm13xx_reg_read(mfd, 0x03, 0x0C, &vterm)) {
		return false;
	}
	return iset == 8 + (RING_CHARGE_UA - 4000) / 500 && vterm == 2 + (RING_CHARGE_TERM_UV - 4000000) / 50000;
}

static void set_charging(bool on, enum ring_charge_stop why)
{
	struct sensor_value v = {.val1 = on ? 1 : 0};

	if (on == charging && why == last_stop) {
		return;
	}
	if (sensor_attr_set(chg, SENSOR_CHAN_GAUGE_DESIRED_CHARGING_CURRENT, SENSOR_ATTR_CONFIGURATION, &v)) {
		LOG_ERR("charger %s command failed", on ? "enable" : "disable");
		return;
	}
	if (on && !charging) {
		charge_since = k_uptime_get();
		LOG_INF("charging enabled: %u mV, %d.%d C", vbat_mv, temp_dc / 10, abs(temp_dc % 10));
	} else if (!on && (charging || why != last_stop)) {
		static const char *const reason[] = {"off the dock", "no thermistor reading", "too cold", "too hot",
						     "cell over-voltage", "safety timer", "charger settings do not match"};
		LOG_WRN("charging disabled: %s (%u mV)", reason[why], vbat_mv);
	}
	charging = on;
	last_stop = why;
}

void power_refresh(void)
{
	struct sensor_value v;

	k_mutex_lock(&lock, K_FOREVER);
	if (sensor_sample_fetch(chg) != 0) {
		LOG_ERR("PMIC not answering: battery state unknown");
		read_at = -1;
		vbat_mv = 0;
		temp_dc = RING_TEMP_UNKNOWN;
		k_mutex_unlock(&lock);
		return;
	}
	sensor_channel_get(chg, SENSOR_CHAN_GAUGE_VOLTAGE, &v);
	vbat_mv = (uint16_t)(v.val1 * 1000 + v.val2 / 1000);
	if (sensor_channel_get(chg, SENSOR_CHAN_GAUGE_TEMP, &v) == 0) {
		temp_dc = (int16_t)(v.val1 * 10 + v.val2 / 100000);
	} else {
		temp_dc = RING_TEMP_UNKNOWN;
	}
	sensor_channel_get(chg, (enum sensor_channel)SENSOR_CHAN_NPM13XX_CHARGER_VBUS_STATUS, &v);
	bool now_docked = (v.val1 & 1) != 0;

	if (now_docked != docked) {
		LOG_INF("%s the dock", now_docked ? "on" : "off");
	}
	docked = now_docked;
	read_at = k_uptime_get();

	if (!docked) {
		set_charging(false, RING_CHARGE_ALLOWED);
		was_allowed = true;
	} else {
		uint32_t minutes = charging ? (uint32_t)((k_uptime_get() - charge_since) / 60000) : 0;
		enum ring_charge_stop s = ring_charge_decide(temp_dc, vbat_mv, minutes, config_matches(), was_allowed);

		/* a timeout or a settings mismatch latches until the ring leaves the dock */
		if (last_stop == RING_CHARGE_STOP_TIMEOUT || last_stop == RING_CHARGE_STOP_CONFIG) {
			s = last_stop;
		}
		if (hot && s == RING_CHARGE_ALLOWED) {
			s = RING_CHARGE_STOP_HOT;
		}
		was_allowed = s == RING_CHARGE_ALLOWED;
		set_charging(was_allowed, s);
	}
	if (!haptic_busy()) {      /* the motor pulls the cell down; only rested readings set the level */
		bt_bas_set_battery_level(charging ? MIN(ring_soc_from_mv(vbat_mv), 99) : ring_soc_from_mv(vbat_mv));
	}
	k_mutex_unlock(&lock);
}

/* Over-temperature watch. The skin sensor is read every 5 s; with the thermistor value from the
 * last PMIC read it feeds ring_overtemp(). On an alarm the ring warns (red halo, health bit in
 * GET_INFO), stops charging, and makes up to three short attempts to trip the battery protector:
 * motor and all halo LEDs on for 400 ms. With a resistive fault on the cell rail the added load
 * can push the cell current over the protector's trip level; the protector then stays open while
 * the fault remains. Without a fault the pulse is a short buzz. Limits: sim/e3/thermal_e3.md. */
#define HOT_PERIOD_MS 5000
static uint8_t trips;
static int64_t next_trip;
static void hot_tick(struct k_work *w);
static K_WORK_DELAYABLE_DEFINE(hot_work, hot_tick);

static void trip_done(struct k_work *w)
{
	halo_force(true, false, false);
}
static K_WORK_DELAYABLE_DEFINE(trip_done_work, trip_done);

static void hot_tick(struct k_work *w)
{
	int16_t skin = RING_TEMP_NONE, shell = RING_TEMP_NONE;
	bool now;

	sensors_temps(&skin, &shell);
	now = ring_overtemp(skin, temp_dc, docked, hot);
	if (now && !hot) {
		LOG_ERR("over-temperature %s the dock: skin %d.%02d C, thermistor %d.%d C. Take the ring off.",
			docked ? "on" : "off", skin == RING_TEMP_NONE ? 0 : skin / 100,
			skin == RING_TEMP_NONE ? 0 : skin % 100, temp_dc == RING_TEMP_UNKNOWN ? 0 : temp_dc / 10,
			temp_dc == RING_TEMP_UNKNOWN ? 0 : abs(temp_dc % 10));
		trips = 0;
		next_trip = k_uptime_get();
		power_refresh();                 /* fresh thermistor value; charging stops through power_refresh */
	} else if (!now && hot) {
		LOG_WRN("over-temperature cleared");
		halo_force(false, false, false);
	}
	hot = now;
	if (hot) {
		if (trips < RING_TRIP_ATTEMPTS && k_uptime_get() >= next_trip) {
			trips++;
			next_trip = k_uptime_get() + RING_TRIP_GAP_MS;
			LOG_ERR("protector trip attempt %u of %u: motor and halo on for %u ms", trips,
				RING_TRIP_ATTEMPTS, RING_TRIP_PULSE_MS);
			haptic_trip_pulse(RING_TRIP_PULSE_MS);
			halo_force(true, true, true);
			k_work_reschedule(&trip_done_work, K_MSEC(RING_TRIP_PULSE_MS));
		} else if (!k_work_delayable_is_pending(&trip_done_work)) {
			halo_force(true, false, false);
		}
	}
	k_work_reschedule(&hot_work, K_MSEC(HOT_PERIOD_MS));
}

bool power_overtemp(void)
{
	return hot;
}

static void tick(struct k_work *w);
static K_WORK_DELAYABLE_DEFINE(work, tick);

static void tick(struct k_work *w)
{
	power_refresh();
	k_work_reschedule(&work, K_MSEC(docked ? PERIOD_DOCK_MS : PERIOD_IDLE_MS));
}

int power_start(void)
{
	if (!device_is_ready(chg)) {
		LOG_ERR("PMIC charger not ready: no charging, no haptics");
		return -ENODEV;
	}
	power_refresh();
	LOG_INF("battery %u mV (%u %%), thermistor %d.%d C, %s", vbat_mv, ring_soc_from_mv(vbat_mv), temp_dc / 10,
		abs(temp_dc % 10), docked ? "on the dock" : "off the dock");
	k_work_reschedule(&work, K_MSEC(PERIOD_DOCK_MS));
	k_work_reschedule(&hot_work, K_MSEC(HOT_PERIOD_MS));
	return 0;
}

uint16_t power_vbat_mv(uint32_t *age_ms)
{
	if (age_ms) {
		*age_ms = read_at < 0 ? UINT32_MAX : (uint32_t)(k_uptime_get() - read_at);
	}
	return vbat_mv;
}

int16_t power_temp_dc(void)
{
	return temp_dc;
}

bool app_on_dock(void)
{
	return docked;
}

bool power_charging(void)
{
	return charging;
}
#else
int power_start(void) { return -ENODEV; }
void power_refresh(void) {}
uint16_t power_vbat_mv(uint32_t *age_ms) { if (age_ms) { *age_ms = UINT32_MAX; } return 0; }
int16_t power_temp_dc(void) { return RING_TEMP_UNKNOWN; }
bool app_on_dock(void) { return false; }
bool power_charging(void) { return false; }
bool power_overtemp(void) { return false; }
#endif
