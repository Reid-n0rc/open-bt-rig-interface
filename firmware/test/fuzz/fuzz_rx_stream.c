/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * proto_rx_feed: a byte stream from the peer, split into chunks as a
 * transport would deliver it (SPEC §3.4).
 *
 * Input: one control byte, then the stream.
 *   bit 7     accept only max_payload 256 from this peer (else 1024)
 *   bits 0-6  chunk pattern: 0 feeds the stream in one call, else the seed
 *             of a pseudo-random split into 1-64 byte chunks
 *
 * Checks: every non-empty frame that a 0x00 ends is either delivered or
 * counted as an error, exactly once; a delivered frame is in bounds, within
 * max_payload, has a good CRC and passes fuzz_check_payload; after any
 * stream, a delimiter and a good frame are received (resynchronisation).
 */
#include <string.h>

#include "fuzz_common.h"

typedef struct {
    proto_rx_t *rx;
    unsigned frames, errors;
    uint8_t last_type, last_token;
    bool check_payloads;
} ctx_t;

static void on_frame(void *vctx, uint8_t type, uint8_t token, const uint8_t *payload, size_t len)
{
    ctx_t *c = vctx;
    const uint8_t *frame = c->rx->frame;
    c->frames++;
    c->last_type = type;
    c->last_token = token;
    FUZZ_ASSERT(payload == frame + 2);
    FUZZ_ASSERT(len + PROTO_FRAME_OVERHEAD <= c->rx->max_frame);
    FUZZ_ASSERT(frame[0] == type && frame[1] == token);
    uint16_t crc = proto_crc16(frame, len + 2);
    FUZZ_ASSERT(payload[len] == (uint8_t)(crc & 0xFFu) && payload[len + 1] == (uint8_t)(crc >> 8));
    if (c->check_payloads) {
        fuzz_check_payload(type, token, payload, len);
    }
}

static void on_error(void *vctx)
{
    ((ctx_t *)vctx)->errors++;
}

static uint32_t next_rand(uint32_t *s)
{
    *s = *s * 1103515245u + 12345u;
    return *s >> 16;
}

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    static proto_rx_t rx;
    static uint8_t good[PROTO_MAX_WIRE];
    if (size < 1) {
        return 0;
    }
    uint8_t ctl = data[0];
    data++;
    size--;

    ctx_t c = {.rx = &rx, .check_payloads = true};
    proto_rx_init(&rx, on_frame, on_error, &c);
    if (ctl & 0x80u) {
        rx.max_frame = PROTO_MIN_PAYLOAD_LIMIT + PROTO_FRAME_OVERHEAD;
    }

    /* Non-empty segments that a delimiter ends. */
    unsigned segments = 0;
    size_t seg_len = 0;
    for (size_t i = 0; i < size; i++) {
        if (data[i] == 0x00) {
            segments += seg_len > 0;
            seg_len = 0;
        } else {
            seg_len++;
        }
    }

    uint32_t seed = ctl & 0x7Fu;
    for (size_t pos = 0; pos < size;) {
        size_t n = seed == 0 ? size - pos : 1u + next_rand(&seed) % 64u;
        if (n > size - pos) {
            n = size - pos;
        }
        proto_rx_feed(&rx, data + pos, n);
        pos += n;
    }
    FUZZ_ASSERT(c.frames + c.errors == segments);
    FUZZ_ASSERT(rx.errors == c.errors);
    FUZZ_ASSERT(rx.len <= sizeof(rx.buf));

    /* Resync: a delimiter ends whatever is pending (one frame or one error
     * at most), then a good frame is received as sent. */
    proto_msg_t ka = {.type = PROTO_KEEPALIVE, .token = 0x5A};
    size_t n = proto_encode(&ka, good + 1, sizeof(good) - 1);
    FUZZ_ASSERT(n > 0);
    good[0] = 0x00;
    unsigned before = c.frames + c.errors;
    c.check_payloads = false;
    proto_rx_feed(&rx, good, n + 1);
    FUZZ_ASSERT(c.last_type == PROTO_KEEPALIVE && c.last_token == 0x5A);
    FUZZ_ASSERT(c.frames + c.errors - before == 1u + (seg_len > 0));
    return 0;
}
