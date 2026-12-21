/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Bluetooth LE on NimBLE (ESP-IDF v6.0.3). NimBLE, not Bluedroid, because
 * the L2CAP CoC transport needs it (SPEC §13.3). Flow follows ESP-IDF's
 * examples/bluetooth/nimble/bleprph.
 *
 *  - GATT service and characteristics with the SPEC §13.1 UUIDs. RX and TX
 *    need an encrypted link with a bonded host; Info is readable by anyone.
 *  - Pairing: LE Secure Connections, "Just Works", bonding only while the
 *    pairing window is open (SPEC §13.5, §15.1). LE Legacy pairing is
 *    refused at the SMP layer: it is compiled out (CONFIG_BT_NIMBLE_SM_LEGACY
 *    off), so a pairing request without the SC bit fails. NimBLE's "SC Only"
 *    mode isn't used: it also demands an authenticated (MITM) link for every
 *    protected attribute, which "Just Works" never gives (#127). A link
 *    encrypted with a key shorter than 16 bytes is dropped. With the window
 *    closed, an unbonded central can connect and read Info briefly (until
 *    the idle watchdog disconnects it so it cannot squat on the single
 *    connection slot), cannot write RX or subscribe to TX, and cannot
 *    persist or evict bonds.
 *  - TX power: capped at BLE_TX_POWER_CAP_DBM (ble_power.h).
 *  - L2CAP CoC (SPEC §13.3) comes later; Info reports it absent.
 */
#include "ble.h"

#include <stdatomic.h>
#include <string.h>

#include "ble_power.h"
#include "esp_bt.h"
#include "esp_log.h"
#include "events.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "hal.h"
#include "host/ble_hs.h"
#include "host/util/util.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "sdkconfig.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"

/* The cap must map to the ESP-IDF level it names, and the controller's
 * default level (used before the first esp_ble_tx_power_set) must not be
 * above it. */
_Static_assert(BLE_DBM_TO_LEVEL(BLE_TX_POWER_CAP_DBM) == ESP_PWR_LVL_P6,
               "BLE TX power cap must be ESP_PWR_LVL_P6 (+6 dBm)");
_Static_assert(CONFIG_BT_CTRL_DFT_TX_POWER_LEVEL_EFF <= ESP_PWR_LVL_P6,
               "sdkconfig: the default BLE TX power level is above the cap");
/* LE Secure Connections on, LE Legacy pairing compiled out (SPEC §15.1).
 * NimBLE's SC Only mode must stay off: with "Just Works" it rejects every
 * protected attribute with Insufficient Authentication (#127). */
#if !defined(CONFIG_BT_NIMBLE_SM_SC)
#error "sdkconfig: CONFIG_BT_NIMBLE_SM_SC must be enabled (SPEC §15.1)"
#endif
#if defined(CONFIG_BT_NIMBLE_SM_LEGACY)
#error "sdkconfig: CONFIG_BT_NIMBLE_SM_LEGACY must be disabled: LE Legacy pairing is refused (SPEC §15.1)"
#endif
_Static_assert(CONFIG_BT_NIMBLE_SM_SC_ONLY == 0,
               "sdkconfig: SC Only mode needs MITM, which Just Works pairing never gives (#127)");

/* Encryption key size a bonded link must use (LE Secure Connections: 16). */
#define BLE_REQUIRED_KEY_SIZE 16u

/* Declared by the NimBLE store config component (see bleprph). */
void ble_store_config_init(void);

/* Maximum time an unbonded peer may hold the single BLE connection slot while
 * the pairing window is closed (prevents 1-slot BLE squatting DoS while still
 * letting a new host connect and read the Info characteristic). */
#define UNBONDED_IDLE_TIMEOUT_MS 15000u

static const char *TAG = "ble";

/* SPEC §13.1 UUIDs, little-endian byte order for BLE_UUID128_INIT. */
/* 274b5780-7929-4cf2-8a88-af1180d8fc04 */
static const ble_uuid128_t svc_uuid = BLE_UUID128_INIT(
    0x04, 0xfc, 0xd8, 0x80, 0x11, 0xaf, 0x88, 0x8a, 0xf2, 0x4c, 0x29, 0x79, 0x80, 0x57, 0x4b, 0x27);
/* 5c287ba9-de76-46de-8ca1-3519ad5fa899 */
static const ble_uuid128_t rx_uuid = BLE_UUID128_INIT(
    0x99, 0xa8, 0x5f, 0xad, 0x19, 0x35, 0xa1, 0x8c, 0xde, 0x46, 0x76, 0xde, 0xa9, 0x7b, 0x28, 0x5c);
/* 3b7d006a-e34e-448c-a911-7f683a261abf */
static const ble_uuid128_t tx_uuid = BLE_UUID128_INIT(
    0xbf, 0x1a, 0x26, 0x3a, 0x68, 0x7f, 0x11, 0xa9, 0x8c, 0x44, 0x4e, 0xe3, 0x6a, 0x00, 0x7d, 0x3b);
/* 9e6aea0a-b69f-4c23-9d32-ff0aa98bc000 */
static const ble_uuid128_t info_uuid = BLE_UUID128_INIT(
    0x00, 0xc0, 0x8b, 0xa9, 0x0a, 0xff, 0x32, 0x9d, 0x23, 0x4c, 0x9f, 0xb6, 0x0a, 0xea, 0x6a, 0x9e);

static uint16_t s_tx_handle;
static _Atomic uint16_t s_conn = BLE_HS_CONN_HANDLE_NONE;
static _Atomic bool s_tx_subscribed = false;
static _Atomic uint32_t s_gatt_gen = 0;
static _Atomic bool s_host_ready = false;
static uint8_t s_own_addr_type;

static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;
static uint8_t s_info[PROTO_INFO_LEN];
static bool s_pairing_open;
static uint32_t s_pair_epoch;
/* Set when the pairing window changes; cleared by the host task when it
 * applies the change. ble_publish() posts s_pair_state_ev again on every
 * call while it is set, because a full host queue drops the event (#127). */
static _Atomic bool s_pair_sync_pending = false;

/* Host-task-only pairing/store state (serialized on NimBLE's default eventq). */
static ble_store_write_fn *s_store_write_orig;
static struct ble_npl_event s_pair_state_ev;
static struct ble_npl_callout s_unbonded_timer;
static bool s_last_pair_open;
static bool s_bond_persisted;
static bool s_bond_write_failed;
static bool s_bond_closed_pending;
static uint32_t s_bond_closed_epoch;

static void advertise(void);

static void pairing_state(bool *open_out, uint32_t *epoch_out)
{
    taskENTER_CRITICAL(&s_lock);
    *open_out = s_pairing_open;
    *epoch_out = s_pair_epoch;
    taskEXIT_CRITICAL(&s_lock);
}

/* Host-task view of whether a new bond is currently permitted. Once a new bond
 * persists, s_bond_closed_pending blocks any further bonding until app_main
 * advances s_pair_epoch (closing the window or opening a fresh one). */
static bool bonding_allowed(void)
{
    bool open;
    uint32_t epoch;
    pairing_state(&open, &epoch);
    if (s_bond_closed_pending && epoch == s_bond_closed_epoch) {
        return false;
    }
    return open;
}

static bool is_bond_store_obj(int obj_type)
{
    return obj_type == BLE_STORE_OBJ_TYPE_OUR_SEC ||
           obj_type == BLE_STORE_OBJ_TYPE_PEER_SEC ||
           obj_type == BLE_STORE_OBJ_TYPE_PEER_ADDR;
}

void ble_publish(const uint8_t info[PROTO_INFO_LEN], bool pairing_open)
{
    bool changed;
    taskENTER_CRITICAL(&s_lock);
    memcpy(s_info, info, PROTO_INFO_LEN);
    changed = (s_pairing_open != pairing_open);
    if (changed) {
        s_pairing_open = pairing_open;
        s_pair_epoch++;
    }
    taskEXIT_CRITICAL(&s_lock);

    if (changed) {
        atomic_store(&s_pair_sync_pending, true);
    }
    /* A put of an event that is already queued does nothing, and one that
     * finds the queue full is dropped with the event left unqueued, so retry
     * until on_pair_state_changed() runs and clears the flag. */
    if (atomic_load(&s_pair_sync_pending) && atomic_load(&s_host_ready)) {
        ble_npl_eventq_put(nimble_port_get_dflt_eventq(), &s_pair_state_ev);
    }
}

bool ble_gatt_session_matches(uint32_t gen)
{
    return atomic_load(&s_conn) != BLE_HS_CONN_HANDLE_NONE &&
           atomic_load(&s_tx_subscribed) &&
           atomic_load(&s_gatt_gen) == gen;
}

static bool conn_bonded(uint16_t conn)
{
    struct ble_gap_conn_desc desc;
    return ble_gap_conn_find(conn, &desc) == 0 && desc.sec_state.encrypted &&
           desc.sec_state.bonded;
}

/* Guards bond writes against pairing-window TOCTOU directly on the NimBLE host
 * task. Once the first record of an allowed pairing succeeds, the remaining
 * records of that same pairing (OUR_SEC/PEER_SEC/PEER_ADDR) complete together
 * without tearing if the pairing window timer expires mid-NVS write. */
static int store_write_cb(int obj_type, const union ble_store_value *val)
{
    if (!s_store_write_orig) {
        return BLE_HS_ENOTSUP;
    }
    if (is_bond_store_obj(obj_type)) {
        bool allowed = bonding_allowed() || (s_bond_persisted && !s_bond_write_failed);
        if (!allowed) {
            ESP_LOGW(TAG, "refused bond write outside pairing window (type %d)", obj_type);
            s_bond_write_failed = true;
            return BLE_HS_EREJECT;
        }
        int rc = s_store_write_orig(obj_type, val);
        if (rc == 0) {
            if (obj_type == BLE_STORE_OBJ_TYPE_OUR_SEC ||
                obj_type == BLE_STORE_OBJ_TYPE_PEER_SEC) {
                s_bond_persisted = true;
            }
        } else if (rc != BLE_HS_ESTORE_CAP) {
            ESP_LOGW(TAG, "bond write failed (type %d, rc %d)", obj_type, rc);
            s_bond_write_failed = true;
        }
        return rc;
    }
    return s_store_write_orig(obj_type, val);
}

/* Refuse ANY store overflow eviction outside an open pairing window: every
 * branch of ble_store_util_status_rr() deletes an existing bond (including on
 * CCCD/CSFC overflow). BLE_STORE_EVENT_FULL still falls through. */
static int store_status_cb(struct ble_store_status_event *event, void *arg)
{
    if (event->event_code == BLE_STORE_EVENT_OVERFLOW) {
        if (!(bonding_allowed() || (s_bond_persisted && !s_bond_write_failed))) {
            ESP_LOGW(TAG, "refused store eviction outside pairing window (type %d)",
                     event->overflow.obj_type);
            if (is_bond_store_obj(event->overflow.obj_type)) {
                s_bond_write_failed = true;
            }
            return BLE_HS_ENOMEM;
        }
        int rc = ble_store_util_status_rr(event, arg);
        if (rc != 0 && is_bond_store_obj(event->overflow.obj_type)) {
            s_bond_write_failed = true;
        }
        return rc;
    }
    return ble_store_util_status_rr(event, arg);
}

static void on_unbonded_timeout(struct ble_npl_event *ev)
{
    (void)ev;
    uint16_t conn = atomic_load(&s_conn);
    if (conn != BLE_HS_CONN_HANDLE_NONE && !bonding_allowed() && !conn_bonded(conn)) {
        ESP_LOGW(TAG, "unbonded peer idle timeout (%u ms): disconnecting",
                 (unsigned)UNBONDED_IDLE_TIMEOUT_MS);
        (void)ble_gap_terminate(conn, BLE_ERR_REM_USER_CONN_TERM);
    }
}

/* Runs on the NimBLE host task whenever the pairing window opens or closes so
 * sm_bonding is always synchronized without cross-task bitfield races. */
static void on_pair_state_changed(struct ble_npl_event *ev)
{
    (void)ev;
    /* Clear before reading the state: a change after this read sets the flag
     * again, so ble_publish() posts another sync. */
    atomic_store(&s_pair_sync_pending, false);
    bool open;
    uint32_t epoch;
    pairing_state(&open, &epoch);
    if (s_bond_closed_pending && (!open || epoch != s_bond_closed_epoch)) {
        s_bond_closed_pending = false;
    }
    bool allow = open && !(s_bond_closed_pending && epoch == s_bond_closed_epoch);
    bool was_open = s_last_pair_open;
    s_last_pair_open = allow;

    ble_hs_cfg.sm_bonding = allow ? 1u : 0u;
    ESP_LOGI(TAG, "pairing window %s; new bonds %s", allow ? "open" : "closed",
             allow ? "allowed" : "refused");

    uint16_t conn = atomic_load(&s_conn);
    if (conn == BLE_HS_CONN_HANDLE_NONE) {
        return;
    }

    if (allow) {
        /* Window opened while an unbonded host is connected: let it pair. */
        ble_npl_callout_stop(&s_unbonded_timer);
    } else if (was_open && !conn_bonded(conn)) {
        /* Window closed while peer is still unbonded: drop immediately so it
         * cannot squat on the slot or reuse a pre-close pairing window. */
        ble_npl_callout_stop(&s_unbonded_timer);
        ESP_LOGW(TAG, "pairing window closed with unbonded peer: disconnecting");
        (void)ble_gap_terminate(conn, BLE_ERR_REM_USER_CONN_TERM);
    }
}

/* --- GATT --- */

static int rx_access(uint16_t conn, uint16_t attr, struct ble_gatt_access_ctxt *ctxt, void *arg)
{
    (void)attr;
    (void)arg;
    if (ctxt->op != BLE_GATT_ACCESS_OP_WRITE_CHR) {
        return BLE_ATT_ERR_UNLIKELY;
    }
    if (!conn_bonded(conn)) {
        return BLE_ATT_ERR_INSUFFICIENT_AUTHEN; /* SPEC §13.5 */
    }
    static uint8_t buf[512];
    uint16_t len = 0;
    if (ble_hs_mbuf_to_flat(ctxt->om, buf, sizeof(buf), &len) != 0) {
        return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
    }
    uint32_t gen = atomic_load(&s_gatt_gen);
    (void)evt_post_gen(EVT_RX, HAL_TRANSPORT_GATT, gen, buf, len);
    return 0;
}

static int tx_access(uint16_t conn, uint16_t attr, struct ble_gatt_access_ctxt *ctxt, void *arg)
{
    (void)conn;
    (void)attr;
    (void)ctxt;
    (void)arg;
    return BLE_ATT_ERR_READ_NOT_PERMITTED; /* notify only */
}

static int info_access(uint16_t conn, uint16_t attr, struct ble_gatt_access_ctxt *ctxt, void *arg)
{
    (void)conn;
    (void)attr;
    (void)arg;
    if (ctxt->op != BLE_GATT_ACCESS_OP_READ_CHR) {
        return BLE_ATT_ERR_UNLIKELY;
    }
    uint8_t v[PROTO_INFO_LEN];
    taskENTER_CRITICAL(&s_lock);
    memcpy(v, s_info, sizeof(v));
    taskEXIT_CRITICAL(&s_lock);
    return os_mbuf_append(ctxt->om, v, sizeof(v)) == 0 ? 0 : BLE_ATT_ERR_INSUFFICIENT_RES;
}

static const struct ble_gatt_svc_def gatt_svcs[] = {
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = &svc_uuid.u,
        .characteristics =
            (struct ble_gatt_chr_def[]){
                {
                    .uuid = &rx_uuid.u,
                    .access_cb = rx_access,
                    .flags = BLE_GATT_CHR_F_WRITE | BLE_GATT_CHR_F_WRITE_NO_RSP |
                             BLE_GATT_CHR_F_WRITE_ENC,
                },
                {
                    .uuid = &tx_uuid.u,
                    .access_cb = tx_access,
                    .val_handle = &s_tx_handle,
                    .flags = BLE_GATT_CHR_F_NOTIFY | BLE_GATT_CHR_F_NOTIFY_INDICATE_ENC,
                },
                {
                    .uuid = &info_uuid.u,
                    .access_cb = info_access,
                    .flags = BLE_GATT_CHR_F_READ,
                },
                {0},
            },
    },
    {0},
};

