/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Outbound priority queue (SPEC §3.5, §9.5, #111): whole frames, control
 * before CAT before audio, a started frame always finishes first (delimiter
 * included), and bounded memory with a defined policy per class when full.
 */
#include <string.h>

#include "fake_hal.h"
#include "proto.h"
#include "txq.h"
#include "unity.h"

static uint8_t ring_ctl[256], ring_cat[256], ring_aud[256], frame_buf[256];
static txq_t q;

static void init_default(void)
{
    txq_buf_t rings[TXQ_CLASSES] = {
        {ring_ctl, sizeof(ring_ctl)}, {ring_cat, sizeof(ring_cat)}, {ring_aud, sizeof(ring_aud)}};
    txq_init(&q, rings, (txq_buf_t){frame_buf, sizeof(frame_buf)});
}

void setUp(void)
{
    fake_reset();
    init_default();
}

void tearDown(void)
{
}

/* A fake wire frame: `len` bytes, non-zero, tagged with `tag`, then 0x00. */
static size_t make(uint8_t *out, size_t len, uint8_t tag)
{
    for (size_t i = 0; i + 1 < len; i++) {
        out[i] = (uint8_t)(tag + i % 7 + 1);
        if (out[i] == 0) {
            out[i] = 1;
        }
    }
    out[0] = tag;
    out[len - 1] = 0x00;
    return len;
}

static int push(txq_class_t cls, size_t len, uint8_t tag)
{
    uint8_t buf[300];
    make(buf, len, tag);
    return txq_push(&q, cls, buf, len);
}

/* Takes the next whole frame; returns its tag (first byte), or 0 if none. */
static uint8_t take_frame(size_t *len)
{
    size_t n = 0;
    const uint8_t *p = txq_next(&q, &n);
    if (p == NULL) {
        TEST_ASSERT_EQUAL_UINT(0, n);
        return 0;
    }
    uint8_t tag = p[0];
    TEST_ASSERT_EQUAL_HEX8(0x00, p[n - 1]);
    txq_consume(&q, n);
    if (len) {
        *len = n;
    }
    return tag;
}

/* --- Transport callback: takes at most `budget` bytes in all --- */

static uint8_t sent[8192];
static size_t sent_len;
static size_t budget;
static unsigned calls;

static size_t send_some(void *ctx, const uint8_t *data, size_t len)
{
    (void)ctx;
    calls++;
    size_t n = len < budget ? len : budget;
    budget -= n;
    memcpy(&sent[sent_len], data, n);
    sent_len += n;
    return n;
}

static void test_class_of_message_types(void)
{
    TEST_ASSERT_EQUAL_INT(TXQ_CONTROL, txq_class_of(PROTO_RESULT));
    TEST_ASSERT_EQUAL_INT(TXQ_CONTROL, txq_class_of(PROTO_PTT_STATUS));
    TEST_ASSERT_EQUAL_INT(TXQ_CONTROL, txq_class_of(PROTO_CAT_CREDIT));
    TEST_ASSERT_EQUAL_INT(TXQ_CONTROL, txq_class_of(PROTO_AUDIO_STATUS));
    TEST_ASSERT_EQUAL_INT(TXQ_CONTROL, txq_class_of(PROTO_TIME_RESP));
    TEST_ASSERT_EQUAL_INT(TXQ_CAT, txq_class_of(PROTO_CAT_DATA));
    TEST_ASSERT_EQUAL_INT(TXQ_AUDIO, txq_class_of(PROTO_AUDIO_FRAME));
}

static void test_priority_order(void)
{
    TEST_ASSERT_TRUE(txq_empty(&q));
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_AUDIO, 20, 0xA1));
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_CAT, 20, 0xC1));
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_AUDIO, 20, 0xA2));
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_CONTROL, 10, 0x51));
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_CAT, 20, 0xC2));
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_CONTROL, 10, 0x52));
    TEST_ASSERT_FALSE(txq_empty(&q));
    /* Control (FIFO), then CAT (FIFO), then audio (FIFO). */
    const uint8_t want[] = {0x51, 0x52, 0xC1, 0xC2, 0xA1, 0xA2};
    for (size_t i = 0; i < sizeof(want); i++) {
        TEST_ASSERT_EQUAL_HEX8(want[i], take_frame(NULL));
    }
    TEST_ASSERT_EQUAL_HEX8(0, take_frame(NULL));
    TEST_ASSERT_TRUE(txq_empty(&q));
}

