/* AS7058A driver API (PPG path). */
#ifndef ONION_AS7058A_H
#define ONION_AS7058A_H
#include <stddef.h>
#include <stdint.h>
#include <zephyr/device.h>

#define AS7058A_REG_PWR_ON        0x2d
#define AS7058A_REG_INT_CFG       0x32
#define AS7058A_REG_LED_CFG       0x43
#define AS7058A_REG_LED1_ICTRL    0x46
#define AS7058A_REG_PPG1_PDSEL1   0x5a
#define AS7058A_REG_IRQ_ENABLE    0x95
#define AS7058A_REG_PPG_FREQL     0x99
#define AS7058A_REG_PPG_FREQH     0x9a
#define AS7058A_REG_FIFO_THRESHOLD 0xca
#define AS7058A_REG_FIFO_CTRL     0xcb
#define AS7058A_REG_SILICON_ID    0xec
#define AS7058A_REG_SEQ_START     0xf0
#define AS7058A_REG_FIFO_LEVEL0   0xfb
#define AS7058A_REG_FIFO_LEVEL1   0xfc
#define AS7058A_REG_FIFOL         0xfd

#define AS7058A_SILICON_ID        0x92
#define AS7058A_FIFO_WORDS        512

/* FIFO word, 24 bits read as FIFOL, FIFOM, FIFOH: ADC data in bits 23..4,
 * block-frame flag in bit 3, data marker in bits 2..0 (datasheet Figure 49;
 * bit order to be confirmed against the ams chip library). */
#define AS7058A_WORD_MARKER(w)    ((w) & 0x7)
#define AS7058A_WORD_DATA(w)      ((w) >> 4)

/* Configure the green PPG path (LED1, photodiodes 1-3 summed in PPG1) at 25 Hz and start. */
int as7058a_start_ppg(const struct device *dev, uint8_t led_current_code);
int as7058a_stop(const struct device *dev);
/* Drain the FIFO; returns the number of PPG1 samples written to out (20-bit codes). */
int as7058a_read_ppg(const struct device *dev, int32_t *out, size_t max);
#endif