/* Stream bytes toward the host: TX notifications of at most ATT_MTU - 3. */
void hal_transport_send(uint8_t transport, const uint8_t *data, size_t len)
{
    if (transport != HAL_TRANSPORT_GATT) {
        return; /* L2CAP CoC and the wired transports come later */
    }
    uint16_t conn = atomic_load(&s_conn);
    if (conn == BLE_HS_CONN_HANDLE_NONE || !atomic_load(&s_tx_subscribed) || !conn_bonded(conn)) {
        return;
    }
    size_t chunk = proto_gatt_chunk_size(ble_att_mtu(conn));
    while (len && chunk) {
        size_t n = len < chunk ? len : chunk;
        struct os_mbuf *om = ble_hs_mbuf_from_flat(data, (uint16_t)n);
        if (!om) {
            ESP_LOGW(TAG, "no mbuf: %u bytes dropped", (unsigned)len);
            return;
        }
        if (ble_gatts_notify_custom(conn, s_tx_handle, om) != 0) {
            ESP_LOGW(TAG, "notify failed");
            return;
        }
        data += n;
        len -= n;
    }
}

void hal_link_status(hal_link_status_t *out)
{
    memset(out, 0, sizeof(*out));
    out->host_link = HAL_LINK_BLUETOOTH;
    uint16_t conn = atomic_load(&s_conn);
    if (conn == BLE_HS_CONN_HANDLE_NONE) {
        return;
    }
    struct ble_gap_conn_desc desc;
    if (ble_gap_conn_find(conn, &desc) == 0) {
        out->conn_interval_us = (uint32_t)desc.conn_itvl * 1250u; /* 1.25 ms units */
    }
    uint8_t tx_phy, rx_phy;
    if (ble_gap_read_le_phy(conn, &tx_phy, &rx_phy) == 0) {
        out->phy = tx_phy; /* 1 1M, 2 2M, 3 Coded: same values as STATUS.phy */
    }
    out->att_mtu = ble_att_mtu(conn);
}

