/* SMP (MCUmgr) client for the simulated phone: uploads a signed image to the
 * ring's secondary slot, checks the ring reports its hash, marks it for test.
 * Included from main.c; uses its connection, CHECK and write helpers. */
#include <zcbor_encode.h>

#define SMP_OP_READ  0
#define SMP_OP_WRITE 2
#define SMP_GRP_IMG  1
#define SMP_ID_STATE 0
#define SMP_ID_UPLOAD 1
#define DFU_CHUNK 192

static K_SEM_DEFINE(sem_smp, 0, 1);
static uint8_t smp_rsp[512];
static uint16_t smp_rsp_len;
static uint8_t smp_seq;
static struct bt_gatt_subscribe_params sub_smp;

static uint8_t smp_notify(struct bt_conn *c, struct bt_gatt_subscribe_params *p, const void *data, uint16_t len)
{
	if (data && len <= sizeof(smp_rsp)) {
		memcpy(smp_rsp, data, len);
		smp_rsp_len = len;
		k_sem_give(&sem_smp);
	}
	return BT_GATT_ITER_CONTINUE;
}

/* Find integer value of text key `key` in a flat CBOR map response (good enough for SMP replies). */
static bool cbor_find_uint(const uint8_t *b, size_t n, const char *key, uint32_t *val)
{
	size_t kl = strlen(key);

	for (size_t i = 0; i + 1 + kl < n; i++) {
		if (b[i] == (0x60 | kl) && !memcmp(&b[i + 1], key, kl)) {
			const uint8_t *v = &b[i + 1 + kl];
			uint8_t ai = v[0] & 0x1f;

			if ((v[0] >> 5) != 0 && (v[0] >> 5) != 1) {
				return false;
			}
			*val = ai < 24 ? ai : ai == 24 ? v[1] : ai == 25 ? (v[1] << 8 | v[2])
			     : ((uint32_t)v[1] << 24 | v[2] << 16 | v[3] << 8 | v[4]);
			if ((v[0] >> 5) == 1) {
				*val = (uint32_t)(-1 - (int32_t)*val);
			}
			return true;
		}
	}
	return false;
}

static int smp_request(uint8_t op, uint8_t id, const uint8_t *cbor, size_t cbor_len)
{
	uint8_t pkt[8 + 240];
	struct bt_gatt_write_params *unused = NULL;

	ARG_UNUSED(unused);
	pkt[0] = op;
	pkt[1] = 0;
	sys_put_be16(cbor_len, &pkt[2]);
	sys_put_be16(SMP_GRP_IMG, &pkt[4]);
	pkt[6] = smp_seq++;
	pkt[7] = id;
	memcpy(&pkt[8], cbor, cbor_len);
	k_sem_reset(&sem_smp);
	if (bt_gatt_write_without_response(conn, h_smp, pkt, 8 + cbor_len, false)) {
		return -EIO;
	}
	return k_sem_take(&sem_smp, K_SECONDS(5));
}

static size_t enc_upload(uint8_t *buf, size_t cap, uint32_t off, const uint8_t *data, size_t len)
{
	ZCBOR_STATE_E(zs, 1, buf, cap, 0);
	bool ok = zcbor_map_start_encode(zs, 6);

	if (off == 0) {
		ok = ok && zcbor_tstr_put_lit(zs, "image") && zcbor_uint32_put(zs, 0);
		ok = ok && zcbor_tstr_put_lit(zs, "len") && zcbor_uint32_put(zs, DFU_IMAGE_LEN);
	}
	ok = ok && zcbor_tstr_put_lit(zs, "off") && zcbor_uint32_put(zs, off);
	ok = ok && zcbor_tstr_put_lit(zs, "data") && zcbor_bstr_encode_ptr(zs, data, len);
	ok = ok && zcbor_map_end_encode(zs, 6);
	return ok ? (size_t)(zs->payload - buf) : 0;
}

static void scan_cb(const bt_addr_le_t *addr, int8_t rssi, uint8_t type, struct net_buf_simple *ad);

