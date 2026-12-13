/* Bluetooth: Onion Ring service (docs/ble-protocol.md), standard Heart Rate
 * and Battery services, bonding policy. */
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/uuid.h>
#include <zephyr/bluetooth/services/hrs.h>
#include <zephyr/bluetooth/services/bas.h>

#include "app.h"

LOG_MODULE_REGISTER(ring_ble, LOG_LEVEL_INF);

#define RING_UUID(n) BT_UUID_128_ENCODE(n, 0x6f6e, 0x696f, 0x6e72, 0x696e67763200)

static const struct bt_uuid_128 svc_uuid = BT_UUID_INIT_128(RING_UUID(0x0a1f0001));
static const struct bt_uuid_128 ctrl_uuid = BT_UUID_INIT_128(RING_UUID(0x0a1f0002));
static const struct bt_uuid_128 live_uuid = BT_UUID_INIT_128(RING_UUID(0x0a1f0003));
static const struct bt_uuid_128 sync_uuid = BT_UUID_INIT_128(RING_UUID(0x0a1f0004));
static const struct bt_uuid_128 status_uuid = BT_UUID_INIT_128(RING_UUID(0x0a1f0005));

static struct bt_conn *conn_cur;
static bool encrypted;
static bool ctrl_ind_on, live_on, sync_on;
static uint8_t stream_bits;
static int64_t stream_until_ms;
static uint8_t live_seq, sync_seq;

/* Pairing policy: new bonds only on the dock (dock supply seen by the PMIC, power.c) or for
 * 30 s after a triple tap. */
static int64_t pair_window_until_ms;

static ssize_t ctrl_write(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			  const void *buf, uint16_t len, uint16_t offset, uint8_t flags);
static ssize_t status_read(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			   void *buf, uint16_t len, uint16_t offset);

static void ctrl_ccc(const struct bt_gatt_attr *attr, uint16_t v) { ctrl_ind_on = v == BT_GATT_CCC_INDICATE; }
static void live_ccc(const struct bt_gatt_attr *attr, uint16_t v) { live_on = v == BT_GATT_CCC_NOTIFY; }
static void sync_ccc(const struct bt_gatt_attr *attr, uint16_t v) { sync_on = v == BT_GATT_CCC_NOTIFY; }

#define ENC_RW (BT_GATT_PERM_READ_ENCRYPT | BT_GATT_PERM_WRITE_ENCRYPT)

/* Attribute order matters to clients that skip descriptor discovery:
 * each CCC directly follows its characteristic value. */
BT_GATT_SERVICE_DEFINE(ring_svc,
	BT_GATT_PRIMARY_SERVICE(&svc_uuid),
	BT_GATT_CHARACTERISTIC(&ctrl_uuid.uuid, BT_GATT_CHRC_WRITE | BT_GATT_CHRC_INDICATE,
			       BT_GATT_PERM_WRITE_ENCRYPT, NULL, ctrl_write, NULL),
	BT_GATT_CCC(ctrl_ccc, ENC_RW),
	BT_GATT_CHARACTERISTIC(&live_uuid.uuid, BT_GATT_CHRC_NOTIFY, BT_GATT_PERM_NONE, NULL, NULL, NULL),
	BT_GATT_CCC(live_ccc, ENC_RW),
	BT_GATT_CHARACTERISTIC(&sync_uuid.uuid, BT_GATT_CHRC_NOTIFY, BT_GATT_PERM_NONE, NULL, NULL, NULL),
	BT_GATT_CCC(sync_ccc, ENC_RW),
	BT_GATT_CHARACTERISTIC(&status_uuid.uuid, BT_GATT_CHRC_READ, BT_GATT_PERM_READ_ENCRYPT,
			       status_read, NULL, NULL),
);

#define ATTR_CTRL (&ring_svc.attrs[2])
#define ATTR_LIVE (&ring_svc.attrs[5])
#define ATTR_SYNC (&ring_svc.attrs[8])

static ssize_t status_read(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			   void *buf, uint16_t len, uint16_t offset)
{
	uint8_t st[8] = {0};
	uint32_t pending = (uint32_t)store_count();

	st[0] = bt_bas_get_battery_level();
	st[1] = 1 /* worn */ | (app_on_dock() ? 2 : 0) | (power_charging() ? 4 : 0) | (stream_bits ? 8 : 0);
	st[2] = app_profile();
	memcpy(&st[4], &pending, 4);
	return bt_gatt_attr_read(conn, attr, buf, len, offset, st, sizeof(st));
}

/* ---- control point ---- */
static struct bt_gatt_indicate_params ind;
static uint8_t ind_buf[8];

