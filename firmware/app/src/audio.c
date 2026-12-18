/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Audio pipeline hooks: stubs until #16, plus the frame-size rules of
 * SPEC §9.4. See audio.h.
 */
#include "audio.h"

#include <string.h>

#include "hal.h"

#define AUDIO_FEATURES (PROTO_F_AUDIO_RX | PROTO_F_AUDIO_TX)
#define AUDIO_FRAME_FIXED 7u /* seq, timestamp, flags: payload bytes besides data */
#define COBS_BLOCK 254u

size_t audio_frame_wire_max(size_t data_len)
{
    /* COBS adds one code byte per started run of 254 non-zero bytes (all
     * non-zero is the worst case), then the 0x00 delimiter (SPEC §3.2). */
    size_t l = AUDIO_FRAME_OVERHEAD + data_len;
    return l + (l + COBS_BLOCK - 1u) / COBS_BLOCK + 1u;
}

uint16_t audio_max_frame_bytes(uint16_t pdu, uint16_t max_payload)
{
    if (pdu <= AUDIO_FRAME_OVERHEAD + 2u || max_payload <= AUDIO_FRAME_FIXED) {
        return 0;
    }
    /* The largest frame length l with l + ceil(l / 254) <= pdu - 1. */
    uint32_t w = pdu - 1u;
    uint32_t l = w - (w + COBS_BLOCK) / (COBS_BLOCK + 1u);
    uint32_t n = l - AUDIO_FRAME_OVERHEAD;
    uint32_t cap = max_payload - AUDIO_FRAME_FIXED;
    return (uint16_t)(n < cap ? n : cap);
}

static bool pcm_rate(uint16_t rate)
{
    return rate == 12000 || rate == 16000; /* AUDIO.rates (SPEC §5.1) */
}

uint16_t audio_max_frame_samples(uint8_t codec, uint16_t sample_rate, uint16_t pdu,
                                 uint16_t max_payload)
{
    uint16_t bytes = audio_max_frame_bytes(pdu, max_payload);
    if (codec == AUDIO_CODEC_PCM16) {
        return pcm_rate(sample_rate) ? (uint16_t)(bytes / 2u) : 0;
    }
    if (codec == AUDIO_CODEC_LC3 && sample_rate == 16000 && bytes >= AUDIO_LC3_MIN_BYTES) {
        return (uint16_t)(sample_rate / 100u); /* 10 ms */
    }
    return 0;
}

int audio_check_format(const board_t *board, const proto_audio_start_t *req, uint16_t pdu,
                       uint16_t max_payload)
{
    if (req->direction != 1 && req->direction != 2) {
        return PROTO_ERR_BAD_VALUE;
    }
    if (req->codec == AUDIO_CODEC_PCM16) {
        if (req->codec_param != 0 || req->frame_samples == 0) {
            return PROTO_ERR_BAD_VALUE;
        }
        if (!pcm_rate(req->sample_rate)) {
            return PROTO_ERR_OUT_OF_RANGE;
        }
        uint16_t max = audio_max_frame_samples(AUDIO_CODEC_PCM16, req->sample_rate, pdu,
                                               max_payload);
        return req->frame_samples <= max ? PROTO_OK : PROTO_ERR_OUT_OF_RANGE;
    }
    if (req->codec != AUDIO_CODEC_LC3) {
        return PROTO_ERR_BAD_VALUE;
    }
    if (!(board->features & PROTO_F_AUDIO_LC3)) {
        return PROTO_ERR_UNSUPPORTED;
    }
    if (req->sample_rate != 16000) { /* LC3 has no 12 kHz */
        return PROTO_ERR_OUT_OF_RANGE;
    }
    /* One LC3 frame per AUDIO_FRAME: 10 ms or 7.5 ms. */
    uint16_t ms10 = (uint16_t)(req->sample_rate / 100u);
    uint16_t ms7_5 = (uint16_t)(req->sample_rate * 3u / 400u);
    if (req->frame_samples != ms10 && req->frame_samples != ms7_5) {
        return PROTO_ERR_BAD_VALUE;
    }
    if (req->codec_param < AUDIO_LC3_MIN_BYTES || req->codec_param > AUDIO_LC3_MAX_BYTES) {
        return PROTO_ERR_BAD_VALUE;
    }
    return req->codec_param <= audio_max_frame_bytes(pdu, max_payload) ? PROTO_OK
                                                                        : PROTO_ERR_OUT_OF_RANGE;
}

void audio_init(audio_t *a)
{
    memset(a, 0, sizeof(*a));
    a->link_pdu = AUDIO_GATT_PDU;
    a->peer_max_payload = PROTO_MIN_PAYLOAD_LIMIT;
}

void audio_set_link(audio_t *a, uint16_t pdu, uint16_t peer_max_payload)
{
    a->link_pdu = pdu;
    a->peer_max_payload = peer_max_payload;
}

uint16_t audio_link_max_frame_samples(const audio_t *a, uint8_t codec, uint16_t sample_rate)
{
    return audio_max_frame_samples(codec, sample_rate, a->link_pdu, a->peer_max_payload);
}

static void fill_status(const audio_t *a, uint8_t direction, proto_audio_status_t *st)
{
    memset(st, 0, sizeof(*st));
    st->direction = direction;
    st->state = (a->running && a->direction == direction) ? 2 : 0;
}

int audio_start(audio_t *a, const board_t *board, const proto_audio_start_t *req,
                proto_audio_status_t *st)
{
    fill_status(a, req->direction, st);
    if (!(board->features & AUDIO_FEATURES)) {
        return PROTO_ERR_UNSUPPORTED;
    }
    int rc = audio_check_format(board, req, a->link_pdu, a->peer_max_payload);
    if (rc != PROTO_OK) {
        return rc;
    }
    /* #16: hal_audio_open(), then report the stream. */
    return PROTO_ERR_UNSUPPORTED;
}

int audio_stop(audio_t *a, const board_t *board, uint8_t direction, proto_audio_status_t *st)
{
    fill_status(a, direction, st);
    if (!(board->features & AUDIO_FEATURES)) {
        return PROTO_ERR_UNSUPPORTED;
    }
    return PROTO_ERR_UNSUPPORTED;
}

int audio_frame(audio_t *a, const board_t *board, const proto_audio_frame_t *f)
{
    (void)a;
    (void)f;
    if (!(board->features & AUDIO_FEATURES)) {
        return PROTO_ERR_UNSUPPORTED;
    }
    return PROTO_ERR_UNSUPPORTED;
}

void audio_session_end(audio_t *a)
{
    if (a->running) {
        hal_audio_close();
    }
    a->running = false;
}