static volatile int8_t s_tx_dbm = BLE_TX_POWER_CAP_DBM;
static volatile bool s_synced;

static void apply_tx_power(void)
{
    int8_t capped = ble_power_step_dbm(s_tx_dbm); /* never above the cap */
    esp_power_level_t level = (esp_power_level_t)BLE_DBM_TO_LEVEL(capped);
    esp_err_t e1 = esp_ble_tx_power_set(ESP_BLE_PWR_TYPE_DEFAULT, level);
    esp_err_t e2 = esp_ble_tx_power_set(ESP_BLE_PWR_TYPE_ADV, level);
    if (e1 != ESP_OK || e2 != ESP_OK) {
        ESP_LOGW(TAG, "TX power set failed (%d, %d)", e1, e2);
    }
    /* Read back: the controller must never run above the cap. */
    esp_power_level_t adv = esp_ble_tx_power_get(ESP_BLE_PWR_TYPE_ADV);
    if (adv != ESP_PWR_LVL_INVALID && adv > ESP_PWR_LVL_P6) {
        ESP_LOGE(TAG, "TX power above the cap; restarting");
        abort();
    }
    ESP_LOGI(TAG, "BLE TX power %d dBm (cap %d dBm)", capped, BLE_TX_POWER_CAP_DBM);
}

