/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * The device core: sessions and dispatch (SPEC §4, §8.7, §12, §13.5, §14).
 */
#include <string.h>

#include "app.h"
#include "ble_power.h"
#include "fake_audio.h"
#include "fake_hal.h"
#include "fake_security.h"
#include "fw_version.h"
#include "unity.h"

static const board_t board = {
    .variant = 'D',
    .hw_revision = 'A',
    .features = PROTO_F_CAT | PROTO_F_PTT_CLOSURE | PROTO_F_CLOCK_SYNC | PROTO_F_BLE_TX_POWER |
                PROTO_F_CONFIG_PERSIST | PROTO_F_PAIRING_WINDOW | PROTO_F_FIRMWARE_UPDATE,
    .serial_modes = 0x01,
    .serial_min_baud = 4800,
    .serial_max_baud = 115200,
    .cat_tx_buffer = 256,
    .ptt_outputs = PTT_TARGET_CLOSURE,
    .pairing_triggers = BOARD_PAIR_POWER_ON | BOARD_PAIR_BUTTON,
    .max_bonds = 4,
    .max_wired_hosts = 2,
    .l2cap_psm = 0,
};

static app_t app;
static uint64_t now_us;
static proto_msg_t got[FAKE_MSG_MAX];
static size_t ngot;

#define GATT HAL_TRANSPORT_GATT

void setUp(void)
{
    fake_reset();
    fake_sec.approved = false;
    fake_sec.approve_result = PROTO_ERR_UNSUPPORTED; /* as the #14 stubs */
    fake_sec.approve_calls = 0;
    fake_sec.bond_count = 0;
    fake_sec.factory_reset_result = PROTO_ERR_UNSUPPORTED;
    fake_aud.start_result = PROTO_ERR_UNSUPPORTED; /* as the #16 stubs */
    now_us = 1000000;
    fake.time_us = now_us;
    app_init(&app, &board, HAL_LINK_BLUETOOTH, PTT_R_BOOT, now_us);
}

void tearDown(void)
{
}

static void advance_ms(uint64_t ms)
{
    now_us += ms * 1000u;
    fake.time_us = now_us;
    app_tick(&app, now_us);
}

static void send_msg(uint8_t transport, const proto_msg_t *m)
{
    uint8_t wire[PROTO_MAX_WIRE];
    size_t n = proto_encode(m, wire, sizeof(wire));
    TEST_ASSERT_TRUE(n > 0);
    app_rx(&app, transport, wire, n, now_us);
}

static size_t receive(uint8_t transport)
{
    ngot = fake_sent(transport, got, FAKE_MSG_MAX);
    return ngot;
}

/* The last message of a type among those received. */
static const proto_msg_t *find(uint8_t type)
{
    for (size_t i = ngot; i > 0; i--) {
        if (got[i - 1].type == type) {
            return &got[i - 1];
        }
    }
    return NULL;
}

static void hello(uint8_t transport, uint8_t minor)
{
    proto_msg_t m = {.type = PROTO_HELLO, .token = 1};
    m.u.hello.proto_major = 0;
    m.u.hello.proto_minor = minor;
    m.u.hello.max_payload = 1024;
    send_msg(transport, &m);
}

static void open_session(void)
{
    hello(GATT, PROTO_VERSION_MINOR);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));
}

static void simple(uint8_t type, uint8_t token)
{
    proto_msg_t m = {.type = type, .token = token};
    send_msg(GATT, &m);
}

static const proto_result_t *result(void)
{
    const proto_msg_t *r = find(PROTO_RESULT);
    TEST_ASSERT_NOT_NULL(r);
    return &r->u.result;
}

static void send_ptt(uint8_t state, uint8_t token)
{
    proto_msg_t m = {.type = PROTO_PTT_SET, .token = token};
    m.u.ptt_set.state = state;
    send_msg(GATT, &m);
}

/* --- Session start (SPEC §4.2) --- */

static void test_hello_answers_device_info(void)
{
    hello(GATT, PROTO_VERSION_MINOR);
    receive(GATT);
    const proto_msg_t *d = find(PROTO_DEVICE_INFO);
    TEST_ASSERT_NOT_NULL(d);
    TEST_ASSERT_EQUAL_UINT8(1, d->token);
    TEST_ASSERT_EQUAL_UINT8(PROTO_VERSION_MAJOR, d->u.device_info.proto_major);
    TEST_ASSERT_EQUAL_UINT8(PROTO_VERSION_MINOR, d->u.device_info.proto_minor);
    TEST_ASSERT_EQUAL_UINT8(FW_VERSION_MAJOR, d->u.device_info.fw_major);
    TEST_ASSERT_EQUAL_UINT8(FW_VERSION_MINOR, d->u.device_info.fw_minor);
    TEST_ASSERT_EQUAL_UINT8(FW_VERSION_PATCH, d->u.device_info.fw_patch);
    TEST_ASSERT_EQUAL_CHAR('D', d->u.device_info.variant);
    TEST_ASSERT_EQUAL_CHAR('A', d->u.device_info.hw_revision);
    TEST_ASSERT_EQUAL_UINT16(PROTO_MAX_PAYLOAD, d->u.device_info.max_payload);
    TEST_ASSERT_TRUE(d->u.device_info.build.len <= PROTO_BUILD_MAX);
    TEST_ASSERT_EQUAL_MEMORY(FW_VERSION_BUILD, d->u.device_info.build.data,
                             d->u.device_info.build.len);
    TEST_ASSERT_EQUAL_UINT8(GATT, app.active);
}

static void test_boot_status_reported_to_first_session(void)
{
    hello(GATT, PROTO_VERSION_MINOR);
    receive(GATT);
    const proto_msg_t *s = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(s);
    TEST_ASSERT_EQUAL_UINT8(0, s->token);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_BOOT, s->u.ptt_status.reason);
    TEST_ASSERT_EQUAL_UINT8(0, s->u.ptt_status.state);
    /* Only once. */
    hello(GATT, PROTO_VERSION_MINOR);
    receive(GATT);
    TEST_ASSERT_NULL(find(PROTO_PTT_STATUS));
}

static void test_watchdog_reset_reported_to_next_session(void)
{
    fake_reset();
    app_init(&app, &board, HAL_LINK_BLUETOOTH, app_boot_reason(APP_RESET_WATCHDOG), now_us);
    TEST_ASSERT_FALSE(fake.closure);
    advance_ms(5000); /* no session yet */
    hello(GATT, PROTO_VERSION_MINOR);
    receive(GATT);
    const proto_msg_t *s = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(s);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_WATCHDOG, s->u.ptt_status.reason);
}

static void test_pending_watchdog_not_hidden_by_later_status(void)
{
    fake_reset();
    app_init(&app, &board, HAL_LINK_WIRED, app_boot_reason(APP_RESET_WATCHDOG), now_us);
    /* Wired serial profile: native lines key PTT with no protocol session. */
    app_native_lines(&app, 0, 0, now_us);
    app_native_lines(&app, 0, PTT_LINE_RTS, now_us);
    TEST_ASSERT_TRUE(fake.closure);
    app_native_lines(&app, 0, 0, now_us);
    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR);
    receive(HAL_TRANSPORT_TCP);
    const proto_msg_t *s = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(s);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_WATCHDOG, s->u.ptt_status.reason);
}

static void test_version_mismatch(void)
{
    hello(GATT, PROTO_VERSION_MINOR + 1);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO)); /* always answers HELLO */
    simple(PROTO_CAPS_GET, 2);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_CAPS));
    simple(PROTO_STATUS_GET, 3);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_VERSION_MISMATCH, result()->code);
    send_ptt(1, 4);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_VERSION_MISMATCH, result()->code);
    TEST_ASSERT_FALSE(fake.closure);
}

static void test_requests_before_hello_are_ignored(void)
{
    send_ptt(1, 5);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));
}

static void test_hello_errors_answered_on_that_transport(void)
{
    const uint8_t bad_hello[] = {0x01, 0x07, 0x00}; /* payload too short */
    uint8_t frame[16], wire[32];
    memcpy(frame, bad_hello, 3);
    uint16_t crc = proto_crc16(frame, 3);
    frame[3] = (uint8_t)crc;
    frame[4] = (uint8_t)(crc >> 8);
    size_t n = proto_cobs_encode(frame, 5, wire, sizeof(wire));
    wire[n++] = 0;
    app_rx(&app, GATT, wire, n, now_us);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_BAD_LENGTH, result()->code);
    TEST_ASSERT_EQUAL_UINT8(0, app.active);
}

/* --- Replies (SPEC §4.3) --- */

static void test_caps(void)
{
    open_session();
    simple(PROTO_CAPS_GET, 9);
    receive(GATT);
    const proto_msg_t *c = find(PROTO_CAPS);
    TEST_ASSERT_NOT_NULL(c);
    TEST_ASSERT_EQUAL_UINT8(9, c->token);
    proto_bytes_t cur = c->u.caps.tlvs;
    proto_tlv_t t;
    bool seen_ptt = false, seen_ble = false, seen_pairing = false;
    while (proto_tlv_next(&cur, &t) == 1) {
        if (t.tag == PROTO_TLV_FEATURES) {
            TEST_ASSERT_EQUAL_UINT32(0, t.v.features.features & PROTO_F_FIRMWARE_UPDATE);
            TEST_ASSERT_TRUE(t.v.features.features & PROTO_F_CAT);
        } else if (t.tag == PROTO_TLV_PTT) {
            seen_ptt = true;
            TEST_ASSERT_EQUAL_UINT16(500, t.v.ptt.keepalive_min_ms);
            TEST_ASSERT_EQUAL_UINT16(10000, t.v.ptt.keepalive_max_ms);
            TEST_ASSERT_EQUAL_UINT32(10, t.v.ptt.max_tx_min_s);
        } else if (t.tag == PROTO_TLV_BLE_TX_POWER) {
            seen_ble = true;
            TEST_ASSERT_EQUAL_INT8(BLE_TX_POWER_CAP_DBM, t.v.ble_tx_power.max_dbm);
            TEST_ASSERT_EQUAL_INT8(-24, t.v.ble_tx_power.min_dbm);
        } else if (t.tag == PROTO_TLV_PAIRING) {
            seen_pairing = true;
            TEST_ASSERT_EQUAL_UINT8(BOARD_PAIR_POWER_ON | BOARD_PAIR_BUTTON, t.v.pairing.triggers);
            TEST_ASSERT_EQUAL_UINT16(30, t.v.pairing.window_min_s);
            TEST_ASSERT_EQUAL_UINT16(600, t.v.pairing.window_max_s);
            TEST_ASSERT_EQUAL_UINT8(4, t.v.pairing.max_bonds);
            TEST_ASSERT_EQUAL_UINT8(2, t.v.pairing.max_wired_hosts);
        }
    }
    TEST_ASSERT_TRUE(seen_ptt && seen_ble && seen_pairing);
}

static void test_ping_status_and_unknown(void)
{
    open_session();
    proto_msg_t m = {.type = PROTO_PING, .token = 6};
    const uint8_t data[] = {0xde, 0xad, 0xbe, 0xef};
    m.u.ping.data.data = data;
    m.u.ping.data.len = 4;
    send_msg(GATT, &m);
    receive(GATT);
    const proto_msg_t *p = find(PROTO_PONG);
    TEST_ASSERT_NOT_NULL(p);
    TEST_ASSERT_EQUAL_UINT16(4, p->u.pong.data.len);
    TEST_ASSERT_EQUAL_MEMORY(data, p->u.pong.data.data, 4);

    static uint8_t big[65];
    m.u.ping.data.data = big;
    m.u.ping.data.len = 65;
    send_msg(GATT, &m);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_BAD_LENGTH, result()->code);

    fake.link.phy = 2;
    fake.link.att_mtu = 247;
    fake.link.flags = 0xFFFF; /* only bit 4 passes; bits 0-2 are the app's (#43) */
    simple(PROTO_STATUS_GET, 7);
    receive(GATT);
    const proto_msg_t *s = find(PROTO_STATUS);
    TEST_ASSERT_NOT_NULL(s);
    TEST_ASSERT_EQUAL_UINT8(GATT, s->u.status.transport);
    TEST_ASSERT_EQUAL_UINT16(247, s->u.status.att_mtu);
    TEST_ASSERT_EQUAL_UINT16(0x0010 | 0x0040 | 0x0080,
                             s->u.status.flags); /* 1.5A, pairing window open, authorized */

    /* A device -> host type sent to the device, and an undefined type. */
    simple(PROTO_PTT_STATUS, 8);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNKNOWN_TYPE, result()->code);
    TEST_ASSERT_EQUAL_UINT8(PROTO_PTT_STATUS, result()->request_type);
    /* Type 0x7E, token 10. */
    uint8_t frame[4] = {0x7e, 0x0a, 0, 0};
    uint16_t crc = proto_crc16(frame, 2);
    frame[2] = (uint8_t)crc;
    frame[3] = (uint8_t)(crc >> 8);
    uint8_t wire[8];
    size_t n = proto_cobs_encode(frame, 4, wire, sizeof(wire));
    wire[n++] = 0;
    app_rx(&app, GATT, wire, n, now_us);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNKNOWN_TYPE, result()->code);
    TEST_ASSERT_EQUAL_UINT8(10, find(PROTO_RESULT)->token);
}

static void test_token_zero_gets_no_reply_on_success(void)
{
    open_session();
    simple(PROTO_KEEPALIVE, 0);
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));
    simple(PROTO_KEEPALIVE, 12);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, result()->code);
    TEST_ASSERT_EQUAL_UINT8(12, find(PROTO_RESULT)->token);
    /* Errors are still reported with token 0. */
    simple(PROTO_TONE_CANCEL, 0);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code);
    TEST_ASSERT_EQUAL_UINT8(0, find(PROTO_RESULT)->token);
}

static void test_frame_errors_rate_limited(void)
{
    open_session();
    const uint8_t bad[] = {0x06, 0x30, 0x01, 0x01, 0x29, 0x2b, 0x00}; /* bad CRC */
    app_rx(&app, GATT, bad, sizeof(bad), now_us);
    app_rx(&app, GATT, bad, sizeof(bad), now_us);
    receive(GATT);
    TEST_ASSERT_EQUAL_size_t(1, ngot);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_FRAME, result()->code);
    TEST_ASSERT_EQUAL_UINT8(0, result()->request_type);
    advance_ms(1000);
    app_rx(&app, GATT, bad, sizeof(bad), now_us);
    receive(GATT);
    TEST_ASSERT_EQUAL_size_t(1, ngot);
    TEST_ASSERT_EQUAL_UINT16(3, app.frame_errors);
}

/* --- PTT through the protocol --- */