static void test_partial_send_resumes_the_same_frame(void)
{
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_AUDIO, 100, 0xA1));
    size_t n;
    const uint8_t *p = txq_next(&q, &n);
    TEST_ASSERT_EQUAL_UINT(100, n);
    TEST_ASSERT_EQUAL_HEX8(0xA1, p[0]);
    txq_consume(&q, 30);
    TEST_ASSERT_FALSE(txq_empty(&q));
    /* Control arrives mid-frame: it waits for the frame boundary. */
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_CONTROL, 10, 0x51));
    p = txq_next(&q, &n);
    TEST_ASSERT_EQUAL_UINT(70, n);
    TEST_ASSERT_EQUAL_HEX8(0x00, p[69]);
    txq_consume(&q, 0); /* the transport took nothing */
    p = txq_next(&q, &n);
    TEST_ASSERT_EQUAL_UINT(70, n);
    txq_consume(&q, 69);
    p = txq_next(&q, &n);
    TEST_ASSERT_EQUAL_UINT(1, n); /* the delimiter alone */
    TEST_ASSERT_EQUAL_HEX8(0x00, p[0]);
    txq_consume(&q, 5); /* more than offered: only the frame's rest counts */
    TEST_ASSERT_EQUAL_HEX8(0x51, take_frame(NULL));
    TEST_ASSERT_TRUE(txq_empty(&q));
    txq_consume(&q, 1); /* nothing in progress: ignored */
    TEST_ASSERT_TRUE(txq_empty(&q));
}

static void test_pump_never_interleaves(void)
{
    /* A mix of frames sent through a transport taking 1..13 bytes a call;
     * the byte stream must decode to the same frames, each whole. */
    uint8_t want[4096];
    size_t want_len = 0;
    uint8_t buf[300];
    /* Priority order is control, CAT, audio when everything is queued
     * before the pump runs. */
    size_t a = make(buf, 60, 0xA1);
    TEST_ASSERT_EQUAL_INT(TXQ_OK, txq_push(&q, TXQ_AUDIO, buf, a));
    size_t c = make(buf, 33, 0xC1);
    TEST_ASSERT_EQUAL_INT(TXQ_OK, txq_push(&q, TXQ_CAT, buf, c));
    size_t r = make(buf, 9, 0x51);
    TEST_ASSERT_EQUAL_INT(TXQ_OK, txq_push(&q, TXQ_CONTROL, buf, r));
    want_len += make(&want[want_len], 9, 0x51);
    want_len += make(&want[want_len], 33, 0xC1);
    want_len += make(&want[want_len], 60, 0xA1);
    sent_len = 0;
    for (budget = 1; !txq_empty(&q); budget = budget % 13 + 1) {
        (void)txq_pump(&q, send_some, NULL);
    }
    TEST_ASSERT_EQUAL_UINT(want_len, sent_len);
    TEST_ASSERT_EQUAL_MEMORY(want, sent, want_len);
}

static void test_pump_stops_when_the_transport_is_full(void)
{
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_CONTROL, 10, 0x51));
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_CONTROL, 10, 0x52));
    sent_len = 0;
    calls = 0;
    budget = 0;
    TEST_ASSERT_EQUAL_UINT(0, txq_pump(&q, send_some, NULL));
    TEST_ASSERT_EQUAL_UINT(1, calls);
    budget = 15; /* the first frame and part of the second */
    TEST_ASSERT_EQUAL_UINT(15, txq_pump(&q, send_some, NULL));
    budget = 1000;
    TEST_ASSERT_EQUAL_UINT(5, txq_pump(&q, send_some, NULL));
    TEST_ASSERT_EQUAL_UINT(20, sent_len);
    TEST_ASSERT_EQUAL_HEX8(0x52, sent[10]);
    TEST_ASSERT_EQUAL_UINT(0, txq_pump(&q, send_some, NULL)); /* empty */
}

