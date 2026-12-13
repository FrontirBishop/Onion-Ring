#include "ring_hr.h"

#include <math.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

/* RMS of the band-passed accelerometer (all axes) above which a window is
 * treated as motion; in such a window the search floor rises to
 * MOVING_FLOOR_BPM and candidates are credited with HARMONIC_WEIGHT times the
 * power at twice their rate. Must match algorithms/hr.py. */
#define MOTION_THRESH_G  0.02f
#define MOVING_FLOOR_BPM 60.0f
#define HARMONIC_WEIGHT  0.5f
/* (RING_HR_MAX_BPM - RING_HR_MIN_BPM) / RING_HR_STEP_BPM + 1, written out so
 * it is an integer constant (static arrays); keep in step with ring_hr.h */
#define NBINS 349

/* butter(3, [0.6, 3.5] Hz, band, fs = 25 Hz) as second-order sections: b0 b1 b2 a0 a1 a2 */
static const float SOS[3][6] = {
	{2.6313909830e-02f, 5.2627819659e-02f, 2.6313909830e-02f, 1.0f, -1.0400958742e+00f, 5.6312717914e-01f},
	{1.0f, 0.0f, -1.0f, 1.0f, -1.3483477711e+00f, 4.4774059537e-01f},
	{1.0f, -2.0f, 1.0f, 1.0f, -1.8649468001e+00f, 8.8855312542e-01f},
};

static float biquad(struct ring_biquad *f, float x)
{
	for (int k = 0; k < 3; k++) {
		const float *c = SOS[k];
		float y = c[0] * x + f->z1[k];

		f->z1[k] = c[1] * x - c[4] * y + f->z2[k];
		f->z2[k] = c[2] * x - c[5] * y;
		x = y;
	}
	return x;
}

void ring_hr_init(struct ring_hr *s)
{
	memset(s, 0, sizeof(*s));
}

/* Window sample i (0 = oldest) of a circular buffer. */
static inline float at(const float *buf, uint32_t head, int i)
{
	return buf[(head + (uint32_t)i) % RING_HR_WIN];
}

/* Solve the symmetric positive definite system A x = b in place (Cholesky). */
static int chol_solve(float A[RING_HR_NREG][RING_HR_NREG], float b[RING_HR_NREG])
{
	const int n = RING_HR_NREG;

	for (int j = 0; j < n; j++) {
		float d = A[j][j];

		for (int k = 0; k < j; k++) {
			d -= A[j][k] * A[j][k];
		}
		if (d <= 0.0f) {
			return -1;
		}
		d = sqrtf(d);
		A[j][j] = d;
		for (int i = j + 1; i < n; i++) {
			float v = A[i][j];

			for (int k = 0; k < j; k++) {
				v -= A[i][k] * A[j][k];
			}
			A[i][j] = v / d;
		}
	}
	for (int i = 0; i < n; i++) {           /* forward: L y = b */
		float v = b[i];

		for (int k = 0; k < i; k++) {
			v -= A[i][k] * b[k];
		}
		b[i] = v / A[i][i];
	}
	for (int i = n - 1; i >= 0; i--) {      /* back: L^T x = y */
		float v = b[i];

		for (int k = i + 1; k < n; k++) {
			v -= A[k][i] * b[k];
		}
		b[i] = v / A[i][i];
	}
	return 0;
}

/* Regressor r at window index t: accelerometer axis r / (2L+1), circular lag
 * as numpy.roll in the reference implementation. */
static inline float reg(const float acc[3][RING_HR_WIN], const float mean[3], int r, int t)
{
	int axis = r / (2 * RING_HR_LAGS + 1);
	int lag = r % (2 * RING_HR_LAGS + 1) - RING_HR_LAGS;
	int idx = ((t - lag) % RING_HR_WIN + RING_HR_WIN) % RING_HR_WIN;

	return acc[axis][idx] - mean[axis];
}

static void cancel_motion(float seg[RING_HR_WIN], const float acc[3][RING_HR_WIN])
{
	static float A[RING_HR_NREG][RING_HR_NREG];
	float b[RING_HR_NREG];
	float mean[3] = {0};
	float tr = 0.0f;

	for (int a = 0; a < 3; a++) {
		for (int t = 0; t < RING_HR_WIN; t++) {
			mean[a] += acc[a][t];
		}
		mean[a] /= RING_HR_WIN;
	}
	for (int i = 0; i < RING_HR_NREG; i++) {
		float v = 0.0f;

		for (int t = 0; t < RING_HR_WIN; t++) {
			v += reg(acc, mean, i, t) * seg[t];
		}
		b[i] = v;
		for (int j = 0; j <= i; j++) {
			float w = 0.0f;

			for (int t = 0; t < RING_HR_WIN; t++) {
				w += reg(acc, mean, i, t) * reg(acc, mean, j, t);
			}
			A[i][j] = A[j][i] = w;
		}
		tr += A[i][i];
	}
	for (int i = 0; i < RING_HR_NREG; i++) {
		A[i][i] += 1e-6f * tr / RING_HR_NREG + 1e-12f;   /* light ridge for stability */
	}
	if (chol_solve(A, b) != 0) {
		return;
	}
	for (int t = 0; t < RING_HR_WIN; t++) {
		float fit = 0.0f;

		for (int r = 0; r < RING_HR_NREG; r++) {
			fit += b[r] * reg(acc, mean, r, t);
		}
		seg[t] -= fit;
	}
}

