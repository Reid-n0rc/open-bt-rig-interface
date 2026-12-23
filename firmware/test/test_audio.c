/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * AUDIO_FRAME sizing (SPEC §9.4, #111): every frame fits one link PDU, and
 * AUDIO_START formats that would not are refused.
 */
#include <string.h>

#include "audio.h"
#include "fake_hal.h"
#include "proto.h"
#include "unity.h"

static const board_t pcm_board = {
    .variant = 'D',
    .hw_revision = 'A',
    .features = PROTO_F_AUDIO_RX | PROTO_F_AUDIO_TX,
};
static const board_t lc3_board = {
    .variant = 'D',
    .hw_revision = 'A',
    .features = PROTO_F_AUDIO_RX | PROTO_F_AUDIO_TX | PROTO_F_AUDIO_LC3,
};

void setUp(void)
{
    fake_reset();
}

void tearDown(void)
{
}

/* The real encoder's wire size for an AUDIO_FRAME with `len` data bytes, all
 * non-zero (COBS's worst case). */
static size_t encoded_wire(size_t len)
{
    static uint8_t data[1100];
    static uint8_t wire[PROTO_MAX_WIRE];
    memset(data, 0xA5, sizeof(data));
    proto_msg_t m = {.type = PROTO_AUDIO_FRAME, .token = 0xFF};
    m.u.audio_frame.seq = 0xFFFF;
    m.u.audio_frame.timestamp = 0xFFFFFFFFu;
    m.u.audio_frame.flags = 0xFF;
    m.u.audio_frame.data.data = data;
    m.u.audio_frame.data.len = (uint16_t)len;
    size_t wlen = proto_encode(&m, wire, sizeof(wire));
    TEST_ASSERT_TRUE(wlen > 0);
    /* A CRC byte may be 0x00 and save a COBS byte; never more than the bound. */
    return wlen;
}

static void test_wire_size_matches_the_encoder(void)
{
    /* 2 + 4 + 1 header bytes, type, token, CRC: 11 bytes before COBS. */
    TEST_ASSERT_EQUAL_UINT(AUDIO_FRAME_OVERHEAD, 11);
    for (size_t len = 0; len <= PROTO_MAX_PAYLOAD - 7; len++) {
        size_t bound = audio_frame_wire_max(len);
        size_t real = encoded_wire(len);
        TEST_ASSERT_TRUE_MESSAGE(real <= bound, "bound below the encoder");
        TEST_ASSERT_TRUE_MESSAGE(real + 1 >= bound, "bound more than a CRC zero above");
    }
    /* Exact values around the COBS block boundary (254). */
    TEST_ASSERT_EQUAL_UINT(13 + 240, audio_frame_wire_max(240)); /* 10 ms at 12 kHz: 253 */
    TEST_ASSERT_EQUAL_UINT(255 + 1, audio_frame_wire_max(243));   /* L = 254: one block */
    TEST_ASSERT_EQUAL_UINT(255 + 2 + 1, audio_frame_wire_max(244)); /* L = 255: two */
}

static void test_max_frame_bytes_fits_one_pdu(void)
{
    /* ATT_MTU 247: 244-byte payload, so 231 data bytes (wire 244). */
    TEST_ASSERT_EQUAL_UINT16(231, audio_max_frame_bytes(AUDIO_GATT_PDU, 256));
    TEST_ASSERT_EQUAL_UINT(244, audio_frame_wire_max(231));
    TEST_ASSERT_TRUE(audio_frame_wire_max(232) > 244);
    /* ATT_MTU 23 (the minimum): 20 bytes, 7 data bytes. */
    TEST_ASSERT_EQUAL_UINT16(7, audio_max_frame_bytes(20, 256));
    /* Too small for any data. */
    TEST_ASSERT_EQUAL_UINT16(0, audio_max_frame_bytes(13, 256));
    TEST_ASSERT_EQUAL_UINT16(0, audio_max_frame_bytes(0, 256));
    /* ATT_MTU 517 (payload 514): the second COBS code byte counts. */
    TEST_ASSERT_EQUAL_UINT16(249, audio_max_frame_bytes(514, 256)); /* max_payload 256 */
    TEST_ASSERT_EQUAL_UINT16(499, audio_max_frame_bytes(514, 1024));
    TEST_ASSERT_EQUAL_UINT(514, audio_frame_wire_max(499));
    TEST_ASSERT_EQUAL_UINT(515, audio_frame_wire_max(500));
    /* A large L2CAP CoC MTU: the peer's max_payload limits it. */
    TEST_ASSERT_EQUAL_UINT16(1017, audio_max_frame_bytes(65535, 1024));
    TEST_ASSERT_EQUAL_UINT16(0, audio_max_frame_bytes(65535, 7));
    TEST_ASSERT_EQUAL_UINT16(0, audio_max_frame_bytes(65535, 0));
    /* Every PDU size: the result fits and one more byte doesn't. */
    for (uint32_t pdu = 14; pdu <= 1100; pdu++) {
        uint16_t n = audio_max_frame_bytes((uint16_t)pdu, 1024);
        TEST_ASSERT_TRUE(audio_frame_wire_max(n) <= pdu);
        if (n < 1017) {
            TEST_ASSERT_TRUE(audio_frame_wire_max(n + 1u) > pdu);
        }
    }
}

static void test_max_frame_samples_per_rate_and_codec(void)
{
    /* PCM16: 2 bytes per sample, whatever the rate. */
    TEST_ASSERT_EQUAL_UINT16(115, audio_max_frame_samples(AUDIO_CODEC_PCM16, 12000,
                                                          AUDIO_GATT_PDU, 256));
    TEST_ASSERT_EQUAL_UINT16(115, audio_max_frame_samples(AUDIO_CODEC_PCM16, 16000,
                                                          AUDIO_GATT_PDU, 256));
    /* The recommended frames fit (SPEC §9.4): 8 ms at 12 kHz, 7 ms at 16 kHz. */
    TEST_ASSERT_TRUE(AUDIO_RECOMMENDED_SAMPLES_12K <= 115);
    TEST_ASSERT_TRUE(AUDIO_RECOMMENDED_SAMPLES_16K <= 115);
    TEST_ASSERT_EQUAL_UINT16(96, AUDIO_RECOMMENDED_SAMPLES_12K);
    TEST_ASSERT_EQUAL_UINT16(112, AUDIO_RECOMMENDED_SAMPLES_16K);
    TEST_ASSERT_EQUAL_UINT(205, audio_frame_wire_max(2 * 96));
    TEST_ASSERT_EQUAL_UINT(237, audio_frame_wire_max(2 * 112));
    /* The old 10 ms frames don't. */
    TEST_ASSERT_TRUE(audio_frame_wire_max(2 * 120) > AUDIO_GATT_PDU);
    TEST_ASSERT_TRUE(audio_frame_wire_max(2 * 160) > AUDIO_GATT_PDU);
    /* LC3 (16 kHz only): a 10 ms frame, if the smallest LC3 frame fits. */
    TEST_ASSERT_EQUAL_UINT16(160, audio_max_frame_samples(AUDIO_CODEC_LC3, 16000,
                                                          AUDIO_GATT_PDU, 256));
    TEST_ASSERT_EQUAL_UINT16(0, audio_max_frame_samples(AUDIO_CODEC_LC3, 12000,
                                                        AUDIO_GATT_PDU, 256));
    TEST_ASSERT_EQUAL_UINT16(0, audio_max_frame_samples(AUDIO_CODEC_LC3, 16000, 20, 256));
    /* Unknown rate or codec. */
    TEST_ASSERT_EQUAL_UINT16(0, audio_max_frame_samples(AUDIO_CODEC_PCM16, 8000,
                                                        AUDIO_GATT_PDU, 256));
    TEST_ASSERT_EQUAL_UINT16(0, audio_max_frame_samples(7, 12000, AUDIO_GATT_PDU, 256));
}

static proto_audio_start_t pcm(uint8_t dir, uint16_t rate, uint16_t samples)
{
    proto_audio_start_t r = {dir, AUDIO_CODEC_PCM16, rate, samples, 0, 0};
    return r;
}

static void test_check_format(void)
{
    proto_audio_start_t r = pcm(1, 12000, 96);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, audio_check_format(&pcm_board, &r, AUDIO_GATT_PDU, 256));
    r = pcm(2, 16000, 112);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, audio_check_format(&pcm_board, &r, AUDIO_GATT_PDU, 256));
    r = pcm(1, 12000, 115);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, audio_check_format(&pcm_board, &r, AUDIO_GATT_PDU, 256));
    /* A frame that would span two notifications. */
    r = pcm(1, 12000, 116);
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_OUT_OF_RANGE,
                          audio_check_format(&pcm_board, &r, AUDIO_GATT_PDU, 256));
    r = pcm(1, 12000, 120);
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_OUT_OF_RANGE,
                          audio_check_format(&pcm_board, &r, AUDIO_GATT_PDU, 256));
    /* ...but fits a bigger PDU. */
    TEST_ASSERT_EQUAL_INT(PROTO_OK, audio_check_format(&pcm_board, &r, 514, 256));
    /* Bad direction, rate, frame size, codec_param. */
    r = pcm(0, 12000, 96);
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_BAD_VALUE,
                          audio_check_format(&pcm_board, &r, AUDIO_GATT_PDU, 256));
    r = pcm(3, 12000, 96);
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_BAD_VALUE,
                          audio_check_format(&pcm_board, &r, AUDIO_GATT_PDU, 256));
    r = pcm(1, 44100, 96);
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_OUT_OF_RANGE,
                          audio_check_format(&pcm_board, &r, AUDIO_GATT_PDU, 256));
    r = pcm(1, 12000, 0);
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_BAD_VALUE,
                          audio_check_format(&pcm_board, &r, AUDIO_GATT_PDU, 256));
    r = pcm(1, 12000, 96);
    r.codec_param = 1;
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_BAD_VALUE,
                          audio_check_format(&pcm_board, &r, AUDIO_GATT_PDU, 256));
    /* Unknown codec. */
    r = pcm(1, 12000, 96);
    r.codec = 2;
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_BAD_VALUE,
                          audio_check_format(&pcm_board, &r, AUDIO_GATT_PDU, 256));
}