static void test_ptt_set_reply_and_keepalive_timeout(void)
{
    open_session();
    send_ptt(1, 24);
    receive(GATT);
    const proto_msg_t *s = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(s);
    TEST_ASSERT_EQUAL_UINT8(24, s->token);
    TEST_ASSERT_EQUAL_UINT8(1, s->u.ptt_status.state);
    TEST_ASSERT_EQUAL_UINT32(300, s->u.ptt_status.remaining_s);
    TEST_ASSERT_EQUAL_size_t(1, ngot); /* exactly one reply, no duplicate */
    TEST_ASSERT_TRUE(fake.closure);

    for (int i = 0; i < 60; i++) {
        simple(PROTO_KEEPALIVE, 0);
        advance_ms(1000);
    }
    TEST_ASSERT_TRUE(fake.closure);
    advance_ms(3000); /* host hangs */
    TEST_ASSERT_FALSE(fake.closure);
    receive(GATT);
    s = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(s);
    TEST_ASSERT_EQUAL_UINT8(0, s->token);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_KEEPALIVE_TIMEOUT, s->u.ptt_status.reason);

    send_ptt(2, 25);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_BAD_VALUE, result()->code);
}

static void test_ptt_set_token_zero(void)
{
    open_session();
    send_ptt(1, 0);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_PTT_STATUS)); /* a change: reported with token 0 */
    send_ptt(1, 0);
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT)); /* no change, token 0: nothing */
}

static void test_link_loss_turns_ptt_off(void)
{
    open_session();
    send_ptt(1, 1);
    TEST_ASSERT_TRUE(fake.closure);
    app_transport_closed(&app, GATT, now_us);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(0, app.active);
    /* Messages after the link loss are ignored until the next HELLO. */
    send_ptt(1, 2);
    TEST_ASSERT_FALSE(fake.closure);
    app_transport_closed(&app, HAL_TRANSPORT_L2CAP, now_us); /* not the active one: no effect */
    app_transport_closed(&app, 0, now_us);
}

static void test_new_hello_restarts_session(void)
{
    open_session();
    send_ptt(1, 1);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);
    /* HELLO on L2CAP takes over; PTT goes off first (LINK_LOST on the old one). */
    hello(HAL_TRANSPORT_L2CAP, PROTO_VERSION_MINOR);
    TEST_ASSERT_FALSE(fake.closure);
    receive(GATT);
    const proto_msg_t *s = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(s);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LINK_LOST, s->u.ptt_status.reason);
    receive(HAL_TRANSPORT_L2CAP);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_L2CAP, app.active);
    /* The old transport is no longer served. */
    send_ptt(1, 3);
    TEST_ASSERT_FALSE(fake.closure);
}

static void test_serial_port_and_modem_lines(void)
{
    open_session();
    proto_msg_t m = {.type = PROTO_MODEM_LINES, .token = 0};
    m.u.modem_lines.port = 0;
    m.u.modem_lines.lines = PTT_LINE_RTS;
    send_msg(GATT, &m);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_STATE, result()->code); /* port not open */

    proto_msg_t o = {.type = PROTO_SERIAL_OPEN, .token = 20};
    o.u.serial_open.port = 0;
    o.u.serial_open.open = 1;
    send_msg(GATT, &o);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, result()->code);

    m.u.modem_lines.lines = 0;
    send_msg(GATT, &m);
    m.u.modem_lines.lines = PTT_LINE_RTS;
    send_msg(GATT, &m);
    TEST_ASSERT_TRUE(fake.closure);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_SRC_LINE, find(PROTO_PTT_STATUS)->u.ptt_status.sources);

    proto_msg_t d = {.type = PROTO_CAT_DATA, .token = 0};
    const uint8_t cat[] = "FA;";
    d.u.cat_data.port = 0;
    d.u.cat_data.data.data = cat;
    d.u.cat_data.data.len = 3;
    send_msg(GATT, &d);
    TEST_ASSERT_EQUAL_MEMORY("FA;", fake.serial_out, 3);
    receive(GATT);
    const proto_msg_t *cr = find(PROTO_CAT_CREDIT);
    TEST_ASSERT_NOT_NULL(cr);
    TEST_ASSERT_EQUAL_UINT16(3, cr->u.cat_credit.credit);

    proto_msg_t s = {.type = PROTO_SERIAL_SET, .token = 22};
    s.u.serial_set.port = 0;
    s.u.serial_set.baud = 38400;
    s.u.serial_set.data_bits = 8;
    send_msg(GATT, &s);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, result()->code);
    TEST_ASSERT_EQUAL_UINT32(38400, fake.serial_cfg[0].baud);

    /* Radio -> host bytes: batched for CAT_BATCH_US (SPEC §7.3). */
    const uint8_t reply[] = "FA00014074000;";
    app_cat_from_radio(&app, 0, reply, 5, now_us);
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));
    TEST_ASSERT_EQUAL_UINT64(now_us + CAT_BATCH_US, app_next_deadline_us(&app, now_us));
    advance_ms(1);
    app_cat_from_radio(&app, 0, reply + 5, sizeof(reply) - 6, now_us);
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));
    advance_ms(1);
    receive(GATT);
    const proto_msg_t *cd = find(PROTO_CAT_DATA);
    TEST_ASSERT_NOT_NULL(cd);
    TEST_ASSERT_EQUAL_UINT16(sizeof(reply) - 1, cd->u.cat_data.data.len);
    TEST_ASSERT_EQUAL_MEMORY(reply, cd->u.cat_data.data.data, sizeof(reply) - 1);
    TEST_ASSERT_EQUAL_UINT64(UINT64_MAX, app_next_deadline_us(&app, now_us));
    app_cat_from_radio(&app, 1, reply, 3, now_us); /* port not open: dropped */
    advance_ms(5);
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));

    /* Session end closes the port and drops PTT. */
    app_transport_closed(&app, GATT, now_us);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_FALSE(fake.serial_open[0]);
}

static void test_cat_from_radio_chunks_to_peer_max_payload(void)
{
    proto_msg_t m = {.type = PROTO_HELLO, .token = 1};
    m.u.hello.proto_minor = PROTO_VERSION_MINOR;
    m.u.hello.max_payload = 100; /* below 256: raised to 256 */
    send_msg(GATT, &m);
    TEST_ASSERT_EQUAL_UINT16(256, app.peer_max_payload);
    proto_msg_t o = {.type = PROTO_SERIAL_OPEN, .token = 0};
    o.u.serial_open.open = 1;
    send_msg(GATT, &o);
    receive(GATT);
    static uint8_t data[600];
    memset(data, 0x55, sizeof(data));
    app_cat_from_radio(&app, 0, data, sizeof(data), now_us);
    receive(GATT); /* full frames go at once */
    TEST_ASSERT_EQUAL_size_t(2, ngot);
    TEST_ASSERT_EQUAL_UINT16(255, got[0].u.cat_data.data.len);
    TEST_ASSERT_EQUAL_UINT16(255, got[1].u.cat_data.data.len);
    advance_ms(2); /* the rest when the batching window ends */
    receive(GATT);
    TEST_ASSERT_EQUAL_size_t(1, ngot);
    TEST_ASSERT_EQUAL_UINT16(90, got[0].u.cat_data.data.len);
}

static void open_port0(void)
{
    open_session();
    proto_msg_t o = {.type = PROTO_SERIAL_OPEN, .token = 0};
    o.u.serial_open.port = 0;
    o.u.serial_open.open = 1;
    send_msg(GATT, &o);
    receive(GATT);
}

static void send_cat(const uint8_t *data, uint16_t len)
{
    proto_msg_t d = {.type = PROTO_CAT_DATA, .token = 0};
    d.u.cat_data.port = 0;
    d.u.cat_data.data.data = data;
    d.u.cat_data.data.len = len;
    send_msg(GATT, &d);
}

static uint32_t credit_received(void)
{
    uint32_t total = 0;
    for (size_t i = 0; i < ngot; i++) {
        if (got[i].type == PROTO_CAT_CREDIT) {
            TEST_ASSERT_EQUAL_UINT8(0, got[i].u.cat_credit.port);
            total += got[i].u.cat_credit.credit;
        }
    }
    return total;
}

/* A slow radio side: bytes within the credit are kept and sent as the UART
 * takes them, and the credit comes back only for bytes that left (§7.4). */
static void test_cat_credit_returned_as_bytes_leave(void)
{
    open_port0();
    static uint8_t data[256];
    for (size_t i = 0; i < sizeof(data); i++) {
        data[i] = (uint8_t)(i ^ 0xA5u);
    }
    fake.serial_accept = 100;
    send_cat(data, 200);
    receive(GATT);
    TEST_ASSERT_NULL(find(PROTO_RESULT)); /* no OVERFLOW: within the credit */
    TEST_ASSERT_EQUAL_UINT32(100, credit_received());
    TEST_ASSERT_EQUAL_size_t(100, fake.serial_out_len);
    TEST_ASSERT_EQUAL_UINT64(now_us + CAT_PUMP_US, app_next_deadline_us(&app, now_us));
    advance_ms(1);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT32(100, credit_received());
    TEST_ASSERT_EQUAL_size_t(200, fake.serial_out_len);
    TEST_ASSERT_EQUAL_MEMORY(data, fake.serial_out, 200); /* byte-exact, in order */
    advance_ms(1);
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT)); /* nothing more to return */
    TEST_ASSERT_EQUAL_UINT64(UINT64_MAX, app_next_deadline_us(&app, now_us));
    TEST_ASSERT_EQUAL_UINT16(0, app.cat.overflows);
}

static void test_cat_over_credit_reports_overflow(void)
{
    open_port0();
    static uint8_t data[300];
    memset(data, 0x3B, sizeof(data));
    fake.serial_accept = 0; /* radio side stalled */
    send_cat(data, 250);
    receive(GATT);
    TEST_ASSERT_EQUAL_size_t(0, ngot);
    send_cat(data, 10); /* 6 fit in the 256-byte credit, 4 don't */
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_OVERFLOW, result()->code);
    TEST_ASSERT_EQUAL_UINT16(1, app.cat.overflows);
    fake.serial_accept = (size_t)-1;
    advance_ms(1);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT32(256, credit_received());
    TEST_ASSERT_EQUAL_size_t(256, fake.serial_out_len);
}

static void test_cat_session_end_discards_queues(void)
{
    open_port0();
    const uint8_t data[] = "FA;";
    fake.serial_accept = 0;
    send_cat(data, 3);
    app_cat_from_radio(&app, 0, data, 3, now_us);
    app_transport_closed(&app, GATT, now_us);
    TEST_ASSERT_EQUAL_UINT64(UINT64_MAX, app_next_deadline_us(&app, now_us));
    fake.serial_accept = (size_t)-1;
    advance_ms(5);
    TEST_ASSERT_EQUAL_size_t(0, fake.serial_out_len);
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));
    /* No session: the radio's bytes go nowhere. */
    app_cat_from_radio(&app, 0, data, 3, now_us);
    TEST_ASSERT_EQUAL_UINT16(0, app.cat.port[0].rxq_len);
}

/* --- Configuration (SPEC §6) --- */

static void config_set(uint8_t flags, uint8_t key, uint8_t selector, uint8_t token,
                       void (*fill)(proto_config_t *))
{
    proto_msg_t m = {.type = PROTO_CONFIG_SET, .token = token};
    m.u.config_set.flags = flags;
    m.u.config_set.config.key = key;
    m.u.config_set.config.selector = selector;
    fill(&m.u.config_set.config);
    send_msg(GATT, &m);
}

static void fill_ble_3(proto_config_t *c)
{
    c->value.ble_tx_power.dbm = 3;
}
static void fill_ble_20(proto_config_t *c)
{
    c->value.ble_tx_power.dbm = 20;
}
static void fill_targets_rts(proto_config_t *c)
{
    c->value.ptt_targets.targets = PTT_TARGET_CLOSURE;
    c->value.ptt_targets.usb_port = 0;
}
static void fill_line_map_dtr(proto_config_t *c)
{
    c->value.line_map.rts_action = PTT_ACT_PTT;
    c->value.line_map.dtr_action = PTT_ACT_PTT;
}
static void fill_max_tx_0(proto_config_t *c)
{
    c->value.max_tx_s.s = 0;
}
static void fill_jack_mode_0(proto_config_t *c)
{
    c->value.serial_jack_mode.mode = 0;
}
static void fill_host_mode_1(proto_config_t *c)
{
    c->value.host_mode.mode = 1;
}

static void test_config_get_set_and_ble_power(void)
{
    open_session();
    proto_msg_t g = {.type = PROTO_CONFIG_GET, .token = 7};
    g.u.config_get.key = PROTO_KEY_MAX_TX_S;
    send_msg(GATT, &g);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT32(300, find(PROTO_CONFIG)->u.config.config.value.max_tx_s.s);
    g.u.config_get.key = 0x7F;
    send_msg(GATT, &g);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_BAD_VALUE, result()->code);

    config_set(0, PROTO_KEY_BLE_TX_POWER, 0, 18, fill_ble_3);
    receive(GATT);
    TEST_ASSERT_EQUAL_INT8(3, find(PROTO_CONFIG)->u.config.config.value.ble_tx_power.dbm);
    TEST_ASSERT_EQUAL_INT8(3, fake.ble_dbm);
    config_set(0, PROTO_KEY_BLE_TX_POWER, 0, 19, fill_ble_20);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_OUT_OF_RANGE, result()->code);
    TEST_ASSERT_EQUAL_INT8(3, fake.ble_dbm); /* unchanged: nothing raises the power */

    /* Token 0: no reply on success. */
    config_set(0, PROTO_KEY_BLE_TX_POWER, 0, 0, fill_ble_3);
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));
}

static void test_config_persist_and_rate_limit(void)
{
    open_session();
    config_set(1, PROTO_KEY_MAX_TX_S, 0, 10, fill_max_tx_0);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_CONFIG));
    TEST_ASSERT_EQUAL_UINT(1, fake.saves);
    config_set(1, PROTO_KEY_BLE_TX_POWER, 0, 11, fill_ble_3);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_RATE_LIMITED, result()->code);
    TEST_ASSERT_EQUAL_UINT(1, fake.saves);
    advance_ms(1000);
    config_set(1, PROTO_KEY_BLE_TX_POWER, 0, 12, fill_ble_3);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT(2, fake.saves);
    /* A storage failure is INTERNAL. */
    advance_ms(1000);
    fake.save_result = -1;
    config_set(1, PROTO_KEY_BLE_TX_POWER, 0, 13, fill_ble_3);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_INTERNAL, result()->code);

    /* The stored configuration is loaded at the next boot. */
    fake.save_result = 0;
    advance_ms(1000);
    config_set(1, PROTO_KEY_MAX_TX_S, 0, 14, fill_max_tx_0);
    app_init(&app, &board, HAL_LINK_BLUETOOTH, PTT_R_BOOT, now_us);
    TEST_ASSERT_EQUAL_UINT32(0, app.cfg.max_tx_s);
    TEST_ASSERT_EQUAL_INT8(3, app.cfg.ble_tx_power);
    TEST_ASSERT_EQUAL_INT8(3, fake.ble_dbm);
    TEST_ASSERT_EQUAL_UINT32(0, app.ptt.cfg.max_tx_s);
}