/* The controller runs at its default level (the cap, sdkconfig) until the
 * host has synced; the requested level is applied then. */
void hal_ble_tx_power_set(int8_t dbm)
{
    s_tx_dbm = ble_power_step_dbm(dbm);
    if (s_synced) {
        apply_tx_power();
    }
}

/* --- GAP --- */

static int gap_event(struct ble_gap_event *event, void *arg)
{
    (void)arg;
    struct ble_gap_conn_desc desc;
    switch (event->type) {
    case BLE_GAP_EVENT_CONNECT:
        if (event->connect.status != 0) {
            advertise();
            return 0;
        }
        atomic_fetch_add(&s_gatt_gen, 1u);
        atomic_store(&s_conn, event->connect.conn_handle);
        atomic_store(&s_tx_subscribed, false);
        s_bond_persisted = false;
        s_bond_write_failed = false;
        /* New bonds only while the pairing window is open (SPEC §13.5). */
        {
            bool allow = bonding_allowed();
            s_last_pair_open = allow;
            ble_hs_cfg.sm_bonding = allow ? 1u : 0u;
            if (allow) {
                ble_npl_callout_stop(&s_unbonded_timer);
            } else {
                ble_npl_callout_reset(&s_unbonded_timer,
                                      ble_npl_time_ms_to_ticks32(UNBONDED_IDLE_TIMEOUT_MS));
            }
            ESP_LOGI(TAG, "connected; new bonds %s", allow ? "allowed" : "refused");
        }
        return 0;

    case BLE_GAP_EVENT_DISCONNECT:
        ESP_LOGI(TAG, "disconnected, reason 0x%x", event->disconnect.reason);
        ble_npl_callout_stop(&s_unbonded_timer);
        atomic_store(&s_tx_subscribed, false);
        atomic_store(&s_conn, BLE_HS_CONN_HANDLE_NONE);
        atomic_fetch_add(&s_gatt_gen, 1u);
        s_bond_persisted = false;
        s_bond_write_failed = false;
        evt_post_ctrl(CTRL_EVT_TRANSPORT_CLOSED);
        advertise();
        return 0;

    case BLE_GAP_EVENT_ENC_CHANGE: {
        bool persisted = s_bond_persisted;
        bool write_failed = s_bond_write_failed;
        s_bond_persisted = false;
        s_bond_write_failed = false;

        if (event->enc_change.status == 0 &&
            ble_gap_conn_find(event->enc_change.conn_handle, &desc) == 0) {
            bool weak_key = desc.sec_state.key_size < BLE_REQUIRED_KEY_SIZE;
            if (!desc.sec_state.encrypted || !desc.sec_state.bonded || weak_key ||
                write_failed) {
                /* Encrypted without a bond, with a short key, or bond
                 * persistence was refused / failed. Clean up a bond this
                 * pairing wrote before disconnecting. */
                if (persisted && (write_failed || weak_key)) {
                    (void)ble_store_util_delete_peer(&desc.peer_id_addr);
                }
                ESP_LOGW(TAG, "unbonded or unpersisted host: disconnecting");
                (void)ble_gap_terminate(event->enc_change.conn_handle, BLE_ERR_AUTH_FAIL);
            } else if (persisted) {
                /* New bond persisted during an open window: latch bonding
                 * closed immediately on the host task until app_main closes
                 * the window via CTRL_EVT_BOND_ADDED. */
                bool open;
                uint32_t epoch;
                pairing_state(&open, &epoch);
                (void)open;
                ble_hs_cfg.sm_bonding = 0;
                s_bond_closed_epoch = epoch;
                s_bond_closed_pending = true;
                s_last_pair_open = false;
                ble_npl_callout_stop(&s_unbonded_timer);
                evt_post_ctrl(CTRL_EVT_BOND_ADDED);
            } else {
                /* Existing bonded peer restored encryption (ENC_RESTORE):
                 * verify the bond record is actually in our store. */
                struct ble_store_key_sec key_sec;
                struct ble_store_value_sec val_sec;
                memset(&key_sec, 0, sizeof(key_sec));
                key_sec.peer_addr = desc.peer_id_addr;
                if (ble_store_read_our_sec(&key_sec, &val_sec) != 0) {
                    ESP_LOGW(TAG, "bonded state without stored key: disconnecting");
                    (void)ble_gap_terminate(event->enc_change.conn_handle, BLE_ERR_AUTH_FAIL);
                    return 0;
                }
                ble_npl_callout_stop(&s_unbonded_timer);
            }
        }
        return 0;
    }

    case BLE_GAP_EVENT_REPEAT_PAIRING:
        /* A bonded host lost its keys: re-pair only inside the window. */
        if (!bonding_allowed()) {
            return BLE_GAP_REPEAT_PAIRING_IGNORE;
        }
        if (ble_gap_conn_find(event->repeat_pairing.conn_handle, &desc) == 0) {
            (void)ble_store_util_delete_peer(&desc.peer_id_addr);
        }
        return BLE_GAP_REPEAT_PAIRING_RETRY;

    case BLE_GAP_EVENT_SUBSCRIBE:
        if (event->subscribe.attr_handle == s_tx_handle) {
            if (event->subscribe.cur_notify) {
                if (!conn_bonded(event->subscribe.conn_handle)) {
                    ESP_LOGW(TAG, "unbonded TX subscribe: disconnecting");
                    atomic_store(&s_tx_subscribed, false);
                    (void)ble_gap_terminate(event->subscribe.conn_handle, BLE_ERR_AUTH_FAIL);
                    return 0;
                }
                atomic_store(&s_tx_subscribed, true);
            } else {
                atomic_store(&s_tx_subscribed, false);
                atomic_fetch_add(&s_gatt_gen, 1u);
                evt_post_ctrl(CTRL_EVT_TRANSPORT_CLOSED);
            }
        }
        return 0;

    case BLE_GAP_EVENT_MTU:
        ESP_LOGI(TAG, "ATT MTU %u", event->mtu.value);
        return 0;

    case BLE_GAP_EVENT_ADV_COMPLETE:
        advertise();
        return 0;

    default:
        return 0;
    }
}

