/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Outbound priority queue (SPEC §3.5, §9.5, #111). Holds whole encoded wire
 * frames (COBS plus the 0x00 delimiter) in one ring per class and hands
 * them to the transport in priority order: control, then CAT_DATA, then
 * AUDIO_FRAME. A frame the transport has started is always finished first,
 * so frames are never interleaved and the delimiter is never lost, however
 * few bytes the transport takes per call.
 *
 * No allocation: the caller provides the rings and a frame buffer (the
 * frame being sent is moved there, out of its ring). When a ring is full:
 *   - control: the push fails with TXQ_ERR_FULL (never dropped silently);
 *     `refused` counts it;
 *   - CAT: the push fails with TXQ_ERR_FULL; the CAT bridge keeps the bytes
 *     (txq_space() tells it how much fits);
 *   - audio: the oldest queued (not started) audio frames are dropped until
 *     the new one fits (SPEC §9.5); `audio_dropped` counts them and the
 *     discontinuity flag is raised for the next frame the sender encodes.
 */
#ifndef TXQ_H
#define TXQ_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef enum { TXQ_CONTROL = 0, TXQ_CAT = 1, TXQ_AUDIO = 2, TXQ_CLASSES = 3 } txq_class_t;

enum {
    TXQ_OK = 0,
    TXQ_ERR_FULL = -1,      /* no room now; nothing was dropped */
    TXQ_ERR_TOO_BIG = -2,   /* the frame can never fit the ring or frame buffer */
    TXQ_ERR_BAD_FRAME = -3, /* not one whole wire frame, or an unknown class */
};

typedef struct {
    uint8_t *buf;
    size_t cap;
} txq_buf_t;

typedef struct {
    txq_buf_t mem;
    size_t head; /* index of the oldest frame's 2-byte length */
    size_t used; /* bytes in use, lengths included */
} txq_ring_t;

typedef struct {
    txq_ring_t ring[TXQ_CLASSES];
    txq_buf_t frame; /* the frame being sent */
    size_t frame_len, frame_sent;
    uint32_t refused[TXQ_CLASSES]; /* pushes refused as full */
    uint32_t audio_dropped;        /* audio frames dropped, oldest first */
    bool audio_discontinuity;      /* audio was dropped since the last take */
} txq_t;

/* The class of a message type (SPEC §3.5). */
txq_class_t txq_class_of(uint8_t type);

void txq_init(txq_t *q, const txq_buf_t ring[TXQ_CLASSES], txq_buf_t frame);
/* Link lost: drop everything, including a frame in progress. Only then: on
 * a live link a cut frame would corrupt the stream. */
void txq_reset(txq_t *q);

/* Queues one whole wire frame: no 0x00 except the last byte (a lone 0x00 is
 * allowed). Returns TXQ_OK or a TXQ_ERR_* code (see above). */
int txq_push(txq_t *q, txq_class_t cls, const uint8_t *wire, size_t len);
/* The largest frame a push to `cls` would accept now without dropping. */
size_t txq_space(const txq_t *q, txq_class_t cls);
/* Drops the oldest queued audio frames until a `len`-byte frame fits.
 * Returns how many were dropped, or TXQ_ERR_TOO_BIG. Call it before
 * encoding an AUDIO_FRAME, then txq_take_audio_discontinuity(). */
int txq_audio_make_room(txq_t *q, size_t len);
/* True if audio was dropped since the last call (sets the next frame's
 * discontinuity flag); clears it. */
bool txq_take_audio_discontinuity(txq_t *q);

bool txq_empty(const txq_t *q);
/* The rest of the frame in progress, starting the next one by priority if
 * none is. NULL and *len = 0 when empty. Valid until the next call. */
const uint8_t *txq_next(txq_t *q, size_t *len);
/* The transport accepted `n` bytes of what txq_next() returned. */
void txq_consume(txq_t *q, size_t n);

/* Transport callback: sends up to `len` bytes, returns how many it took. */
typedef size_t (*txq_send_fn)(void *ctx, const uint8_t *data, size_t len);
/* Offers frames to `send` until it takes less than offered or the queue
 * empties. Returns the bytes sent. */
size_t txq_pump(txq_t *q, txq_send_fn send, void *ctx);

#ifdef __cplusplus
}
#endif

#endif /* TXQ_H */
