#include "ring_haptic.h"

struct pulse { uint16_t start, len; };

/* on-segments of each pattern, ms */
static const struct pulse TAP[] = {{0, 300}};
static const struct pulse DOUBLE[] = {{0, 250}, {400, 250}};
static const struct pulse LONG[] = {{0, 800}};

static const struct pulse *pulses(uint8_t pattern, int *n)
{
	switch (pattern) {
	case RING_HAPTIC_TAP: *n = 1; return TAP;
	case RING_HAPTIC_DOUBLE: *n = 2; return DOUBLE;
	case RING_HAPTIC_LONG: *n = 1; return LONG;
	default: *n = 0; return 0;
	}
}

uint32_t ring_haptic_length_ms(uint8_t pattern)
{
	int n;
	const struct pulse *p = pulses(pattern, &n);

	return n ? (uint32_t)p[n - 1].start + p[n - 1].len : 0;
}

uint32_t ring_haptic_on_ms(uint8_t pattern)
{
	int n;
	const struct pulse *p = pulses(pattern, &n);
	uint32_t sum = 0;

	for (int k = 0; k < n; k++) {
		sum += p[k].len;
	}
	return sum;
}

static int segment(uint8_t pattern, uint32_t t_ms, uint32_t *into)
{
	int n;
	const struct pulse *p = pulses(pattern, &n);

	for (int k = 0; k < n; k++) {
		if (t_ms >= p[k].start && t_ms < (uint32_t)p[k].start + p[k].len) {
			*into = t_ms - p[k].start;
			return 1;
		}
	}
	return 0;
}

uint8_t ring_haptic_on(uint8_t pattern, uint32_t t_ms)
{
	uint32_t into;

	return (uint8_t)segment(pattern, t_ms, &into);
}

uint8_t ring_haptic_starting(uint8_t pattern, uint32_t t_ms)
{
	uint32_t into;

	return (uint8_t)(segment(pattern, t_ms, &into) && into < RING_HAPTIC_START_MS);
}

enum ring_haptic_deny ring_haptic_check(uint8_t pattern, uint16_t vbat_mv, uint32_t age_ms, int16_t temp_dc,
					uint32_t used_ms)
{
	uint32_t on = ring_haptic_on_ms(pattern);

	if (!on) {
		return RING_HAPTIC_DENY_PATTERN;
	}
	if (vbat_mv == 0 || age_ms > RING_HAPTIC_MAX_AGE_MS) {
		return RING_HAPTIC_DENY_NO_READING;
	}
	if (vbat_mv < RING_HAPTIC_MIN_MV) {
		return RING_HAPTIC_DENY_LOW;
	}
	/* unknown temperature is treated as cold */
	if ((temp_dc == RING_HAPTIC_TEMP_UNKNOWN || temp_dc < RING_HAPTIC_COLD_DC) && vbat_mv < RING_HAPTIC_MIN_COLD_MV) {
		return RING_HAPTIC_DENY_COLD;
	}
	if (used_ms + on > RING_HAPTIC_BUDGET_MS) {
		return RING_HAPTIC_DENY_BUDGET;
	}
	return RING_HAPTIC_OK;
}