static void test_corrupt_storage_uses_defaults(void)
{
    memset(fake.stored, 0xA5, 100);
    fake.stored_len = 100;
    app_init(&app, &board, HAL_LINK_BLUETOOTH, PTT_R_BOOT, now_us);
    TEST_ASSERT_EQUAL_UINT32(300, app.cfg.max_tx_s);
    TEST_ASSERT_EQUAL_INT8(BLE_TX_POWER_CAP_DBM, fake.ble_dbm);
}

static void test_config_reset(void)
{
    open_session();
    config_set(0, PROTO_KEY_BLE_TX_POWER, 0, 1, fill_ble_3);
    proto_msg_t r = {.type = PROTO_CONFIG_RESET, .token = 19};
    r.u.config_reset.flags = 1;
    send_msg(GATT, &r);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, result()->code);
    TEST_ASSERT_EQUAL_INT8(BLE_TX_POWER_CAP_DBM, fake.ble_dbm);
    TEST_ASSERT_EQUAL_UINT(1, fake.saves);
    send_msg(GATT, &r); /* second persisted write within a second */
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_RATE_LIMITED, result()->code);
    r.u.config_reset.flags = 0;
    send_msg(GATT, &r);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, result()->code);
}

static void test_ptt_config_change_while_keyed_releases(void)
{
    open_session();
    send_ptt(1, 1);
    TEST_ASSERT_TRUE(fake.closure);
    config_set(0, PROTO_KEY_LINE_MAP, 0, 2, fill_line_map_dtr);
    TEST_ASSERT_FALSE(fake.closure);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_MODE_CHANGE, find(PROTO_PTT_STATUS)->u.ptt_status.reason);
    TEST_ASSERT_NOT_NULL(find(PROTO_CONFIG));
    send_ptt(1, 3);
    config_set(0, PROTO_KEY_PTT_TARGETS, 0, 4, fill_targets_rts);
    TEST_ASSERT_TRUE(fake.closure); /* same targets: no change, stays keyed */
}

static void test_non_ptt_config_never_asserts(void)
{
    open_session();
    unsigned on_before = fake.closure_on_count;
    config_set(0, PROTO_KEY_SERIAL_JACK_MODE, 0, 1, fill_jack_mode_0);
    config_set(0, PROTO_KEY_HOST_MODE, 0, 2, fill_host_mode_1);
    config_set(0, PROTO_KEY_LINE_MAP, 0, 3, fill_line_map_dtr);
    TEST_ASSERT_EQUAL_UINT(on_before, fake.closure_on_count);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_TRUE(fake.jack_mode_sets >= 2);
}

/* --- Other messages --- */

static void test_time_audio_tone(void)
{
    open_session();
    proto_msg_t t = {.type = PROTO_TIME_REQ, .token = 30};
    t.u.time_req.host_t1 = 1000000;
    fake.time_us = now_us + 120;
    send_msg(GATT, &t);
    receive(GATT);
    const proto_msg_t *r = find(PROTO_TIME_RESP);
    TEST_ASSERT_NOT_NULL(r);
    TEST_ASSERT_EQUAL_UINT64(1000000, r->u.time_resp.host_t1);
    TEST_ASSERT_EQUAL_UINT64(now_us, r->u.time_resp.device_t2);
    TEST_ASSERT_EQUAL_UINT64(now_us + 120, r->u.time_resp.device_t3);

    proto_msg_t s = {.type = PROTO_TIME_SET, .token = 31};
    s.u.time_set.device_time_us = now_us - 10;
    s.u.time_set.utc_us = 1790000000000000ull;
    send_msg(GATT, &s);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, result()->code);
    simple(PROTO_STATUS_GET, 32);
    receive(GATT);
    TEST_ASSERT_TRUE(find(PROTO_STATUS)->u.status.flags & (1u << 3)); /* UTC fresh */

    proto_msg_t a = {.type = PROTO_AUDIO_START, .token = 26};
    a.u.audio_start.direction = 1;
    send_msg(GATT, &a);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code);
    a.type = PROTO_AUDIO_STOP;
    send_msg(GATT, &a);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code);
    proto_msg_t f = {.type = PROTO_AUDIO_FRAME, .token = 0};
    send_msg(GATT, &f);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code);
    const uint8_t tones[] = {1, 2};
    proto_msg_t d = {.type = PROTO_TONE_DATA, .token = 33};
    d.u.tone_data.tones.data = tones;
    d.u.tone_data.tones.len = 2;
    send_msg(GATT, &d);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code);
    simple(PROTO_TONE_SETUP, 34);
    simple(PROTO_TONE_START, 35);
    receive(GATT);
    TEST_ASSERT_EQUAL_size_t(2, ngot);
}

static void test_audio_start_answers_audio_status(void)
{
    /* With a pipeline (#16; faked here) AUDIO_START answers AUDIO_STATUS, not
     * RESULT, and STATUS reports the audio running (§16.1 bit 5). */
    fake_aud.start_result = PROTO_OK;
    open_session();
    proto_msg_t a = {.type = PROTO_AUDIO_START, .token = 40};
    a.u.audio_start.direction = 1;
    send_msg(GATT, &a);
    receive(GATT);
    const proto_msg_t *st = find(PROTO_AUDIO_STATUS);
    TEST_ASSERT_NOT_NULL(st);
    TEST_ASSERT_EQUAL_UINT8(40, st->token);
    TEST_ASSERT_EQUAL_UINT8(1, st->u.audio_status.direction);
    TEST_ASSERT_EQUAL_UINT8(2, st->u.audio_status.state);
    TEST_ASSERT_NULL(find(PROTO_RESULT));
    simple(PROTO_STATUS_GET, 41);
    receive(GATT);
    TEST_ASSERT_TRUE(find(PROTO_STATUS)->u.status.flags & (1u << 5));
}

/* --- Wired mode (SPEC §14) --- */

static void auth(uint8_t transport, uint8_t token)
{
    proto_msg_t m = {.type = PROTO_AUTH, .token = token};
    memset(m.u.auth.host_token, 0x5A, sizeof(m.u.auth.host_token));
    send_msg(transport, &m);
}

/* --- Security (SPEC §15); the stores are #64 and fail closed --- */

static void test_wired_host_needs_approval(void)
{
    fake_reset();
    app_init(&app, &board, HAL_LINK_WIRED, PTT_R_BOOT, now_us);
    TEST_ASSERT_TRUE(app_pairing_open(&app)); /* power-on opens the window in wired mode too */
    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_FALSE(app.authorized);
    /* Only HELLO, CAPS_GET, PING and AUTH work. */
    proto_msg_t k = {.type = PROTO_PTT_SET, .token = 5};
    k.u.ptt_set.state = 1;
    send_msg(HAL_TRANSPORT_TCP, &k);
    TEST_ASSERT_FALSE(fake.closure);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_NOT_AUTHORIZED, result()->code);
    proto_msg_t c = {.type = PROTO_CAPS_GET, .token = 6};
    send_msg(HAL_TRANSPORT_TCP, &c);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_NOT_NULL(find(PROTO_CAPS));
    /* AUTH: the host store is #64, so no host is approved yet. */
    auth(HAL_TRANSPORT_TCP, 7);
    receive(HAL_TRANSPORT_TCP);
    const proto_msg_t *s = find(PROTO_AUTH_STATUS);
    TEST_ASSERT_NOT_NULL(s);
    TEST_ASSERT_EQUAL_UINT8(1, s->u.auth_status.state);
    TEST_ASSERT_EQUAL_UINT8(0xFF, s->u.auth_status.slot);
    TEST_ASSERT_FALSE(app.authorized);
    advance_ms(120000); /* window closed */
    auth(HAL_TRANSPORT_TCP, 8);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(1, find(PROTO_AUTH_STATUS)->u.auth_status.state);
}

static void test_bluetooth_host_is_authorized_by_its_bond(void)
{
    open_session();
    TEST_ASSERT_TRUE(app.authorized);
    auth(GATT, 3);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(0, find(PROTO_AUTH_STATUS)->u.auth_status.state);
}

static void test_trust_list_and_factory_reset(void)
{
    open_session();
    simple(PROTO_TRUST_LIST_GET, 1);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code); /* #64 */
    proto_msg_t r = {.type = PROTO_TRUST_REMOVE, .token = 2};
    r.u.trust_remove.kind = 1;
    send_msg(GATT, &r);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code);
    proto_msg_t f = {.type = PROTO_FACTORY_RESET, .token = 3};
    f.u.factory_reset.confirm = 0x12345678;
    send_msg(GATT, &f);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_BAD_VALUE, result()->code);
    f.u.factory_reset.confirm = PROTO_FACTORY_RESET_CONFIRM;
    send_msg(GATT, &f);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code); /* #64 */
    fake_sec.factory_reset_result = PROTO_OK;
    send_msg(GATT, &f);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, result()->code);
    TEST_ASSERT_EQUAL_UINT(1, fake.restarts);
}

static void test_wired_host_approval_paths(void)
{
    fake_reset();
    app_init(&app, &board, HAL_LINK_WIRED, PTT_R_BOOT, now_us);
    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR);
    /* No free slot. */
    fake_sec.approve_result = PROTO_ERR_OVERFLOW;
    auth(HAL_TRANSPORT_TCP, 1);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(2, find(PROTO_AUTH_STATUS)->u.auth_status.state);
    TEST_ASSERT_FALSE(app.authorized);
    /* Approved inside the window: the window closes. */
    fake_sec.approve_result = PROTO_OK;
    auth(HAL_TRANSPORT_TCP, 2);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(0, find(PROTO_AUTH_STATUS)->u.auth_status.state);
    TEST_ASSERT_TRUE(app.authorized);
    TEST_ASSERT_FALSE(app_pairing_open(&app));
    /* A new HELLO needs a new AUTH; a known host is approved without the window. */
    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR);
    TEST_ASSERT_FALSE(app.authorized);
    fake_sec.approved = true;
    unsigned calls = fake_sec.approve_calls;
    auth(HAL_TRANSPORT_TCP, 3);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(0, find(PROTO_AUTH_STATUS)->u.auth_status.state);
    TEST_ASSERT_TRUE(app.authorized);
    TEST_ASSERT_EQUAL_UINT(calls, fake_sec.approve_calls);
}

static void fill_port_lock(proto_config_t *c, uint8_t level)
{
    c->value.wired_port_lock.level = level;
}
static void fill_lock_1(proto_config_t *c)
{
    fill_port_lock(c, 1);
}
static void fill_lock_3(proto_config_t *c)
{
    fill_port_lock(c, 3);
}
static void fill_lock_4(proto_config_t *c)
{
    fill_port_lock(c, 4);
}

static void test_wired_port_lock(void)
{
    /* Wired serial profile: the bridge port's RTS keys PTT with no session. */
    app_host_link_changed(&app, HAL_LINK_WIRED, now_us);
    app_native_lines(&app, 0, 0, now_us);
    app_native_lines(&app, 0, PTT_LINE_RTS, now_us);
    TEST_ASSERT_TRUE(fake.closure);
    /* An authorized (here: Bluetooth-style) session sets the lock. */
    app.host_link = HAL_LINK_BLUETOOTH;
    open_session();
    config_set(0, PROTO_KEY_WIRED_PORT_LOCK, 0, 1, fill_lock_4);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_BAD_VALUE, result()->code);
    config_set(0, PROTO_KEY_WIRED_PORT_LOCK, 0, 2, fill_lock_3);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_OUT_OF_RANGE, result()->code); /* no radio-port disconnect */
    TEST_ASSERT_TRUE(fake.closure);
    config_set(0, PROTO_KEY_WIRED_PORT_LOCK, 0, 3, fill_lock_1);
    TEST_ASSERT_FALSE(fake.closure); /* the native line's PTT is released first */
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(1, find(PROTO_CONFIG)->u.config.config.value.wired_port_lock.level);
    /* Native lines no longer key. */
    app.host_link = HAL_LINK_WIRED;
    app_native_lines(&app, 0, 0, now_us);
    app_native_lines(&app, 0, PTT_LINE_RTS, now_us);
    TEST_ASSERT_FALSE(fake.closure);
}

static void test_wired_mode_rules(void)
{
    fake_reset();
    app_init(&app, &board, HAL_LINK_WIRED, PTT_R_BOOT, now_us);
    hello(HAL_TRANSPORT_CONTROL, PROTO_VERSION_MINOR);
    receive(HAL_TRANSPORT_CONTROL);
    app.authorized = true; /* as if approved (the host store is #64) */
    /* Audio messages: UNSUPPORTED (wired audio is USB Audio Class). */
    proto_msg_t a = {.type = PROTO_AUDIO_START, .token = 1};
    send_msg(HAL_TRANSPORT_CONTROL, &a);
    proto_msg_t f = {.type = PROTO_AUDIO_FRAME, .token = 0};
    send_msg(HAL_TRANSPORT_CONTROL, &f);
    /* Serial messages: only over the USB network in the network profile. */
    proto_msg_t o = {.type = PROTO_SERIAL_OPEN, .token = 2};
    o.u.serial_open.open = 1;
    send_msg(HAL_TRANSPORT_CONTROL, &o);
    receive(HAL_TRANSPORT_CONTROL);
    TEST_ASSERT_EQUAL_size_t(3, ngot);
    for (size_t i = 0; i < ngot; i++) {
        TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, got[i].u.result.code);
    }
    app_transport_closed(&app, HAL_TRANSPORT_CONTROL, now_us);
    app.cfg.wired_profile = 0;
    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR);
    app.authorized = true;
    send_msg(HAL_TRANSPORT_TCP, &o);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, result()->code);
    /* USB reset ends the wired session. */
    proto_msg_t k = {.type = PROTO_PTT_SET, .token = 5};
    k.u.ptt_set.state = 1;
    send_msg(HAL_TRANSPORT_TCP, &k);
    TEST_ASSERT_TRUE(fake.closure);
    app_usb_reset(&app, now_us);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(0, app.active);
}

static void test_native_lines_only_in_wired_mode(void)
{
    app_native_lines(&app, PTT_PORT_CONTROL, 0, now_us);
    app_native_lines(&app, PTT_PORT_CONTROL, PTT_LINE_RTS, now_us);
    TEST_ASSERT_FALSE(fake.closure); /* Bluetooth mode: ignored */
    app_host_link_changed(&app, HAL_LINK_WIRED, now_us);
    app_native_lines(&app, 3, PTT_LINE_RTS, now_us); /* not a device serial port */
    app_native_lines(&app, PTT_PORT_CONTROL, 0, now_us);
    app_native_lines(&app, PTT_PORT_CONTROL, PTT_LINE_RTS, now_us);
    TEST_ASSERT_TRUE(fake.closure);
    advance_ms(10000); /* no keepalive needed */
    TEST_ASSERT_TRUE(fake.closure);
    app_usb_reset(&app, now_us); /* unplug / suspend / reset */
    TEST_ASSERT_FALSE(fake.closure);
}

