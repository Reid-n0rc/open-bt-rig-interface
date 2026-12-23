/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
#include "fuzz_common.h"

#include <string.h>

typedef struct {
    unsigned frames;
    uint8_t type, token;
    uint8_t payload[PROTO_MAX_PAYLOAD];
    size_t len;
} echo_t;

static void echo_frame(void *ctx, uint8_t type, uint8_t token, const uint8_t *payload,
                       size_t len)
{
    echo_t *e = ctx;
    e->frames++;
    e->type = type;
    e->token = token;
    FUZZ_ASSERT(len <= sizeof(e->payload));
    memcpy(e->payload, payload, len);
    e->len = len;
}

static void echo_error(void *ctx)
{
    (void)ctx;
    fprintf(stderr, "invariant failed: proto_rx_feed rejected a frame from proto_encode\n");
    abort();
}

static void check_wire_round_trip(const proto_msg_t *m, const uint8_t *payload, size_t len)
{
    static uint8_t wire[PROTO_MAX_WIRE];
    static proto_rx_t rx;
    static echo_t echo;

    size_t n = proto_encode(m, wire, sizeof(wire));
    FUZZ_ASSERT(n > 0 && n <= PROTO_MAX_WIRE);
    FUZZ_ASSERT(wire[n - 1] == 0x00);
    FUZZ_ASSERT(memchr(wire, 0x00, n - 1) == NULL); /* COBS: one delimiter, at the end */

    memset(&echo, 0, sizeof(echo));
    proto_rx_init(&rx, echo_frame, echo_error, &echo);
    proto_rx_feed(&rx, wire, n);
    FUZZ_ASSERT(echo.frames == 1 && rx.errors == 0);
    FUZZ_ASSERT(echo.type == m->type && echo.token == m->token);
    FUZZ_ASSERT(echo.len == len && memcmp(echo.payload, payload, len) == 0);
}

static void check_walks(const proto_msg_t *m, size_t len)
{
    if (m->type == PROTO_CAPS) {
        /* A CAPS payload that decodes is a whole TLV list. */
        proto_bytes_t cur = m->u.caps.tlvs;
        const uint8_t *end = cur.data + cur.len;
        proto_tlv_t t;
        int rc;
        while ((rc = proto_tlv_next(&cur, &t)) == 1) {
            FUZZ_ASSERT(t.value + t.len <= end);
            FUZZ_ASSERT(cur.data == t.value + t.len);
        }
        FUZZ_ASSERT(rc == 0 && cur.len == 0);
    } else if (m->type == PROTO_TRUST_LIST) {
        proto_bytes_t cur = m->u.trust_list.records;
        proto_trust_record_t r;
        size_t records = 0;
        while (proto_trust_next(&cur, &r) == 1) {
            records++;
        }
        FUZZ_ASSERT(records * PROTO_TRUST_RECORD_LEN == len && cur.len == 0);
    } else if (m->type == PROTO_CONFIG || m->type == PROTO_CONFIG_SET) {
        const proto_config_t *c =
            m->type == PROTO_CONFIG ? &m->u.config.config : &m->u.config_set.config;
        int vlen = proto_config_value_len(c->key);
        size_t head = m->type == PROTO_CONFIG_SET ? 1u : 0u;
        FUZZ_ASSERT(vlen >= 0 && head + 2u + (size_t)vlen == len);
    }
}

void fuzz_check_payload(uint8_t type, uint8_t token, const uint8_t *payload, size_t len)
{
    static proto_msg_t m;
    int rc = proto_decode_payload(type, token, payload, len, &m);
    FUZZ_ASSERT(rc == PROTO_OK || rc == PROTO_ERR_UNKNOWN_TYPE || rc == PROTO_ERR_BAD_LENGTH ||
                rc == PROTO_ERR_BAD_VALUE);
    FUZZ_ASSERT(m.type == type && m.token == token);
    FUZZ_ASSERT((rc == PROTO_ERR_UNKNOWN_TYPE) == !proto_type_known(type));
    if (len > PROTO_MAX_PAYLOAD) {
        FUZZ_ASSERT(rc != PROTO_OK);
    }
    if (rc != PROTO_OK) {
        return;
    }

    static uint8_t out[PROTO_MAX_PAYLOAD];
    size_t n = 0;
    FUZZ_ASSERT(proto_encode_payload(&m, out, sizeof(out), &n) == PROTO_OK);
    FUZZ_ASSERT(n == len && (len == 0 || memcmp(out, payload, len) == 0));

    check_walks(&m, len);
    check_wire_round_trip(&m, payload, len);
}
