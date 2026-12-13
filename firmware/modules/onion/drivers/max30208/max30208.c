/* Analog Devices MAX30208 temperature sensor, Zephyr sensor API.
 * One-shot conversion on fetch (datasheet 19-100550 rev 1): write 0xC1 to
 * TEMP_SETUP, wait for STATUS.TEMP_RDY, read two bytes from FIFO_DATA. */
#define DT_DRV_COMPAT maxim_max30208

#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/logging/log.h>
#include "max30208.h"

LOG_MODULE_REGISTER(max30208, CONFIG_SENSOR_LOG_LEVEL);

struct max30208_config {
	struct i2c_dt_spec i2c;
};

struct max30208_data {
	int16_t raw;
};

static int max30208_fetch(const struct device *dev, enum sensor_channel chan)
{
	const struct max30208_config *cfg = dev->config;
	struct max30208_data *data = dev->data;
	uint8_t st = 0, b[2];
	int ret = i2c_reg_write_byte_dt(&cfg->i2c, MAX30208_REG_TEMP_SETUP, MAX30208_CONVERT);

	if (ret) {
		return ret;
	}
	for (int i = 0; i < 10 && !(st & MAX30208_STATUS_TEMP_RDY); i++) {
		k_msleep(5);   /* conversion takes about 15 ms */
		ret = i2c_reg_read_byte_dt(&cfg->i2c, MAX30208_REG_STATUS, &st);
		if (ret) {
			return ret;
		}
	}
	if (!(st & MAX30208_STATUS_TEMP_RDY)) {
		return -ETIMEDOUT;
	}
	ret = i2c_burst_read_dt(&cfg->i2c, MAX30208_REG_FIFO_DATA, b, 2);
	if (ret) {
		return ret;
	}
	data->raw = (int16_t)(b[0] << 8 | b[1]);
	return 0;
}

static int max30208_get(const struct device *dev, enum sensor_channel chan, struct sensor_value *val)
{
	struct max30208_data *data = dev->data;

	if (chan != SENSOR_CHAN_AMBIENT_TEMP && chan != SENSOR_CHAN_DIE_TEMP) {
		return -ENOTSUP;
	}
	int32_t mc = data->raw * MAX30208_LSB_MC;

	val->val1 = mc / 1000;
	val->val2 = (mc % 1000) * 1000;
	return 0;
}

static DEVICE_API(sensor, max30208_api) = {
	.sample_fetch = max30208_fetch,
	.channel_get = max30208_get,
};

static int max30208_init(const struct device *dev)
{
	const struct max30208_config *cfg = dev->config;
	uint8_t id;

	if (!i2c_is_ready_dt(&cfg->i2c)) {
		return -ENODEV;
	}
	if (i2c_reg_read_byte_dt(&cfg->i2c, MAX30208_REG_PART_ID, &id) || id != MAX30208_PART_ID) {
		LOG_ERR("part id 0x%02x", id);
		return -EIO;
	}
	return 0;
}

#define MAX30208_DEFINE(n)                                                                         \
	static struct max30208_data max30208_data_##n;                                             \
	static const struct max30208_config max30208_cfg_##n = {.i2c = I2C_DT_SPEC_INST_GET(n)};   \
	SENSOR_DEVICE_DT_INST_DEFINE(n, max30208_init, NULL, &max30208_data_##n,                   \
				     &max30208_cfg_##n, POST_KERNEL, CONFIG_SENSOR_INIT_PRIORITY,  \
				     &max30208_api);

DT_INST_FOREACH_STATUS_OKAY(MAX30208_DEFINE)
