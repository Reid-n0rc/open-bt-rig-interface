/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Clock sync (SPEC §10). See clock_sync.h for the model.
 *
 * Integer arithmetic only. Times are uint64_t microseconds and UTC
 * differences are taken modulo 2^64, so no input overflows; drift is in
 * parts per billion and always within ±CLOCK_DRIFT_MAX_PPB.
 */
#include "clock_sync.h"

#include <string.h>

#define GIGA 1000000000ull
/* Baselines are shortened to this before a ratio, so numerator * 1e9 fits
 * in int64 (the numerator is at most a few hundred ppm of it plus 60 ms). */
#define BASELINE_MAX (1ull << 33)

void clock_sync_init(clock_sync_t *c)
{
    memset(c, 0, sizeof(*c));
}

void clock_sync_resp(const proto_time_req_t *req, uint64_t t2, uint64_t t3,
                     proto_time_resp_t *resp)
{
    resp->host_t1 = req->host_t1;
    resp->device_t2 = t2;
    resp->device_t3 = t3;
}

/* dt * ppb / 1e9 for any dt, 0 <= ppb <= 2 * CLOCK_DRIFT_MAX_PPB. */
static uint64_t scale(uint64_t dt, uint64_t ppb)
{
    return (dt / GIGA) * ppb + (dt % GIGA) * ppb / GIGA;
}

/* dt * ppb / 1e9 for a signed ppb, modulo 2^64. */
static uint64_t scale_signed(uint64_t dt, int64_t ppb)
{
    return ppb >= 0 ? scale(dt, (uint64_t)ppb) : 0u - scale(dt, (uint64_t)-ppb);
}

static int64_t drift_mid(const clock_sync_t *c)
{
    return ((int64_t)c->drift_lo_ppb + c->drift_hi_ppb) / 2;
}

/* Bound on |true drift - drift_mid| now: the interval's half width (plus
 * 1 ppb for rounding) and the wander allowance, but never more than the
 * crystal's own limit allows. */
static uint64_t drift_rate_ppb(const clock_sync_t *c)
{
    int64_t mid = drift_mid(c);
    int64_t half = ((int64_t)c->drift_hi_ppb - c->drift_lo_ppb) / 2 + 1 + CLOCK_WANDER_PPB;
    int64_t limit = CLOCK_DRIFT_MAX_PPB + (mid < 0 ? -mid : mid);
    return (uint64_t)(half < limit ? half : limit);
}

static uint64_t error_at_age(const clock_sync_t *c, uint64_t age)
{
    return c->anchor.unc_us + scale(age, drift_rate_ppb(c));
}

uint64_t clock_sync_error_us(const clock_sync_t *c, uint64_t device_us)
{
    if (!c->mapped) {
        return UINT64_MAX;
    }
    uint64_t age = device_us > c->anchor.device_us ? device_us - c->anchor.device_us : 0;
    return error_at_age(c, age);
}

int32_t clock_sync_drift_ppb(const clock_sync_t *c)
{
    return (int32_t)drift_mid(c);
}

static bool within_budget(uint64_t error_us)
{
    return error_us <= CLOCK_BUDGET_US - CLOCK_SLACK_US;
}

bool clock_sync_fresh(const clock_sync_t *c, uint64_t now_us)
{
    return c->mapped && within_budget(clock_sync_error_us(c, now_us));
}

static void restart(clock_sync_t *c, const clock_point_t *p)
{
    c->mapped = true;
    c->base = *p;
    c->anchor = *p;
    c->drift_lo_ppb = -CLOCK_DRIFT_MAX_PPB;
    c->drift_hi_ppb = CLOCK_DRIFT_MAX_PPB;
}

/* The drift interval that the base point and `p` allow, clamped to the
 * crystal's range. Returns false if it is empty. */
static bool pair_interval(const clock_sync_t *c, const clock_point_t *p, int64_t *lo,
                          int64_t *hi)
{
    uint64_t den = p->device_us - c->base.device_us; /* > 0 */
    int64_t num = (int64_t)(p->utc_us - c->base.utc_us - den);
    uint64_t unc = (uint64_t)c->base.unc_us + p->unc_us;
    while (den > BASELINE_MAX) {
        den /= 2;
        num /= 2;
        unc = (unc + 1) / 2;
    }
    int64_t est = num * (int64_t)GIGA / (int64_t)den;
    /* +2 ppb: the two divisions above round toward zero. */
    int64_t delta = (int64_t)(unc * GIGA / den) + 2;
    *lo = est - delta > -CLOCK_DRIFT_MAX_PPB ? est - delta : -CLOCK_DRIFT_MAX_PPB;
    *hi = est + delta < CLOCK_DRIFT_MAX_PPB ? est + delta : CLOCK_DRIFT_MAX_PPB;
    return *lo <= *hi;
}

int clock_sync_set(clock_sync_t *c, const proto_time_set_t *set, uint64_t now_us)
{
    if (set->device_time_us > now_us) {
        return PROTO_ERR_BAD_VALUE;
    }
    if (set->uncertainty_us > CLOCK_BUDGET_US) {
        return PROTO_ERR_OUT_OF_RANGE;
    }
    clock_point_t p = {set->device_time_us, set->utc_us, set->uncertainty_us};
    if (!c->mapped) {
        restart(c, &p);
        return PROTO_OK;
    }
    if (p.device_us <= c->anchor.device_us) {
        return PROTO_ERR_BAD_VALUE;
    }
    /* Where the model puts the new point, and how far off it may be. */
    uint64_t age = p.device_us - c->anchor.device_us;
    uint64_t res = p.utc_us - c->anchor.utc_us - age - scale_signed(age, drift_mid(c));
    uint64_t off = (int64_t)res < 0 ? 0u - res : res;
    int64_t lo, hi;
    if (off > error_at_age(c, age) + p.unc_us || !pair_interval(c, &p, &lo, &hi)) {
        c->restarts++;
        restart(c, &p);
        return PROTO_OK;
    }
    c->anchor = p;
    c->drift_lo_ppb = (int32_t)lo;
    c->drift_hi_ppb = (int32_t)hi;
    return PROTO_OK;
}

bool clock_sync_utc_to_device(const clock_sync_t *c, uint64_t utc_us, uint64_t now_us,
                              uint64_t *device_us)
{
    if (!c->mapped) {
        return false;
    }
    uint64_t du = utc_us - c->anchor.utc_us;
    if ((int64_t)du < 0) {
        return false; /* before the latest TIME_SET */
    }
    /* Device time = UTC time / (1 + drift), exact to a microsecond. */
    uint64_t d = GIGA + (uint64_t)drift_mid(c);
    uint64_t dd = (du / d) * GIGA + (du % d) * GIGA / d;
    uint64_t age_now = now_us > c->anchor.device_us ? now_us - c->anchor.device_us : 0;
    if (!within_budget(error_at_age(c, dd > age_now ? dd : age_now))) {
        return false;
    }
    *device_us = c->anchor.device_us + dd;
    return true;
}
