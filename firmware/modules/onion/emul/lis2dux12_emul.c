/* LIS2DUX12 register emulator for the upstream Zephyr driver (I2C).
 * Register file plus: WHO_AM_I, self-clearing SW_RESET, and OUT_X..Z
 * returning the sim/ring accelerometer at the current simulated time. */
#define DT_DRV_COMPAT st_lis2dux12

#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/emul.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/i2c_emul.h>
#include <onion/sensor_world.h>

#define REG_WHO_AM_I 0x0F
#define REG_CTRL1    0x10
#define REG_CTRL5    0x14
#define REG_STATUS   0x25
#define REG_OUT_X_L  0x28
#define SW_RESET     BIT(5)

struct lis_emul_data {
	uint8_t reg[256];
	uint8_t ptr;
};

static float lsb_mg(const uint8_t *reg)
{
	static const float s[] = {0.061f, 0.122f, 0.244f, 0.488f};

	return s[reg[REG_CTRL5] & 0x3];
}

static void latch_output(struct lis_emul_data *d)
{
	int16_t mg[3];
	uint32_t k = (uint32_t)(k_uptime_get() / (1000 / WORLD_FS));

	world_accel_mg(k ? k - 1 : 0, mg);
	for (int a = 0; a < 3; a++) {
		int16_t raw = (int16_t)(mg[a] / lsb_mg(d->reg));

		d->reg[REG_OUT_X_L + 2 * a] = (uint8_t)raw;
		d->reg[REG_OUT_X_L + 2 * a + 1] = (uint8_t)(raw >> 8);
	}
	d->reg[REG_STATUS] |= 0x01; /* data ready */
}

static int lis_transfer(const struct emul *target, struct i2c_msg *msgs, int num_msgs, int addr)
{
	if (world_fault("accel_nak")) {
		return -EIO;
	}
	struct lis_emul_data *d = target->data;

	for (int m = 0; m < num_msgs; m++) {
		struct i2c_msg *msg = &msgs[m];

		if (!(msg->flags & I2C_MSG_READ)) {
			d->ptr = msg->buf[0];
			for (uint32_t i = 1; i < msg->len; i++) {
				uint8_t r = d->ptr++;

				d->reg[r] = msg->buf[i];
				if (r == REG_CTRL1) {
					d->reg[r] &= ~SW_RESET;   /* reset completes at once */
				}
			}
		} else {
			if (d->ptr == REG_OUT_X_L || d->ptr == REG_STATUS) {
				latch_output(d);
			}
			for (uint32_t i = 0; i < msg->len; i++) {
				msg->buf[i] = d->reg[d->ptr++];
			}
		}
	}
	return 0;
}

static const struct i2c_emul_api lis_api = {.transfer = lis_transfer};

static int lis_emul_init(const struct emul *target, const struct device *parent)
{
	struct lis_emul_data *d = target->data;

	d->reg[REG_WHO_AM_I] = 0x47;
	return 0;
}

#define LIS_EMUL(n)                                                                                \
	static struct lis_emul_data lis_emul_data_##n;                                             \
	EMUL_DT_INST_DEFINE(n, lis_emul_init, &lis_emul_data_##n, NULL, &lis_api, NULL)

DT_INST_FOREACH_STATUS_OKAY(LIS_EMUL)
