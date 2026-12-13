/* Simulated phone for BabbleSim: finds the ring, checks that unencrypted
 * access is refused, bonds with LE Secure Connections, streams heart rate,
 * syncs minute records and compares everything with the fixture's ground
 * truth. Exits 0 on pass, 1 on fail. */
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/uuid.h>
#include "nsi_main.h"

#include "ring_proto.h"
#include "fixture.h"

#define RING_UUID(n) BT_UUID_128_ENCODE(n, 0x6f6e, 0x696f, 0x6e72, 0x696e67763200)

#define EPOCH 1796000000u   /* 2026-11-29, set on the ring by SET_TIME */
#define STREAM_S 140

static struct bt_conn *conn;
static K_SEM_DEFINE(sem_conn, 0, 1);
static K_SEM_DEFINE(sem_disc, 0, 1);
static K_SEM_DEFINE(sem_write, 0, 1);
static K_SEM_DEFINE(sem_sec, 0, 1);
static K_SEM_DEFINE(sem_sync_end, 0, 1);
static uint8_t write_err;
static int sec_ok, sec_sc;
static uint16_t h_ctrl, h_live, h_sync, h_smp;   /* value handles */
static int64_t set_time_uptime_ms;

static int fails;
static K_SEM_DEFINE(sem_info, 0, 1);
static K_SEM_DEFINE(sem_disconn, 0, 1);
static int info_health = -1;

/* Fault scenarios (firmware/bsim/run_faults.sh) relax or add checks:
 *   HR_MISSING_OK   windows the ring may miss while a part is down (default 2)
 *   EXPECT_HEALTH   health byte GET_INFO must report right after boot
 *   DFU_DROP_AT     drop the link after this many bytes of the update, reconnect and resume
 *   START_DELAY_S   the phone starts scanning this late (ring has dropped to slow advertising)
 *   DFU_CORRUPT_AT  flip one byte of the image at this offset; the ring must refuse it */
#ifndef HR_MISSING_OK
#define HR_MISSING_OK 2
#endif
#define CHECK(cond, ...) do { if (!(cond)) { printk("FAIL: " __VA_ARGS__); printk("\n"); fails++; } \
			      else { printk("ok: " __VA_ARGS__); printk("\n"); } } while (0)

/* ---- results ---- */
static int n_beats;
static float abs_err_sum;
static int16_t est_dbpm[FIXTURE_NTRUTH];
static int n_minutes;
static struct { uint32_t epoch; uint8_t hr; uint8_t moving; } minutes[8];
static uint16_t crc_calc = 0xFFFF, end_count, end_crc;

static uint8_t live_cb(struct bt_conn *c, struct bt_gatt_subscribe_params *p, const void *data, uint16_t len)
{
	const uint8_t *d = data;

	if (!data || len < RING_PROTO_HDR + 4 || d[0] != RING_T_BEAT) {
		return BT_GATT_ITER_CONTINUE;
	}
	uint64_t t = 0;

	for (int i = 0; i < 6; i++) {
		t |= (uint64_t)d[2 + i] << (8 * i);
	}
	/* back to fixture time: window centre c = 4 s + 2 s * k */
	int64_t fixture_ms = (int64_t)(t - (uint64_t)EPOCH * 1000) + set_time_uptime_ms - 40;
	int k = (int)((fixture_ms - 4000 + 1000) / 2000);
	uint8_t bpm = d[8];

	if (k >= 0 && k < FIXTURE_NTRUTH) {
		est_dbpm[k] = bpm * 10;
		abs_err_sum += fabsf(bpm - fixture_truth_dbpm[k] / 10.0f);
		n_beats++;
		if (k % 5 == 0) {
			printk("t=%3d s  ring %3u bpm  truth %3d.%d bpm  quality %u\n", 4 + 2 * k, bpm,
			       fixture_truth_dbpm[k] / 10, fixture_truth_dbpm[k] % 10, d[11]);
		}
	}
	return BT_GATT_ITER_CONTINUE;
}