static void test_check_format_lc3(void)
{
    proto_audio_start_t r = {1, AUDIO_CODEC_LC3, 16000, 160, 40, 0};
    /* Without the AUDIO_LC3 feature. */
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_UNSUPPORTED,
                          audio_check_format(&pcm_board, &r, AUDIO_GATT_PDU, 256));
    TEST_ASSERT_EQUAL_INT(PROTO_OK, audio_check_format(&lc3_board, &r, AUDIO_GATT_PDU, 256));
    r.frame_samples = 120; /* 7.5 ms */
    TEST_ASSERT_EQUAL_INT(PROTO_OK, audio_check_format(&lc3_board, &r, AUDIO_GATT_PDU, 256));
    r.frame_samples = 96; /* not an LC3 frame duration */
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_BAD_VALUE,
                          audio_check_format(&lc3_board, &r, AUDIO_GATT_PDU, 256));
    r.frame_samples = 160;
    r.sample_rate = 12000; /* not an LC3 rate */
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_OUT_OF_RANGE,
                          audio_check_format(&lc3_board, &r, AUDIO_GATT_PDU, 256));
    r.sample_rate = 16000;
    r.codec_param = 19; /* below the LC3 minimum */
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_BAD_VALUE,
                          audio_check_format(&lc3_board, &r, AUDIO_GATT_PDU, 256));
    r.codec_param = 401; /* above the LC3 maximum */
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_BAD_VALUE,
                          audio_check_format(&lc3_board, &r, AUDIO_GATT_PDU, 256));
    r.codec_param = 231; /* the largest that fits one 244-byte PDU */
    TEST_ASSERT_EQUAL_INT(PROTO_OK, audio_check_format(&lc3_board, &r, AUDIO_GATT_PDU, 256));
    r.codec_param = 232;
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_OUT_OF_RANGE,
                          audio_check_format(&lc3_board, &r, AUDIO_GATT_PDU, 256));
}