static void test_host_link_change_turns_ptt_off(void)
{
    open_session();
    send_ptt(1, 1);
    TEST_ASSERT_TRUE(fake.closure);
    app_pairing_button(&app, now_us);
    TEST_ASSERT_TRUE(app_pairing_open(&app));
    app_host_link_changed(&app, HAL_LINK_WIRED, now_us);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(0, app.active);
    TEST_ASSERT_FALSE(app_pairing_open(&app)); /* a host-mode change closes the window */
    app_pairing_button(&app, now_us);          /* the button opens it in wired mode too */
    TEST_ASSERT_TRUE(app_pairing_open(&app));
}

static void test_fault_turns_ptt_off(void)
{
    open_session();
    send_ptt(1, 1);
    app_fault(&app, now_us);
    TEST_ASSERT_FALSE(fake.closure);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_FAULT, find(PROTO_PTT_STATUS)->u.ptt_status.reason);
}

/* --- Pairing window (SPEC §13.5) --- */

static void test_pairing_window_local_only(void)
{
    uint8_t info[PROTO_INFO_LEN];
    TEST_ASSERT_TRUE(app_pairing_open(&app)); /* opened by power-on */
    app_info(&app, info);
    TEST_ASSERT_EQUAL_HEX8(PROTO_INFO_F_PAIRING_OPEN, info[3]);
    advance_ms(120000);
    TEST_ASSERT_FALSE(app_pairing_open(&app));
    app_info(&app, info);
    TEST_ASSERT_EQUAL_HEX8(0, info[3]);

    /* No protocol message opens it: send every type with junk payloads. */
    open_session();
    for (unsigned type = 1; type < 0x100; type++) {
        uint8_t frame[8] = {(uint8_t)type, 0x01, 0x01, 0x01};
        uint16_t crc = proto_crc16(frame, 4);
        frame[4] = (uint8_t)crc;
        frame[5] = (uint8_t)(crc >> 8);
        uint8_t wire[16];
        size_t n = proto_cobs_encode(frame, 6, wire, sizeof(wire));
        wire[n++] = 0;
        app_rx(&app, GATT, wire, n, now_us);
        TEST_ASSERT_FALSE(app_pairing_open(&app));
    }
    fake_clear_tx();

    app_pairing_button(&app, now_us);
    TEST_ASSERT_TRUE(app_pairing_open(&app));
    app_bond_added(&app);
    TEST_ASSERT_FALSE(app_pairing_open(&app));
}

static void test_info_and_led(void)
{
    uint8_t info[PROTO_INFO_LEN];
    board_t coc = board;
    coc.l2cap_psm = 0x0080;
    app.board = &coc;
    app_info(&app, info);
    TEST_ASSERT_EQUAL_HEX8(PROTO_INFO_F_L2CAP | PROTO_INFO_F_PAIRING_OPEN, info[3]);
    TEST_ASSERT_EQUAL_HEX8(0x80, info[4]);
    app.board = &board;

    /* Pairing window: 4 Hz. */
    TEST_ASSERT_TRUE(app_led(&app, 0));
    TEST_ASSERT_FALSE(app_led(&app, 125000));
    advance_ms(120000);
    /* Idle: 1 Hz. */
    TEST_ASSERT_TRUE(app_led(&app, 0));
    TEST_ASSERT_TRUE(app_led(&app, 499000));
    TEST_ASSERT_FALSE(app_led(&app, 500000));
    /* Session: steady on. */
    open_session();
    TEST_ASSERT_TRUE(app_led(&app, 500000));
}

static void test_max_payload_clamped_and_other_transport_errors(void)
{
    proto_msg_t m = {.type = PROTO_HELLO, .token = 1};
    m.u.hello.proto_minor = PROTO_VERSION_MINOR;
    m.u.hello.max_payload = 4096;
    send_msg(GATT, &m);
    TEST_ASSERT_EQUAL_UINT16(PROTO_MAX_PAYLOAD, app.peer_max_payload);
    receive(GATT);
    /* A frame error on a transport without the session: counted, not answered. */
    const uint8_t bad[] = {0x06, 0x30, 0x01, 0x01, 0x29, 0x2b, 0x00};
    app_rx(&app, HAL_TRANSPORT_L2CAP, bad, sizeof(bad), now_us);
    TEST_ASSERT_EQUAL_UINT16(1, app.frame_errors);
    TEST_ASSERT_EQUAL_size_t(0, receive(HAL_TRANSPORT_L2CAP));
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));
}

static void test_bad_transport_numbers_ignored(void)
{
    const uint8_t zero = 0;
    app_rx(&app, 0, &zero, 1, now_us);
    app_rx(&app, HAL_TRANSPORT_MAX + 1, &zero, 1, now_us);
    app_transport_closed(&app, HAL_TRANSPORT_MAX + 1, now_us);
    TEST_ASSERT_EQUAL_UINT8(0, app.active);
}

/* --- Radio USB port, Bluetooth mode (#43, SPEC §5, §7, §8.3) --- */

static board_t usb_board;

/* The test board with the RADIO_USB_HOST feature. */
static void use_usb_board(void)
{
    usb_board = board;
    usb_board.features |= PROTO_F_RADIO_USB_HOST;
    usb_board.ptt_outputs = PTT_TARGET_CLOSURE | PTT_TARGET_RTS | PTT_TARGET_DTR;
    fake_reset();
    fake.time_us = now_us;
    app_init(&app, &usb_board, HAL_LINK_BLUETOOTH, PTT_R_BOOT, now_us);
}

/* A dual-port CP2105, its interfaces listed out of order. */
static const usb_radio_desc_t cp2105 = {
    .vid = USB_RADIO_VID_SILABS,
    .pid = 0xEA70,
    .n_ifaces = 2,
    .iface = {{1, USB_RADIO_CLASS_VENDOR, 0, 0}, {0, USB_RADIO_CLASS_VENDOR, 0, 0}},
};

static void serial_open(uint8_t port, uint8_t open, uint8_t token)
{
    proto_msg_t o = {.type = PROTO_SERIAL_OPEN, .token = token};
    o.u.serial_open.port = port;
    o.u.serial_open.open = open;
    send_msg(GATT, &o);
}

static void modem_lines(uint8_t port, uint8_t lines)
{
    proto_msg_t m = {.type = PROTO_MODEM_LINES, .token = 0};
    m.u.modem_lines.port = port;
    m.u.modem_lines.lines = lines;
    send_msg(GATT, &m);
}

/* How many RADIO_USB_SERIAL TLVs the CAPS carries; checks the CP2105's. */
static unsigned caps_radio_ports(const proto_msg_t *c)
{
    proto_bytes_t cur = c->u.caps.tlvs;
    proto_tlv_t t;
    unsigned n = 0;
    while (proto_tlv_next(&cur, &t) == 1) {
        if (t.tag != PROTO_TLV_RADIO_USB_SERIAL) {
            continue;
        }
        n++;
        TEST_ASSERT_EQUAL_UINT8(n, t.v.radio_usb_serial.port);
        TEST_ASSERT_EQUAL_UINT8(USB_CHIP_CP210X, t.v.radio_usb_serial.chip);
        TEST_ASSERT_EQUAL_UINT16(USB_RADIO_VID_SILABS, t.v.radio_usb_serial.vid);
        TEST_ASSERT_EQUAL_UINT16(0xEA70, t.v.radio_usb_serial.pid);
        TEST_ASSERT_EQUAL_UINT8(n - 1, t.v.radio_usb_serial.interface); /* interface order */
        TEST_ASSERT_EQUAL_UINT16(256, t.v.radio_usb_serial.tx_buffer);
    }
    return n;
}

static void test_radio_usb_attach_reports_ports(void)
{
    use_usb_board();
    open_session();
    serial_open(1, 1, 5);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code); /* not enumerated */

    TEST_ASSERT_EQUAL_size_t(2, app_radio_usb_attached(&app, 3, &cp2105, now_us));
    receive(GATT);
    const proto_msg_t *c = find(PROTO_CAPS);
    TEST_ASSERT_NOT_NULL(c);
    TEST_ASSERT_EQUAL_UINT8(0, c->token);
    TEST_ASSERT_EQUAL_UINT(2, caps_radio_ports(c));
    const proto_msg_t *st = find(PROTO_STATUS);
    TEST_ASSERT_NOT_NULL(st);
    TEST_ASSERT_EQUAL_UINT8(0, st->token);
    TEST_ASSERT_EQUAL_UINT16(0x0001, st->u.status.flags & 0x0007); /* serial chip present */

    serial_open(2, 1, 6);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, result()->code);
    TEST_ASSERT_TRUE(fake.serial_open[2]);

    /* The same device again changes nothing and sends nothing. */
    TEST_ASSERT_EQUAL_size_t(0, app_radio_usb_attached(&app, 3, &cp2105, now_us));
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));

    /* CAPS_GET lists the ports too. */
    simple(PROTO_CAPS_GET, 9);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT(2, caps_radio_ports(find(PROTO_CAPS)));

    /* Detach: both ports go, CAPS and STATUS follow. */
    app_radio_usb_detached(&app, 3, now_us);
    TEST_ASSERT_FALSE(fake.serial_open[2]);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT(0, caps_radio_ports(find(PROTO_CAPS)));
    TEST_ASSERT_EQUAL_UINT16(0, find(PROTO_STATUS)->u.status.flags & 0x0007);
    serial_open(2, 1, 7);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code);
}

static void test_radio_usb_status_flags_for_audio_and_unusable(void)
{
    use_usb_board();
    open_session();
    usb_radio_desc_t codec = {.vid = 0x08BB, .pid = 0x2901, .n_ifaces = 3,
                              .iface = {{0, USB_RADIO_CLASS_AUDIO, 0x01, 0},
                                        {1, USB_RADIO_CLASS_AUDIO, USB_RADIO_SUBCLASS_AUDIO_STREAMING, 0},
                                        {2, USB_RADIO_CLASS_AUDIO, USB_RADIO_SUBCLASS_AUDIO_STREAMING, 0}}};
    TEST_ASSERT_EQUAL_size_t(0, app_radio_usb_attached(&app, 4, &codec, now_us));
    receive(GATT);
    TEST_ASSERT_NULL(find(PROTO_CAPS)); /* no port changed (audio is #16) */
    TEST_ASSERT_EQUAL_UINT16(0x0002, find(PROTO_STATUS)->u.status.flags & 0x0007);

    usb_radio_desc_t hid = {.vid = 0x1234, .pid = 1, .n_ifaces = 1, .iface = {{0, 0x03, 0, 0}}};
    app_radio_usb_attached(&app, 5, &hid, now_us);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT16(0x0006, find(PROTO_STATUS)->u.status.flags & 0x0007);

    app_radio_usb_detached(&app, 5, now_us);
    app_radio_usb_detached(&app, 4, now_us);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT16(0, find(PROTO_STATUS)->u.status.flags & 0x0007);
    app_radio_usb_detached(&app, 4, now_us); /* already gone: nothing */
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));
}

static void test_radio_usb_detach_drops_passthrough_ptt(void)
{
    use_usb_board();
    open_session();
    app_radio_usb_attached(&app, 3, &cp2105, now_us);
    serial_open(1, 1, 5);
    modem_lines(1, PTT_LINE_RTS); /* default action 2: forwarded to the chip */
    TEST_ASSERT_EQUAL_UINT8(PTT_LINE_RTS, fake.radio_lines[1]);
    TEST_ASSERT_FALSE(fake.closure);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_SRC_PASSTHROUGH, find(PROTO_PTT_STATUS)->u.ptt_status.sources);

    /* The radio is unplugged mid-TX. */
    app_radio_usb_detached(&app, 3, now_us);
    TEST_ASSERT_EQUAL_UINT8(0, fake.radio_lines[1]);
    TEST_ASSERT_FALSE(fake.serial_open[1]);
    receive(GATT);
    const proto_msg_t *ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(ps);
    TEST_ASSERT_EQUAL_UINT8(0, ps->u.ptt_status.sources);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_PORT_CLOSED, ps->u.ptt_status.reason);
    TEST_ASSERT_EQUAL_UINT16(0, app.cat.port[1].txq_len);
    TEST_ASSERT_FALSE(cat_is_open(&app.cat, 1));
}

static void test_radio_usb_detach_drops_keyed_ptt_and_reattach_is_blocked(void)
{
    use_usb_board();
    open_session();
    app_radio_usb_attached(&app, 3, &cp2105, now_us);
    config_set(0, PROTO_KEY_LINE_MAP, 2, 2, fill_line_map_dtr); /* port 2: action 1 */
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_CONFIG));
    serial_open(2, 1, 5);
    modem_lines(2, 0);
    modem_lines(2, PTT_LINE_RTS); /* armed, then asserted: keys the closure */
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(0, fake.radio_lines[2]); /* action 1 isn't forwarded */
    const uint8_t cat[] = "TX;";
    proto_msg_t d = {.type = PROTO_CAT_DATA, .token = 0};
    d.u.cat_data.port = 2;
    d.u.cat_data.data.data = cat;
    d.u.cat_data.data.len = 3;
    fake.serial_accept = 0; /* the chip takes nothing: the bytes stay queued */
    send_msg(GATT, &d);
    TEST_ASSERT_EQUAL_UINT16(3, app.cat.port[2].txq_len);
    receive(GATT);

    app_radio_usb_detached(&app, 3, now_us);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_EQUAL_UINT16(0, app.cat.port[2].txq_len);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_PORT_CLOSED, find(PROTO_PTT_STATUS)->u.ptt_status.reason);

    /* Re-enumerated: the port is closed, and once opened its lines are
     * BLOCKED until seen deasserted (§8.4). */
    fake.serial_accept = SIZE_MAX;
    app_radio_usb_attached(&app, 6, &cp2105, now_us);
    TEST_ASSERT_FALSE(cat_is_open(&app.cat, 2));
    serial_open(2, 1, 6);
    modem_lines(2, PTT_LINE_RTS);
    TEST_ASSERT_FALSE(fake.closure);
    modem_lines(2, 0);
    modem_lines(2, PTT_LINE_RTS);
    TEST_ASSERT_TRUE(fake.closure);
}

static void test_radio_usb_detach_of_closed_port(void)
{
    use_usb_board();
    open_session();
    send_ptt(1, 1);
    TEST_ASSERT_TRUE(fake.closure);
    app_radio_usb_attached(&app, 3, &cp2105, now_us);
    receive(GATT);
    app_radio_usb_detached(&app, 3, now_us);
    TEST_ASSERT_TRUE(fake.closure); /* PTT_SET from the session isn't the port's */
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_CAPS));
    const proto_msg_t *ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_TRUE(ps == NULL || (ps->u.ptt_status.sources & PTT_SRC_SET));
}

