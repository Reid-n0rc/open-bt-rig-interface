/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Clock sync (SPEC §10, #111): drift estimated from successive TIME_SETs,
 * and the mapping is fresh only while its predicted error fits the ±20 ms
 * budget of REQ-TIM-002 with a ±50 ppm crystal.
 */
#include <stdlib.h>
#include <string.h>

#include "clock_sync.h"
#include "fake_hal.h"
#include "unity.h"

void setUp(void)
{
    fake_reset();
}

void tearDown(void)
{
}

#define S 1000000ull /* one second in microseconds */
static const uint64_t U0 = 1790000000000000ull; /* UTC at device time 0 */

/* The true UTC at device time d for a device clock whose UTC rate is
 * (1 + ppb / 1e9) per device microsecond. */
static uint64_t true_utc(uint64_t d, int64_t ppb)
{
    __int128 x = (__int128)d * ppb / 1000000000;
    return U0 + d + (uint64_t)(int64_t)x;
}

static int set(clock_sync_t *c, uint64_t d, uint64_t utc, uint32_t unc, uint64_t now)
{
    proto_time_set_t s = {d, utc, unc};
    return clock_sync_set(c, &s, now);
}

/* |device time the mapping gives for the true UTC at t| - t. */
static uint64_t conversion_error(const clock_sync_t *c, uint64_t t, int64_t ppb, bool *ok)
{
    uint64_t dev = 0;
    *ok = clock_sync_utc_to_device(c, true_utc(t, ppb), t, &dev);
    return dev > t ? dev - t : t - dev;
}

static void test_resp_echoes_and_timestamps(void)
{
    proto_time_req_t req = {1000000};
    proto_time_resp_t resp;
    clock_sync_resp(&req, 55000000, 55000120, &resp);
    TEST_ASSERT_EQUAL_UINT64(1000000, resp.host_t1);
    TEST_ASSERT_EQUAL_UINT64(55000000, resp.device_t2);
    TEST_ASSERT_EQUAL_UINT64(55000120, resp.device_t3);
}

static void test_set_validation(void)
{
    clock_sync_t c;
    clock_sync_init(&c);
    uint64_t dev;
    TEST_ASSERT_FALSE(clock_sync_fresh(&c, 60 * S));
    TEST_ASSERT_FALSE(clock_sync_utc_to_device(&c, U0, 60 * S, &dev));
    TEST_ASSERT_EQUAL_UINT64(UINT64_MAX, clock_sync_error_us(&c, 60 * S));
    /* A mapping point in the future. */
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_BAD_VALUE, set(&c, 55 * S, U0, 8000, 50 * S));
    /* An uncertainty that can never meet the budget. */
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_OUT_OF_RANGE,
                          set(&c, 55 * S, U0, CLOCK_BUDGET_US + 1, 60 * S));
    TEST_ASSERT_FALSE(c.mapped);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, 55 * S, U0, 8000, 60 * S));
    TEST_ASSERT_TRUE(clock_sync_fresh(&c, 60 * S));
    TEST_ASSERT_TRUE(clock_sync_utc_to_device(&c, U0 + 15 * S, 60 * S, &dev));
    TEST_ASSERT_EQUAL_UINT64(55 * S + 15 * S, dev);
    TEST_ASSERT_FALSE(clock_sync_utc_to_device(&c, U0 - 1, 60 * S, &dev)); /* before it */
    /* A point not after the current one is refused and changes nothing. */
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_BAD_VALUE, set(&c, 55 * S, U0, 1000, 60 * S));
    TEST_ASSERT_EQUAL_INT(PROTO_ERR_BAD_VALUE, set(&c, 54 * S, U0 - S, 1000, 60 * S));
    TEST_ASSERT_EQUAL_UINT32(8000, c.anchor.unc_us);
    TEST_ASSERT_EQUAL_UINT64(55 * S, c.anchor.device_us);
    /* Exactly the budget is accepted, but with the slack it is never fresh. */
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, 56 * S, U0 + S, CLOCK_BUDGET_US, 60 * S));
    TEST_ASSERT_FALSE(clock_sync_fresh(&c, 60 * S));
    /* A caller's `now` before the mapping point counts as age 0. */
    TEST_ASSERT_EQUAL_UINT64(CLOCK_BUDGET_US, clock_sync_error_us(&c, 1 * S));
}