static uint8_t sync_cb(struct bt_conn *c, struct bt_gatt_subscribe_params *p, const void *data, uint16_t len)
{
	const uint8_t *d = data;

	if (!data || len < RING_PROTO_HDR + 1) {
		return BT_GATT_ITER_CONTINUE;
	}
	if (d[0] == RING_T_MINUTE) {
		uint8_t cnt = d[8];

		crc_calc = ring_crc16_ccitt(d + 9, 12u * cnt, crc_calc);
		for (int i = 0; i < cnt && n_minutes < 8; i++) {
			const uint8_t *r = d + 9 + 12 * i;

			minutes[n_minutes].epoch = r[0] | r[1] << 8 | r[2] << 16 | (uint32_t)r[3] << 24;
			minutes[n_minutes].hr = r[4];
			minutes[n_minutes].moving = (r[11] >> 2) & 1;
			n_minutes++;
		}
	} else if (d[0] == RING_T_END) {
		end_count = d[8] | d[9] << 8;
		end_crc = d[10] | d[11] << 8;
		k_sem_give(&sem_sync_end);
	}
	return BT_GATT_ITER_CONTINUE;
}

static uint8_t ctrl_cb(struct bt_conn *c, struct bt_gatt_subscribe_params *p, const void *data, uint16_t len)
{
	if (data && len >= 2) {
		const uint8_t *d = data;

		if (d[1] != 0) {
			printk("control response op 0x%02x status %u\n", d[0], d[1]);
		}
		if (d[0] == RING_OP_GET_INFO && d[1] == 0 && len >= 8) {
			info_health = d[7];
			k_sem_give(&sem_info);
		}
	}
	return BT_GATT_ITER_CONTINUE;
}

/* ---- GATT helpers ---- */
static void write_cb(struct bt_conn *c, uint8_t err, struct bt_gatt_write_params *p)
{
	write_err = err;
	k_sem_give(&sem_write);
}

static int write_handle(uint16_t handle, const uint8_t *buf, uint16_t len)
{
	static struct bt_gatt_write_params wp;

	wp.handle = handle;
	wp.offset = 0;
	wp.data = buf;
	wp.length = len;
	wp.func = write_cb;
	if (bt_gatt_write(conn, &wp)) {
		return -1;
	}
	k_sem_take(&sem_write, K_SECONDS(5));
	return write_err;
}

static int write_ctrl(const uint8_t *buf, uint16_t len)
{
	return write_handle(h_ctrl, buf, len);
}

#ifdef DFU_IMAGE_H
#include DFU_IMAGE_H
#include "smp_dfu.h"
#endif

static struct bt_gatt_discover_params disc;

static const uint8_t smp_char_uuid[16] = {BT_UUID_128_ENCODE(0xda2e7828, 0xfbce, 0x4e01, 0xae9e, 0x261174997c48)};

static uint8_t disc_cb(struct bt_conn *c, const struct bt_gatt_attr *attr, struct bt_gatt_discover_params *p)
{
	if (!attr) {
		k_sem_give(&sem_disc);
		return BT_GATT_ITER_STOP;
	}
	const struct bt_gatt_chrc *ch = attr->user_data;
	const struct bt_uuid_128 *u = (const struct bt_uuid_128 *)ch->uuid;

	if (ch->uuid->type == BT_UUID_TYPE_128) {
		uint32_t id = u->val[12] | u->val[13] << 8 | u->val[14] << 16 | (uint32_t)u->val[15] << 24;

		if (!memcmp(u->val, smp_char_uuid, 16)) {
			h_smp = ch->value_handle;
		} else if (id == 0x0a1f0002) {
			h_ctrl = ch->value_handle;
		} else if (id == 0x0a1f0003) {
			h_live = ch->value_handle;
		} else if (id == 0x0a1f0004) {
			h_sync = ch->value_handle;
		}
	}
	return BT_GATT_ITER_CONTINUE;
}

static struct bt_gatt_subscribe_params sub_ctrl, sub_live, sub_sync;

static int subscribe(struct bt_gatt_subscribe_params *s, uint16_t value, uint16_t ccc_val, bt_gatt_notify_func_t fn)
{
	s->value_handle = value;
	s->ccc_handle = value + 1;   /* ring places each CCC right after its value */
	s->value = ccc_val;
	s->notify = fn;
	return bt_gatt_subscribe(conn, s);
}

