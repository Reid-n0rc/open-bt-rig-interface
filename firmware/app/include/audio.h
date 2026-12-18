/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Audio pipeline hooks (SPEC §9). The pipeline itself (jitter buffer, rate
 * matching, codec, radio USB sound card) is #16 and #43. Until then the
 * device doesn't report AUDIO_RX/AUDIO_TX, and every audio message gets
 * UNSUPPORTED (SPEC §5.2).
 *
 * Frame size (SPEC §9.4, #111): every AUDIO_FRAME must fit one link PDU (one
 * GATT notification or one L2CAP CoC SDU), so a frame never waits for a
 * second connection event and control frames wait at most one PDU (§3.5).
 * The checks below are complete; AUDIO_START still ends in UNSUPPORTED
 * until the pipeline exists.
 */
#ifndef AUDIO_H
#define AUDIO_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "board.h"
#include "proto.h"

#ifdef __cplusplus
extern "C" {
#endif

/* AUDIO_START.codec (SPEC §9.2). */
#define AUDIO_CODEC_PCM16 0u
#define AUDIO_CODEC_LC3 1u

/* Bytes of an AUDIO_FRAME besides `data`, before COBS: type, token, seq u16,
 * timestamp u32, flags u8, CRC-16 (SPEC §3.1, §9.3). */
#define AUDIO_FRAME_OVERHEAD 11u
/* ATT payload at ATT_MTU 247, the MTU the device asks for (SPEC §13.4). */
#define AUDIO_GATT_PDU 244u
/* LC3 frame sizes in bytes (codec_param), per the LC3 specification. */
#define AUDIO_LC3_MIN_BYTES 20u
#define AUDIO_LC3_MAX_BYTES 400u
/* Recommended frame_samples (SPEC §9.4): the largest whole millisecond that
 * fits a 244-byte PDU as PCM16: 8 ms at 12 kHz, 7 ms at 16 kHz. */
#define AUDIO_RECOMMENDED_SAMPLES_12K 96u
#define AUDIO_RECOMMENDED_SAMPLES_16K 112u

typedef struct {
    bool running;
    uint8_t direction; /* 1 RX, 2 TX */
    /* The active link: its largest PDU (ATT_MTU - 3 for GATT, the CoC MTU
     * for L2CAP) and the peer's HELLO max_payload. */
    uint16_t link_pdu;
    uint16_t peer_max_payload;
} audio_t;

/* Worst-case wire bytes (COBS and delimiter included) of an AUDIO_FRAME with
 * `data_len` data bytes. */
size_t audio_frame_wire_max(size_t data_len);
/* The most data bytes an AUDIO_FRAME can carry so that its wire bytes fit
 * one `pdu`-byte PDU and its payload fits the peer's `max_payload`. */
uint16_t audio_max_frame_bytes(uint16_t pdu, uint16_t max_payload);
/* The largest frame_samples for a codec and rate on such a link (the
 * AUDIO TLV's max_frame_samples is the PCM16 value). For LC3 it is the
 * 10 ms frame if the smallest LC3 frame fits. 0 = not possible. */
uint16_t audio_max_frame_samples(uint8_t codec, uint16_t sample_rate, uint16_t pdu,
                                 uint16_t max_payload);
/* Checks an AUDIO_START format against the board and the link. Returns
 * PROTO_OK, BAD_VALUE (malformed), UNSUPPORTED (codec not on this board) or
 * OUT_OF_RANGE (a rate the device lacks, or a frame that wouldn't fit one
 * PDU). */
int audio_check_format(const board_t *board, const proto_audio_start_t *req, uint16_t pdu,
                       uint16_t max_payload);

void audio_init(audio_t *a);
/* The transport reports the link (after the MTU exchange or CoC setup, and
 * after HELLO). Until then audio_init assumes AUDIO_GATT_PDU and the
 * smallest max_payload. */
void audio_set_link(audio_t *a, uint16_t pdu, uint16_t peer_max_payload);
/* audio_max_frame_samples() for the current link. */
uint16_t audio_link_max_frame_samples(const audio_t *a, uint8_t codec, uint16_t sample_rate);
/* AUDIO_START. Fills *st for the reply. Returns a PROTO code. */
int audio_start(audio_t *a, const board_t *board, const proto_audio_start_t *req,
                proto_audio_status_t *st);
/* AUDIO_STOP. */
int audio_stop(audio_t *a, const board_t *board, uint8_t direction, proto_audio_status_t *st);
/* AUDIO_FRAME from the host (TX). */
int audio_frame(audio_t *a, const board_t *board, const proto_audio_frame_t *f);
/* Session end (SPEC §8.7): stop audio. */
void audio_session_end(audio_t *a);

#ifdef __cplusplus
}
#endif

#endif /* AUDIO_H */