/* Goertzel power of a Hann-windowed, mean-removed segment at each bin. */
static void band_power(const float seg[RING_HR_WIN], float p[NBINS])
{
	static float win[RING_HR_WIN];
	static int ready;
	float x[RING_HR_WIN];
	float mean = 0.0f;

	if (!ready) {
		for (int i = 0; i < RING_HR_WIN; i++) {
			win[i] = 0.5f - 0.5f * cosf(2.0f * (float)M_PI * i / (RING_HR_WIN - 1));
		}
		ready = 1;
	}
	for (int i = 0; i < RING_HR_WIN; i++) {
		mean += seg[i];
	}
	mean /= RING_HR_WIN;
	for (int i = 0; i < RING_HR_WIN; i++) {
		x[i] = (seg[i] - mean) * win[i];
	}
	for (int k = 0; k < NBINS; k++) {
		float f = (RING_HR_MIN_BPM + k * RING_HR_STEP_BPM) / 60.0f;
		float c = 2.0f * cosf(2.0f * (float)M_PI * f / RING_HR_FS);
		float s1 = 0.0f, s2 = 0.0f;

		for (int i = 0; i < RING_HR_WIN; i++) {
			float s0 = x[i] + c * s1 - s2;

			s2 = s1;
			s1 = s0;
		}
		p[k] = s1 * s1 + s2 * s2 - c * s1 * s2;
	}
}

static void estimate(struct ring_hr *s, struct ring_hr_out *out)
{
	/* Scratch kept off the stack: about 6 KB, more than a work-queue thread
	 * should carry. The estimator runs from one thread at a time. */
	static float seg[RING_HR_WIN];
	static float acc[3][RING_HR_WIN];
	static float p[NBINS], h[NBINS];
	float ms = 0.0f, sum = 0.0f;
	int moving, best = 0;

	for (int i = 0; i < RING_HR_WIN; i++) {
		seg[i] = at(s->ppg, s->head, i);
		for (int a = 0; a < 3; a++) {
			acc[a][i] = at(s->acc[a], s->head, i);
			ms += acc[a][i] * acc[a][i];
		}
	}
	moving = sqrtf(ms / RING_HR_WIN) > MOTION_THRESH_G;
	if (moving) {
		cancel_motion(seg, acc);
	}
	band_power(seg, p);
	/* second-harmonic credit, motion windows only (see algorithms/hr.py):
	 * bin k is (MIN + k STEP) bpm, so twice that rate is bin 2k + MIN/STEP;
	 * above the band it counts as zero */
	for (int k = 0; k < NBINS; k++) {
		int k2 = 2 * k + (int)(RING_HR_MIN_BPM / RING_HR_STEP_BPM);

		h[k] = p[k] + (moving && k2 < NBINS ? HARMONIC_WEIGHT * p[k2] : 0.0f);
	}
	for (int k = 0; k < NBINS; k++) {
		float bpm = RING_HR_MIN_BPM + k * RING_HR_STEP_BPM;

		p[k] = (moving && bpm < MOVING_FLOOR_BPM) ? 0.0f : h[k];
		if (s->prev_bpm > 0.0f) {
			float d = (bpm - s->prev_bpm) / (moving ? 25.0f : 40.0f);

			p[k] *= expf(-0.5f * d * d);
		}
		sum += p[k];
		if (p[k] > p[best]) {
			best = k;
		}
	}
	if (!(sum > 0.0f)) {
		/* no signal at all: repeat the last estimate, flagged unusable */
		out->hr_bpm = s->prev_bpm;
		out->raw_bpm = 0.0f;
		out->quality = 0.0f;
		out->moving = (uint8_t)moving;
		return;
	}
	float raw = RING_HR_MIN_BPM + best * RING_HR_STEP_BPM;
	/* parabolic refinement between bins */
	if (best > 0 && best < NBINS - 1) {
		float y0 = p[best - 1], y1 = p[best], y2 = p[best + 1];
		float den = y0 - 2.0f * y1 + y2;

		if (den < 0.0f) {
			raw += RING_HR_STEP_BPM * 0.5f * (y0 - y2) / den;
		}
	}
	/* The reference sums power over 4096-point FFT bins (0.366 bpm apart);
	 * rescale so the quality figure means the same thing. */
	float q = sum > 0.0f ? p[best] / sum * (0.366f / RING_HR_STEP_BPM) : 0.0f;

	s->prev_bpm = s->prev_bpm > 0.0f ? 0.6f * raw + 0.4f * s->prev_bpm : raw;
	out->hr_bpm = s->prev_bpm;
	out->raw_bpm = raw;
	q *= 20.0f;
	out->quality = (q > 1.0f ? 1.0f : q) * (moving ? 0.5f : 1.0f);
	out->moving = (uint8_t)moving;
}

int ring_hr_push(struct ring_hr *s, float ppg, const float acc_g[3], struct ring_hr_out *out)
{
	if (s->n == 0) {
		s->x0_ppg = ppg;
		for (int a = 0; a < 3; a++) {
			s->x0_acc[a] = acc_g[a];
		}
	}
	s->ppg[s->head] = biquad(&s->f_ppg, ppg - s->x0_ppg);
	for (int a = 0; a < 3; a++) {
		s->acc[a][s->head] = biquad(&s->f_acc[a], acc_g[a] - s->x0_acc[a]);
	}
	s->head = (s->head + 1) % RING_HR_WIN;
	s->n++;
	if (s->n >= RING_HR_WIN && (s->n - RING_HR_WIN) % RING_HR_HOP == 0) {
		estimate(s, out);
		return 1;
	}
	return 0;
}
