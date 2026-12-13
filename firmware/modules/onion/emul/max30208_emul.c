/* MAX30208 emulator: part ID, one-shot conversion into the FIFO. The device
 * at address 0x50 is on the skin side, 0x52 faces outwards. */
#define DT_DRV_COMPAT maxim_max30208

#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/emul.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/i2c_emul.h>
#include <onion/sensor_world.h>
#include "../drivers/max30208/max30208.h"

struct max_emul_data {
	uint8_t reg[256];
	uint8_t ptr;
	uint8_t fifo[2];
	uint8_t fifo_pos;
	uint16_t addr;
};

static void convert(struct max_emul_data *d)
{
	int64_t t = k_uptime_get();
	int32_t mc = d->addr == 0x50 ? world_skin_mc(t) : world_ambient_mc(t);
	int16_t raw = (int16_t)(mc / MAX30208_LSB_MC);

	d->fifo[0] = (uint8_t)(raw >> 8);
	d->fifo[1] = (uint8_t)raw;
	d->fifo_pos = 0;
	d->reg[MAX30208_REG_STATUS] |= MAX30208_STATUS_TEMP_RDY;
	d->reg[MAX30208_REG_FIFO_COUNT] = 1;
}

static int max_transfer(const struct emul *target, struct i2c_msg *msgs, int num_msgs, int addr)
{
	struct max_emul_data *d = target->data;

	d->addr = addr;
	if (world_fault(addr == 0x50 ? "skin_nak" : "shell_nak")) {
		return -EIO;   /* no ACK: sensor unplugged, cracked joint or bus stuck */
	}
	for (int m = 0; m < num_msgs; m++) {
		struct i2c_msg *msg = &msgs[m];

		if (!(msg->flags & I2C_MSG_READ)) {
			d->ptr = msg->buf[0];
			for (uint32_t i = 1; i < msg->len; i++) {
				d->reg[d->ptr] = msg->buf[i];
				if (d->ptr == MAX30208_REG_TEMP_SETUP && (msg->buf[i] & 1)) {
					convert(d);
				}
				d->ptr++;
			}
		} else {
			for (uint32_t i = 0; i < msg->len; i++) {
				if (d->ptr == MAX30208_REG_FIFO_DATA) {
					msg->buf[i] = d->fifo[d->fifo_pos++ & 1];
					d->reg[MAX30208_REG_FIFO_COUNT] = 0;
					continue;   /* FIFO_DATA does not auto-increment */
				}
				msg->buf[i] = d->reg[d->ptr];
				if (d->ptr == MAX30208_REG_STATUS) {
					d->reg[MAX30208_REG_STATUS] = 0;   /* clear on read */
				}
				d->ptr++;
			}
		}
	}
	return 0;
}

static const struct i2c_emul_api max_api = {.transfer = max_transfer};

static int max_emul_init(const struct emul *target, const struct device *parent)
{
	struct max_emul_data *d = target->data;

	d->reg[MAX30208_REG_PART_ID] = MAX30208_PART_ID;
	return 0;
}

#define MAX_EMUL(n)                                                                                \
	static struct max_emul_data max_emul_data_##n;                                             \
	EMUL_DT_INST_DEFINE(n, max_emul_init, &max_emul_data_##n, NULL, &max_api, NULL)

DT_INST_FOREACH_STATUS_OKAY(MAX_EMUL)
