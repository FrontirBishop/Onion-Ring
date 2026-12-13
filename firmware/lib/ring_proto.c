#include "ring_proto.h"

static void put_u16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static void put_u32(uint8_t *p, uint32_t v) { put_u16(p, (uint16_t)v); put_u16(p + 2, (uint16_t)(v >> 16)); }
static uint16_t get_u16(const uint8_t *p) { return (uint16_t)(p[0] | p[1] << 8); }
static uint32_t get_u32(const uint8_t *p) { return get_u16(p) | (uint32_t)get_u16(p + 2) << 16; }

size_t ring_frame_header(uint8_t *out, uint8_t type, uint8_t seq, uint64_t t_ms)
{
	out[0] = type;
	out[1] = seq;
	for (int i = 0; i < 6; i++) {
		out[2 + i] = (uint8_t)(t_ms >> (8 * i));
	}
	return RING_PROTO_HDR;
}

size_t ring_ppg_payload(uint8_t *out, uint8_t channel, uint8_t fs, const int32_t *samples, uint8_t count)
{
	if (3u + 3u * count > RING_PROTO_MAX_PAYLOAD) {
		return 0;
	}
	out[0] = channel;
	out[1] = fs;
	out[2] = count;
	for (int i = 0; i < count; i++) {
		int32_t v = samples[i];

		v = v > 0x7FFFFF ? 0x7FFFFF : (v < -0x800000 ? -0x800000 : v);
		out[3 + 3 * i] = (uint8_t)v;
		out[4 + 3 * i] = (uint8_t)(v >> 8);
		out[5 + 3 * i] = (uint8_t)(v >> 16);
	}
	return 3u + 3u * count;
}

size_t ring_accel_payload(uint8_t *out, uint8_t fs, const int16_t (*xyz_mg)[3], uint8_t count)
{
	if (2u + 6u * count > RING_PROTO_MAX_PAYLOAD) {
		return 0;
	}
	out[0] = fs;
	out[1] = count;
	for (int i = 0; i < count; i++) {
		for (int a = 0; a < 3; a++) {
			put_u16(out + 2 + 6 * i + 2 * a, (uint16_t)xyz_mg[i][a]);
		}
	}
	return 2u + 6u * count;
}

size_t ring_beat_payload(uint8_t *out, uint8_t hr_bpm, uint16_t ibi_ms, uint8_t quality)
{
	out[0] = hr_bpm;
	put_u16(out + 1, ibi_ms);
	out[3] = quality;
	return 4;
}

size_t ring_minute_pack(uint8_t *out, const struct ring_minute *m)
{
	put_u32(out, m->epoch);
	out[4] = m->hr_bpm;
	out[5] = m->rmssd_ms;
	out[6] = m->spo2;
	put_u16(out + 7, (uint16_t)m->skin_temp_centi_c);
	put_u16(out + 9, m->steps);
	out[11] = (uint8_t)(m->worn | m->asleep << 1 | m->moving << 2 | m->charging << 3);
	return 12;
}

size_t ring_end_payload(uint8_t *out, uint16_t count, uint16_t crc)
{
	put_u16(out, count);
	put_u16(out + 2, crc);
	return 4;
}

uint16_t ring_crc16_ccitt(const uint8_t *data, size_t len, uint16_t crc)
{
	for (size_t i = 0; i < len; i++) {
		crc ^= (uint16_t)data[i] << 8;
		for (int b = 0; b < 8; b++) {
			crc = crc & 0x8000 ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
		}
	}
	return crc;
}

int ring_cmd_parse(const uint8_t *in, size_t len, struct ring_cmd *cmd)
{
	if (len < 1) {
		return RING_ST_BAD_LEN;
	}
	cmd->op = in[0];
	switch (in[0]) {
	case RING_OP_GET_INFO:
		return len == 1 ? RING_ST_OK : RING_ST_BAD_LEN;
	case RING_OP_SET_TIME:
	case RING_OP_SYNC:
	case RING_OP_SYNC_ACK:
		if (len != 5) {
			return RING_ST_BAD_LEN;
		}
		cmd->epoch = get_u32(in + 1);
		return RING_ST_OK;
	case RING_OP_STREAM:
		if (len != 4) {
			return RING_ST_BAD_LEN;
		}
		cmd->stream.bits = in[1];
		cmd->stream.duration_s = get_u16(in + 2);
		return in[1] & 0x80 ? RING_ST_BAD_ARG : RING_ST_OK;
	case RING_OP_SET_PROFILE:
		if (len != 2) {
			return RING_ST_BAD_LEN;
		}
		cmd->profile = in[1];
		return in[1] <= 2 ? RING_ST_OK : RING_ST_BAD_ARG;
	case RING_OP_HALO:
		if (len != 7) {
			return RING_ST_BAD_LEN;
		}
		cmd->halo.pattern = in[1];
		cmd->halo.r = in[2];
		cmd->halo.g = in[3];
		cmd->halo.b = in[4];
		cmd->halo.ms = get_u16(in + 5);
		return RING_ST_OK;
	case RING_OP_HAPTIC:
		if (len != 3) {
			return RING_ST_BAD_LEN;
		}
		cmd->haptic.pattern = in[1];
		cmd->haptic.strength = in[2];
		return RING_ST_OK;
	case RING_OP_CONTROLLER:
		if (len != 2) {
			return RING_ST_BAD_LEN;
		}
		cmd->controller = in[1];
		return in[1] <= 1 ? RING_ST_OK : RING_ST_BAD_ARG;
	default:
		return RING_ST_UNKNOWN_OP;
	}
}