/* ---- connection ---- */
static void connected(struct bt_conn *c, uint8_t err)
{
	if (err) {
		printk("connect failed 0x%02x\n", err);
		return;
	}
	k_sem_give(&sem_conn);
}

static void disconnected(struct bt_conn *c, uint8_t reason)
{
	printk("disconnected (reason 0x%02x)\n", reason);
	if (c == conn) {
		bt_conn_unref(conn);
		conn = NULL;
	}
	k_sem_give(&sem_disconn);
}

static void security_changed(struct bt_conn *c, bt_security_t level, enum bt_security_err err)
{
	struct bt_conn_info info;

	bt_conn_get_info(c, &info);
	sec_ok = !err && level >= BT_SECURITY_L2;
	sec_sc = !!(info.security.flags & BT_SECURITY_FLAG_SC);
	k_sem_give(&sem_sec);
}

BT_CONN_CB_DEFINE(cb) = { .connected = connected, .disconnected = disconnected,
			  .security_changed = security_changed };

static bool name_match(struct bt_data *data, void *user)
{
	bool *found = user;

	if (data->type == BT_DATA_NAME_COMPLETE && data->data_len == 10 && !memcmp(data->data, "Onion Ring", 10)) {
		*found = true;
		return false;
	}
	return true;
}

static void scan_cb(const bt_addr_le_t *addr, int8_t rssi, uint8_t type, struct net_buf_simple *ad)
{
	bool found = false;

	if (conn) {
		return;
	}
	bt_data_parse(ad, name_match, &found);
	if (!found) {
		return;
	}
	bt_le_scan_stop();
	printk("found Onion Ring, rssi %d\n", rssi);
	if (bt_conn_le_create(addr, BT_CONN_LE_CREATE_CONN, BT_LE_CONN_PARAM_DEFAULT, &conn)) {
		printk("create conn failed\n");
	}
}