static void test_single_set_uses_the_crystal_bound(void)
{
    clock_sync_t c;
    clock_sync_init(&c);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, 100 * S, U0, 0, 100 * S));
    TEST_ASSERT_EQUAL_INT32(0, clock_sync_drift_ppb(&c));
    /* error = 50 ppm x age; fresh while error + slack <= 20 ms:
     * age <= 399.819999 s. */
    TEST_ASSERT_TRUE(clock_sync_fresh(&c, 100 * S + 399819999ull));
    TEST_ASSERT_FALSE(clock_sync_fresh(&c, 100 * S + 399820000ull));
    TEST_ASSERT_EQUAL_UINT64(19990, clock_sync_error_us(&c, 100 * S + 399819999ull));
    /* With 8 ms of uncertainty the window shrinks to 239.82 s. */
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, 101 * S, U0 + S, 8000, 101 * S));
    TEST_ASSERT_TRUE(clock_sync_fresh(&c, 101 * S + 239819999ull));
    TEST_ASSERT_FALSE(clock_sync_fresh(&c, 101 * S + 239820000ull));
}

/* The host re-syncs every `period` for `duration`, its measurements off by
 * up to `unc` (alternating sign: the worst case for a drift estimate), then
 * stops. While the device calls the mapping fresh, scheduling by UTC must be
 * within ±20 ms of the truth; and it must go stale eventually. Returns the
 * fresh time after the last TIME_SET. */
static uint64_t run_worst_case(int64_t ppb, uint32_t unc, uint64_t period, uint64_t duration,
                               bool always_fresh)
{
    clock_sync_t c;
    clock_sync_init(&c);
    const uint64_t t0 = 10 * S;
    uint64_t last = t0;
    int sign = 1;
    for (uint64_t t = t0; t <= t0 + duration; t += period) {
        uint64_t utc = true_utc(t, ppb) + (uint64_t)(int64_t)(sign * (int64_t)unc);
        sign = -sign;
        TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, t, utc, unc, t + 50000));
        TEST_ASSERT_EQUAL_UINT32(0, c.restarts);
        last = t;
        /* Check every second until the next TIME_SET. */
        TEST_ASSERT_TRUE(clock_sync_fresh(&c, t));
        for (uint64_t u = t; u < t + period; u += S) {
            bool fresh = clock_sync_fresh(&c, u);
            TEST_ASSERT_TRUE(fresh || !always_fresh);
            bool ok;
            uint64_t err = conversion_error(&c, u, ppb, &ok);
            TEST_ASSERT_TRUE(fresh || !ok);
            if (ok) {
                TEST_ASSERT_TRUE_MESSAGE(err <= CLOCK_BUDGET_US, "over 20 ms while re-syncing");
            }
        }
    }
    /* The host stops: fresh until the predicted error reaches the budget. */
    uint64_t u = last;
    for (; u < last + 24 * 3600 * S; u += S / 10) {
        if (!clock_sync_fresh(&c, u)) {
            break;
        }
        TEST_ASSERT_TRUE(clock_sync_error_us(&c, u) + CLOCK_SLACK_US <= CLOCK_BUDGET_US);
        bool ok;
        uint64_t err = conversion_error(&c, u, ppb, &ok);
        if (ok) {
            TEST_ASSERT_TRUE_MESSAGE(err <= CLOCK_BUDGET_US, "over 20 ms while fresh");
        }
    }
    bool ok;
    (void)conversion_error(&c, u, ppb, &ok);
    TEST_ASSERT_FALSE(ok);
    return u - last;
}

