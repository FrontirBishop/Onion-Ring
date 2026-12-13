/* On-ring heart rate estimator. Port of algorithms/hr.py:estimate_hr with a
 * causal filter, so it runs sample by sample on the nRF54LM20.
 *
 * Pure C99 with no Zephyr dependency: the same file builds into the firmware,
 * the Zephyr unit tests and a host shared library used by the Python tests.
 */
#ifndef RING_HR_H
#define RING_HR_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RING_HR_FS        25    /* PPG and accelerometer sample rate, Hz */
#define RING_HR_WIN       200   /* 8 s window */
#define RING_HR_HOP       50    /* 2 s step */
#define RING_HR_LAGS      3     /* motion regressor lags each side */
#define RING_HR_NREG      (3 * (2 * RING_HR_LAGS + 1))
#define RING_HR_MIN_BPM   36.0f
#define RING_HR_MAX_BPM   210.0f
#define RING_HR_STEP_BPM  0.5f

struct ring_biquad {
	float z1[3], z2[3];
};

struct ring_hr {
	struct ring_biquad f_ppg, f_acc[3];
	float ppg[RING_HR_WIN];        /* filtered PPG, circular */
	float acc[3][RING_HR_WIN];     /* filtered accelerometer, circular */
	float x0_ppg, x0_acc[3];       /* first sample, removed to shorten the start-up transient */
	uint32_t n;                    /* samples pushed */
	uint32_t head;                 /* next write index */
	float prev_bpm;                /* smoothed estimate, 0 until the first window */
};

struct ring_hr_out {
	float hr_bpm;    /* smoothed heart rate */
	float raw_bpm;   /* this window's peak before smoothing */
	float quality;   /* 0..1 */
	uint8_t moving;  /* window flagged as motion */
};

void ring_hr_init(struct ring_hr *s);

/* Push one PPG sample (any linear unit) and one accelerometer sample in g.
 * Returns 1 and fills *out when a new 2 s estimate is ready, else 0. */
int ring_hr_push(struct ring_hr *s, float ppg, const float acc_g[3], struct ring_hr_out *out);

#ifdef __cplusplus
}
#endif
#endif