static void respond(uint8_t op, uint8_t status)
{
	if (!conn_cur || !ctrl_ind_on) {
		return;
	}
	ind_buf[0] = op;
	ind_buf[1] = status;
	ind.attr = ATTR_CTRL;
	ind.data = ind_buf;
	ind.len = 2;
	ind.func = NULL;
	if (op == RING_OP_GET_INFO && status == RING_ST_OK) {
		uint32_t caps = RING_STREAM_PPG | RING_STREAM_ACCEL | RING_STREAM_BEATS;

		ind_buf[2] = RING_PROTO_VERSION;
		memcpy(&ind_buf[3], &caps, 4);
		ind_buf[7] = sensors_health();
		ind.len = 8;
	}
	bt_gatt_indicate(conn_cur, &ind);
}

/* Sync runs on its own work queue: notifications there may wait for
 * buffers, which the system work queue must never do. */
static void sync_work_fn(struct k_work *w);
static K_WORK_DEFINE(sync_work, sync_work_fn);
static K_THREAD_STACK_DEFINE(sync_stack, 2048);
static struct k_work_q sync_q;
static uint32_t sync_from;

static ssize_t ctrl_write(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			  const void *buf, uint16_t len, uint16_t offset, uint8_t flags)
{
	struct ring_cmd cmd;
	int st = ring_cmd_parse(buf, len, &cmd);

	if (st == RING_ST_OK) {
		switch (cmd.op) {
		case RING_OP_SET_TIME:
			app_set_time(cmd.epoch);
			break;
		case RING_OP_STREAM:
			stream_bits = cmd.stream.duration_s ? cmd.stream.bits : 0;
			stream_until_ms = k_uptime_get() + cmd.stream.duration_s * 1000LL;
			LOG_INF("stream bits 0x%02x for %u s", stream_bits, cmd.stream.duration_s);
			break;
		case RING_OP_SYNC:
			sync_from = cmd.epoch;
			k_work_submit_to_queue(&sync_q, &sync_work);
			break;
		case RING_OP_SYNC_ACK:
			store_ack(cmd.epoch);
			break;
		case RING_OP_SET_PROFILE:
			app_set_profile(cmd.profile);
			break;
		case RING_OP_HALO:
			halo_set(cmd.halo.r, cmd.halo.g, cmd.halo.b);
			break;
		case RING_OP_HAPTIC:
			switch (haptic_play(cmd.haptic.pattern, cmd.haptic.strength)) {
			case 0:
				break;
			case -EINVAL:
				st = RING_ST_BAD_ARG;
				break;
			default:        /* battery gate, cool-down, already running */
				st = RING_ST_REFUSED;
				break;
			}
			break;
		default:
			break; /* CONTROLLER: accepted, output not modelled yet */
		}
	}
	respond(len ? ((const uint8_t *)buf)[0] : 0, (uint8_t)st);
	return len;
}

bool ble_streaming(void)
{
	if (stream_bits && k_uptime_get() > stream_until_ms) {
		stream_bits = 0;
	}
	return conn_cur != NULL && stream_bits != 0;
}

/* ---- live and sync frames ---- */
void ble_send_beat(uint64_t t_ms, const struct ring_hr_out *o)
{
	uint8_t f[RING_PROTO_HDR + 4];
	uint8_t bpm = (uint8_t)(o->hr_bpm + 0.5f);

	bt_hrs_notify(bpm);
	if (stream_bits && k_uptime_get() > stream_until_ms) {
		stream_bits = 0;
	}
	if (!conn_cur || !encrypted || !live_on || !(stream_bits & RING_STREAM_BEATS)) {
		return;
	}
	ring_frame_header(f, RING_T_BEAT, live_seq++, t_ms);
	ring_beat_payload(f + RING_PROTO_HDR, bpm, (uint16_t)(60000.0f / o->hr_bpm),
			  (uint8_t)(o->quality * 100.0f));
	bt_gatt_notify(conn_cur, ATTR_LIVE, f, sizeof(f));
}

static void sync_work_fn(struct k_work *w)
{
	uint8_t f[RING_PROTO_MAX_FRAME];
	uint16_t crc = 0xFFFF, sent = 0;
	size_t i = 0, n = store_count();
	const size_t per_frame = (RING_PROTO_MAX_PAYLOAD - 1) / 12;

	if (!conn_cur || !sync_on) {
		return;
	}
	while (i < n) {
		uint8_t cnt = 0;
		size_t off = RING_PROTO_HDR + 1;

		for (; i < n && cnt < per_frame; i++) {
			const struct ring_minute *m = store_get(i);

			if (m->epoch < sync_from) {
				continue;
			}
			ring_minute_pack(f + off, m);
			crc = ring_crc16_ccitt(f + off, 12, crc);
			off += 12;
			cnt++;
		}
		if (!cnt) {
			break;
		}
		ring_frame_header(f, RING_T_MINUTE, sync_seq++, app_time_ms());
		f[RING_PROTO_HDR] = cnt;
		sent += cnt;
		if (bt_gatt_notify(conn_cur, ATTR_SYNC, f, off)) {
			LOG_ERR("sync notify failed");
			return;
		}
	}
	ring_frame_header(f, RING_T_END, sync_seq++, app_time_ms());
	ring_end_payload(f + RING_PROTO_HDR, sent, crc);
	if (bt_gatt_notify(conn_cur, ATTR_SYNC, f, RING_PROTO_HDR + 4)) {
		LOG_ERR("sync END notify failed");
	}
	LOG_INF("sync: %u records, crc 0x%04x", sent, crc);
}