static void test_radio_usb_not_in_wired_mode_or_without_feature(void)
{
    /* The plain test board has no RADIO_USB_HOST. */
    TEST_ASSERT_EQUAL_size_t(0, app_radio_usb_attached(&app, 3, &cp2105, now_us));
    TEST_ASSERT_FALSE(cat_port_exists(&app.cat, 1));

    use_usb_board();
    app_radio_usb_attached(&app, 3, &cp2105, now_us); /* no session: nothing sent */
    TEST_ASSERT_TRUE(cat_port_exists(&app.cat, 1));
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));

    /* Wired mode: the radio's chips go to the host, ports 1-4 go away. */
    app_host_link_changed(&app, HAL_LINK_WIRED, now_us);
    TEST_ASSERT_FALSE(cat_port_exists(&app.cat, 1));
    TEST_ASSERT_FALSE(cat_port_exists(&app.cat, 2));
    TEST_ASSERT_EQUAL_UINT8(0, usb_radio_ports_present(&app.radio_usb));
    TEST_ASSERT_EQUAL_size_t(0, app_radio_usb_attached(&app, 3, &cp2105, now_us));
    TEST_ASSERT_FALSE(cat_port_exists(&app.cat, 1));
}

/* --- Remaining paths (#90 coverage) --- */

static void hello_major(uint8_t transport, uint8_t major)
{
    proto_msg_t m = {.type = PROTO_HELLO, .token = 1};
    m.u.hello.proto_major = major;
    m.u.hello.proto_minor = PROTO_VERSION_MINOR;
    m.u.hello.max_payload = 1024;
    send_msg(transport, &m);
}

static void test_other_major_version_is_a_mismatch_but_ping_works(void)
{
    hello_major(GATT, 1);
    receive(GATT);
    simple(PROTO_STATUS_GET, 2);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_VERSION_MISMATCH, result()->code);
    /* PING is answered before the versions agree (§4). */
    proto_msg_t m = {.type = PROTO_PING, .token = 3};
    send_msg(GATT, &m);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_PONG));
}

static void test_ping_before_auth_on_a_wired_host(void)
{
    fake_reset();
    app_init(&app, &board, HAL_LINK_WIRED, PTT_R_BOOT, now_us);
    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR);
    receive(HAL_TRANSPORT_TCP);
    proto_msg_t m = {.type = PROTO_PING, .token = 4};
    send_msg(HAL_TRANSPORT_TCP, &m);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_NOT_NULL(find(PROTO_PONG));
}

static const board_t bare = {
    .variant = 'D',
    .hw_revision = 'A',
    .features = PROTO_F_PTT_CLOSURE,
    .serial_modes = 0x01,
    .serial_min_baud = 4800,
    .serial_max_baud = 115200,
    .cat_tx_buffer = 256,
    .ptt_outputs = PTT_TARGET_CLOSURE,
    .pairing_triggers = BOARD_PAIR_BUTTON,
    .max_bonds = 4,
};

static void test_caps_of_a_board_without_options(void)
{
    /* No CAT, no BLE TX power control, no pairing window: no TLVs for them,
     * and power-on doesn't open a window. */
    fake_reset();
    app_init(&app, &bare, HAL_LINK_BLUETOOTH, PTT_R_BOOT, now_us);
    TEST_ASSERT_FALSE(app_pairing_open(&app));
    open_session();
    simple(PROTO_CAPS_GET, 5);
    receive(GATT);
    proto_bytes_t cur = find(PROTO_CAPS)->u.caps.tlvs;
    proto_tlv_t t;
    while (proto_tlv_next(&cur, &t) == 1) {
        TEST_ASSERT_NOT_EQUAL(PROTO_TLV_SERIAL_JACK, t.tag);
        TEST_ASSERT_NOT_EQUAL(PROTO_TLV_BLE_TX_POWER, t.tag);
        TEST_ASSERT_NOT_EQUAL(PROTO_TLV_PAIRING, t.tag);
    }
    simple(PROTO_STATUS_GET, 6);
    receive(GATT);
    TEST_ASSERT_FALSE(find(PROTO_STATUS)->u.status.flags & (1u << 6)); /* window closed */
}

static void fill_keepalive_2000(proto_config_t *c)
{
    c->value.ptt_keepalive_ms.ms = 2000;
}

static void fill_wired_port_lock_1(proto_config_t *c)
{
    c->value.wired_port_lock.level = 1;
}

static void test_ptt_keys_reconfigure_the_controller(void)
{
    open_session();
    config_set(0, PROTO_KEY_PTT_KEEPALIVE_MS, 0, 7, fill_keepalive_2000);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, find(PROTO_CONFIG) ? PROTO_OK : result()->code);
    TEST_ASSERT_EQUAL_UINT16(2000, app.ptt.cfg.keepalive_ms);
    config_set(0, PROTO_KEY_WIRED_PORT_LOCK, 0, 8, fill_wired_port_lock_1);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(1, app.cfg.wired_port_lock);
}

static void test_auth_on_l2cap_is_approved_by_the_bond(void)
{
    hello(HAL_TRANSPORT_L2CAP, PROTO_VERSION_MINOR);
    receive(HAL_TRANSPORT_L2CAP);
    proto_msg_t m = {.type = PROTO_AUTH, .token = 9};
    send_msg(HAL_TRANSPORT_L2CAP, &m);
    receive(HAL_TRANSPORT_L2CAP);
    const proto_msg_t *a = find(PROTO_AUTH_STATUS);
    TEST_ASSERT_NOT_NULL(a);
    TEST_ASSERT_EQUAL_UINT8(0, a->u.auth_status.state); /* 0 approved (§15.2) */
}

static void wired_session(uint8_t transport)
{
    fake_reset();
    fake_sec.approved = true;
    app_init(&app, &board, HAL_LINK_WIRED, PTT_R_BOOT, now_us);
    hello(transport, PROTO_VERSION_MINOR);
    receive(transport);
    proto_msg_t a = {.type = PROTO_AUTH, .token = 1};
    send_msg(transport, &a);
    receive(transport);
    TEST_ASSERT_TRUE(app.authorized);
}

static void expect_serial_refused(uint8_t transport)
{
    proto_msg_t m = {.type = PROTO_SERIAL_OPEN, .token = 10};
    m.u.serial_open.port = 0;
    m.u.serial_open.open = 1;
    send_msg(transport, &m);
    receive(transport);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code);
    proto_msg_t s = {.type = PROTO_SERIAL_SET, .token = 11};
    s.u.serial_set.port = 0;
    send_msg(transport, &s);
    receive(transport);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code);
    static const uint8_t fa[] = "FA;";
    proto_msg_t d = {.type = PROTO_CAT_DATA, .token = 12};
    d.u.cat_data.port = 0;
    d.u.cat_data.data.data = fa;
    d.u.cat_data.data.len = 3;
    send_msg(transport, &d);
    receive(transport);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code);
    proto_msg_t l = {.type = PROTO_MODEM_LINES, .token = 15};
    l.u.modem_lines.port = 0;
    send_msg(transport, &l);
    receive(transport);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code);
}

static void fill_wired_profile_0(proto_config_t *c)
{
    c->value.wired_profile.profile = 0;
}

static void fill_wired_profile_1(proto_config_t *c)
{
    c->value.wired_profile.profile = 1;
}

static void fill_max_tx_10(proto_config_t *c)
{
    c->value.max_tx_s.s = 10;
}

static void fill_lock_0(proto_config_t *c)
{
    fill_port_lock(c, 0);
}

static void test_wired_serial_needs_the_network_profile_over_tcp(void)
{
    /* The USB control channel never carries the SERIAL jack (§14), in
     * either profile. */
    wired_session(HAL_TRANSPORT_CONTROL);
    expect_serial_refused(HAL_TRANSPORT_CONTROL);
    app.cfg.wired_profile = 0;
    expect_serial_refused(HAL_TRANSPORT_CONTROL);
    /* Nor does TCP in the serial profile (wired_profile 1). */
    wired_session(HAL_TRANSPORT_TCP);
    proto_msg_t m = {.type = PROTO_CONFIG_SET, .token = 13};
    m.u.config_set.config.key = PROTO_KEY_WIRED_PROFILE;
    fill_wired_profile_1(&m.u.config_set.config);
    send_msg(HAL_TRANSPORT_TCP, &m);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(1, app.cfg.wired_profile);
    expect_serial_refused(HAL_TRANSPORT_TCP);
    /* In the network profile only port 0 is reachable: the radio's own
     * chips are the host's directly over the hub. */
    wired_session(HAL_TRANSPORT_TCP);
    proto_msg_t o = {.type = PROTO_SERIAL_OPEN, .token = 16};
    o.u.serial_open.port = 1;
    o.u.serial_open.open = 1;
    send_msg(HAL_TRANSPORT_TCP, &o);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_UNSUPPORTED, result()->code);
}

static void test_frame_error_counter_saturates_and_needs_a_session(void)
{
    const uint8_t bad[] = {0x06, 0x30, 0x01, 0x01, 0x29, 0x2b, 0x00}; /* bad CRC */
    app_rx(&app, 0, bad, sizeof(bad), now_us); /* transport 0 is ignored */
    app_rx(&app, GATT, bad, sizeof(bad), now_us); /* no session: not reported */
    receive(GATT);
    TEST_ASSERT_EQUAL_size_t(0, ngot);
    app.frame_errors = 0xFFFFu;
    app_rx(&app, GATT, bad, sizeof(bad), now_us);
    TEST_ASSERT_EQUAL_UINT16(0xFFFFu, app.frame_errors);
}

static void test_usb_reset_ends_a_wired_session(void)
{
    wired_session(HAL_TRANSPORT_TCP);
    app_usb_reset(&app, now_us);
    TEST_ASSERT_EQUAL_UINT8(0, app.active);
    wired_session(HAL_TRANSPORT_CONTROL);
    app_usb_reset(&app, now_us);
    TEST_ASSERT_EQUAL_UINT8(0, app.active);
    /* A Bluetooth session doesn't depend on USB. */
    fake_reset();
    app_init(&app, &board, HAL_LINK_BLUETOOTH, PTT_R_BOOT, now_us);
    open_session();
    app_usb_reset(&app, now_us);
    TEST_ASSERT_EQUAL_UINT8(GATT, app.active);
}

static void test_switch_back_to_bluetooth(void)
{
    fake_reset();
    app_init(&app, &board, HAL_LINK_WIRED, PTT_R_BOOT, now_us);
    app_host_link_changed(&app, HAL_LINK_BLUETOOTH, now_us);
    TEST_ASSERT_EQUAL_UINT8(HAL_LINK_BLUETOOTH, app.host_link);
    open_session();
    proto_msg_t m = {.type = PROTO_SERIAL_OPEN, .token = 14};
    m.u.serial_open.port = 0;
    m.u.serial_open.open = 1;
    send_msg(GATT, &m);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, result()->code);
}

static void test_pending_max_tx_replaces_fault_and_is_kept(void)
{
    /* A FAULT reset is pending; a MAX_TX release, also sticky, replaces it;
     * the routine RELEASED after it doesn't hide it (§8.5). */
    fake_reset();
    app_init(&app, &board, HAL_LINK_WIRED, app_boot_reason(APP_RESET_PANIC), now_us);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_FAULT, app.pending.reason);
    app_native_lines(&app, 0, 0, now_us);
    app_native_lines(&app, 0, PTT_LINE_RTS, now_us);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_FAULT, app.pending.reason);
    for (int i = 0; i < 301; i++) {
        advance_ms(1000);
        app_tick(&app, now_us);
    }
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_MAX_TX, app.pending.reason);
    app_native_lines(&app, 0, 0, now_us);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_MAX_TX, app.pending.reason);
}

/* --- Security & spec compliance (#109) --- */

static void test_power_on_pairing_only_when_factory_fresh(void)
{
    /* Factory-fresh (0 bonds): power-on opens the pairing window. */
    TEST_ASSERT_TRUE(app_pairing_open(&app));

    /* With stored bonds on a button-equipped board: boot must NOT auto-open
     * pairing (SPEC §13.5). */
    fake_reset();
    fake_sec.bond_count = 1;
    app_init(&app, &board, HAL_LINK_BLUETOOTH, PTT_R_BOOT, now_us);
    TEST_ASSERT_FALSE(app_pairing_open(&app));

    /* An explicit local pairing button press still opens the window. */
    app_pairing_button(&app, now_us);
    TEST_ASSERT_TRUE(app_pairing_open(&app));

    /* A buttonless board (BOARD_PAIR_POWER_ON only, no BOARD_PAIR_BUTTON)
     * must still open the pairing window on boot even when bonded so it is
     * never permanently locked out. */
    board_t buttonless = board;
    buttonless.pairing_triggers = BOARD_PAIR_POWER_ON;
    fake_reset();
    fake_sec.bond_count = 2;
    app_init(&app, &buttonless, HAL_LINK_BLUETOOTH, PTT_R_BOOT, now_us);
    TEST_ASSERT_TRUE(app_pairing_open(&app));
}

static void test_unauthenticated_hello_does_not_disrupt_authorized_session(void)
{
    open_session();
    send_ptt(1, 1);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(GATT, app.active);
    TEST_ASSERT_TRUE(app.authorized);

    /* Unauthenticated wired HELLO on TCP answers DEVICE_INFO (SPEC §4.2) and
     * records TCP as pending without tearing down GATT or dropping PTT. */
    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(GATT, app.active);
    TEST_ASSERT_TRUE(app.authorized);
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_TCP, app.pending_transport);
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));
    TEST_ASSERT_NULL(find(PROTO_RESULT));

    /* Active authorized wired CONTROL session is also protected from TCP HELLO. */
    wired_session(HAL_TRANSPORT_CONTROL);
    proto_msg_t k = {.type = PROTO_PTT_SET, .token = 2};
    k.u.ptt_set.state = 1;
    send_msg(HAL_TRANSPORT_CONTROL, &k);
    receive(HAL_TRANSPORT_CONTROL);
    TEST_ASSERT_TRUE(fake.closure);

    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_CONTROL, app.active);
    TEST_ASSERT_TRUE(app.authorized);
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_TCP, app.pending_transport);
    TEST_ASSERT_EQUAL_size_t(0, receive(HAL_TRANSPORT_CONTROL));
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));
    TEST_ASSERT_NULL(find(PROTO_RESULT));

    /* An unauthorized wired session may still be replaced by another HELLO. */
    app_transport_closed(&app, HAL_TRANSPORT_CONTROL, now_us);
    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_TCP, app.active);
    TEST_ASSERT_EQUAL_UINT8(0, app.pending_transport);
    TEST_ASSERT_FALSE(app.authorized);
    hello(HAL_TRANSPORT_CONTROL, PROTO_VERSION_MINOR);
    receive(HAL_TRANSPORT_CONTROL);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_CONTROL, app.active);
}