static void smp_dfu_test(void)
{
	uint8_t cbor[240];
	uint32_t off = 0, rc = 0, rsp_off = 0;
	int64_t t0;

	CHECK(h_smp != 0, "firmware update (SMP) characteristic found");
	if (!h_smp) {
		return;
	}
	sub_smp.value_handle = h_smp;
	sub_smp.ccc_handle = h_smp + 1;
	sub_smp.value = BT_GATT_CCC_NOTIFY;
	sub_smp.notify = smp_notify;
	CHECK(bt_gatt_subscribe(conn, &sub_smp) == 0, "subscribed to SMP responses");
	/* Phones shorten the connection interval for updates */
	bt_conn_le_param_update(conn, BT_LE_CONN_PARAM(6, 6, 0, 400));
	k_sleep(K_MSEC(500));

	t0 = k_uptime_get();
#ifdef DFU_DROP_AT
	bool dropped = false;
#endif
	while (off < DFU_IMAGE_LEN) {
		size_t n = MIN(DFU_CHUNK, DFU_IMAGE_LEN - off);
		const uint8_t *src = &dfu_image[off];
#ifdef DFU_CORRUPT_AT
		static uint8_t tmp[DFU_CHUNK];

		if (off <= DFU_CORRUPT_AT && DFU_CORRUPT_AT < off + n) {
			memcpy(tmp, src, n);
			tmp[DFU_CORRUPT_AT - off] ^= 0x01;   /* one bit flipped in transit or in storage */
			src = tmp;
			printk("fault: flipped one bit at offset %u\n", DFU_CORRUPT_AT);
		}
#endif
#ifdef DFU_DROP_AT
		if (!dropped && off >= DFU_DROP_AT) {
			dropped = true;
			printk("fault: dropping the link at %u of %u bytes\n", off, DFU_IMAGE_LEN);
			bt_conn_disconnect(conn, BT_HCI_ERR_REMOTE_USER_TERM_CONN);
			CHECK(k_sem_take(&sem_disconn, K_SECONDS(5)) == 0, "link dropped mid-update");
			k_sleep(K_MSEC(500));
			bt_le_scan_start(BT_LE_SCAN_PASSIVE, scan_cb);
			CHECK(k_sem_take(&sem_conn, K_SECONDS(10)) == 0, "reconnected to the ring");
			bt_conn_set_security(conn, BT_SECURITY_L2);
			CHECK(k_sem_take(&sem_sec, K_SECONDS(10)) == 0 && sec_ok, "link re-encrypted with the stored bond");
			{
				int se = bt_gatt_subscribe(conn, &sub_smp);

				/* a bonded peer keeps the CCC, so the stack may report it already active */
				CHECK(se == 0 || se == -EALREADY, "SMP responses resubscribed (%d)", se);
			}
			bt_conn_le_param_update(conn, BT_LE_CONN_PARAM(6, 6, 0, 400));
			k_sleep(K_MSEC(500));
			/* ask the ring where it got to: an upload request with no data at off 0 restarts,
			 * so resume from the last offset it acknowledged */
			printk("resuming the upload at %u\n", off);
			n = MIN(DFU_CHUNK, DFU_IMAGE_LEN - off);
			src = &dfu_image[off];
		}
#endif
		size_t cl = enc_upload(cbor, sizeof(cbor), off, src, n);

		if (!cl || smp_request(SMP_OP_WRITE, SMP_ID_UPLOAD, cbor, cl)) {
			break;
		}
		if (cbor_find_uint(smp_rsp + 8, smp_rsp_len - 8, "rc", &rc) && rc != 0) {
			break;
		}
		if (!cbor_find_uint(smp_rsp + 8, smp_rsp_len - 8, "off", &rsp_off)) {
			break;
		}
		off = rsp_off;
	}
	int64_t dt = k_uptime_get() - t0;

	printk("uploaded %u of %u bytes in %lld ms (%u B/s)\n", off, DFU_IMAGE_LEN, dt,
	       dt ? (unsigned)(off * 1000ULL / dt) : 0);
	#ifdef DFU_CORRUPT_AT
	const char *what = "corrupted ";
#else
	const char *what = "signed ";
#endif
	CHECK(off == DFU_IMAGE_LEN && rc == 0, "%simage uploaded over the encrypted link", what);
#ifdef DFU_DROP_AT
	CHECK(dropped, "upload resumed after the link loss, not restarted");
#endif

	/* Image list: the ring must report our image in slot 1 with the right hash */
	CHECK(smp_request(SMP_OP_READ, SMP_ID_STATE, (const uint8_t[]){0xa0}, 1) == 0, "image list read");
	bool hash_seen = false;

	for (size_t i = 0; i + 34 <= smp_rsp_len; i++) {
		if (smp_rsp[i] == 0x58 && smp_rsp[i + 1] == 32 && !memcmp(&smp_rsp[i + 2], dfu_image_sha, 32)) {
			hash_seen = true;
		}
	}
#ifdef DFU_CORRUPT_AT
	CHECK(!hash_seen, "corrupted image is not in the ring's image list");
#else
	CHECK(hash_seen, "ring reports the uploaded image's SHA-256 in its image list");
#endif

	/* Mark it for test: MCUboot swaps it in on next boot, after checking the signature */
	{
		ZCBOR_STATE_E(zs, 1, cbor, sizeof(cbor), 0);
		bool ok = zcbor_map_start_encode(zs, 2) && zcbor_tstr_put_lit(zs, "hash") &&
			  zcbor_bstr_encode_ptr(zs, dfu_image_sha, 32) && zcbor_tstr_put_lit(zs, "confirm") &&
			  zcbor_bool_put(zs, false) && zcbor_map_end_encode(zs, 2);

		rc = 99;
		if (ok && smp_request(SMP_OP_WRITE, SMP_ID_STATE, cbor, zs->payload - cbor) == 0) {
			rc = 0;
			cbor_find_uint(smp_rsp + 8, smp_rsp_len - 8, "rc", &rc);
		}
	}
#ifdef DFU_CORRUPT_AT
	CHECK(!hash_seen || rc != 0, "corrupted image refused: hash mismatch, not marked for boot (rc %u)", rc);
#else
	CHECK(rc == 0, "image marked pending for the next boot");
#endif
}
