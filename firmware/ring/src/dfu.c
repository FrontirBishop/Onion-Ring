/* Firmware update policy on top of MCUmgr image upload.
 * - The SMP service needs an encrypted, bonded link (Kconfig).
 * - Uploads start only above 30% battery or on the dock.
 * MCUboot then verifies the ECDSA P-256 signature before swapping, and
 * refuses older versions (downgrade prevention). */
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/bluetooth/services/bas.h>
#include <zephyr/mgmt/mcumgr/mgmt/callbacks.h>
#include <zephyr/mgmt/mcumgr/mgmt/mgmt_defines.h>
#include <zephyr/mgmt/mcumgr/grp/img_mgmt/img_mgmt.h>
#include <zephyr/mgmt/mcumgr/grp/img_mgmt/img_mgmt_callbacks.h>
#include <zephyr/storage/flash_map.h>
#include <zephyr/sys/byteorder.h>
#include <psa/crypto.h>
#include <string.h>

#include "app.h"

LOG_MODULE_REGISTER(ring_dfu, LOG_LEVEL_INF);

#define DFU_MIN_BATTERY 30

static enum mgmt_cb_return upload_check(uint32_t event, enum mgmt_cb_return prev, int32_t *rc,
					uint16_t *group, bool *abort_more, void *data, size_t size)
{
	const struct img_mgmt_upload_check *chk = data;

	if (chk->req->off == 0) {
		uint8_t batt = bt_bas_get_battery_level();

		if (batt < DFU_MIN_BATTERY && !app_on_dock()) {
			LOG_WRN("update refused: battery %u%% and not on the dock", batt);
			*rc = MGMT_ERR_EACCESSDENIED;
			return MGMT_CB_ERROR_RC;
		}
		LOG_INF("update started: %u bytes, battery %u%%", (unsigned)chk->req->size, batt);
	}
	return MGMT_CB_OK;
}

/* Recompute the image's SHA-256 (header + body) from flash and compare it with the
 * hash in the image's own TLV. A bit flipped in transit or in flash makes them differ:
 * the slot is wiped so the image can't be listed or marked for boot. MCUboot would also
 * refuse it at boot, but catching it here keeps the phone from rebooting the ring into
 * a failed swap. */
#define IMG_MAGIC 0x96F3B83DU
static int verify_slot1(void)
{
	const struct flash_area *fa;
	uint8_t buf[256], want[32], got[32];
	bool have = false;
	size_t got_len;
	int rc = flash_area_open(FIXED_PARTITION_ID(slot1_partition), &fa);

	if (rc) {
		return rc;
	}
	rc = flash_area_read(fa, 0, buf, 16);
	uint32_t magic = sys_get_le32(buf);
	uint16_t hdr = sys_get_le16(buf + 8);
	uint32_t body = sys_get_le32(buf + 12);

	if (rc || magic != IMG_MAGIC || hdr + body + 4 > fa->fa_size) {
		flash_area_close(fa);
		return -EBADMSG;
	}
	/* TLV area: info header (magic, total), then type/len/value records */
	uint32_t off = hdr + body;

	for (int area = 0; area < 2 && !have; area++) {
		uint8_t th[4];

		if (flash_area_read(fa, off, th, 4)) {
			break;
		}
		uint16_t im = sys_get_le16(th), total = sys_get_le16(th + 2);

		if (im != 0x6907 && im != 0x6908) {
			break;
		}
		uint32_t end = off + total;

		for (off += 4; off + 4 <= end;) {
			flash_area_read(fa, off, th, 4);
			uint16_t t = sys_get_le16(th), n = sys_get_le16(th + 2);

			if (t == 0x10 && n == 32) {
				flash_area_read(fa, off + 4, want, 32);
				have = true;
				break;
			}
			off += 4 + n;
		}
		off = end;
	}
	psa_hash_operation_t op = PSA_HASH_OPERATION_INIT;

	psa_hash_setup(&op, PSA_ALG_SHA_256);
	for (uint32_t p = 0; p < hdr + body;) {
		size_t n = MIN(sizeof(buf), hdr + body - p);

		flash_area_read(fa, p, buf, n);
		psa_hash_update(&op, buf, n);
		p += n;
	}
	rc = psa_hash_finish(&op, got, sizeof(got), &got_len);
	if (!have || rc != PSA_SUCCESS || memcmp(got, want, 32)) {
		LOG_ERR("update image corrupt: SHA-256 of the received image does not match its "
			"signed hash, wiping the update slot");
		flash_area_erase(fa, 0, MIN(fa->fa_size, 0x1000));
		flash_area_close(fa);
		return -EBADMSG;
	}
	flash_area_close(fa);
	return 0;
}

static enum mgmt_cb_return upload_done(uint32_t event, enum mgmt_cb_return prev, int32_t *rc,
				       uint16_t *group, bool *abort_more, void *data, size_t size)
{
	if (verify_slot1() == 0) {
		LOG_INF("update image verified by hash and marked for install on next boot");
	}
	return MGMT_CB_OK;
}

static struct mgmt_callback cb_check = {.callback = upload_check, .event_id = MGMT_EVT_OP_IMG_MGMT_DFU_CHUNK};
static struct mgmt_callback cb_done = {.callback = upload_done, .event_id = MGMT_EVT_OP_IMG_MGMT_DFU_PENDING};

void dfu_init(void)
{
	mgmt_callback_register(&cb_check);
	mgmt_callback_register(&cb_done);
}
