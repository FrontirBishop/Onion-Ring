#include "ring_power.h"

static const uint16_t OCV_MV[] = {3000, 3450, 3620, 3720, 3800, 3920, 4100, 4330};
static const uint8_t OCV_PCT[] = {0, 5, 10, 20, 40, 60, 80, 100};

uint8_t ring_soc_from_mv(uint16_t mv)
{
	const int n = sizeof(OCV_MV) / sizeof(OCV_MV[0]);

	if (mv <= OCV_MV[0]) {
		return 0;
	}
	for (int i = 1; i < n; i++) {
		if (mv < OCV_MV[i]) {
			uint32_t span = OCV_MV[i] - OCV_MV[i - 1];
			uint32_t d = mv - OCV_MV[i - 1];

			return (uint8_t)(OCV_PCT[i - 1] + (OCV_PCT[i] - OCV_PCT[i - 1]) * d / span);
		}
	}
	return 100;
}

enum ring_charge_stop ring_charge_decide(int16_t temp_dc, uint16_t vbat_mv, uint32_t minutes,
					 uint8_t config_ok, uint8_t was_allowed)
{
	int16_t lo = RING_CHARGE_COLD_DC, hi = RING_CHARGE_HOT_DC;

	if (!config_ok) {
		return RING_CHARGE_STOP_CONFIG;
	}
	if (temp_dc == RING_TEMP_UNKNOWN || temp_dc < -400 || temp_dc > 1000) {
		return RING_CHARGE_STOP_NO_TEMP;
	}
	if (!was_allowed) {             /* stopped: come back only with margin */
		lo += RING_CHARGE_HYST_DC;
		hi -= RING_CHARGE_HYST_DC;
	}
	if (temp_dc < lo) {
		return RING_CHARGE_STOP_COLD;
	}
	if (temp_dc > hi) {
		return RING_CHARGE_STOP_HOT;
	}
	if (vbat_mv > RING_CHARGE_MAX_MV) {
		return RING_CHARGE_STOP_OVERVOLT;
	}
	if (minutes > RING_CHARGE_MAX_MIN) {
		return RING_CHARGE_STOP_TIMEOUT;
	}
	return RING_CHARGE_ALLOWED;
}

uint8_t ring_overtemp(int16_t skin_cc, int16_t ntc_dc, uint8_t docked, uint8_t was_alarm)
{
	int32_t skin_lim = docked ? RING_HOT_DOCK_C * 100 : RING_HOT_SKIN_CC;
	int32_t ntc_lim = docked ? RING_HOT_DOCK_C * 10 : RING_HOT_NTC_DC;

	if (was_alarm) {
		skin_lim -= RING_HOT_CLEAR_K * 100;
		ntc_lim -= RING_HOT_CLEAR_K * 10;
	}
	if (skin_cc != INT16_MIN && skin_cc >= skin_lim && skin_cc < 12500) {
		return 1;
	}
	if (ntc_dc != RING_TEMP_UNKNOWN && ntc_dc >= ntc_lim && ntc_dc <= 1000) {
		return 1;
	}
	return 0;
}

uint8_t ring_ppg_should_run(uint8_t profile, uint32_t uptime_s, uint8_t streaming)
{
	uint32_t period = profile == 1 ? RING_PPG_PERIOD_BAL_S : profile == 2 ? RING_PPG_PERIOD_END_S : 0;

	if (streaming || period == 0) {
		return 1;
	}
	return uptime_s % period < RING_PPG_ON_S;
}
