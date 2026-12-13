/* AS7058A SPI emulator: register file, silicon ID, and a FIFO that fills at
 * 25 Hz from the sim/ring PPG once the sequencer is started. */
#define DT_DRV_COMPAT ams_as7058a

#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/emul.h>
#include <zephyr/drivers/spi.h>
#include <zephyr/drivers/spi_emul.h>
#include <zephyr/logging/log.h>
#include <onion/as7058a.h>
#include <onion/sensor_world.h>

LOG_MODULE_REGISTER(as7058a_emul, LOG_LEVEL_INF);

struct as_emul_data {
	uint8_t reg[256];
	bool running;
	uint32_t next_k;          /* next fixture sample to enter the FIFO */
	uint32_t fifo[AS7058A_FIFO_WORDS];
	uint32_t head, count;
	uint8_t byte_phase;       /* position inside the current 24-bit word */
	uint32_t overflows;
};

static void produce(struct as_emul_data *d)
{
	if (!d->running) {
		return;
	}
	uint32_t avail = (uint32_t)(k_uptime_get() / (1000 / WORLD_FS));   /* samples 0..avail-1 exist */

	while (d->next_k < avail) {
		uint32_t code;

		if (!world_ppg_code(d->next_k, &code)) {
			break;
		}
		uint32_t w = (code & 0xFFFFF) << 4 | 0x0;   /* marker 000: PPG1 */

		if (d->count == AS7058A_FIFO_WORDS) {
			d->overflows++;
		} else {
			d->fifo[(d->head + d->count) % AS7058A_FIFO_WORDS] = w;
			d->count++;
		}
		d->next_k++;
	}
	d->reg[AS7058A_REG_FIFO_LEVEL0] = d->count & 0xff;
	d->reg[AS7058A_REG_FIFO_LEVEL1] = (d->count >> 8) & 0x3;
}

static uint8_t read_reg(struct as_emul_data *d, uint8_t r)
{
	if (r >= AS7058A_REG_FIFOL) {
		if (!d->count) {
			return 0;
		}
		uint8_t b = (uint8_t)(d->fifo[d->head] >> (8 * d->byte_phase));

		if (++d->byte_phase == 3) {
			d->byte_phase = 0;
			d->head = (d->head + 1) % AS7058A_FIFO_WORDS;
			d->count--;
		}
		return b;
	}
	return d->reg[r];
}

static void write_reg(struct as_emul_data *d, uint8_t r, uint8_t v)
{
	d->reg[r] = v;
	if (r == AS7058A_REG_SEQ_START) {
		bool run = v & 1;

		if (run && !d->running) {
			d->next_k = (uint32_t)(k_uptime_get() / (1000 / WORLD_FS));
			d->head = d->count = d->byte_phase = 0;
			LOG_INF("sequencer started at sample %u", d->next_k);
		}
		d->running = run;
	}
}

static int as_io(const struct emul *target, const struct spi_config *config,
		 const struct spi_buf_set *tx_bufs, const struct spi_buf_set *rx_bufs)
{
	if (world_fault("afe_spi")) {
		return -EIO;
	}
	struct as_emul_data *d = target->data;
	uint8_t flat_tx[512] = {0};
	size_t ntx = 0, nrx = 0;

	for (size_t i = 0; tx_bufs && i < tx_bufs->count; i++) {
		const struct spi_buf *b = &tx_bufs->buffers[i];

		if (b->buf) {
			memcpy(flat_tx + ntx, b->buf, b->len);
		}
		ntx += b->len;
	}
	for (size_t i = 0; rx_bufs && i < rx_bufs->count; i++) {
		nrx += rx_bufs->buffers[i].len;
	}
	size_t total = MAX(ntx, nrx);
	uint8_t flat_rx[512] = {0};

	if (total < 2 || total > sizeof(flat_rx)) {
		return -EINVAL;
	}
	uint8_t r = flat_tx[0];
	bool read = flat_tx[1] & 0x80;

	if (read) {
		produce(d);
	}
	for (size_t i = 2; i < total; i++) {
		if (read) {
			flat_rx[i] = read_reg(d, r);
		} else {
			write_reg(d, r, flat_tx[i]);
		}
		if (r < AS7058A_REG_FIFOL) {
			r++;
		}
	}
	size_t pos = 0;

	for (size_t i = 0; rx_bufs && i < rx_bufs->count; i++) {
		const struct spi_buf *b = &rx_bufs->buffers[i];

		if (b->buf) {
			memcpy(b->buf, flat_rx + pos, b->len);
		}
		pos += b->len;
	}
	return 0;
}

static const struct spi_emul_api as_api = {.io = as_io};

static int as_emul_init(const struct emul *target, const struct device *parent)
{
	struct as_emul_data *d = target->data;

	d->reg[AS7058A_REG_SILICON_ID] = AS7058A_SILICON_ID;
	return 0;
}

#define AS_EMUL(n)                                                                                 \
	static struct as_emul_data as_emul_data_##n;                                               \
	EMUL_DT_INST_DEFINE(n, as_emul_init, &as_emul_data_##n, NULL, &as_api, NULL)

DT_INST_FOREACH_STATUS_OKAY(AS_EMUL)