static void test_push_rejects_malformed_frames(void)
{
    uint8_t buf[8] = {1, 2, 3, 0};
    TEST_ASSERT_EQUAL_INT(TXQ_ERR_BAD_FRAME, txq_push(&q, TXQ_CONTROL, buf, 0));
    TEST_ASSERT_EQUAL_INT(TXQ_ERR_BAD_FRAME, txq_push(&q, TXQ_CONTROL, buf, 1)); /* no 0x00 */
    buf[0] = 0;
    TEST_ASSERT_EQUAL_INT(TXQ_OK, txq_push(&q, TXQ_CONTROL, buf, 1)); /* a lone 0x00 is fine */
    buf[0] = 1;
    TEST_ASSERT_EQUAL_INT(TXQ_ERR_BAD_FRAME, txq_push(&q, TXQ_CONTROL, buf, 3)); /* no 0x00 */
    buf[1] = 0;
    TEST_ASSERT_EQUAL_INT(TXQ_ERR_BAD_FRAME, txq_push(&q, TXQ_CONTROL, buf, 4)); /* two */
    TEST_ASSERT_EQUAL_INT(TXQ_ERR_BAD_FRAME, txq_push(&q, (txq_class_t)3, buf, 2));
    /* Larger than the frame buffer can hold. */
    uint8_t big[300];
    make(big, 257, 0x11);
    TEST_ASSERT_EQUAL_INT(TXQ_ERR_TOO_BIG, txq_push(&q, TXQ_CONTROL, big, 257));
}

static void test_control_full_is_reported_not_dropped(void)
{
    /* 256-byte ring: frames take 2 + len bytes. */
    for (int i = 0; i < 4; i++) {
        TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_CONTROL, 60, (uint8_t)(0x50 + i)));
    }
    TEST_ASSERT_EQUAL_UINT(256 - 4 * 62 - 2, txq_space(&q, TXQ_CONTROL));
    TEST_ASSERT_EQUAL_INT(TXQ_ERR_FULL, push(TXQ_CONTROL, 60, 0x5F));
    TEST_ASSERT_EQUAL_UINT32(1, q.refused[TXQ_CONTROL]);
    /* Everything queued is still there, in order. */
    for (int i = 0; i < 4; i++) {
        TEST_ASSERT_EQUAL_HEX8(0x50 + i, take_frame(NULL));
    }
    TEST_ASSERT_TRUE(txq_empty(&q));
}

static void test_cat_full_is_reported(void)
{
    TEST_ASSERT_EQUAL_UINT(254, txq_space(&q, TXQ_CAT));
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_CAT, 200, 0xC1));
    TEST_ASSERT_FALSE(txq_empty(&q)); /* only CAT queued */
    TEST_ASSERT_EQUAL_UINT(52, txq_space(&q, TXQ_CAT));
    TEST_ASSERT_EQUAL_INT(TXQ_ERR_FULL, push(TXQ_CAT, 53, 0xC2));
    TEST_ASSERT_EQUAL_UINT32(1, q.refused[TXQ_CAT]);
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_CAT, 52, 0xC3));
    TEST_ASSERT_EQUAL_UINT(0, txq_space(&q, TXQ_CAT));
    TEST_ASSERT_EQUAL_HEX8(0xC1, take_frame(NULL));
    TEST_ASSERT_EQUAL_HEX8(0xC3, take_frame(NULL));
    /* Space never exceeds the frame buffer. */
    uint8_t small_frame[16];
    txq_buf_t rings[TXQ_CLASSES] = {
        {ring_ctl, sizeof(ring_ctl)}, {ring_cat, sizeof(ring_cat)}, {ring_aud, sizeof(ring_aud)}};
    txq_init(&q, rings, (txq_buf_t){small_frame, sizeof(small_frame)});
    TEST_ASSERT_EQUAL_UINT(16, txq_space(&q, TXQ_CAT));
    TEST_ASSERT_EQUAL_UINT(0, txq_space(&q, (txq_class_t)3));
}