static void test_worst_case_crystal_stays_within_budget(void)
{
    /* One TIME_SET, ±50 ppm: about 400 s minus the uncertainty. */
    uint64_t w = run_worst_case(50000, 5000, 60 * S, 0, true);
    TEST_ASSERT_TRUE(w >= 299 * S && w <= 300 * S);
    w = run_worst_case(-50000, 5000, 60 * S, 0, true);
    TEST_ASSERT_TRUE(w >= 299 * S && w <= 300 * S);
    /* Re-syncs every 60 s for an hour: the drift is learnt and the window
     * after the last one grows well past the old fixed 10 minutes. */
    w = run_worst_case(50000, 5000, 60 * S, 3600 * S, true);
    TEST_ASSERT_TRUE(w > 1800 * S);
    w = run_worst_case(-50000, 5000, 60 * S, 3600 * S, true);
    TEST_ASSERT_TRUE(w > 1800 * S);
    w = run_worst_case(0, 8000, 60 * S, 1800 * S, true);
    TEST_ASSERT_TRUE(w > 600 * S);
    /* Infrequent re-syncs with nearly the largest uncertainty: fresh only
     * part of the time, but never wrong while fresh. Three hours also
     * exercises the long-baseline arithmetic. */
    (void)run_worst_case(37000, 19000, 300 * S, 3 * 3600 * S, false);
}

static void test_drift_estimate_converges(void)
{
    clock_sync_t c;
    clock_sync_init(&c);
    const int64_t ppb = 37000;
    int sign = 1;
    for (uint64_t t = 10 * S; t <= 3610 * S; t += 60 * S) {
        uint64_t utc = true_utc(t, ppb) + (uint64_t)(int64_t)(sign * 2000);
        sign = -sign;
        TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, t, utc, 2000, t));
        /* The true drift is always inside the interval. */
        TEST_ASSERT_TRUE(c.drift_lo_ppb <= ppb && ppb <= c.drift_hi_ppb);
    }
    /* After an hour: (2 + 2 ms) / 3600 s = 1.1 ppm either side. */
    TEST_ASSERT_INT32_WITHIN(1200, ppb, clock_sync_drift_ppb(&c));
    TEST_ASSERT_TRUE((c.drift_hi_ppb - c.drift_lo_ppb) / 2 <= 1200);
}

static void test_inconsistent_set_restarts_the_estimate(void)
{
    clock_sync_t c;
    clock_sync_init(&c);
    for (uint64_t t = 10 * S; t <= 1210 * S; t += 60 * S) {
        TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, t, true_utc(t, 20000), 1000, t));
    }
    TEST_ASSERT_INT32_WITHIN(2000, 20000, clock_sync_drift_ppb(&c));
    /* The host's UTC steps by a second: impossible for a ±50 ppm crystal.
     * The host is the authority, so the device takes the new point but
     * forgets the drift it learnt. */
    uint64_t t = 1270 * S;
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, t, true_utc(t, 20000) + S, 1000, t));
    TEST_ASSERT_EQUAL_UINT32(1, c.restarts);
    TEST_ASSERT_EQUAL_INT32(0, clock_sync_drift_ppb(&c));
    TEST_ASSERT_EQUAL_INT32(-CLOCK_DRIFT_MAX_PPB, c.drift_lo_ppb);
    TEST_ASSERT_EQUAL_INT32(CLOCK_DRIFT_MAX_PPB, c.drift_hi_ppb);
    TEST_ASSERT_EQUAL_UINT64(t, c.base.device_us);
    uint64_t dev;
    TEST_ASSERT_TRUE(clock_sync_utc_to_device(&c, true_utc(t, 20000) + S, t, &dev));
    TEST_ASSERT_EQUAL_UINT64(t, dev);
}

