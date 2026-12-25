/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Task Watchdog Timer (TWDT) registry and wrapper for every long-lived task in
 * main/. Every long-lived task has an ID in watched_task_id_t, subscribes to
 * the TWDT before entering its event loop, and bounds every blocking wait to
 * WATCHED_TASK_WAIT_MS so idle tasks feed well inside the TWDT timeout.
 *
 * Force-included into every main/ translation unit via -include in
 * main/CMakeLists.txt: unless WATCHED_TASK_ALLOW_RAW_CREATE is defined (only
 * on watched_task.c), raw FreeRTOS task, pthread, FreeRTOS timer, and
 * esp_timer creation calls are poisoned at compile time.
 */
#ifndef WATCHED_TASK_H
#define WATCHED_TASK_H

#include <pthread.h>
#include <stdint.h>

#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/timers.h"
#include "sdkconfig.h"

/* Maximum blocking wait for any watched task's event loop so idle tasks feed
 * the TWDT well inside CONFIG_ESP_TASK_WDT_TIMEOUT_S. */
#define WATCHED_TASK_WAIT_MS 500u

_Static_assert(WATCHED_TASK_WAIT_MS <= 1000u,
               "WATCHED_TASK_WAIT_MS must be at most 1 s");
_Static_assert(WATCHED_TASK_WAIT_MS * 3u <= (unsigned)CONFIG_ESP_TASK_WDT_TIMEOUT_S * 1000u,
               "WATCHED_TASK_WAIT_MS must leave at least 3x margin inside TWDT timeout");

typedef enum {
    WTASK_APP = 0,
    WTASK_BUTTON,
    WTASK_UART_RX,
    WTASK_USB_LIB,
    WTASK_USB_SERIAL,
    WTASK_USB_CLIENT,
    WTASK_COUNT,
} watched_task_id_t;

_Static_assert(WTASK_COUNT <= 32, "watched_task_id_t bitmask must fit in uint32_t");

typedef struct {
    const char *name;
    uint32_t stack_bytes;
    UBaseType_t priority;
} watched_task_spec_t;

/* Authoritative task table (defined in watched_task.c, sized to WTASK_COUNT). */
extern const watched_task_spec_t k_watched_tasks[];

/* Subscribes the calling task to the TWDT (idempotent if already subscribed)
 * and sets its bit in the watched-task subscription mask. */
void watched_task_subscribe_self(watched_task_id_t id);

/* Feeds (resets) the TWDT for the calling task. Aborts if not subscribed. */
void watched_task_feed(void);

/* Spawns a long-lived task from k_watched_tasks[id] through a trampoline that
 * subscribes the new task to the TWDT before invoking fn(arg). Uses static
 * per-id slot storage (no heap allocation for wrapper state). */
BaseType_t watched_task_create(watched_task_id_t id, TaskFunction_t fn, void *arg,
                               TaskHandle_t *out_handle);

/* Bitmask of watched_task_id_t bits currently subscribed to the TWDT. */
uint32_t watched_task_subscribed_mask(void);

#ifndef WATCHED_TASK_ALLOW_RAW_CREATE
#pragma GCC poison xTaskCreate xTaskCreatePinnedToCore xTaskCreateStatic
#pragma GCC poison xTaskCreateStaticPinnedToCore xTaskCreateWithCaps
#pragma GCC poison xTaskCreatePinnedToCoreWithCaps xTaskCreateRestricted
#pragma GCC poison xTaskCreateRestrictedStatic xTaskCreateRestrictedPinnedToCore
#pragma GCC poison pthread_create xTimerCreate xTimerCreateStatic esp_timer_create
#endif

#endif /* WATCHED_TASK_H */