static void advertise(void)
{
    struct ble_hs_adv_fields fields;
    memset(&fields, 0, sizeof(fields));
    fields.flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP;
    fields.uuids128 = &svc_uuid; /* hosts can filter scans by it (SPEC §13.1) */
    fields.num_uuids128 = 1;
    fields.uuids128_is_complete = 1;
    int rc = ble_gap_adv_set_fields(&fields);
    if (rc != 0) {
        ESP_LOGE(TAG, "adv fields: %d", rc);
        return;
    }
    struct ble_hs_adv_fields rsp;
    memset(&rsp, 0, sizeof(rsp));
    const char *name = ble_svc_gap_device_name();
    rsp.name = (const uint8_t *)name;
    rsp.name_len = (uint8_t)strlen(name);
    rsp.name_is_complete = 1;
    rc = ble_gap_adv_rsp_set_fields(&rsp);
    if (rc != 0) {
        ESP_LOGE(TAG, "scan response: %d", rc);
        return;
    }
    struct ble_gap_adv_params params;
    memset(&params, 0, sizeof(params));
    params.conn_mode = BLE_GAP_CONN_MODE_UND;
    params.disc_mode = BLE_GAP_DISC_MODE_GEN;
    rc = ble_gap_adv_start(s_own_addr_type, NULL, BLE_HS_FOREVER, &params, gap_event, NULL);
    if (rc != 0 && rc != BLE_HS_EALREADY) {
        ESP_LOGE(TAG, "advertising: %d", rc);
    }
}