static void test_incompatible_hello_does_not_disrupt_authorized_session(void)
{
    open_session();
    send_ptt(1, 1);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);

    /* Incompatible-version HELLO on L2CAP answers DEVICE_INFO (SPEC §4.2) and
     * must not drop PTT or end GATT. */
    hello(HAL_TRANSPORT_L2CAP, PROTO_VERSION_MINOR + 1);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(GATT, app.active);
    TEST_ASSERT_TRUE(app.authorized);
    TEST_ASSERT_TRUE(app.version_ok);
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));
    receive(HAL_TRANSPORT_L2CAP);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));
    TEST_ASSERT_NULL(find(PROTO_RESULT));

    /* Same-transport incompatible-version HELLO also answers DEVICE_INFO
     * without disrupting the active session. */
    hello(GATT, PROTO_VERSION_MINOR + 1);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(GATT, app.active);
    TEST_ASSERT_TRUE(app.authorized);
    TEST_ASSERT_TRUE(app.version_ok);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));
    TEST_ASSERT_NULL(find(PROTO_RESULT));

    /* Bad-version HELLO on a pending wired transport clears pending_transport
     * while answering DEVICE_INFO and leaving GATT intact. */
    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_TCP, app.pending_transport);
    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR + 1);
    TEST_ASSERT_EQUAL_UINT8(0, app.pending_transport);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(GATT, app.active);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));
    TEST_ASSERT_NULL(find(PROTO_RESULT));
}

static void test_pending_wired_takeover_onboarding_and_auth(void)
{
    open_session();
    send_ptt(1, 1);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);

    /* Wired TCP host sends compatible HELLO with custom max_payload while BLE
     * is active and keyed. */
    proto_msg_t h = {.type = PROTO_HELLO, .token = 2};
    h.u.hello.proto_major = 0;
    h.u.hello.proto_minor = PROTO_VERSION_MINOR;
    h.u.hello.max_payload = 512;
    send_msg(HAL_TRANSPORT_TCP, &h);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_TCP, app.pending_transport);
    TEST_ASSERT_EQUAL_UINT8(GATT, app.active);
    TEST_ASSERT_TRUE(fake.closure);

    /* Unapproved wired PTT_SET on pending transport gets NOT_AUTHORIZED and
     * never disturbs the active BLE session. */
    proto_msg_t k = {.type = PROTO_PTT_SET, .token = 3};
    k.u.ptt_set.state = 0;
    send_msg(HAL_TRANSPORT_TCP, &k);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_NOT_AUTHORIZED, result()->code);
    TEST_ASSERT_EQUAL_UINT8(PROTO_PTT_SET, result()->request_type);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(GATT, app.active);

    /* CAPS_GET and PING (valid and bad length) work on the pending transport
     * (SPEC §15.2) without disturbing BLE. */
    proto_msg_t c = {.type = PROTO_CAPS_GET, .token = 4};
    send_msg(HAL_TRANSPORT_TCP, &c);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_NOT_NULL(find(PROTO_CAPS));
    TEST_ASSERT_EQUAL_UINT8(4, find(PROTO_CAPS)->token);

    const uint8_t ping_bytes[] = {0x11, 0x22, 0x33};
    proto_msg_t p = {.type = PROTO_PING, .token = 5};
    p.u.ping.data.data = ping_bytes;
    p.u.ping.data.len = sizeof(ping_bytes);
    send_msg(HAL_TRANSPORT_TCP, &p);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_NOT_NULL(find(PROTO_PONG));
    TEST_ASSERT_EQUAL_MEMORY(ping_bytes, find(PROTO_PONG)->u.pong.data.data, 3);

    static uint8_t big_ping[PROTO_PING_MAX + 1];
    p.token = 6;
    p.u.ping.data.data = big_ping;
    p.u.ping.data.len = sizeof(big_ping);
    send_msg(HAL_TRANSPORT_TCP, &p);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_BAD_LENGTH, result()->code);

    /* Malformed frame on pending transport returns a decode RESULT on TCP. */
    uint8_t bad_auth[5] = {PROTO_AUTH, 7, 0xAA, 0, 0}; /* AUTH needs 16 bytes */
    uint16_t crc = proto_crc16(bad_auth, 3);
    bad_auth[3] = (uint8_t)crc;
    bad_auth[4] = (uint8_t)(crc >> 8);
    uint8_t wire[16];
    size_t n = proto_cobs_encode(bad_auth, sizeof(bad_auth), wire, sizeof(wire));
    wire[n++] = 0;
    app_rx(&app, HAL_TRANSPORT_TCP, wire, n, now_us);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_BAD_LENGTH, result()->code);
    TEST_ASSERT_EQUAL_UINT8(7, find(PROTO_RESULT)->token);
    TEST_ASSERT_TRUE(fake.closure);

    /* AUTH with OVERFLOW during open pairing window -> AUTH_REFUSED, BLE intact. */
    fake_sec.approve_result = PROTO_ERR_OVERFLOW;
    auth(HAL_TRANSPORT_TCP, 8);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(2, find(PROTO_AUTH_STATUS)->u.auth_status.state);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(GATT, app.active);

    /* AUTH when pairing window is closed and host not approved -> NOT_APPROVED. */
    pairing_close(&app.pairing);
    auth(HAL_TRANSPORT_TCP, 9);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(1, find(PROTO_AUTH_STATUS)->u.auth_status.state);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(GATT, app.active);

    /* Closing the pending transport clears pending_transport cleanly. */
    app_transport_closed(&app, HAL_TRANSPORT_TCP, now_us);
    TEST_ASSERT_EQUAL_UINT8(0, app.pending_transport);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(GATT, app.active);
    send_msg(HAL_TRANSPORT_TCP, &c);
    TEST_ASSERT_EQUAL_size_t(0, receive(HAL_TRANSPORT_TCP));

    /* Re-HELLO on TCP, then pre-approved AUTH promotes TCP and drops BLE PTT. */
    send_msg(HAL_TRANSPORT_TCP, &h);
    receive(HAL_TRANSPORT_TCP);
    fake_sec.approved = true;
    auth(HAL_TRANSPORT_TCP, 10);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_TCP, app.active);
    TEST_ASSERT_EQUAL_UINT8(0, app.pending_transport);
    TEST_ASSERT_TRUE(app.authorized);
    TEST_ASSERT_TRUE(app.version_ok);
    TEST_ASSERT_EQUAL_UINT16(512, app.peer_max_payload);
    receive(GATT);
    const proto_msg_t *dropped = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(dropped);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LINK_LOST, dropped->u.ptt_status.reason);
    receive(HAL_TRANSPORT_TCP);
    const proto_msg_t *as = find(PROTO_AUTH_STATUS);
    TEST_ASSERT_NOT_NULL(as);
    TEST_ASSERT_EQUAL_UINT8(10, as->token);
    TEST_ASSERT_EQUAL_UINT8(0, as->u.auth_status.state);

    /* Subsequent commands now work on the promoted wired TCP session. */
    k.u.ptt_set.state = 1;
    k.token = 11;
    send_msg(HAL_TRANSPORT_TCP, &k);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_NOT_NULL(find(PROTO_PTT_STATUS));
}

static void test_pending_wired_takeover_via_pairing_window_and_pending_status(void)
{
    /* Path A: wired CONTROL approved via open pairing window takes over from BLE. */
    open_session();
    send_ptt(1, 1);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_TRUE(app_pairing_open(&app));

    hello(HAL_TRANSPORT_CONTROL, PROTO_VERSION_MINOR);
    receive(HAL_TRANSPORT_CONTROL);
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_CONTROL, app.pending_transport);

    fake_sec.approve_result = PROTO_OK;
    auth(HAL_TRANSPORT_CONTROL, 2);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_CONTROL, app.active);
    TEST_ASSERT_EQUAL_UINT8(0, app.pending_transport);
    TEST_ASSERT_TRUE(app.authorized);
    TEST_ASSERT_FALSE(app_pairing_open(&app));
    receive(HAL_TRANSPORT_CONTROL);
    TEST_ASSERT_EQUAL_UINT8(0, find(PROTO_AUTH_STATUS)->u.auth_status.state);

    /* Path B: pending status queued before pending promotion is flushed on AUTH. */
    wired_session(HAL_TRANSPORT_CONTROL);
    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_TCP, app.pending_transport);
    app_transport_closed(&app, HAL_TRANSPORT_CONTROL, now_us);
    app_native_lines(&app, 0, 0, now_us);
    app_native_lines(&app, 0, PTT_LINE_RTS, now_us);
    TEST_ASSERT_TRUE(fake.closure);
    app_fault(&app, now_us);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_TRUE(app.status_pending);
    auth(HAL_TRANSPORT_TCP, 3);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(HAL_TRANSPORT_TCP, app.active);
    TEST_ASSERT_FALSE(app.status_pending);
    TEST_ASSERT_NOT_NULL(find(PROTO_AUTH_STATUS));
    const proto_msg_t *ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(ps);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_FAULT, ps->u.ptt_status.reason);
}

static void test_status_authorized_flag(void)
{
    /* Authorized Bluetooth session sets STATUS.flags bit 7 (SPEC §16.1). */
    open_session();
    simple(PROTO_STATUS_GET, 1);
    receive(GATT);
    TEST_ASSERT_TRUE(find(PROTO_STATUS)->u.status.flags & (1u << 7));

    /* Authorized wired session sets STATUS.flags bit 7. */
    wired_session(HAL_TRANSPORT_TCP);
    proto_msg_t sg = {.type = PROTO_STATUS_GET, .token = 2};
    send_msg(HAL_TRANSPORT_TCP, &sg);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_TRUE(find(PROTO_STATUS)->u.status.flags & (1u << 7));

    /* Unsolicited STATUS on an unauthorized session has bit 7 clear. */
    use_usb_board();
    hello(HAL_TRANSPORT_TCP, PROTO_VERSION_MINOR);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_FALSE(app.authorized);
    app_radio_usb_attached(&app, 3, &cp2105, now_us);
    receive(HAL_TRANSPORT_TCP);
    const proto_msg_t *st = find(PROTO_STATUS);
    TEST_ASSERT_NOT_NULL(st);
    TEST_ASSERT_FALSE(st->u.status.flags & (1u << 7));
}

static void test_factory_reset_drops_ptt_ends_session_and_resets_state(void)
{
    open_session();

    proto_msg_t o = {.type = PROTO_SERIAL_OPEN, .token = 2};
    o.u.serial_open.port = 0;
    o.u.serial_open.open = 1;
    send_msg(GATT, &o);
    TEST_ASSERT_TRUE(fake.serial_open[0]);

    /* Mutate persisted & volatile config, UTC clock, and pairing window. */
    config_set(1, PROTO_KEY_MAX_TX_S, 0, 3, fill_max_tx_0);
    config_set(0, PROTO_KEY_BLE_TX_POWER, 0, 4, fill_ble_3);
    fake.jack_mode = 2; /* confirm FACTORY_RESET restores SERIAL-jack mode 0 */
    proto_msg_t ts = {.type = PROTO_TIME_SET, .token = 5};
    ts.u.time_set.device_time_us = now_us - 10;
    ts.u.time_set.utc_us = 1790000000000000ull;
    send_msg(GATT, &ts);
    TEST_ASSERT_TRUE(clock_sync_fresh(&app.clock, now_us));
    app_pairing_button(&app, now_us);
    TEST_ASSERT_TRUE(app_pairing_open(&app));

    /* Key PTT after mutating config so PTT is live when FACTORY_RESET runs. */
    send_ptt(1, 1);
    TEST_ASSERT_TRUE(fake.closure);
    receive(GATT);

    fake_sec.factory_reset_result = PROTO_OK;
    proto_msg_t f = {.type = PROTO_FACTORY_RESET, .token = 9};
    f.u.factory_reset.confirm = PROTO_FACTORY_RESET_CONFIRM;
    send_msg(GATT, &f);
    receive(GATT);

    const proto_msg_t *res = find(PROTO_RESULT);
    TEST_ASSERT_NOT_NULL(res);
    TEST_ASSERT_EQUAL_UINT8(9, res->token);
    TEST_ASSERT_EQUAL_UINT8(PROTO_FACTORY_RESET, res->u.result.request_type);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, res->u.result.code);
    const proto_msg_t *ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(ps);
    TEST_ASSERT_EQUAL_UINT8(0, ps->u.ptt_status.state);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LINK_LOST, ps->u.ptt_status.reason);

    /* Session ended, PTT off, ports closed, config/clock/pairing reset, restart triggered. */
    TEST_ASSERT_EQUAL_UINT(1, fake.restarts);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_FALSE(fake.serial_open[0]);
    TEST_ASSERT_EQUAL_UINT8(0, app.active);
    TEST_ASSERT_FALSE(app.authorized);
    TEST_ASSERT_FALSE(app.version_ok);
    TEST_ASSERT_EQUAL_UINT32(PTT_MAX_TX_DEFAULT_S, app.cfg.max_tx_s);
    TEST_ASSERT_EQUAL_UINT32(PTT_MAX_TX_DEFAULT_S, app.ptt.cfg.max_tx_s);
    TEST_ASSERT_EQUAL_INT8(BLE_TX_POWER_CAP_DBM, app.cfg.ble_tx_power);
    TEST_ASSERT_EQUAL_INT8(BLE_TX_POWER_CAP_DBM, fake.ble_dbm);
    TEST_ASSERT_EQUAL_UINT8(0, fake.jack_mode);
    TEST_ASSERT_FALSE(clock_sync_fresh(&app.clock, now_us));
    TEST_ASSERT_FALSE(app_pairing_open(&app));

    /* Post-reset messages without HELLO are ignored. */
    send_ptt(1, 10);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_EQUAL_size_t(0, receive(GATT));

    /* Persist rate-limit (1 s, SPEC §12.2) is preserved across FACTORY_RESET. */
    open_session();
    config_set(1, PROTO_KEY_BLE_TX_POWER, 0, 11, fill_ble_3);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_RATE_LIMITED, result()->code);
    advance_ms(1000);
    config_set(1, PROTO_KEY_BLE_TX_POWER, 0, 12, fill_ble_3);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_CONFIG));

    /* Persisted configuration was reset to defaults by FACTORY_RESET (before
     * the post-rate-limit BLE_TX_POWER write above). */
    app_init(&app, &board, HAL_LINK_BLUETOOTH, PTT_R_BOOT, now_us);
    TEST_ASSERT_EQUAL_UINT32(PTT_MAX_TX_DEFAULT_S, app.cfg.max_tx_s);
    TEST_ASSERT_EQUAL_INT8(3, app.cfg.ble_tx_power);
}

