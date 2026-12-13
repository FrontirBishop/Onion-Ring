/* Minute records: mean heart rate of good-quality windows, motion flag. */
#include <string.h>
#include "app.h"

#define STORE_LEN 1440
#define MIN_QUALITY 0.15f

static struct ring_minute recs[STORE_LEN];
static size_t head, count;
static float hr_sum;
static int hr_n, moving_n, est_n;

void store_add_estimate(const struct ring_hr_out *o)
{
	est_n++;
	if (o->moving) {
		moving_n++;
	}
	if (o->quality >= MIN_QUALITY) {
		hr_sum += o->hr_bpm;
		hr_n++;
	}
}

void store_tick_minute(uint32_t epoch_s, int16_t skin_centi_c)
{
	struct ring_minute m = {0};

	m.epoch = epoch_s;
	m.hr_bpm = hr_n ? (uint8_t)(hr_sum / hr_n + 0.5f) : 0;
	m.worn = est_n > 0;
	m.skin_temp_centi_c = skin_centi_c;
	m.moving = moving_n * 2 > est_n;
	recs[(head + count) % STORE_LEN] = m;
	if (count < STORE_LEN) {
		count++;
	} else {
		head = (head + 1) % STORE_LEN;
	}
	hr_sum = 0.0f;
	hr_n = moving_n = est_n = 0;
}

size_t store_count(void)
{
	return count;
}

const struct ring_minute *store_get(size_t i)
{
	return i < count ? &recs[(head + i) % STORE_LEN] : NULL;
}

void store_ack(uint32_t up_to_epoch)
{
	while (count && recs[head].epoch < up_to_epoch) {
		head = (head + 1) % STORE_LEN;
		count--;
	}
}