static void on_sync(void)
{
    int rc = ble_hs_util_ensure_addr(0);
    if (rc == 0) {
        rc = ble_hs_id_infer_auto(0, &s_own_addr_type);
    }
    if (rc != 0) {
        ESP_LOGE(TAG, "address: %d", rc);
        return;
    }
    s_synced = true;
    bool allow = bonding_allowed();
    s_last_pair_open = allow;
    ble_hs_cfg.sm_bonding = allow ? 1u : 0u;
    apply_tx_power();
    advertise();
    ESP_LOGI(TAG, "advertising");
}

static void on_reset(int reason)
{
    ESP_LOGE(TAG, "host reset, reason %d", reason);
    atomic_store(&s_tx_subscribed, false);
    atomic_fetch_add(&s_gatt_gen, 1u);
    if (atomic_exchange(&s_conn, BLE_HS_CONN_HANDLE_NONE) != BLE_HS_CONN_HANDLE_NONE) {
        ble_npl_callout_stop(&s_unbonded_timer);
        s_bond_persisted = false;
        s_bond_write_failed = false;
        evt_post_ctrl(CTRL_EVT_TRANSPORT_CLOSED);
    }
}

static void host_task(void *param)
{
    (void)param;
    nimble_port_run();
    nimble_port_freertos_deinit();
}