static void test_factory_reset_reports_persist_failure_and_still_tears_down(void)
{
    open_session();
    config_set(0, PROTO_KEY_BLE_TX_POWER, 0, 1, fill_ble_3);
    proto_msg_t ts = {.type = PROTO_TIME_SET, .token = 2};
    ts.u.time_set.device_time_us = now_us - 10;
    ts.u.time_set.utc_us = 1790000000000000ull;
    send_msg(GATT, &ts);
    app_pairing_button(&app, now_us);
    send_ptt(1, 3);
    TEST_ASSERT_TRUE(fake.closure);
    receive(GATT);

    fake_sec.factory_reset_result = PROTO_OK;
    fake.save_result = -1;
    proto_msg_t f = {.type = PROTO_FACTORY_RESET, .token = 11};
    f.u.factory_reset.confirm = PROTO_FACTORY_RESET_CONFIRM;
    send_msg(GATT, &f);
    receive(GATT);

    const proto_msg_t *res = find(PROTO_RESULT);
    TEST_ASSERT_NOT_NULL(res);
    TEST_ASSERT_EQUAL_UINT8(11, res->token);
    TEST_ASSERT_EQUAL_UINT8(PROTO_FACTORY_RESET, res->u.result.request_type);
    TEST_ASSERT_EQUAL_UINT8(PROTO_ERR_INTERNAL, res->u.result.code);
    const proto_msg_t *ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(ps);
    TEST_ASSERT_EQUAL_UINT8(0, ps->u.ptt_status.state);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LINK_LOST, ps->u.ptt_status.reason);

    TEST_ASSERT_EQUAL_UINT(1, fake.restarts);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(0, app.active);
    TEST_ASSERT_FALSE(app.authorized);
    TEST_ASSERT_EQUAL_INT8(BLE_TX_POWER_CAP_DBM, app.cfg.ble_tx_power);
    TEST_ASSERT_EQUAL_INT8(BLE_TX_POWER_CAP_DBM, fake.ble_dbm);
    TEST_ASSERT_FALSE(clock_sync_fresh(&app.clock, now_us));
    TEST_ASSERT_FALSE(app_pairing_open(&app));
}

static void wired_config_set(uint8_t transport, uint8_t key, uint8_t token,
                             void (*fill)(proto_config_t *))
{
    proto_msg_t m = {.type = PROTO_CONFIG_SET, .token = token};
    m.u.config_set.config.key = key;
    fill(&m.u.config_set.config);
    send_msg(transport, &m);
    receive(transport);
    TEST_ASSERT_NOT_NULL(find(PROTO_CONFIG));
}

static void test_native_lines_require_serial_profile_and_unlocked_port(void)
{
    /* Setting WIRED_PROFILE in Bluetooth mode doesn't touch native PTT. */
    open_session();
    config_set(0, PROTO_KEY_WIRED_PROFILE, 0, 1, fill_wired_profile_0);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(0, app.cfg.wired_profile);

    /* Wired mode with authorized control session: starts in serial profile (1). */
    wired_session(HAL_TRANSPORT_CONTROL);
    app_native_lines(&app, 0, 0, now_us);
    app_native_lines(&app, 0, PTT_LINE_RTS, now_us);
    TEST_ASSERT_TRUE(fake.closure);

    /* Switching WIRED_PROFILE 1 -> 0 releases native port 0 immediately, and
     * native port 0 can no longer key in the network profile (SPEC §14.1). */
    wired_config_set(HAL_TRANSPORT_CONTROL, PROTO_KEY_WIRED_PROFILE, 2, fill_wired_profile_0);
    TEST_ASSERT_FALSE(fake.closure);
    app_native_lines(&app, 0, 0, now_us);
    app_native_lines(&app, 0, PTT_LINE_RTS, now_us);
    TEST_ASSERT_FALSE(fake.closure);

    /* Control port (0x0F) still works when WIRED_PORT_LOCK == 0 (§14.3). */
    app_native_lines(&app, PTT_PORT_CONTROL, 0, now_us);
    app_native_lines(&app, PTT_PORT_CONTROL, PTT_LINE_RTS, now_us);
    TEST_ASSERT_TRUE(fake.closure);
    app_native_lines(&app, PTT_PORT_CONTROL, 0, now_us);
    TEST_ASSERT_FALSE(fake.closure);

    /* WIRED_PORT_LOCK >= 1 (set via CONFIG_SET) blocks both control port and port 0. */
    wired_config_set(HAL_TRANSPORT_CONTROL, PROTO_KEY_WIRED_PORT_LOCK, 3, fill_lock_1);
    app_native_lines(&app, PTT_PORT_CONTROL, 0, now_us);
    app_native_lines(&app, PTT_PORT_CONTROL, PTT_LINE_RTS, now_us);
    TEST_ASSERT_FALSE(fake.closure);
    wired_config_set(HAL_TRANSPORT_CONTROL, PROTO_KEY_WIRED_PROFILE, 4, fill_wired_profile_1);
    app_native_lines(&app, 0, 0, now_us);
    app_native_lines(&app, 0, PTT_LINE_RTS, now_us);
    TEST_ASSERT_FALSE(fake.closure);

    /* Unlocking WIRED_PORT_LOCK in serial profile allows port 0 native RTS keying. */
    wired_config_set(HAL_TRANSPORT_CONTROL, PROTO_KEY_WIRED_PORT_LOCK, 5, fill_lock_0);
    app_native_lines(&app, 0, 0, now_us);
    app_native_lines(&app, 0, PTT_LINE_RTS, now_us);
    TEST_ASSERT_TRUE(fake.closure);
}

static void test_max_tx_lockout_clears_after_wired_port_lock(void)
{
    wired_session(HAL_TRANSPORT_CONTROL);
    wired_config_set(HAL_TRANSPORT_CONTROL, PROTO_KEY_MAX_TX_S, 1, fill_max_tx_10);

    /* Key native port 0 until MAX_TX lockout fires. */
    app_native_lines(&app, 0, 0, now_us);
    app_native_lines(&app, 0, PTT_LINE_RTS, now_us);
    TEST_ASSERT_TRUE(fake.closure);
    for (int i = 0; i < 11; i++) {
        advance_ms(1000);
    }
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_TRUE(app.ptt.locked_out);
    receive(HAL_TRANSPORT_CONTROL);

    /* Enable WIRED_PORT_LOCK = 1 while native RTS is still held high. */
    wired_config_set(HAL_TRANSPORT_CONTROL, PROTO_KEY_WIRED_PORT_LOCK, 2, fill_lock_1);
    proto_msg_t k = {.type = PROTO_PTT_SET, .token = 3};
    k.u.ptt_set.state = 1;
    send_msg(HAL_TRANSPORT_CONTROL, &k);
    receive(HAL_TRANSPORT_CONTROL);
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LOCKED_OUT, find(PROTO_PTT_STATUS)->u.ptt_status.reason);

    /* Release PTT_SET request, then drop native RTS: lockout must clear even
     * while WIRED_PORT_LOCK == 1 (no permanent deadlock). */
    k.u.ptt_set.state = 0;
    k.token = 4;
    send_msg(HAL_TRANSPORT_CONTROL, &k);
    app_native_lines(&app, 0, 0, now_us);
    TEST_ASSERT_FALSE(app.ptt.locked_out);
    receive(HAL_TRANSPORT_CONTROL);

    /* Protocol PTT_SET works again; native RTS remains locked out by port lock. */
    k.u.ptt_set.state = 1;
    k.token = 5;
    send_msg(HAL_TRANSPORT_CONTROL, &k);
    TEST_ASSERT_TRUE(fake.closure);
    k.u.ptt_set.state = 0;
    k.token = 6;
    send_msg(HAL_TRANSPORT_CONTROL, &k);
    TEST_ASSERT_FALSE(fake.closure);
    app_native_lines(&app, 0, PTT_LINE_RTS, now_us);
    TEST_ASSERT_FALSE(fake.closure);
}

static void test_max_tx_lockout_survives_repeated_hello_and_blocks_ptt_set(void)
{
    open_session();
    config_set(0, PROTO_KEY_MAX_TX_S, 0, 1, fill_max_tx_10);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_CONFIG));

    send_ptt(1, 2);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);

    for (int i = 0; i < 10; i++) {
        simple(PROTO_KEEPALIVE, 0);
        advance_ms(1000);
    }
    TEST_ASSERT_FALSE(fake.closure);
    receive(GATT);
    const proto_msg_t *ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(ps);
    TEST_ASSERT_EQUAL_UINT8(0, ps->u.ptt_status.state);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_MAX_TX, ps->u.ptt_status.reason);

    /* Repeated HELLO on the same authorized GATT transport restarts the session
     * but must NOT clear the MAX_TX lockout. */
    hello(GATT, PROTO_VERSION_MINOR);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));

    send_ptt(1, 3);
    receive(GATT);
    ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(ps);
    TEST_ASSERT_EQUAL_UINT8(0, ps->u.ptt_status.state);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LOCKED_OUT, ps->u.ptt_status.reason);
    TEST_ASSERT_FALSE(fake.closure);

    /* Explicit PTT_SET(0) clears the lockout; subsequent PTT_SET(1) keys. */
    send_ptt(0, 4);
    receive(GATT);
    TEST_ASSERT_FALSE(fake.closure);
    send_ptt(1, 5);
    receive(GATT);
    ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(ps);
    TEST_ASSERT_EQUAL_UINT8(1, ps->u.ptt_status.state);
    TEST_ASSERT_TRUE(fake.closure);
}

static void test_max_tx_from_modem_lines_survives_hello_until_deassert(void)
{
    /* Path A: MAX_TX from MODEM_LINES -> HELLO -> reopen + assert stays locked
     * out -> deassert clears lockout -> PTT_SET(1) keys. */
    open_session();
    config_set(0, PROTO_KEY_MAX_TX_S, 0, 1, fill_max_tx_10);
    receive(GATT);
    serial_open(0, 1, 2);
    receive(GATT);
    modem_lines(0, 0);
    modem_lines(0, PTT_LINE_RTS);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);

    for (int i = 0; i < 10; i++) {
        simple(PROTO_KEEPALIVE, 0);
        advance_ms(1000);
    }
    TEST_ASSERT_FALSE(fake.closure);
    receive(GATT);
    const proto_msg_t *ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(ps);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_MAX_TX, ps->u.ptt_status.reason);

    /* Repeated HELLO closes port 0, but MAX_TX lockout must survive. */
    hello(GATT, PROTO_VERSION_MINOR);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));

    send_ptt(1, 3);
    receive(GATT);
    ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(ps);
    TEST_ASSERT_EQUAL_UINT8(0, ps->u.ptt_status.state);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LOCKED_OUT, ps->u.ptt_status.reason);
    TEST_ASSERT_FALSE(fake.closure);

    /* Reopening port 0 and asserting RTS keeps lockout active; PTT_SET(0)
     * releases the refused PTT_SET request but cannot clear active RTS lockout. */
    serial_open(0, 1, 4);
    receive(GATT);
    modem_lines(0, PTT_LINE_RTS);
    receive(GATT);
    ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(ps);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LOCKED_OUT, ps->u.ptt_status.reason);
    TEST_ASSERT_FALSE(fake.closure);

    send_ptt(0, 5);
    receive(GATT);
    TEST_ASSERT_TRUE(app.ptt.locked_out);

    /* Deasserting RTS clears the lockout and allows PTT_SET(1) to key. */
    modem_lines(0, 0);
    receive(GATT);
    TEST_ASSERT_FALSE(app.ptt.locked_out);

    send_ptt(1, 6);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);
    send_ptt(0, 7);
    receive(GATT);
    TEST_ASSERT_FALSE(fake.closure);

    /* Path B: MAX_TX from MODEM_LINES -> HELLO -> explicit PTT_SET(0) clears
     * closed-port lockout -> PTT_SET(1) keys. */
    modem_lines(0, PTT_LINE_RTS);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);
    for (int i = 0; i < 10; i++) {
        simple(PROTO_KEEPALIVE, 0);
        advance_ms(1000);
    }
    TEST_ASSERT_FALSE(fake.closure);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_MAX_TX, find(PROTO_PTT_STATUS)->u.ptt_status.reason);

    hello(GATT, PROTO_VERSION_MINOR);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));

    send_ptt(1, 8);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LOCKED_OUT, find(PROTO_PTT_STATUS)->u.ptt_status.reason);
    TEST_ASSERT_FALSE(fake.closure);

    send_ptt(0, 9);
    receive(GATT);
    TEST_ASSERT_FALSE(app.ptt.locked_out);

    send_ptt(1, 10);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);
}

static void test_native_max_tx_host_link_change_to_ble_recovers_on_ptt_set_zero(void)
{
    fake_reset();
    app_init(&app, &board, HAL_LINK_WIRED, PTT_R_BOOT, now_us);
    wired_session(HAL_TRANSPORT_CONTROL);
    wired_config_set(HAL_TRANSPORT_CONTROL, PROTO_KEY_MAX_TX_S, 1, fill_max_tx_10);

    /* Native control port (0x0F) hits MAX_TX lockout. */
    app_native_lines(&app, PTT_PORT_CONTROL, 0, now_us);
    app_native_lines(&app, PTT_PORT_CONTROL, PTT_LINE_RTS, now_us);
    TEST_ASSERT_TRUE(fake.closure);
    for (int i = 0; i < 10; i++) {
        advance_ms(1000);
    }
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_TRUE(app.ptt.locked_out);
    receive(HAL_TRANSPORT_CONTROL);

    /* Switching out of wired mode to Bluetooth without app_usb_reset() must
     * preserve the lockout on PTT_SET(1), then recover cleanly on PTT_SET(0). */
    app_host_link_changed(&app, HAL_LINK_BLUETOOTH, now_us);
    TEST_ASSERT_TRUE(app.ptt.locked_out);

    open_session();
    send_ptt(1, 2);
    receive(GATT);
    const proto_msg_t *ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(ps);
    TEST_ASSERT_EQUAL_UINT8(0, ps->u.ptt_status.state);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LOCKED_OUT, ps->u.ptt_status.reason);
    TEST_ASSERT_FALSE(fake.closure);

    send_ptt(0, 3);
    receive(GATT);
    TEST_ASSERT_FALSE(app.ptt.locked_out);

    send_ptt(1, 4);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);
}

