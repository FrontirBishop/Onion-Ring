/* Sensor layer on the real drivers: AS7058A (PPG FIFO), LIS2DUX12
 * (accelerometer), two MAX30208 (skin and shell temperature) and the nPM1304
 * LED sinks for the halo. In simulation the same drivers talk to chip
 * emulators. */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/led.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/logging/log.h>
#include <onion/as7058a.h>
#ifdef CONFIG_ONION_EMUL
#include <onion/sensor_world.h>
#endif

#include "app.h"

LOG_MODULE_REGISTER(sensors, LOG_LEVEL_INF);

static const struct device *const afe = DEVICE_DT_GET(DT_NODELABEL(afe));
static const struct device *const accel = DEVICE_DT_GET(DT_NODELABEL(accel));
static const struct device *const t_skin = DEVICE_DT_GET(DT_NODELABEL(temp_skin));
static const struct device *const t_shell = DEVICE_DT_GET(DT_NODELABEL(temp_shell));
static const struct device *const halo = DEVICE_DT_GET(DT_NODELABEL(halo));

/* Health, one bit per part (RING_HEALTH_*): set while the part is not answering. The ring keeps
 * running on whatever still works: heart rate without the accelerometer, records without
 * temperature, Bluetooth with no sensors at all. */
static uint8_t health;
static bool afe_on, afe_paused;
static int afe_fail;
static int accel_fail;
static int64_t afe_retry_ms;
static int64_t afe_fail_since;

uint8_t sensors_health(void)
{
	return health | (power_overtemp() ? RING_HEALTH_OVERTEMP : 0);
}

static void mark(uint8_t bit, bool bad, const char *what)
{
	if (bad && !(health & bit)) {
		LOG_WRN("%s not answering", what);
	} else if (!bad && (health & bit)) {
		LOG_INF("%s answering again", what);
	}
	health = bad ? (health | bit) : (health & ~bit);
}

static int afe_start(void)
{
	int ret = device_is_ready(afe) ? as7058a_start_ppg(afe, 0x40) : -ENODEV;

	afe_on = ret == 0;
	afe_fail = 0;
	mark(RING_HEALTH_AFE, !afe_on, "optical front end");
	return ret;
}

/* Profile duty cycle (main.c): pause stops the AFE and its LEDs; resume goes through the normal
 * restart path, so the caller sees -EAGAIN from sensors_poll() and restarts its window. */
void sensors_ppg_pause(bool pause)
{
	if (pause && !afe_paused && afe_on) {
		as7058a_stop(afe);
		afe_on = false;
		afe_paused = true;
		LOG_INF("optics paused by the profile duty cycle");
	} else if (!pause && afe_paused) {
		afe_paused = false;
		afe_retry_ms = 0;
	}
}

int sensors_start(void)
{
	const struct device *devs[] = {accel, t_skin, t_shell, halo};
	const uint8_t bits[] = {RING_HEALTH_ACCEL, RING_HEALTH_SKIN_T, RING_HEALTH_SHELL_T, RING_HEALTH_PMIC};

	for (size_t i = 0; i < ARRAY_SIZE(devs); i++) {
		if (!device_is_ready(devs[i])) {
			LOG_ERR("%s not ready at boot: running without it", devs[i]->name);
			health |= bits[i];
		}
	}
	if (afe_start()) {
		LOG_ERR("optical front end failed to start: retrying every second");
	}
	return health;
}

