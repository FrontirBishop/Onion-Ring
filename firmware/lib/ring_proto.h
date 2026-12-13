/* Onion Ring Bluetooth protocol v1 encoders (see docs/ble-protocol.md).
 * Byte-for-byte equal to protocol/onion_proto.py; tests/test_firmware_lib.py checks it. */
#ifndef RING_PROTO_H
#define RING_PROTO_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RING_PROTO_VERSION     1
#define RING_PROTO_HDR         8
#define RING_PROTO_MAX_PAYLOAD 236
#define RING_PROTO_MAX_FRAME   (RING_PROTO_HDR + RING_PROTO_MAX_PAYLOAD)

enum ring_frame_type {
	RING_T_PPG = 0x01, RING_T_ECG = 0x02, RING_T_ACCEL = 0x03, RING_T_TEMP = 0x04,
	RING_T_EDA = 0x05, RING_T_BEAT = 0x06, RING_T_GESTURE = 0x07,
	RING_T_MINUTE = 0x20, RING_T_EVENT = 0x21, RING_T_END = 0x2F,
};

enum ring_opcode {
	RING_OP_GET_INFO = 0x01, RING_OP_SET_TIME = 0x02, RING_OP_STREAM = 0x10,
	RING_OP_SYNC = 0x20, RING_OP_SYNC_ACK = 0x21, RING_OP_SET_PROFILE = 0x30,
	RING_OP_HALO = 0x40, RING_OP_HAPTIC = 0x41, RING_OP_CONTROLLER = 0x50,
};

enum ring_stream_bits {
	RING_STREAM_PPG = 1, RING_STREAM_ECG = 2, RING_STREAM_ACCEL = 4, RING_STREAM_TEMP = 8,
	RING_STREAM_EDA = 16, RING_STREAM_BEATS = 32, RING_STREAM_GESTURES = 64,
};

enum ring_status { RING_ST_OK = 0, RING_ST_BAD_LEN = 1, RING_ST_UNKNOWN_OP = 2, RING_ST_BAD_ARG = 3,
		   RING_ST_REFUSED = 4 /* valid command the ring will not run now: battery gate, cool-down, busy */ };

struct ring_minute {
	uint32_t epoch;
	uint8_t hr_bpm, rmssd_ms, spo2;
	int16_t skin_temp_centi_c;     /* RING_TEMP_NONE = no reading */
	uint16_t steps;
	uint8_t worn : 1, asleep : 1, moving : 1, charging : 1;
};

/* Each returns the number of bytes written to out, or 0 if it does not fit. */
size_t ring_frame_header(uint8_t *out, uint8_t type, uint8_t seq, uint64_t t_ms);
size_t ring_ppg_payload(uint8_t *out, uint8_t channel, uint8_t fs, const int32_t *samples, uint8_t count);
size_t ring_accel_payload(uint8_t *out, uint8_t fs, const int16_t (*xyz_mg)[3], uint8_t count);
size_t ring_beat_payload(uint8_t *out, uint8_t hr_bpm, uint16_t ibi_ms, uint8_t quality);
size_t ring_minute_pack(uint8_t *out, const struct ring_minute *m);
size_t ring_end_payload(uint8_t *out, uint16_t count, uint16_t crc);
uint16_t ring_crc16_ccitt(const uint8_t *data, size_t len, uint16_t crc);

/* Parsed control command. */
struct ring_cmd {
	uint8_t op;
	union {
		uint32_t epoch;                              /* SET_TIME, SYNC, SYNC_ACK */
		struct { uint8_t bits; uint16_t duration_s; } stream;
		uint8_t profile;                             /* SET_PROFILE */
		struct { uint8_t pattern, r, g, b; uint16_t ms; } halo;
		struct { uint8_t pattern, strength; } haptic;
		uint8_t controller;
	};
};

/* Returns a ring_status; on RING_ST_OK *cmd is filled. */
int ring_cmd_parse(const uint8_t *in, size_t len, struct ring_cmd *cmd);

/* minute record and TEMP frames: no temperature reading this minute */
#define RING_TEMP_NONE INT16_MIN

/* GET_INFO health byte: bit set while that part is not answering */
enum {
	RING_HEALTH_AFE = 1, RING_HEALTH_ACCEL = 2, RING_HEALTH_SKIN_T = 4, RING_HEALTH_SHELL_T = 8,
	RING_HEALTH_PMIC = 16,
	RING_HEALTH_OVERTEMP = 32,   /* a sensor reads hotter than normal use allows: take the ring off */
};

#ifdef __cplusplus
}
#endif
#endif