static void test_wired_profile_change_preserves_native_max_tx_lockout(void)
{
    wired_session(HAL_TRANSPORT_CONTROL);
    wired_config_set(HAL_TRANSPORT_CONTROL, PROTO_KEY_MAX_TX_S, 1, fill_max_tx_10);

    /* Native port 0 hits MAX_TX lockout in serial profile (1). */
    app_native_lines(&app, 0, 0, now_us);
    app_native_lines(&app, 0, PTT_LINE_RTS, now_us);
    TEST_ASSERT_TRUE(fake.closure);
    for (int i = 0; i < 10; i++) {
        advance_ms(1000);
    }
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_TRUE(app.ptt.locked_out);
    receive(HAL_TRANSPORT_CONTROL);

    /* Switching WIRED_PROFILE 1 -> 0 must NOT bypass the MAX_TX lockout. */
    wired_config_set(HAL_TRANSPORT_CONTROL, PROTO_KEY_WIRED_PROFILE, 2, fill_wired_profile_0);
    TEST_ASSERT_TRUE(app.ptt.locked_out);

    proto_msg_t k = {.type = PROTO_PTT_SET, .token = 3};
    k.u.ptt_set.state = 1;
    send_msg(HAL_TRANSPORT_CONTROL, &k);
    receive(HAL_TRANSPORT_CONTROL);
    const proto_msg_t *ps = find(PROTO_PTT_STATUS);
    TEST_ASSERT_NOT_NULL(ps);
    TEST_ASSERT_EQUAL_UINT8(0, ps->u.ptt_status.state);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LOCKED_OUT, ps->u.ptt_status.reason);
    TEST_ASSERT_FALSE(fake.closure);

    /* Explicit PTT_SET(0) clears the closed-port lockout; PTT_SET(1) keys. */
    k.u.ptt_set.state = 0;
    k.token = 4;
    send_msg(HAL_TRANSPORT_CONTROL, &k);
    receive(HAL_TRANSPORT_CONTROL);
    TEST_ASSERT_FALSE(app.ptt.locked_out);

    k.u.ptt_set.state = 1;
    k.token = 5;
    send_msg(HAL_TRANSPORT_CONTROL, &k);
    receive(HAL_TRANSPORT_CONTROL);
    TEST_ASSERT_TRUE(fake.closure);
}

static void test_line_asserted_during_lockout_survives_hello(void)
{
    open_session();
    config_set(0, PROTO_KEY_MAX_TX_S, 0, 1, fill_max_tx_10);
    receive(GATT);
    serial_open(0, 1, 2);
    receive(GATT);

    send_ptt(1, 3);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);
    for (int i = 0; i < 10; i++) {
        simple(PROTO_KEEPALIVE, 0);
        advance_ms(1000);
    }
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_TRUE(app.ptt.locked_out);
    receive(GATT);

    /* Assert MODEM_LINES(0, RTS) during lockout, then clear PTT_SET. */
    modem_lines(0, PTT_LINE_RTS);
    send_ptt(0, 4);
    receive(GATT);
    TEST_ASSERT_TRUE(app.ptt.locked_out);

    /* Repeated HELLO must preserve lockout from the line asserted during lockout. */
    hello(GATT, PROTO_VERSION_MINOR);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));
    TEST_ASSERT_TRUE(app.ptt.locked_out);

    send_ptt(1, 5);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LOCKED_OUT, find(PROTO_PTT_STATUS)->u.ptt_status.reason);
    TEST_ASSERT_FALSE(fake.closure);

    send_ptt(0, 6);
    receive(GATT);
    TEST_ASSERT_FALSE(app.ptt.locked_out);

    send_ptt(1, 7);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);
}

static void test_passthrough_max_tx_survives_hello_until_deassert_or_ptt_off(void)
{
    use_usb_board();
    open_session();
    app_radio_usb_attached(&app, 3, &cp2105, now_us);
    receive(GATT);
    config_set(0, PROTO_KEY_MAX_TX_S, 0, 1, fill_max_tx_10);
    receive(GATT);

    /* Path A: pass-through on radio port 1 hits MAX_TX -> HELLO -> reopen + RTS
     * stays locked out -> MODEM_LINES(1, 0) clears lockout. */
    serial_open(1, 1, 2);
    receive(GATT);
    modem_lines(1, PTT_LINE_RTS);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_LINE_RTS, fake.radio_lines[1]);
    TEST_ASSERT_FALSE(fake.closure);

    for (int i = 0; i < 10; i++) {
        simple(PROTO_KEEPALIVE, 0);
        advance_ms(1000);
    }
    TEST_ASSERT_EQUAL_UINT8(0, fake.radio_lines[1]);
    TEST_ASSERT_TRUE(app.ptt.locked_out);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_MAX_TX, find(PROTO_PTT_STATUS)->u.ptt_status.reason);

    hello(GATT, PROTO_VERSION_MINOR);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));

    send_ptt(1, 3);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LOCKED_OUT, find(PROTO_PTT_STATUS)->u.ptt_status.reason);
    TEST_ASSERT_FALSE(fake.closure);

    serial_open(1, 1, 4);
    receive(GATT);
    modem_lines(1, PTT_LINE_RTS);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LOCKED_OUT, find(PROTO_PTT_STATUS)->u.ptt_status.reason);
    TEST_ASSERT_EQUAL_UINT8(0, fake.radio_lines[1]);

    send_ptt(0, 5);
    receive(GATT);
    TEST_ASSERT_TRUE(app.ptt.locked_out);

    modem_lines(1, 0);
    receive(GATT);
    TEST_ASSERT_FALSE(app.ptt.locked_out);

    /* Path B: pass-through MAX_TX -> HELLO -> explicit PTT_SET(0) clears
     * closed-port lockout -> PTT_SET(1) keys. */
    modem_lines(1, PTT_LINE_RTS);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_LINE_RTS, fake.radio_lines[1]);
    for (int i = 0; i < 10; i++) {
        simple(PROTO_KEEPALIVE, 0);
        advance_ms(1000);
    }
    TEST_ASSERT_EQUAL_UINT8(0, fake.radio_lines[1]);
    TEST_ASSERT_TRUE(app.ptt.locked_out);
    receive(GATT);

    hello(GATT, PROTO_VERSION_MINOR);
    receive(GATT);
    TEST_ASSERT_NOT_NULL(find(PROTO_DEVICE_INFO));

    send_ptt(1, 6);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LOCKED_OUT, find(PROTO_PTT_STATUS)->u.ptt_status.reason);
    TEST_ASSERT_FALSE(fake.closure);

    send_ptt(0, 7);
    receive(GATT);
    TEST_ASSERT_FALSE(app.ptt.locked_out);

    send_ptt(1, 8);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);
}

static void test_max_tx_lockout_survives_factory_reset(void)
{
    open_session();
    config_set(0, PROTO_KEY_MAX_TX_S, 0, 1, fill_max_tx_10);
    receive(GATT);

    send_ptt(1, 2);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);
    for (int i = 0; i < 10; i++) {
        simple(PROTO_KEEPALIVE, 0);
        advance_ms(1000);
    }
    TEST_ASSERT_FALSE(fake.closure);
    TEST_ASSERT_TRUE(app.ptt.locked_out);
    receive(GATT);

    fake_sec.factory_reset_result = PROTO_OK;
    proto_msg_t f = {.type = PROTO_FACTORY_RESET, .token = 3};
    f.u.factory_reset.confirm = PROTO_FACTORY_RESET_CONFIRM;
    send_msg(GATT, &f);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, result()->code);
    TEST_ASSERT_TRUE(app.ptt.locked_out);

    open_session();
    send_ptt(1, 4);
    receive(GATT);
    TEST_ASSERT_EQUAL_UINT8(PTT_R_LOCKED_OUT, find(PROTO_PTT_STATUS)->u.ptt_status.reason);
    TEST_ASSERT_FALSE(fake.closure);

    send_ptt(0, 5);
    receive(GATT);
    TEST_ASSERT_FALSE(app.ptt.locked_out);

    send_ptt(1, 6);
    receive(GATT);
    TEST_ASSERT_TRUE(fake.closure);
}

static void test_wired_profile_change_does_not_touch_protocol_port0(void)
{
    /* In wired network profile over TCP, port 0 opened via protocol
     * (PTT_ORIGIN_PROTOCOL) must NOT be closed or relabeled when WIRED_PROFILE
     * is written. */
    wired_session(HAL_TRANSPORT_TCP);
    wired_config_set(HAL_TRANSPORT_TCP, PROTO_KEY_WIRED_PROFILE, 1, fill_wired_profile_0);

    proto_msg_t o = {.type = PROTO_SERIAL_OPEN, .token = 2};
    o.u.serial_open.port = 0;
    o.u.serial_open.open = 1;
    send_msg(HAL_TRANSPORT_TCP, &o);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_EQUAL_UINT8(PROTO_OK, result()->code);
    TEST_ASSERT_EQUAL_UINT8(PTT_ORIGIN_PROTOCOL, app.ptt.port[0].origin);

    proto_msg_t ml = {.type = PROTO_MODEM_LINES, .token = 0};
    ml.u.modem_lines.port = 0;
    ml.u.modem_lines.lines = 0;
    send_msg(HAL_TRANSPORT_TCP, &ml);
    ml.u.modem_lines.lines = PTT_LINE_RTS;
    send_msg(HAL_TRANSPORT_TCP, &ml);
    receive(HAL_TRANSPORT_TCP);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(PTT_ORIGIN_PROTOCOL, app.ptt.port[0].origin);

    /* Writing WIRED_PROFILE = 0 must leave protocol-opened port 0 keyed and untouched. */
    wired_config_set(HAL_TRANSPORT_TCP, PROTO_KEY_WIRED_PROFILE, 3, fill_wired_profile_0);
    TEST_ASSERT_TRUE(fake.closure);
    TEST_ASSERT_EQUAL_UINT8(PTT_ORIGIN_PROTOCOL, app.ptt.port[0].origin);
    TEST_ASSERT_NULL(find(PROTO_PTT_STATUS));
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_hello_answers_device_info);
    RUN_TEST(test_boot_status_reported_to_first_session);
    RUN_TEST(test_watchdog_reset_reported_to_next_session);
    RUN_TEST(test_pending_watchdog_not_hidden_by_later_status);
    RUN_TEST(test_version_mismatch);
    RUN_TEST(test_requests_before_hello_are_ignored);
    RUN_TEST(test_hello_errors_answered_on_that_transport);
    RUN_TEST(test_caps);
    RUN_TEST(test_ping_status_and_unknown);
    RUN_TEST(test_token_zero_gets_no_reply_on_success);
    RUN_TEST(test_frame_errors_rate_limited);
    RUN_TEST(test_ptt_set_reply_and_keepalive_timeout);
    RUN_TEST(test_ptt_set_token_zero);
    RUN_TEST(test_link_loss_turns_ptt_off);
    RUN_TEST(test_new_hello_restarts_session);
    RUN_TEST(test_serial_port_and_modem_lines);
    RUN_TEST(test_cat_from_radio_chunks_to_peer_max_payload);
    RUN_TEST(test_cat_credit_returned_as_bytes_leave);
    RUN_TEST(test_cat_over_credit_reports_overflow);
    RUN_TEST(test_cat_session_end_discards_queues);
    RUN_TEST(test_config_get_set_and_ble_power);
    RUN_TEST(test_config_persist_and_rate_limit);
    RUN_TEST(test_corrupt_storage_uses_defaults);
    RUN_TEST(test_config_reset);
    RUN_TEST(test_ptt_config_change_while_keyed_releases);
    RUN_TEST(test_non_ptt_config_never_asserts);
    RUN_TEST(test_time_audio_tone);
    RUN_TEST(test_audio_start_answers_audio_status);
    RUN_TEST(test_wired_host_needs_approval);
    RUN_TEST(test_bluetooth_host_is_authorized_by_its_bond);
    RUN_TEST(test_trust_list_and_factory_reset);
    RUN_TEST(test_wired_host_approval_paths);
    RUN_TEST(test_wired_port_lock);
    RUN_TEST(test_wired_mode_rules);
    RUN_TEST(test_native_lines_only_in_wired_mode);
    RUN_TEST(test_host_link_change_turns_ptt_off);
    RUN_TEST(test_fault_turns_ptt_off);
    RUN_TEST(test_pairing_window_local_only);
    RUN_TEST(test_info_and_led);
    RUN_TEST(test_max_payload_clamped_and_other_transport_errors);
    RUN_TEST(test_bad_transport_numbers_ignored);
    RUN_TEST(test_radio_usb_attach_reports_ports);
    RUN_TEST(test_radio_usb_status_flags_for_audio_and_unusable);
    RUN_TEST(test_radio_usb_detach_drops_passthrough_ptt);
    RUN_TEST(test_radio_usb_detach_drops_keyed_ptt_and_reattach_is_blocked);
    RUN_TEST(test_radio_usb_detach_of_closed_port);
    RUN_TEST(test_radio_usb_not_in_wired_mode_or_without_feature);
    RUN_TEST(test_other_major_version_is_a_mismatch_but_ping_works);
    RUN_TEST(test_ping_before_auth_on_a_wired_host);
    RUN_TEST(test_caps_of_a_board_without_options);
    RUN_TEST(test_ptt_keys_reconfigure_the_controller);
    RUN_TEST(test_auth_on_l2cap_is_approved_by_the_bond);
    RUN_TEST(test_wired_serial_needs_the_network_profile_over_tcp);
    RUN_TEST(test_frame_error_counter_saturates_and_needs_a_session);
    RUN_TEST(test_usb_reset_ends_a_wired_session);
    RUN_TEST(test_switch_back_to_bluetooth);
    RUN_TEST(test_pending_max_tx_replaces_fault_and_is_kept);
    RUN_TEST(test_power_on_pairing_only_when_factory_fresh);
    RUN_TEST(test_unauthenticated_hello_does_not_disrupt_authorized_session);
    RUN_TEST(test_incompatible_hello_does_not_disrupt_authorized_session);
    RUN_TEST(test_pending_wired_takeover_onboarding_and_auth);
    RUN_TEST(test_pending_wired_takeover_via_pairing_window_and_pending_status);
    RUN_TEST(test_status_authorized_flag);
    RUN_TEST(test_factory_reset_drops_ptt_ends_session_and_resets_state);
    RUN_TEST(test_factory_reset_reports_persist_failure_and_still_tears_down);
    RUN_TEST(test_native_lines_require_serial_profile_and_unlocked_port);
    RUN_TEST(test_max_tx_lockout_clears_after_wired_port_lock);
    RUN_TEST(test_max_tx_lockout_survives_repeated_hello_and_blocks_ptt_set);
    RUN_TEST(test_max_tx_from_modem_lines_survives_hello_until_deassert);
    RUN_TEST(test_native_max_tx_host_link_change_to_ble_recovers_on_ptt_set_zero);
    RUN_TEST(test_wired_profile_change_preserves_native_max_tx_lockout);
    RUN_TEST(test_line_asserted_during_lockout_survives_hello);
    RUN_TEST(test_passthrough_max_tx_survives_hello_until_deassert_or_ptt_off);
    RUN_TEST(test_max_tx_lockout_survives_factory_reset);
    RUN_TEST(test_wired_profile_change_does_not_touch_protocol_port0);
    return UNITY_END();
}
