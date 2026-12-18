/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * The smaller public decoders: COBS, config records, the GATT Info value,
 * frame checks, CAPS TLV and TRUST_LIST walks (SPEC §3, §5.1, §6, §13.2, §15.3).
 *
 * Input: a selector byte (mod 6), then that decoder's input. Buffers are
 * heap copies of the exact size, so any over-read or over-write is an ASan
 * finding.
 */
#include <string.h>

#include "fuzz_common.h"

enum { SEL_COBS, SEL_CONFIG, SEL_INFO, SEL_FRAME, SEL_TLV, SEL_TRUST, SEL_COUNT };

static uint8_t *dup_exact(const uint8_t *data, size_t size)
{
    uint8_t *p = malloc(size ? size : 1);
    FUZZ_ASSERT(p != NULL);
    if (size) {
        memcpy(p, data, size);
    }
    return p;
}

/* COBS. Input: a room byte, then the data. Any data encodes (no 0x00 in
 * the output) and decodes back; too little room gives 0, never a write past
 * it. The data as a COBS block: decoded into exactly `room` bytes, it gives
 * the same result as with plenty of room, or -1 if it doesn't fit; what
 * decodes re-encodes to a block that decodes to the same bytes. */
static void fuzz_cobs(const uint8_t *in, size_t len)
{
    if (len < 1) {
        return;
    }
    size_t room = in[0];
    in++;
    len--;
    size_t need = PROTO_COBS_MAX(len);
    uint8_t *enc = malloc(need);
    uint8_t *dec = malloc(len ? len : 1);
    FUZZ_ASSERT(enc && dec);

    size_t n = proto_cobs_encode(in, len, enc, need);
    FUZZ_ASSERT(n > 0 && n <= need);
    FUZZ_ASSERT(memchr(enc, 0x00, n) == NULL);
    int d = proto_cobs_decode(enc, n, dec, len);
    FUZZ_ASSERT(d >= 0 && (size_t)d == len && (len == 0 || memcmp(dec, in, len) == 0));

    uint8_t *small = malloc(n - 1 ? n - 1 : 1);
    FUZZ_ASSERT(small);
    FUZZ_ASSERT(proto_cobs_encode(in, len, small, n - 1) == 0);
    free(small);

    /* The data as a block; a COBS block never decodes to more than len - 1. */
    int full = proto_cobs_decode(in, len, dec, len);
    FUZZ_ASSERT(full >= -1 && full < (int)(len ? len : 1));
    uint8_t *tight = malloc(room ? room : 1);
    FUZZ_ASSERT(tight);
    int t = proto_cobs_decode(in, len, tight, room);
    if (full >= 0 && (size_t)full <= room) {
        FUZZ_ASSERT(t == full && (full == 0 || memcmp(tight, dec, (size_t)full) == 0));
    } else {
        FUZZ_ASSERT(t == -1);
    }
    free(tight);
    if (full >= 0) {
        size_t m = proto_cobs_encode(dec, (size_t)full, enc, need);
        FUZZ_ASSERT(m > 0 && m <= PROTO_COBS_MAX((size_t)full));
        uint8_t *again = malloc(full ? (size_t)full : 1);
        FUZZ_ASSERT(again);
        FUZZ_ASSERT(proto_cobs_decode(enc, m, again, (size_t)full) == full);
        FUZZ_ASSERT(full == 0 || memcmp(again, dec, (size_t)full) == 0);
        free(again);
    }
    free(enc);
    free(dec);
}

static void fuzz_config(const uint8_t *in, size_t len)
{
    proto_config_t c;
    int rc = proto_config_decode(in, len, &c);
    FUZZ_ASSERT(rc == PROTO_OK || rc == PROTO_ERR_BAD_LENGTH || rc == PROTO_ERR_BAD_VALUE);
    if (len < 2) {
        FUZZ_ASSERT(rc == PROTO_ERR_BAD_LENGTH);
    } else {
        /* Unknown key: BAD_VALUE; known key: exactly its length (SPEC §3.4.5). */
        int vlen = proto_config_value_len(in[0]);
        FUZZ_ASSERT(vlen < 0 ? rc == PROTO_ERR_BAD_VALUE
                             : (rc == PROTO_OK) == ((size_t)vlen + 2u == len));
    }
    if (rc != PROTO_OK) {
        return;
    }
    uint8_t *out = malloc(len);
    FUZZ_ASSERT(out);
    size_t pos = 0;
    FUZZ_ASSERT(proto_config_encode(&c, out, len, &pos) == PROTO_OK);
    FUZZ_ASSERT(pos == len && memcmp(out, in, len) == 0);
    /* One byte short: OVERFLOW, never a write past `cap`. */
    pos = 0;
    FUZZ_ASSERT(proto_config_encode(&c, out, len - 1, &pos) == PROTO_ERR_OVERFLOW);
    free(out);
}

