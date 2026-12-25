/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Regional BLE TX power caps (#128, ADR-0014 §4): the region jumper, the cap
 * it selects, and that nothing (CONFIG_SET, stored configuration, CAPS)
 * goes above the active cap.
 */
#include <string.h>

#include "app.h"
#include "ble_power.h"
#include "cfg.h"
#include "fake_hal.h"
#include "unity.h"

static const board_t board = {
    .variant = 'D',
    .hw_revision = 'A',
    .features = PROTO_F_CAT | PROTO_F_PTT_CLOSURE | PROTO_F_BLE_TX_POWER,
    .serial_modes = 0x01,
    .serial_min_baud = 4800,
    .serial_max_baud = 115200,
    .cat_tx_buffer = 256,
    .ptt_outputs = PTT_TARGET_CLOSURE,
    .pairing_triggers = BOARD_PAIR_BUTTON,
    .max_bonds = 4,
};

static app_t app;
static int8_t boot_cap;           /* the cap before anything selected a region */
static ble_region_t boot_region;

void setUp(void)
{
    fake_reset();
    ble_power_init(HAL_REGION_ABSENT);
}

void tearDown(void)
{
}

static proto_config_t power_rec(int8_t dbm)
{
    proto_config_t c;
    memset(&c, 0, sizeof(c));
    c.key = PROTO_KEY_BLE_TX_POWER;
    c.value.ble_tx_power.dbm = dbm;
    return c;
}

/* --- Limits --- */

static void test_caps_are_the_highest_steps_within_each_limit(void)
{
    /* US: <= 10.3 dBm conducted (FCC grant); +12 would exceed it. */
    TEST_ASSERT_EQUAL_INT(9, BLE_TX_POWER_US_CAP_DBM);
    TEST_ASSERT_TRUE(BLE_TX_POWER_US_CAP_DBM * 100 <= BLE_TX_POWER_FCC_MAX_CDBM);
    TEST_ASSERT_TRUE((BLE_TX_POWER_US_CAP_DBM + 3) * 100 > BLE_TX_POWER_FCC_MAX_CDBM);
    /* EU: cap + 3.96 dBi <= 9.96 dBm e.i.r.p.; +9 would exceed it. */
    TEST_ASSERT_EQUAL_INT(396, BLE_ANTENNA_GAIN_CDBI);
    TEST_ASSERT_EQUAL_INT(6, BLE_TX_POWER_EU_CAP_DBM);
    TEST_ASSERT_TRUE(BLE_TX_POWER_EU_CAP_DBM * 100 + BLE_ANTENNA_GAIN_CDBI <=
                     BLE_TX_POWER_EU_MAX_EIRP_CDBM);
    TEST_ASSERT_TRUE((BLE_TX_POWER_EU_CAP_DBM + 3) * 100 + BLE_ANTENNA_GAIN_CDBI >
                     BLE_TX_POWER_EU_MAX_EIRP_CDBM);
    /* ESP-IDF levels: ESP_PWR_LVL_P6 = 10, ESP_PWR_LVL_P9 = 11. */
    TEST_ASSERT_EQUAL_INT(10, BLE_DBM_TO_LEVEL(BLE_TX_POWER_EU_CAP_DBM));
    TEST_ASSERT_EQUAL_INT(11, BLE_DBM_TO_LEVEL(BLE_TX_POWER_US_CAP_DBM));
    /* The default is the EU (lower) cap. */
    TEST_ASSERT_EQUAL_INT(BLE_TX_POWER_EU_CAP_DBM, BLE_TX_POWER_CAP_DBM);
}

/* --- Region selection --- */

static void test_only_a_us_jumper_selects_us(void)
{
    TEST_ASSERT_EQUAL_INT(BLE_REGION_US, ble_power_region_from_jumper(HAL_REGION_US));
    TEST_ASSERT_EQUAL_INT(BLE_REGION_EU, ble_power_region_from_jumper(HAL_REGION_EU));
    TEST_ASSERT_EQUAL_INT(BLE_REGION_EU, ble_power_region_from_jumper(HAL_REGION_ABSENT));
    TEST_ASSERT_EQUAL_INT(BLE_REGION_EU, ble_power_region_from_jumper((hal_region_t)99));
}

static void test_region_caps(void)
{
    TEST_ASSERT_EQUAL_INT8(9, ble_power_region_cap_dbm(BLE_REGION_US));
    TEST_ASSERT_EQUAL_INT8(6, ble_power_region_cap_dbm(BLE_REGION_EU));
    TEST_ASSERT_EQUAL_INT8(6, ble_power_region_cap_dbm((ble_region_t)7)); /* unknown: EU */
}

static void test_eu_before_any_selection(void)
{
    TEST_ASSERT_EQUAL_INT(BLE_REGION_EU, boot_region);
    TEST_ASSERT_EQUAL_INT8(BLE_TX_POWER_EU_CAP_DBM, boot_cap);
}

static void test_init_selects_the_active_cap(void)
{
    ble_power_init(HAL_REGION_US);
    TEST_ASSERT_EQUAL_INT(BLE_REGION_US, ble_power_region());
    TEST_ASSERT_EQUAL_INT8(9, ble_power_cap_dbm());
    ble_power_init(HAL_REGION_EU);
    TEST_ASSERT_EQUAL_INT(BLE_REGION_EU, ble_power_region());
    TEST_ASSERT_EQUAL_INT8(6, ble_power_cap_dbm());
    ble_power_init(HAL_REGION_US);
    ble_power_init(HAL_REGION_ABSENT); /* open / unreadable / no jumper */
    TEST_ASSERT_EQUAL_INT(BLE_REGION_EU, ble_power_region());
    TEST_ASSERT_EQUAL_INT8(6, ble_power_cap_dbm());
}

/* --- The clamp follows the active cap --- */

static void check_step_never_exceeds(int8_t cap)
{
    for (int dbm = -128; dbm <= 127; dbm++) {
        int8_t s = ble_power_step_dbm(dbm);
        TEST_ASSERT_TRUE(s <= cap);
        TEST_ASSERT_TRUE(s >= BLE_TX_POWER_MIN_DBM);
        TEST_ASSERT_EQUAL_INT(0, (s - BLE_TX_POWER_MIN_DBM) % BLE_TX_POWER_STEP_DB);
        if (dbm >= BLE_TX_POWER_MIN_DBM) {
            TEST_ASSERT_TRUE(s <= dbm); /* rounds down, never up */
        }
    }
    TEST_ASSERT_EQUAL_INT8(cap, ble_power_step_dbm(127));
}

static void test_step_never_exceeds_the_active_cap(void)
{
    check_step_never_exceeds(6);
    TEST_ASSERT_EQUAL_INT8(6, ble_power_step_dbm(9));
    ble_power_init(HAL_REGION_US);
    check_step_never_exceeds(9);
    TEST_ASSERT_EQUAL_INT8(9, ble_power_step_dbm(9));
    TEST_ASSERT_EQUAL_INT8(6, ble_power_step_dbm(8));
    TEST_ASSERT_EQUAL_INT8(9, ble_power_step_dbm(20));
}

/* --- Configuration: the protocol can only lower the power --- */

static void test_cfg_default_and_range_follow_the_region(void)
{
    cfg_t cfg;
    proto_config_t c;

    cfg_defaults(&cfg, &board);
    TEST_ASSERT_EQUAL_INT8(6, cfg.ble_tx_power);
    c = power_rec(9);
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_OUT_OF_RANGE, cfg_set(&cfg, &board, &c));
    c = power_rec(6);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, cfg_set(&cfg, &board, &c));

    ble_power_init(HAL_REGION_US);
    cfg_defaults(&cfg, &board);
    TEST_ASSERT_EQUAL_INT8(9, cfg.ble_tx_power);
    c = power_rec(10);
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_OUT_OF_RANGE, cfg_set(&cfg, &board, &c));
    c = power_rec(12);
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_OUT_OF_RANGE, cfg_set(&cfg, &board, &c));
    TEST_ASSERT_EQUAL_INT8(9, cfg.ble_tx_power);
    c = power_rec(3);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, cfg_set(&cfg, &board, &c));
    TEST_ASSERT_EQUAL_INT8(3, cfg.ble_tx_power);
    c = power_rec(9);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, cfg_set(&cfg, &board, &c));
    TEST_ASSERT_EQUAL_INT8(9, cfg.ble_tx_power);
}