int sensors_poll(float *ppg, float acc_g[][3], int max)
{
	int32_t raw[16];
	struct sensor_value v[3];
	float a[3] = {0, 0, 0};
	int64_t now = k_uptime_get();

	if (!afe_on) {
		if (afe_paused) {
			return 0;
		}
		if (now < afe_retry_ms) {
			return 0;
		}
		afe_retry_ms = now + 1000;
		if (afe_start() == 0) {
			LOG_INF("optical front end restarted: heart rate window restarts");
			return -EAGAIN;
		}
		return 0;
	}
	int n = as7058a_read_ppg(afe, raw, MIN(max, (int)ARRAY_SIZE(raw)));

	if (n < 0) {
		/* A bad transfer leaves the samples in the 512-word FIFO (about 20 s deep), so short
		 * glitches cost nothing. Only a part that stays silent for a second is restarted. */
		if (afe_fail++ == 0) {
			afe_fail_since = now;
		}
		if (now - afe_fail_since >= 1000) {
			LOG_ERR("optical front end: %d failed reads over %lld ms, restarting it", afe_fail,
				now - afe_fail_since);
			afe_on = false;
			mark(RING_HEALTH_AFE, true, "optical front end");
		}
		return 0;
	}
	if (afe_fail) {
		LOG_INF("optical front end read ok after %d failed reads, no samples lost", afe_fail);
		afe_fail = 0;
	}
	if (n == 0) {
		return 0;
	}
	if (!(health & RING_HEALTH_ACCEL) || accel_fail % 25 == 0) {
		if (device_is_ready(accel) && !sensor_sample_fetch_chan(accel, SENSOR_CHAN_ACCEL_XYZ) &&
		    !sensor_channel_get(accel, SENSOR_CHAN_ACCEL_XYZ, v)) {
			for (int k = 0; k < 3; k++) {
				a[k] = (float)sensor_value_to_double(&v[k]) / 9.80665f;
			}
			accel_fail = 0;
			mark(RING_HEALTH_ACCEL, false, "accelerometer");
		} else {
			mark(RING_HEALTH_ACCEL, true, "accelerometer (heart rate continues without motion input)");
		}
	}
	if (health & RING_HEALTH_ACCEL) {
		accel_fail++;    /* retry once a second (every 25 polls) */
	}
	for (int i = 0; i < n; i++) {
		ppg[i] = (float)raw[i];
		for (int k = 0; k < 3; k++) {
			acc_g[i][k] = a[k];
		}
	}
	return n;
}

static int read_temp(const struct device *dev, uint8_t bit, const char *what, int16_t *centi_c)
{
	struct sensor_value v;

	if (!device_is_ready(dev) || sensor_sample_fetch(dev) ||
	    sensor_channel_get(dev, SENSOR_CHAN_AMBIENT_TEMP, &v)) {
		*centi_c = RING_TEMP_NONE;
		mark(bit, true, what);
		return -EIO;
	}
	*centi_c = (int16_t)(v.val1 * 100 + v.val2 / 10000);
	mark(bit, false, what);
	return 0;
}

int sensors_temps(int16_t *skin_centi_c, int16_t *shell_centi_c)
{
	int a = read_temp(t_skin, RING_HEALTH_SKIN_T, "skin temperature sensor", skin_centi_c);
	int b = read_temp(t_shell, RING_HEALTH_SHELL_T, "shell temperature sensor", shell_centi_c);

	return a || b ? -EIO : 0;
}

void halo_force(bool r, bool g, bool b)
{
	const bool c[3] = {r, g, b};

	for (int i = 0; i < 3; i++) {
		if (c[i]) {
			led_on(halo, i);
		} else {
			led_off(halo, i);
		}
	}
}

void halo_set(uint8_t r, uint8_t g, uint8_t b)
{
	/* nPM1304 sinks are on/off: LED0 red, LED1 green, LED2 blue */
	uint8_t c[3] = {r, g, b};

	if (haptic_busy() && (r | g | b) >= 128) {
		/* motor start plus halo can reach the battery protector's trip current */
		LOG_WRN("halo held off while the motor runs");
		c[0] = c[1] = c[2] = 0;
	}

	for (int i = 0; i < 3; i++) {
		if (c[i] >= 128) {
			led_on(halo, i);
		} else {
			led_off(halo, i);
		}
	}
#ifdef CONFIG_ONION_EMUL
	uint8_t m = world_halo_mask();

	LOG_INF("halo LEDs lit: %s%s%s", m & 1 ? "R" : "-", m & 2 ? "G" : "-", m & 4 ? "B" : "-");
#endif
}
