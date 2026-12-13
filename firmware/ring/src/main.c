/* Onion Ring firmware: sensor sampling, on-ring heart rate, minute store,
 * Bluetooth. Runs unchanged on the nRF54LM20 BabbleSim board; the sensor
 * layer is the only part swapped for hardware. */
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include "app.h"
#include "ring_power.h"

LOG_MODULE_REGISTER(ring, LOG_LEVEL_INF);

#define SAMPLE_MS (1000 / RING_HR_FS)

static struct ring_hr hr;
static uint32_t sample_idx;
static int64_t epoch_offset_ms;    /* Unix ms minus ms since boot */
static bool time_set;
static uint8_t profile = 1;
static uint64_t next_minute_ms;

uint64_t app_time_ms(void)
{
	return (uint64_t)(k_uptime_get() + epoch_offset_ms);
}

void app_set_time(uint32_t epoch_s)
{
	epoch_offset_ms = (int64_t)epoch_s * 1000 - k_uptime_get();
	time_set = true;
	next_minute_ms = ((uint64_t)epoch_s / 60 + 1) * 60000ULL;
	LOG_INF("time set: %u", epoch_s);
}

uint8_t app_profile(void) { return profile; }
void app_set_profile(uint8_t p) { profile = p; }

static void minute_tick(void)
{
	int16_t skin = 0, shell = 0;

	sensors_temps(&skin, &shell);
	store_tick_minute((uint32_t)(next_minute_ms / 1000 - 60), skin);
	if (skin == RING_TEMP_NONE) {
		LOG_WRN("minute stored: skin temperature unavailable (recorded as no reading), health 0x%02x",
			sensors_health());
	} else {
		if (shell == RING_TEMP_NONE) {
			LOG_WRN("minute stored: skin %d.%02d C, shell temperature unavailable, health 0x%02x",
				skin / 100, skin % 100, sensors_health());
		} else {
			LOG_INF("minute stored: skin %d.%02d C, shell %d.%02d C", skin / 100, skin % 100,
				shell / 100, shell % 100);
		}
	}
	next_minute_ms += 60000;
}

static void sample_work_fn(struct k_work *w)
{
	float ppg[8], acc[8][3];
	struct ring_hr_out o;
	int n;

	sensors_ppg_pause(!ring_ppg_should_run(profile, (uint32_t)(k_uptime_get() / 1000), ble_streaming()));
	do {   /* drain any backlog the AFE FIFO kept through a bus glitch */
	n = sensors_poll(ppg, acc, ARRAY_SIZE(ppg));
	if (n == -EAGAIN) {
		/* the AFE restarted and its FIFO was cleared: restart the window and the sample clock */
		ring_hr_init(&hr);
		sample_idx = (uint32_t)(k_uptime_get() / SAMPLE_MS);
		n = 0;
	}
	for (int i = 0; i < n; i++) {
		sample_idx++;
		if (ring_hr_push(&hr, ppg[i], acc[i], &o)) {
			/* Frame time is the centre of the 8 s window. Sample k is
			 * taken at (k + 1) * SAMPLE_MS after the AFE starts at boot. */
			int64_t centre_up = ((int64_t)sample_idx - RING_HR_WIN / 2 + 1) * SAMPLE_MS;

			store_add_estimate(&o);
			ble_send_beat((uint64_t)(centre_up + epoch_offset_ms), &o);
		}
	}
	} while (n == (int)ARRAY_SIZE(ppg));
	if (time_set && app_time_ms() >= next_minute_ms) {
		minute_tick();
	}
}

static K_WORK_DEFINE(sample_work, sample_work_fn);

static void sample_timer_fn(struct k_timer *t)
{
	k_work_submit(&sample_work);
}

static K_TIMER_DEFINE(sample_timer, sample_timer_fn, NULL);

int main(void)
{
	ring_hr_init(&hr);
	int bad = sensors_start();

	if (bad) {
		/* Degraded, not dead: Bluetooth, sync and updates still run, so the phone can see
		 * the fault and the ring can be fixed over the air. */
		LOG_ERR("starting with parts down, health 0x%02x", bad);
	}
	if (power_start() != 0) {
		LOG_ERR("no battery readings: charging stays off and haptics are refused");
	}
	/* the AFE's first FIFO sample is the one taken after this point */
	sample_idx = (uint32_t)(k_uptime_get() / SAMPLE_MS);
	if (ble_start() != 0) {
		LOG_ERR("bluetooth failed");
		return 0;
	}
	dfu_init();
	k_timer_start(&sample_timer, K_MSEC(SAMPLE_MS), K_MSEC(SAMPLE_MS));
	LOG_INF("Onion Ring firmware running");
	return 0;
}