static void test_stored_us_power_is_not_loaded_under_the_eu_cap(void)
{
    cfg_t cfg;
    uint8_t blob[CFG_BLOB_MAX];
    ble_power_init(HAL_REGION_US);
    cfg_defaults(&cfg, &board); /* +9 dBm */
    size_t n = cfg_serialize(&cfg, blob, sizeof(blob));
    TEST_ASSERT_TRUE(n > 0);

    ble_power_init(HAL_REGION_EU);
    cfg_defaults(&cfg, &board);
    (void)cfg_deserialize(&cfg, &board, blob, n);
    TEST_ASSERT_EQUAL_INT8(6, cfg.ble_tx_power);
}

/* --- Boot: the core reads the jumper once and applies the region's cap --- */

static void test_app_boot_reads_the_jumper_once(void)
{
    static const struct {
        hal_region_t jumper;
        int8_t cap;
    } cases[] = {
        {HAL_REGION_ABSENT, 6}, /* dev kit, or unreadable */
        {HAL_REGION_EU, 6},     /* open jumper */
        {HAL_REGION_US, 9},
    };
    for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); i++) {
        fake_reset();
        ble_power_init(HAL_REGION_US); /* a stale selection must not survive */
        fake.region_jumper = cases[i].jumper;
        app_init(&app, &board, HAL_LINK_BLUETOOTH, PTT_R_BOOT, 1000000);
        TEST_ASSERT_EQUAL_UINT(1, fake.region_reads);
        TEST_ASSERT_EQUAL_INT8(cases[i].cap, ble_power_cap_dbm());
        TEST_ASSERT_EQUAL_INT8(cases[i].cap, app.cfg.ble_tx_power);
        TEST_ASSERT_EQUAL_INT8(cases[i].cap, fake.ble_dbm); /* applied at boot */
        TEST_ASSERT_TRUE(fake.ble_sets > 0);
    }
}