esp_err_t ble_start(const char *device_name)
{
    esp_err_t err = nimble_port_init();
    if (err != ESP_OK) {
        return err;
    }
    ble_hs_cfg.reset_cb = on_reset;
    ble_hs_cfg.sync_cb = on_sync;
    ble_hs_cfg.store_status_cb = store_status_cb; /* full: evict oldest only during pairing */
    ble_hs_cfg.sm_io_cap = BLE_SM_IO_CAP_NO_IO;   /* "Just Works" */
    ble_hs_cfg.sm_sc = 1;                         /* LE Secure Connections */
    ble_hs_cfg.sm_sc_only = 0; /* Legacy is compiled out instead: SC Only needs MITM (#127) */
    ble_hs_cfg.sm_mitm = 0;
    {
        bool allow = bonding_allowed();
        s_last_pair_open = allow;
        ble_hs_cfg.sm_bonding = allow ? 1u : 0u; /* synchronized on window open/close */
    }
    ble_hs_cfg.sm_our_key_dist = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;
    ble_hs_cfg.sm_their_key_dist = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;

    ble_svc_gap_init();
    ble_svc_gatt_init();
    int rc = ble_gatts_count_cfg(gatt_svcs);
    if (rc == 0) {
        rc = ble_gatts_add_svcs(gatt_svcs);
    }
    if (rc == 0) {
        rc = ble_svc_gap_device_name_set(device_name);
    }
    if (rc != 0) {
        ESP_LOGE(TAG, "GATT setup: %d", rc);
        return ESP_FAIL;
    }
    ble_store_config_init();
    s_store_write_orig = ble_hs_cfg.store_write_cb;
    ble_hs_cfg.store_write_cb = store_write_cb;

    ble_npl_event_init(&s_pair_state_ev, on_pair_state_changed, NULL);
    if (ble_npl_callout_init(&s_unbonded_timer, nimble_port_get_dflt_eventq(),
                             on_unbonded_timeout, NULL) != 0) {
        ESP_LOGE(TAG, "unbonded timer init failed");
        return ESP_FAIL;
    }
    atomic_store(&s_host_ready, true);
    nimble_port_freertos_init(host_task);
    return ESP_OK;
}
