/* nPM1304 register emulator: 16-bit (base, offset) register file for the
 * upstream mfd, regulator, LED and charger drivers. LED SET/CLR tasks drive the
 * simulated halo so tests can see it. The ADC tasks convert the simulated cell
 * voltage and battery thermistor (sensor_world.c); VBUS status follows the
 * simulated dock; the charger enable tasks are reported to the world. */
#define DT_DRV_COMPAT nordic_npm1304

#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/emul.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/i2c_emul.h>
#include <math.h>
#include <onion/sensor_world.h>

#define NBASE 0x16
#define LED_BASE 0x0A
#define VBUS_BASE 0x02
#define CHGR_BASE 0x03
#define ADC_BASE 0x05
#define NTC_R0 10000.0
#define NTC_BETA 3380.0

struct npm_emul_data {
	uint8_t reg[NBASE][256];
	uint8_t base, off;
};

/* ADC results block at ADC base 0x10, laid out as the charger driver reads it */
static void adc_convert(struct npm_emul_data *d)
{
	int64_t now = k_uptime_get();
	uint16_t vbat = (uint16_t)(world_battery_mv(now) * 1024 / 5000);
	int32_t mc = world_ntc_mc(now);
	uint16_t ntc = 1023;                       /* open thermistor reads full scale */
	uint8_t *r = &d->reg[ADC_BASE][0x10];

	if (mc != INT32_MIN) {
		double res = NTC_R0 * exp(NTC_BETA * (1.0 / (mc / 1000.0 + 273.15) - 1.0 / 298.15));

		ntc = (uint16_t)(1024.0 * res / (res + NTC_R0));
	}
	r[0] = world_charger_on() && world_docked(now) ? 0x0F : 0x04;   /* charging / discharging */
	r[1] = vbat >> 2;
	r[2] = ntc >> 2;
	r[3] = 360 >> 2;                           /* die temperature code, about 37 C */
	r[5] = (vbat & 3) | ((ntc & 3) << 2);
}

static void on_write(struct npm_emul_data *d, uint8_t base, uint8_t off, uint8_t v)
{
	if (base == ADC_BASE && off <= 2 && v) {
		adc_convert(d);
	}
	if (base == CHGR_BASE && v && (off == 0x04 || off == 0x05)) {
		d->reg[CHGR_BASE][0x04] = off == 0x04;     /* BCHGENABLESET reads back the state */
		world_charger_set(off == 0x04);
	}
	if (base == LED_BASE && off >= 3 && off <= 8 && v) {
		int led = (off - 3) / 2;

		world_halo_set(led, ((off - 3) % 2) == 0);   /* 3,5,7 = SET; 4,6,8 = CLR */
	}
}

static int npm_transfer(const struct emul *target, struct i2c_msg *msgs, int num_msgs, int addr)
{
	struct npm_emul_data *d = target->data;

	for (int m = 0; m < num_msgs; m++) {
		struct i2c_msg *msg = &msgs[m];
		uint32_t i = 0;

		if (!(msg->flags & I2C_MSG_READ)) {
			if (msg->len >= 2 && m == 0) {
				d->base = msg->buf[0];
				d->off = msg->buf[1];
				i = 2;
			}
			for (; i < msg->len; i++) {
				if (d->base < NBASE) {
					d->reg[d->base][d->off] = msg->buf[i];
					on_write(d, d->base, d->off, msg->buf[i]);
				}
				d->off++;
			}
		} else {
			if (world_fault("pmic_nak")) {
				return -EIO;
			}
			d->reg[VBUS_BASE][0x07] = world_docked(k_uptime_get()) ? 1 : 0;
			d->reg[CHGR_BASE][0x34] = world_charger_on() && world_docked(k_uptime_get()) ? 0x08 : 0;
			if (world_fault("pmic_cfg")) {      /* charge current register reads back wrong */
				d->reg[CHGR_BASE][0x08] = 200;
			}
			for (; i < msg->len; i++) {
				msg->buf[i] = d->base < NBASE ? d->reg[d->base][d->off] : 0;
				d->off++;
			}
		}
	}
	return 0;
}

static const struct i2c_emul_api npm_api = {.transfer = npm_transfer};

static int npm_emul_init(const struct emul *target, const struct device *parent)
{
	return 0;
}

#define NPM_EMUL(n)                                                                                \
	static struct npm_emul_data npm_emul_data_##n;                                             \
	EMUL_DT_INST_DEFINE(n, npm_emul_init, &npm_emul_data_##n, NULL, &npm_api, NULL)

DT_INST_FOREACH_STATUS_OKAY(NPM_EMUL)