int main(void)
{
	uint8_t cmd[8];

	bt_enable(NULL);
#ifdef START_DELAY_S
	k_sleep(K_SECONDS(START_DELAY_S));
#endif
	bt_le_scan_start(BT_LE_SCAN_PASSIVE, scan_cb);
	if (k_sem_take(&sem_conn, K_SECONDS(30))) {
		printk("FAIL: no connection\n");
		nsi_exit(1);
	}
	printk("connected at %lld ms\n", k_uptime_get());

	disc.uuid = NULL;
	disc.func = disc_cb;
	disc.start_handle = BT_ATT_FIRST_ATTRIBUTE_HANDLE;
	disc.end_handle = BT_ATT_LAST_ATTRIBUTE_HANDLE;
	disc.type = BT_GATT_DISCOVER_CHARACTERISTIC;
	bt_gatt_discover(conn, &disc);
	k_sem_take(&sem_disc, K_SECONDS(5));
	CHECK(h_ctrl && h_live && h_sync, "Onion Ring service discovered (control %u, live %u, sync %u)",
	      h_ctrl, h_live, h_sync);

	/* 1. Unencrypted write must be refused */
	cmd[0] = RING_OP_GET_INFO;
	int e = write_ctrl(cmd, 1);

	CHECK(e == BT_ATT_ERR_INSUFFICIENT_ENCRYPTION || e == BT_ATT_ERR_AUTHENTICATION,
	      "unencrypted control write refused (ATT error 0x%02x)", e);
	if (h_smp) {
		uint8_t ccc[2] = {1, 0};

		e = write_handle(h_smp + 1, ccc, 2);
		CHECK(e == BT_ATT_ERR_INSUFFICIENT_ENCRYPTION || e == BT_ATT_ERR_AUTHENTICATION,
		      "firmware update service refused without encryption (ATT error 0x%02x)", e);
	}

	/* 2. Bond with LE Secure Connections */
	bt_conn_set_security(conn, BT_SECURITY_L2);
	k_sem_take(&sem_sec, K_SECONDS(10));
	CHECK(sec_ok && sec_sc, "link encrypted with LE Secure Connections");

	/* 3. Subscribe and start streaming */
	CHECK(subscribe(&sub_ctrl, h_ctrl, BT_GATT_CCC_INDICATE, ctrl_cb) == 0, "subscribed to control");
	CHECK(subscribe(&sub_live, h_live, BT_GATT_CCC_NOTIFY, live_cb) == 0, "subscribed to live");
	CHECK(subscribe(&sub_sync, h_sync, BT_GATT_CCC_NOTIFY, sync_cb) == 0, "subscribed to sync");
	k_sleep(K_MSEC(300));

	cmd[0] = RING_OP_GET_INFO;
	CHECK(write_ctrl(cmd, 1) == 0 && k_sem_take(&sem_info, K_SECONDS(2)) == 0,
	      "GET_INFO answered, part health 0x%02x", info_health);
#ifdef EXPECT_HEALTH
	CHECK(info_health == EXPECT_HEALTH, "ring reports the failed part in GET_INFO (health 0x%02x, want 0x%02x)",
	      info_health, EXPECT_HEALTH);
#endif

	cmd[0] = RING_OP_SET_TIME;
	sys_put_le32(EPOCH, &cmd[1]);
	set_time_uptime_ms = k_uptime_get();
	CHECK(write_ctrl(cmd, 5) == 0, "SET_TIME accepted");
	cmd[0] = RING_OP_STREAM;
	cmd[1] = RING_STREAM_BEATS;
	sys_put_le16(STREAM_S, &cmd[2]);
	CHECK(write_ctrl(cmd, 4) == 0, "STREAM beats accepted");
	cmd[0] = RING_OP_SET_PROFILE;
	cmd[1] = 9;
	CHECK(write_ctrl(cmd, 2) == 0, "bad SET_PROFILE written (ring answers with status 3 on control)");

	cmd[0] = RING_OP_HALO;
	cmd[1] = 1; cmd[2] = 255; cmd[3] = 0; cmd[4] = 255;
	sys_put_le16(2000, &cmd[5]);
	CHECK(write_ctrl(cmd, 7) == 0, "HALO magenta accepted");
	cmd[0] = RING_OP_HAPTIC;
	cmd[1] = 2; cmd[2] = 255;
	CHECK(write_ctrl(cmd, 3) == 0, "HAPTIC double tap accepted");

	/* 4. Let the fixture play out: 60 s rest, then 60 s walking */
	k_sleep(K_SECONDS(124));

	int covered = 0;
	for (int k = 0; k < FIXTURE_NTRUTH; k++) {
		covered += est_dbpm[k] != 0;
	}
	float mae = n_beats ? abs_err_sum / n_beats : 99.0f;
	printk("streamed estimates: %d of %d windows, MAE %d.%02d bpm\n", n_beats, FIXTURE_NTRUTH,
	       (int)mae, (int)(mae * 100) % 100);
	CHECK(covered >= FIXTURE_NTRUTH - HR_MISSING_OK, "heart rate streamed for %d of %d windows (may miss %d)",
	      covered, FIXTURE_NTRUTH, HR_MISSING_OK);
	CHECK(mae <= 5.0f, "streamed heart rate MAE <= 5 bpm (rest and walking)");

	/* 5. Sync stored minutes */
	cmd[0] = RING_OP_SYNC;
	sys_put_le32(0, &cmd[1]);
	CHECK(write_ctrl(cmd, 5) == 0, "SYNC accepted");
	CHECK(k_sem_take(&sem_sync_end, K_SECONDS(5)) == 0, "sync ended with END frame");
	CHECK(end_count == n_minutes && end_crc == crc_calc,
	      "END count %u and CRC 0x%04x match the records received (%d, 0x%04x)",
	      end_count, end_crc, n_minutes, crc_calc);
	for (int i = 0; i < n_minutes; i++) {
		printk("minute %u: hr %u bpm, moving %u\n", minutes[i].epoch, minutes[i].hr, minutes[i].moving);
	}
	CHECK(n_minutes >= 1 && minutes[0].epoch % 60 == 0, "minute records are minute-aligned");

#ifdef DFU_IMAGE_H
	smp_dfu_test();
#endif

#ifdef LINGER_S
	/* keep the simulation running so the ring's later recovery shows in its log */
	k_sleep(K_SECONDS(LINGER_S));
#endif
	printk("\n%s: %d check(s) failed\n", fails ? "FAIL" : "PASS", fails);
	nsi_exit(fails ? 1 : 0);
	return 0;
}