static void test_drift_past_the_crystal_limit_restarts(void)
{
    /* Exact points at +50 ppm pin the drift to the top of the range; a point
     * within the wander allowance of the anchor but implying more than
     * 50 ppm over the whole baseline is inconsistent. */
    clock_sync_t c;
    clock_sync_init(&c);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, 10 * S, true_utc(10 * S, 50000), 0, 10 * S));
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, 610 * S, true_utc(610 * S, 50000), 0, 610 * S));
    TEST_ASSERT_INT32_WITHIN(2, 50000, c.drift_lo_ppb); /* rounding margin */
    TEST_ASSERT_EQUAL_INT32(50000, c.drift_hi_ppb);
    TEST_ASSERT_EQUAL_UINT32(0, c.restarts);
    /* 600 s later, 1 ppm more: 600 us off, inside the 2 ppm wander bound
     * (1200 us) from the anchor. */
    uint64_t utc = true_utc(610 * S, 50000) + 600 * S + 600 * 50 + 600;
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, 1210 * S, utc, 0, 1210 * S));
    TEST_ASSERT_EQUAL_UINT32(1, c.restarts);
    /* The same at -50 ppm. */
    clock_sync_init(&c);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, 10 * S, true_utc(10 * S, -50000), 0, 10 * S));
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, 610 * S, true_utc(610 * S, -50000), 0, 610 * S));
    utc = true_utc(610 * S, -50000) + 600 * S - 600 * 50 - 600;
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, 1210 * S, utc, 0, 1210 * S));
    TEST_ASSERT_EQUAL_UINT32(1, c.restarts);
}

static void test_far_future_target_is_refused(void)
{
    clock_sync_t c;
    clock_sync_init(&c);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, 10 * S, U0, 0, 10 * S));
    uint64_t dev;
    /* Fresh now, but a start 500 s ahead is past the window. */
    TEST_ASSERT_TRUE(clock_sync_fresh(&c, 10 * S));
    TEST_ASSERT_TRUE(clock_sync_utc_to_device(&c, U0 + 300 * S, 10 * S, &dev));
    TEST_ASSERT_FALSE(clock_sync_utc_to_device(&c, U0 + 500 * S, 10 * S, &dev));
    /* A target already past is judged at `now`. */
    TEST_ASSERT_TRUE(clock_sync_utc_to_device(&c, U0 + 1 * S, 200 * S, &dev));
    TEST_ASSERT_EQUAL_UINT64(11 * S, dev);
    TEST_ASSERT_FALSE(clock_sync_utc_to_device(&c, U0 + 1 * S, 500 * S, &dev));
    /* Absurd targets don't overflow. */
    TEST_ASSERT_FALSE(clock_sync_utc_to_device(&c, UINT64_MAX, 10 * S, &dev));
}

static void test_large_times(void)
{
    /* Device time far beyond any real uptime and UTC near the top of u64,
     * wrapping past zero: the arithmetic is modular and never overflows. */
    clock_sync_t c;
    clock_sync_init(&c);
    const uint64_t d0 = 1ull << 62;
    const uint64_t u0 = UINT64_MAX - 30 * S;
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, d0, u0, 1000, d0));
    const uint64_t d1 = d0 + 120 * S;
    const uint64_t u1 = u0 + 120 * S + 120 * 10; /* +10 ppm, wraps past 0 */
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, d1, u1, 1000, d1));
    TEST_ASSERT_EQUAL_UINT32(0, c.restarts);
    TEST_ASSERT_INT32_WITHIN(17000, 10000, clock_sync_drift_ppb(&c));
    uint64_t dev;
    TEST_ASSERT_TRUE(clock_sync_utc_to_device(&c, u1 + 10 * S, d1, &dev));
    TEST_ASSERT_UINT64_WITHIN(1000, d1 + 10 * S, dev);
    TEST_ASSERT_TRUE(clock_sync_fresh(&c, d1 + 10 * S));
    /* Device time at the very top. */
    clock_sync_init(&c);
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, UINT64_MAX - S, U0, 0, UINT64_MAX - S));
    TEST_ASSERT_EQUAL_INT(PROTO_OK, set(&c, UINT64_MAX, U0 + S, 0, UINT64_MAX));
    TEST_ASSERT_TRUE(clock_sync_fresh(&c, UINT64_MAX));
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_resp_echoes_and_timestamps);
    RUN_TEST(test_set_validation);
    RUN_TEST(test_single_set_uses_the_crystal_bound);
    RUN_TEST(test_worst_case_crystal_stays_within_budget);
    RUN_TEST(test_drift_estimate_converges);
    RUN_TEST(test_inconsistent_set_restarts_the_estimate);
    RUN_TEST(test_drift_past_the_crystal_limit_restarts);
    RUN_TEST(test_far_future_target_is_refused);
    RUN_TEST(test_large_times);
    return UNITY_END();
}