static void test_start_uses_the_link_pdu(void)
{
    audio_t a;
    audio_init(&a);
    /* Until the transport reports its PDU, assume ATT_MTU 247. */
    TEST_ASSERT_EQUAL_UINT16(AUDIO_GATT_PDU, a.link_pdu);
    TEST_ASSERT_EQUAL_UINT16(PROTO_MIN_PAYLOAD_LIMIT, a.peer_max_payload);
    proto_audio_status_t st;
    proto_audio_start_t r = pcm(1, 12000, 120);
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_OUT_OF_RANGE, audio_start(&a, &pcm_board, &r, &st));
    TEST_ASSERT_EQUAL_UINT8(1, st.direction);
    TEST_ASSERT_EQUAL_UINT8(0, st.state);
    /* A format that fits still waits for the pipeline (#16). */
    r = pcm(1, 12000, 96);
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_UNSUPPORTED, audio_start(&a, &pcm_board, &r, &st));
    /* A bigger link (e.g. ATT_MTU 517 or L2CAP CoC) takes bigger frames. */
    audio_set_link(&a, 514, 1024);
    r = pcm(1, 12000, 120);
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_UNSUPPORTED, audio_start(&a, &pcm_board, &r, &st));
    TEST_ASSERT_EQUAL_UINT16(249, audio_link_max_frame_samples(&a, AUDIO_CODEC_PCM16, 12000));
    audio_set_link(&a, 20, 256);
    TEST_ASSERT_EQUAL_UINT16(3, audio_link_max_frame_samples(&a, AUDIO_CODEC_PCM16, 12000));
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_wire_size_matches_the_encoder);
    RUN_TEST(test_max_frame_bytes_fits_one_pdu);
    RUN_TEST(test_max_frame_samples_per_rate_and_codec);
    RUN_TEST(test_check_format);
    RUN_TEST(test_check_format_lc3);
    RUN_TEST(test_start_uses_the_link_pdu);
    return UNITY_END();
}