static void test_audio_full_drops_oldest(void)
{
    /* Four 62-byte audio frames fill the 256-byte ring. */
    for (int i = 0; i < 4; i++) {
        TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_AUDIO, 60, (uint8_t)(0xA0 + i)));
    }
    TEST_ASSERT_FALSE(txq_empty(&q)); /* only audio queued */
    TEST_ASSERT_FALSE(txq_take_audio_discontinuity(&q));
    /* The oldest one has started: it is never dropped. */
    size_t n;
    (void)txq_next(&q, &n);
    txq_consume(&q, 10);
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_AUDIO, 60, 0xA4));
    TEST_ASSERT_EQUAL_UINT32(0, q.audio_dropped); /* the started frame left the ring */
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_AUDIO, 120, 0xA5)); /* needs two dropped */
    TEST_ASSERT_EQUAL_UINT32(2, q.audio_dropped);
    TEST_ASSERT_TRUE(txq_take_audio_discontinuity(&q));
    TEST_ASSERT_FALSE(txq_take_audio_discontinuity(&q)); /* taking clears it */
    /* The started frame finishes, then the survivors in order. */
    const uint8_t *p = txq_next(&q, &n);
    TEST_ASSERT_EQUAL_UINT(50, n);
    TEST_ASSERT_EQUAL_HEX8(0x00, p[49]);
    txq_consume(&q, n);
    TEST_ASSERT_EQUAL_HEX8(0xA3, take_frame(NULL));
    TEST_ASSERT_EQUAL_HEX8(0xA4, take_frame(NULL));
    TEST_ASSERT_EQUAL_HEX8(0xA5, take_frame(NULL));
    TEST_ASSERT_TRUE(txq_empty(&q));
    /* A frame bigger than the whole ring can never fit. */
    uint8_t small_ring[64];
    txq_buf_t rings[TXQ_CLASSES] = {
        {ring_ctl, sizeof(ring_ctl)}, {ring_cat, sizeof(ring_cat)}, {small_ring, sizeof(small_ring)}};
    txq_init(&q, rings, (txq_buf_t){frame_buf, sizeof(frame_buf)});
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_AUDIO, 30, 0xA0));
    TEST_ASSERT_EQUAL_INT(TXQ_ERR_TOO_BIG, push(TXQ_AUDIO, 63, 0xA1));
    TEST_ASSERT_EQUAL_UINT32(0, q.audio_dropped); /* nothing dropped for it */
    TEST_ASSERT_EQUAL_HEX8(0xA0, take_frame(NULL));
}

static void test_frame_buffer_limit(void)
{
    uint8_t large_rings[TXQ_CLASSES][256];
    txq_buf_t rings[TXQ_CLASSES] = {
        {large_rings[0], sizeof(large_rings[0])},
        {large_rings[1], sizeof(large_rings[1])},
        {large_rings[2], sizeof(large_rings[2])},
    };
    uint8_t small_frame[64];
    txq_init(&q, rings, (txq_buf_t){small_frame, sizeof(small_frame)});

    /* This frame fits its ring but not the temporary encoding buffer. */
    TEST_ASSERT_EQUAL_INT(TXQ_ERR_TOO_BIG, push(TXQ_AUDIO, 65, 0xA1));
    TEST_ASSERT_EQUAL_UINT32(0, q.audio_dropped);
}

static void test_audio_make_room_before_encoding(void)
{
    /* The audio sender makes room first, so it knows whether the frame it
     * is about to encode follows a loss (SPEC §9.5 discontinuity flag). */
    for (int i = 0; i < 4; i++) {
        TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_AUDIO, 60, (uint8_t)(0xA0 + i)));
    }
    TEST_ASSERT_EQUAL_INT(1, txq_audio_make_room(&q, 60));
    TEST_ASSERT_TRUE(txq_take_audio_discontinuity(&q));
    TEST_ASSERT_EQUAL_INT(0, txq_audio_make_room(&q, 60));
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_AUDIO, 60, 0xA4));
    TEST_ASSERT_EQUAL_UINT32(1, q.audio_dropped);
    TEST_ASSERT_EQUAL_INT(TXQ_ERR_TOO_BIG, txq_audio_make_room(&q, 300));
    TEST_ASSERT_EQUAL_HEX8(0xA1, take_frame(NULL));
}