static void fuzz_info(const uint8_t *in, size_t len)
{
    proto_info_t info;
    int rc = proto_info_decode(in, len, &info);
    FUZZ_ASSERT((rc == PROTO_OK) == (len == PROTO_INFO_LEN));
    if (rc == PROTO_OK) {
        uint8_t out[PROTO_INFO_LEN];
        proto_info_encode(&info, out);
        FUZZ_ASSERT(memcmp(out, in, PROTO_INFO_LEN) == 0);
    }
}

static void fuzz_frame(const uint8_t *in, size_t len)
{
    uint8_t type = 0, token = 0;
    const uint8_t *payload = NULL;
    size_t plen = 0;
    int rc = proto_frame_check(in, len, &type, &token, &payload, &plen);
    FUZZ_ASSERT(rc == PROTO_OK || rc == PROTO_ERR_FRAME);
    if (rc != PROTO_OK) {
        return;
    }
    FUZZ_ASSERT(len >= PROTO_FRAME_OVERHEAD && len <= PROTO_MAX_FRAME);
    FUZZ_ASSERT(type == in[0] && token == in[1] && payload == in + 2 && plen == len - 4);
    uint16_t crc = proto_crc16(in, len - 2);
    FUZZ_ASSERT(in[len - 2] == (uint8_t)(crc & 0xFFu) && in[len - 1] == (uint8_t)(crc >> 8));
    fuzz_check_payload(type, token, payload, plen);
}

static void fuzz_tlv(const uint8_t *in, size_t len)
{
    if (len > PROTO_MAX_PAYLOAD) {
        return; /* a TLV list is a payload: at most 1024 bytes (uint16_t cursor) */
    }
    proto_bytes_t cur = {in, (uint16_t)len};
    const uint8_t *end = in + len;
    proto_tlv_t t;
    int rc;
    while ((rc = proto_tlv_next(&cur, &t)) == 1) {
        FUZZ_ASSERT(t.value >= in && t.value + t.len <= end);
        FUZZ_ASSERT(cur.data == t.value + t.len && cur.data + cur.len == end);
        if (t.known) {
            /* A known TLV re-encodes from its decoded fields. A longer one
             * from a newer minor version keeps only the fields it knows. */
            uint8_t out[2u + 255u];
            size_t pos = 0;
            proto_tlv_t k = t;
            k.value = NULL;
            FUZZ_ASSERT(proto_tlv_put(&k, out, sizeof(out), &pos) == PROTO_OK);
            FUZZ_ASSERT(pos >= 2 && pos - 2u <= t.len);
            if (pos - 2u == t.len) {
                FUZZ_ASSERT(memcmp(out + 2, t.value, t.len) == 0);
            }
            proto_bytes_t again = {out, (uint16_t)pos};
            proto_tlv_t u;
            FUZZ_ASSERT(proto_tlv_next(&again, &u) == 1 && again.len == 0);
            FUZZ_ASSERT(u.known && u.tag == t.tag);
            FUZZ_ASSERT(memcmp(&u.v, &t.v, sizeof(t.v)) == 0);
        }
    }
    FUZZ_ASSERT(rc == 0 || rc == -1);
    if (rc == 0) {
        FUZZ_ASSERT(cur.len == 0);
    }
}

static void fuzz_trust(const uint8_t *in, size_t len)
{
    if (len > PROTO_MAX_PAYLOAD) {
        return;
    }
    proto_bytes_t cur = {in, (uint16_t)len};
    proto_trust_record_t r;
    size_t n = 0;
    while (proto_trust_next(&cur, &r) == 1) {
        uint8_t out[PROTO_TRUST_RECORD_LEN];
        size_t pos = 0;
        FUZZ_ASSERT(proto_trust_put(&r, out, sizeof(out), &pos) == PROTO_OK);
        FUZZ_ASSERT(memcmp(out, in + n * PROTO_TRUST_RECORD_LEN, sizeof(out)) == 0);
        n++;
    }
    FUZZ_ASSERT(n == len / PROTO_TRUST_RECORD_LEN && cur.len == len % PROTO_TRUST_RECORD_LEN);
}

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    if (size < 1) {
        return 0;
    }
    uint8_t *in = dup_exact(data + 1, size - 1);
    size_t len = size - 1;
    switch (data[0] % SEL_COUNT) {
    case SEL_COBS: fuzz_cobs(in, len); break;
    case SEL_CONFIG: fuzz_config(in, len); break;
    case SEL_INFO: fuzz_info(in, len); break;
    case SEL_FRAME: fuzz_frame(in, len); break;
    case SEL_TLV: fuzz_tlv(in, len); break;
    default: fuzz_trust(in, len); break;
    }
    free(in);
    return 0;
}