/* ---- connection, security, advertising ---- */
static const struct bt_data ad[] = {
	BT_DATA_BYTES(BT_DATA_FLAGS, BT_LE_AD_GENERAL | BT_LE_AD_NO_BREDR),
	BT_DATA_BYTES(BT_DATA_UUID16_SOME, BT_UUID_16_ENCODE(BT_UUID_HRS_VAL), BT_UUID_16_ENCODE(BT_UUID_BAS_VAL)),
	BT_DATA(BT_DATA_NAME_COMPLETE, CONFIG_BT_DEVICE_NAME, sizeof(CONFIG_BT_DEVICE_NAME) - 1),
};
static const struct bt_data sd[] = {
	BT_DATA_BYTES(BT_DATA_UUID128_ALL, RING_UUID(0x0a1f0001)),
};

/* Advertising: fast (30 to 60 ms) for 30 s after boot or a disconnect so the phone reconnects
 * quickly, then every 2 s. Staying fast costs about 70 uA more than the whole 2 s budget
 * (sim/power/power_model.py), which is one to two days of battery. */
#define ADV_FAST_S 30
#define ADV_SLOW BT_LE_ADV_PARAM(BT_LE_ADV_OPT_CONN, 0x0C80, 0x0C80, NULL)   /* 2.0 s */

static void adv_slow_fn(struct k_work *w)
{
	int err;

	if (conn_cur) {
		return;
	}
	bt_le_adv_stop();
	err = bt_le_adv_start(ADV_SLOW, ad, ARRAY_SIZE(ad), sd, ARRAY_SIZE(sd));
	if (err && err != -EALREADY) {
		LOG_ERR("slow advertising failed (%d)", err);
	} else {
		LOG_INF("advertising every 2 s");
	}
}
static K_WORK_DELAYABLE_DEFINE(adv_slow_work, adv_slow_fn);

static void adv_start(void)
{
	int err = bt_le_adv_start(BT_LE_ADV_CONN_FAST_1, ad, ARRAY_SIZE(ad), sd, ARRAY_SIZE(sd));

	if (err && err != -EALREADY) {
		LOG_ERR("advertising failed (%d)", err);
	}
	k_work_reschedule(&adv_slow_work, K_SECONDS(ADV_FAST_S));
}

static void connected(struct bt_conn *conn, uint8_t err)
{
	if (err) {
		return;
	}
	conn_cur = bt_conn_ref(conn);
	encrypted = false;
	LOG_INF("connected");
}

static void disconnected(struct bt_conn *conn, uint8_t reason)
{
	if (conn_cur) {
		bt_conn_unref(conn_cur);
		conn_cur = NULL;
	}
	encrypted = false;
	stream_bits = 0;
	LOG_INF("disconnected (0x%02x)", reason);
}

static void recycled(void)
{
	adv_start();
}

static void security_changed(struct bt_conn *conn, bt_security_t level, enum bt_security_err err)
{
	struct bt_conn_info info;

	bt_conn_get_info(conn, &info);
	encrypted = !err && level >= BT_SECURITY_L2;
	LOG_INF("security level %d, err %d, secure connections %s", level, err,
		(info.security.flags & BT_SECURITY_FLAG_SC) ? "yes" : "no");
}

BT_CONN_CB_DEFINE(conn_cb) = {
	.connected = connected,
	.disconnected = disconnected,
	.recycled = recycled,
	.security_changed = security_changed,
};

static enum bt_security_err pairing_accept(struct bt_conn *conn, const struct bt_conn_pairing_feat *const feat)
{
	if (app_on_dock() || k_uptime_get() < pair_window_until_ms) {
		return BT_SECURITY_ERR_SUCCESS;
	}
	LOG_WRN("pairing refused: not on dock and no triple-tap window");
	return BT_SECURITY_ERR_PAIR_NOT_ALLOWED;
}

static struct bt_conn_auth_cb auth_cb = {
	.pairing_accept = pairing_accept,
};

int ble_start(void)
{
	int err = bt_enable(NULL);

	if (err) {
		return err;
	}
	bt_conn_auth_cb_register(&auth_cb);
	k_work_queue_start(&sync_q, sync_stack, K_THREAD_STACK_SIZEOF(sync_stack), K_PRIO_PREEMPT(8), NULL);
	adv_start();
	return 0;
}