static void test_wraparound(void)
{
    /* Odd sizes so frames and headers straddle the end of each ring. */
    uint8_t tag = 1;
    for (int round = 0; round < 200; round++) {
        size_t len = 11 + (size_t)(round * 37) % 113;
        txq_class_t cls = (txq_class_t)(round % TXQ_CLASSES);
        uint8_t buf[300];
        make(buf, len, tag);
        TEST_ASSERT_EQUAL_INT(TXQ_OK, txq_push(&q, cls, buf, len));
        make(buf, len + 3, (uint8_t)(tag + 1));
        TEST_ASSERT_EQUAL_INT(TXQ_OK, txq_push(&q, cls, buf, len + 3));
        for (int k = 0; k < 2; k++) {
            size_t n;
            const uint8_t *p = txq_next(&q, &n);
            TEST_ASSERT_NOT_NULL(p);
            make(buf, k ? len + 3 : len, (uint8_t)(tag + k));
            TEST_ASSERT_EQUAL_UINT(k ? len + 3 : len, n);
            TEST_ASSERT_EQUAL_MEMORY(buf, p, n);
            txq_consume(&q, n);
        }
        tag = (uint8_t)(tag % 200 + 2);
    }
    TEST_ASSERT_TRUE(txq_empty(&q));
}

static void test_reset_drops_everything(void)
{
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_CONTROL, 10, 0x51));
    TEST_ASSERT_EQUAL_INT(TXQ_OK, push(TXQ_AUDIO, 10, 0xA1));
    size_t n;
    (void)txq_next(&q, &n);
    txq_consume(&q, 3);
    q.audio_discontinuity = true;
    txq_reset(&q); /* link lost: the peer resyncs at the next 0x00 anyway */
    TEST_ASSERT_TRUE(txq_empty(&q));
    TEST_ASSERT_NULL(txq_next(&q, &n));
    TEST_ASSERT_FALSE(txq_take_audio_discontinuity(&q));
    TEST_ASSERT_EQUAL_UINT(254, txq_space(&q, TXQ_CONTROL));
}

static void test_real_frames_round_trip(void)
{
    /* Encoded protocol frames go through the queue and decode unchanged. */
    proto_msg_t m = {.type = PROTO_RESULT, .token = 9};
    m.u.result.request_type = PROTO_PTT_SET;
    m.u.result.code = PROTO_OK;
    uint8_t wire[64];
    size_t len = proto_encode(&m, wire, sizeof(wire));
    TEST_ASSERT_EQUAL_INT(TXQ_OK, txq_push(&q, txq_class_of(m.type), wire, len));
    size_t n;
    const uint8_t *p = txq_next(&q, &n);
    TEST_ASSERT_EQUAL_UINT(len, n);
    TEST_ASSERT_EQUAL_MEMORY(wire, p, len);
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_class_of_message_types);
    RUN_TEST(test_priority_order);
    RUN_TEST(test_partial_send_resumes_the_same_frame);
    RUN_TEST(test_pump_never_interleaves);
    RUN_TEST(test_pump_stops_when_the_transport_is_full);
    RUN_TEST(test_push_rejects_malformed_frames);
    RUN_TEST(test_control_full_is_reported_not_dropped);
    RUN_TEST(test_cat_full_is_reported);
    RUN_TEST(test_audio_full_drops_oldest);
    RUN_TEST(test_audio_make_room_before_encoding);
    RUN_TEST(test_frame_buffer_limit);
    RUN_TEST(test_wraparound);
    RUN_TEST(test_reset_drops_everything);
    RUN_TEST(test_real_frames_round_trip);
    return UNITY_END();
}
