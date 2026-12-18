/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Clock sync (SPEC §10). Device time is microseconds since boot and is never
 * set by the host; TIME_SET only records a device-time <-> UTC mapping,
 * which survives sessions. Scheduled audio (#16) and tone sequences (#17)
 * use it, and need it within ±20 ms of UTC (REQ-TIM-002) with a device
 * crystal of ±50 ppm.
 *
 * Model (SPEC §10.3, #111): UTC = anchor.utc + age * (1 + drift), where the
 * anchor is the latest TIME_SET and age the device time since it. The drift
 * is known to lie in [drift_lo, drift_hi]: at first the crystal's ±50 ppm;
 * each later TIME_SET narrows it to what the base point (the first of the
 * run) and the new point allow given both uncertainties. The predicted
 * error at a device time is
 *
 *     anchor.unc + age * min(half width + wander, 50 ppm + |drift|)
 *
 * and the mapping is fresh while that, plus a few microseconds of rounding
 * slack, is within the 20 ms budget. One TIME_SET with uncertainty u is
 * fresh for (20 ms - u) / 50 ppm, about 400 s - u * 20 000.
 *
 * A TIME_SET that contradicts the model (outside the predicted error plus
 * its own uncertainty, or implying a drift beyond ±50 ppm) can't come from
 * a ±50 ppm crystal: the host's UTC stepped, or the earlier points were
 * wrong. The host is the authority for UTC, so the device takes the new
 * point and starts the drift estimate again from it (`restarts` counts
 * these).
 */
#ifndef CLOCK_SYNC_H
#define CLOCK_SYNC_H

#include <stdbool.h>
#include <stdint.h>

#include "proto.h"

#ifdef __cplusplus
extern "C" {
#endif

#define CLOCK_BUDGET_US 20000u     /* REQ-TIM-002: ±20 ms */
#define CLOCK_SLACK_US 10u         /* integer rounding in the conversions */
#define CLOCK_DRIFT_MAX_PPB 50000  /* ±50 ppm crystal (REQ-AUD-011) */
#define CLOCK_WANDER_PPB 2000      /* drift change not seen by the estimate (verify, #18) */

typedef struct {
    uint64_t device_us; /* device time of the point */
    uint64_t utc_us;    /* UTC at that device time */
    uint32_t unc_us;    /* its uncertainty */
} clock_point_t;

typedef struct {
    bool mapped;
    clock_point_t base;   /* first TIME_SET of the current estimate */
    clock_point_t anchor; /* latest TIME_SET */
    int32_t drift_lo_ppb, drift_hi_ppb; /* UTC rate - 1, in parts per billion */
    uint32_t restarts;    /* inconsistent TIME_SETs that restarted the estimate */
} clock_sync_t;

void clock_sync_init(clock_sync_t *c);
/* TIME_REQ received at device time t2; t3 is the device time just before the
 * reply is sent (SPEC §10.1). */
void clock_sync_resp(const proto_time_req_t *req, uint64_t t2, uint64_t t3,
                     proto_time_resp_t *resp);
/* TIME_SET. Returns PROTO_OK; PROTO_ERR_BAD_VALUE for a mapping point in the
 * future or not after the current one; PROTO_ERR_OUT_OF_RANGE for an
 * uncertainty above CLOCK_BUDGET_US. Errors leave the mapping unchanged. */
int clock_sync_set(clock_sync_t *c, const proto_time_set_t *set, uint64_t now_us);
/* Predicted error of the mapping at a device time, in microseconds
 * (UINT64_MAX without a mapping). */
uint64_t clock_sync_error_us(const clock_sync_t *c, uint64_t device_us);
/* The drift estimate (centre of the interval), in parts per billion. */
int32_t clock_sync_drift_ppb(const clock_sync_t *c);
/* STATUS.flags bit 3: the predicted error now is within the budget. */
bool clock_sync_fresh(const clock_sync_t *c, uint64_t now_us);
/* UTC -> device time. Returns false (STATE_ERROR) unless the predicted error
 * at both `now_us` and the resulting device time is within the budget, or
 * for a UTC before the latest TIME_SET. */
bool clock_sync_utc_to_device(const clock_sync_t *c, uint64_t utc_us, uint64_t now_us,
                              uint64_t *device_us);

#ifdef __cplusplus
}
#endif

#endif /* CLOCK_SYNC_H */
