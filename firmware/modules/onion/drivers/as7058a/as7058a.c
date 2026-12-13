/* ams OSRAM AS7058A driver, PPG path, SPI.
 *
 * SPI framing per datasheet Figures 59 and 60 (mode 2: CPOL=1, CPHA=0):
 * byte 0 = register address, byte 1 = RW flag in bit 7 (read = 1), then
 * data bytes with auto-increment. The FIFO is read as a byte stream from
 * FIFOL.
 *
 * The register values written in as7058a_start_ppg follow the register
 * map in DS001077 v2-00. Bit-level settings are a first cut and must be
 * checked against the ams chip library before hardware bring-up. */
#define DT_DRV_COMPAT ams_as7058a

#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/spi.h>
#include <zephyr/logging/log.h>
#include <onion/as7058a.h>

LOG_MODULE_REGISTER(as7058a, CONFIG_SENSOR_LOG_LEVEL);

struct as7058a_config {
	struct spi_dt_spec spi;
};

static int xfer(const struct device *dev, uint8_t reg, bool read, uint8_t *data, size_t len)
{
	const struct as7058a_config *cfg = dev->config;
	uint8_t hdr[2] = {reg, read ? 0x80 : 0x00};
	struct spi_buf tx[2] = {{.buf = hdr, .len = 2}, {.buf = data, .len = len}};
	struct spi_buf_set txs = {.buffers = tx, .count = read ? 1 : 2};

	if (!read) {
		return spi_write_dt(&cfg->spi, &txs);
	}
	struct spi_buf rx[2] = {{.buf = NULL, .len = 2}, {.buf = data, .len = len}};
	struct spi_buf_set rxs = {.buffers = rx, .count = 2};

	return spi_transceive_dt(&cfg->spi, &txs, &rxs);
}

static int wr(const struct device *dev, uint8_t reg, uint8_t v)
{
	return xfer(dev, reg, false, &v, 1);
}

int as7058a_start_ppg(const struct device *dev, uint8_t led_current_code)
{
	/* 25 Hz: PPG_FREQ counts the 1 MHz internal clock (40000 = 0x9C40); first cut */
	const uint16_t period = 40000;
	const uint8_t seq[][2] = {
		{AS7058A_REG_PWR_ON, 0x01},
		{AS7058A_REG_LED_CFG, 0x01},               /* LED driver 1 on */
		{AS7058A_REG_LED1_ICTRL, led_current_code},
		{AS7058A_REG_PPG1_PDSEL1, 0x01},           /* PD1 -> PPG1 */
		{AS7058A_REG_PPG1_PDSEL1 + 1, 0x01},       /* PD2 -> PPG1 */
		{AS7058A_REG_PPG1_PDSEL1 + 2, 0x01},       /* PD3 -> PPG1 */
		{AS7058A_REG_PPG_FREQL, period & 0xff},
		{AS7058A_REG_PPG_FREQH, period >> 8},
		{AS7058A_REG_FIFO_THRESHOLD, 25},           /* interrupt once a second */
		{AS7058A_REG_IRQ_ENABLE, 0x02},            /* irq_en_fifothreshold */
		{AS7058A_REG_SEQ_START, 0x01},
	};

	for (size_t i = 0; i < ARRAY_SIZE(seq); i++) {
		int ret = wr(dev, seq[i][0], seq[i][1]);

		if (ret) {
			return ret;
		}
	}
	return 0;
}

int as7058a_stop(const struct device *dev)
{
	return wr(dev, AS7058A_REG_SEQ_START, 0x00);
}

int as7058a_read_ppg(const struct device *dev, int32_t *out, size_t max)
{
	uint8_t lvl[2];
	uint8_t buf[3 * 32];
	int n = 0;
	int ret = xfer(dev, AS7058A_REG_FIFO_LEVEL0, true, lvl, 2);

	if (ret) {
		return ret;
	}
	size_t words = lvl[0] | (lvl[1] & 0x3) << 8;

	/* Read at most what the caller can take; the rest stays in the FIFO for the next call.
	 * (Reading everything and keeping max silently dropped a backlog, found by fault injection.) */
	words = MIN(words, max);

	while (words) {
		size_t chunk = MIN(words, sizeof(buf) / 3);

		ret = xfer(dev, AS7058A_REG_FIFOL, true, buf, 3 * chunk);
		if (ret) {
			return ret;
		}
		for (size_t i = 0; i < chunk; i++) {
			uint32_t w = buf[3 * i] | buf[3 * i + 1] << 8 | (uint32_t)buf[3 * i + 2] << 16;
			uint8_t mk = AS7058A_WORD_MARKER(w);

			if ((mk == 0 || mk == 1) && (size_t)n < max) {
				out[n++] = (int32_t)AS7058A_WORD_DATA(w);
			}
		}
		words -= chunk;
	}
	return n;
}

static int as7058a_init(const struct device *dev)
{
	const struct as7058a_config *cfg = dev->config;
	uint8_t id;

	if (!spi_is_ready_dt(&cfg->spi)) {
		return -ENODEV;
	}
	if (xfer(dev, AS7058A_REG_SILICON_ID, true, &id, 1) || id != AS7058A_SILICON_ID) {
		LOG_ERR("silicon id 0x%02x, expected 0x%02x", id, AS7058A_SILICON_ID);
		return -EIO;
	}
	LOG_INF("AS7058A found");
	return 0;
}

#define AS7058A_DEFINE(n)                                                                          \
	static const struct as7058a_config as7058a_cfg_##n = {                                     \
		.spi = SPI_DT_SPEC_INST_GET(n, SPI_OP_MODE_CONTROLLER | SPI_WORD_SET(8) |              \
					       SPI_MODE_CPOL | SPI_TRANSFER_MSB),                  \
	};                                                                                         \
	DEVICE_DT_INST_DEFINE(n, as7058a_init, NULL, NULL, &as7058a_cfg_##n, POST_KERNEL,          \
			      CONFIG_SENSOR_INIT_PRIORITY, NULL);

DT_INST_FOREACH_STATUS_OKAY(AS7058A_DEFINE)
