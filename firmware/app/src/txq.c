/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Outbound priority queue. See txq.h.
 *
 * Each ring holds frames as a 2-byte little-endian length then the bytes,
 * wrapping at the end of the buffer.
 */
#include "txq.h"

#include <string.h>

#include "proto.h"

#define HDR 2u

txq_class_t txq_class_of(uint8_t type)
{
    switch (type) {
    case PROTO_CAT_DATA:
        return TXQ_CAT;
    case PROTO_AUDIO_FRAME:
        return TXQ_AUDIO;
    default:
        return TXQ_CONTROL; /* RESULT, PTT_*, statuses, CAT_CREDIT, ... */
    }
}

void txq_init(txq_t *q, const txq_buf_t ring[TXQ_CLASSES], txq_buf_t frame)
{
    memset(q, 0, sizeof(*q));
    for (int i = 0; i < TXQ_CLASSES; i++) {
        q->ring[i].mem = ring[i];
    }
    q->frame = frame;
}

void txq_reset(txq_t *q)
{
    for (int i = 0; i < TXQ_CLASSES; i++) {
        q->ring[i].head = 0;
        q->ring[i].used = 0;
    }
    q->frame_len = 0;
    q->frame_sent = 0;
    q->audio_discontinuity = false;
}

static void ring_write(txq_ring_t *r, size_t pos, const uint8_t *src, size_t n)
{
    pos %= r->mem.cap;
    size_t first = r->mem.cap - pos < n ? r->mem.cap - pos : n;
    memcpy(&r->mem.buf[pos], src, first);
    memcpy(r->mem.buf, src + first, n - first);
}

static void ring_read(const txq_ring_t *r, size_t pos, uint8_t *dst, size_t n)
{
    pos %= r->mem.cap;
    size_t first = r->mem.cap - pos < n ? r->mem.cap - pos : n;
    memcpy(dst, &r->mem.buf[pos], first);
    memcpy(dst + first, r->mem.buf, n - first);
}

static size_t ring_head_len(const txq_ring_t *r)
{
    uint8_t h[HDR];
    ring_read(r, r->head, h, HDR);
    return (size_t)h[0] | (size_t)h[1] << 8;
}

static void ring_drop_head(txq_ring_t *r)
{
    size_t n = HDR + ring_head_len(r);
    r->head = (r->head + n) % r->mem.cap;
    r->used -= n;
}

static size_t ring_free(const txq_ring_t *r)
{
    return r->mem.cap - r->used;
}

/* Fits a frame of `len` in an empty ring and the frame buffer? */
static bool can_ever_fit(const txq_t *q, txq_class_t cls, size_t len)
{
    return HDR + len <= q->ring[cls].mem.cap && len <= q->frame.cap;
}

int txq_audio_make_room(txq_t *q, size_t len)
{
    if (!can_ever_fit(q, TXQ_AUDIO, len)) {
        return TXQ_ERR_TOO_BIG;
    }
    txq_ring_t *r = &q->ring[TXQ_AUDIO];
    int dropped = 0;
    while (ring_free(r) < HDR + len) {
        ring_drop_head(r); /* never empty here: an empty ring fits it */
        dropped++;
        q->audio_dropped++;
        q->audio_discontinuity = true;
    }
    return dropped;
}

int txq_push(txq_t *q, txq_class_t cls, const uint8_t *wire, size_t len)
{
    if ((unsigned)cls >= TXQ_CLASSES || len == 0 || wire[len - 1] != 0x00 ||
        memchr(wire, 0x00, len - 1) != NULL) {
        return TXQ_ERR_BAD_FRAME;
    }
    if (!can_ever_fit(q, cls, len)) {
        return TXQ_ERR_TOO_BIG;
    }
    txq_ring_t *r = &q->ring[cls];
    if (cls == TXQ_AUDIO) {
        (void)txq_audio_make_room(q, len);
    } else if (ring_free(r) < HDR + len) {
        q->refused[cls]++;
        return TXQ_ERR_FULL;
    }
    uint8_t h[HDR] = {(uint8_t)len, (uint8_t)(len >> 8)};
    size_t tail = r->head + r->used;
    ring_write(r, tail, h, HDR);
    ring_write(r, tail + HDR, wire, len);
    r->used += HDR + len;
    return TXQ_OK;
}

size_t txq_space(const txq_t *q, txq_class_t cls)
{
    if ((unsigned)cls >= TXQ_CLASSES) {
        return 0;
    }
    size_t avail = ring_free(&q->ring[cls]);
    size_t n = avail > HDR ? avail - HDR : 0;
    return n < q->frame.cap ? n : q->frame.cap;
}

bool txq_take_audio_discontinuity(txq_t *q)
{
    bool d = q->audio_discontinuity;
    q->audio_discontinuity = false;
    return d;
}

bool txq_empty(const txq_t *q)
{
    return q->frame_sent == q->frame_len && q->ring[TXQ_CONTROL].used == 0 &&
           q->ring[TXQ_CAT].used == 0 && q->ring[TXQ_AUDIO].used == 0;
}

const uint8_t *txq_next(txq_t *q, size_t *len)
{
    if (q->frame_sent == q->frame_len) {
        q->frame_len = 0;
        q->frame_sent = 0;
        for (int i = 0; i < TXQ_CLASSES && q->frame_len == 0; i++) {
            txq_ring_t *r = &q->ring[i];
            if (r->used > 0) {
                q->frame_len = ring_head_len(r);
                ring_read(r, r->head + HDR, q->frame.buf, q->frame_len);
                ring_drop_head(r);
            }
        }
    }
    *len = q->frame_len - q->frame_sent;
    return *len ? &q->frame.buf[q->frame_sent] : NULL;
}

void txq_consume(txq_t *q, size_t n)
{
    size_t left = q->frame_len - q->frame_sent;
    q->frame_sent += n < left ? n : left;
}

size_t txq_pump(txq_t *q, txq_send_fn send, void *ctx)
{
    size_t total = 0;
    for (;;) {
        size_t len;
        const uint8_t *p = txq_next(q, &len);
        if (p == NULL) {
            return total;
        }
        size_t n = send(ctx, p, len);
        txq_consume(q, n);
        total += n < len ? n : len;
        if (n < len) {
            return total;
        }
    }
}
