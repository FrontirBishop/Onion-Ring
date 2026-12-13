/* Coin-motor alerts (rev E3): MOTOR_ON (P1.06) switches the motor's 3.0 V regulator U14.
 * The schedule and the start gate are in lib/ring_haptic.c. A pattern starts only on a fresh
 * battery reading that passes the gate; the halo is switched off and held off while the motor
 * runs, because motor start plus halo can reach the battery protector's trip current. */
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/logging/log.h>

#include "app.h"
#include "ring_haptic.h"

LOG_MODULE_REGISTER(haptic, LOG_LEVEL_INF);

#if DT_NODE_HAS_PROP(DT_PATH(zephyr_user), motor_gpios)
static const struct gpio_dt_spec motor = GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), motor_gpios);
#define HAVE_PIN 1
#else
#define HAVE_PIN 0
#endif

static uint8_t pat;
static uint32_t t_ms, len_ms, on_ms;
static bool busy;
static bool pin_ready __maybe_unused;
static int64_t window_start;
static uint32_t window_used_ms;
static void step(struct k_work *w);
static K_WORK_DELAYABLE_DEFINE(work, step);

static void out(bool on)
{
#if HAVE_PIN
	if (pin_ready) {
		gpio_pin_set_dt(&motor, on);
	}
#endif
	if (on) {
		on_ms += RING_HAPTIC_STEP_MS;
	}
}

bool haptic_busy(void)
{
	return busy;
}

static void step(struct k_work *w)
{
	if (t_ms >= len_ms) {
		out(false);
		busy = false;
		window_used_ms += on_ms;
		LOG_INF("haptic pattern %u done: %u ms, motor on %u ms", pat, len_ms, on_ms);
		return;
	}
	out(ring_haptic_on(pat, t_ms));
	t_ms += RING_HAPTIC_STEP_MS;
	k_work_reschedule(&work, K_MSEC(RING_HAPTIC_STEP_MS));
}

int haptic_play(uint8_t pattern, uint8_t strength)
{
	static const char *const why[] = {"", "unknown pattern", "no fresh battery reading", "battery too low",
					  "battery cold and too low", "cooling down"};
	uint32_t age;
	uint16_t mv;

	ARG_UNUSED(strength);   /* the motor runs at its rated 3.0 V or not at all */
#if HAVE_PIN
	if (!pin_ready) {
		pin_ready = gpio_is_ready_dt(&motor) && gpio_pin_configure_dt(&motor, GPIO_OUTPUT_INACTIVE) == 0;
		if (!pin_ready) {
			LOG_ERR("motor enable pin not available");
			return -ENODEV;
		}
	}
#endif
	if (busy) {
		return -EBUSY;
	}
	if (k_uptime_get() - window_start >= RING_HAPTIC_WINDOW_MS) {
		window_start = k_uptime_get();
		window_used_ms = 0;
	}
	power_refresh();
	mv = power_vbat_mv(&age);
	enum ring_haptic_deny d = ring_haptic_check(pattern, mv, age, power_temp_dc(), window_used_ms);

	if (d == RING_HAPTIC_DENY_PATTERN) {
		return -EINVAL;
	}
	if (d != RING_HAPTIC_OK) {
		LOG_WRN("haptic refused: %s (%u mV)", why[d], mv);
		return -EAGAIN;
	}
	halo_set(0, 0, 0);          /* motor start + halo could reach the protector trip current */
	pat = pattern;
	len_ms = ring_haptic_length_ms(pattern);
	t_ms = 0;
	on_ms = 0;
	busy = true;
	k_work_reschedule(&work, K_NO_WAIT);
	return 0;
}

/* Protector trip assist (power.c, sim/e3/thermal_e3.md): run the motor without the battery gate.
 * Used only on an over-temperature alarm, where a resistive fault on the cell rail is suspected
 * and the aim is to push the cell current over the protector's trip level. */
static void trip_end(struct k_work *w)
{
	out(false);
	busy = false;
}
static K_WORK_DELAYABLE_DEFINE(trip_work, trip_end);

void haptic_trip_pulse(uint32_t ms)
{
#if HAVE_PIN
	if (!pin_ready) {
		pin_ready = gpio_is_ready_dt(&motor) && gpio_pin_configure_dt(&motor, GPIO_OUTPUT_INACTIVE) == 0;
	}
#endif
	k_work_cancel_delayable(&work);
	busy = true;
	out(true);
	k_work_reschedule(&trip_work, K_MSEC(ms));
}