static void test_app_us_boot_loads_a_stored_lower_power(void)
{
    cfg_t cfg;
    ble_power_init(HAL_REGION_US);
    cfg_defaults(&cfg, &board);
    proto_config_t c = power_rec(3);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, cfg_set(&cfg, &board, &c));
    fake.stored_len = cfg_serialize(&cfg, fake.stored, sizeof(fake.stored));
    TEST_ASSERT_TRUE(fake.stored_len > 0);

    fake.region_jumper = HAL_REGION_US;
    app_init(&app, &board, HAL_LINK_BLUETOOTH, PTT_R_BOOT, 1000000);
    TEST_ASSERT_EQUAL_INT8(3, app.cfg.ble_tx_power);
    TEST_ASSERT_EQUAL_INT8(3, fake.ble_dbm);
}

/* CAPS reports the active cap as BLE_TX_POWER.max_dbm. */
static int8_t caps_max_dbm(void)
{
    uint8_t wire[PROTO_MAX_WIRE];
    proto_msg_t m = {.type = PROTO_HELLO, .token = 1};
    m.u.hello.proto_major = 0;
    m.u.hello.proto_minor = PROTO_VERSION_MINOR;
    m.u.hello.max_payload = 1024;
    size_t n = proto_encode(&m, wire, sizeof(wire));
    TEST_ASSERT_TRUE(n > 0);
    app_rx(&app, HAL_TRANSPORT_GATT, wire, n, 1000000);
    memset(&m, 0, sizeof(m));
    m.type = PROTO_CAPS_GET;
    m.token = 2;
    n = proto_encode(&m, wire, sizeof(wire));
    TEST_ASSERT_TRUE(n > 0);
    app_rx(&app, HAL_TRANSPORT_GATT, wire, n, 1000000);

    static proto_msg_t got[FAKE_MSG_MAX];
    size_t ngot = fake_sent(HAL_TRANSPORT_GATT, got, FAKE_MSG_MAX);
    for (size_t i = 0; i < ngot; i++) {
        if (got[i].type != PROTO_CAPS) {
            continue;
        }
        proto_bytes_t cur = got[i].u.caps.tlvs;
        proto_tlv_t t;
        while (proto_tlv_next(&cur, &t) == 1) {
            if (t.tag == PROTO_TLV_BLE_TX_POWER) {
                TEST_ASSERT_EQUAL_INT8(BLE_TX_POWER_MIN_DBM, t.v.ble_tx_power.min_dbm);
                return t.v.ble_tx_power.max_dbm;
            }
        }
    }
    TEST_FAIL_MESSAGE("no BLE_TX_POWER TLV in CAPS");
    return 0;
}

static void test_caps_reports_the_active_cap(void)
{
    fake.region_jumper = HAL_REGION_ABSENT;
    app_init(&app, &board, HAL_LINK_BLUETOOTH, PTT_R_BOOT, 1000000);
    TEST_ASSERT_EQUAL_INT8(6, caps_max_dbm());

    fake_reset();
    fake.region_jumper = HAL_REGION_US;
    app_init(&app, &board, HAL_LINK_BLUETOOTH, PTT_R_BOOT, 1000000);
    TEST_ASSERT_EQUAL_INT8(9, caps_max_dbm());
}

int main(void)
{
    boot_cap = ble_power_cap_dbm();
    boot_region = ble_power_region();

    UNITY_BEGIN();
    RUN_TEST(test_caps_are_the_highest_steps_within_each_limit);
    RUN_TEST(test_only_a_us_jumper_selects_us);
    RUN_TEST(test_region_caps);
    RUN_TEST(test_eu_before_any_selection);
    RUN_TEST(test_init_selects_the_active_cap);
    RUN_TEST(test_step_never_exceeds_the_active_cap);
    RUN_TEST(test_cfg_default_and_range_follow_the_region);
    RUN_TEST(test_stored_us_power_is_not_loaded_under_the_eu_cap);
    RUN_TEST(test_app_boot_reads_the_jumper_once);
    RUN_TEST(test_app_us_boot_loads_a_stored_lower_power);
    RUN_TEST(test_caps_reports_the_active_cap);
    return UNITY_END();
}
