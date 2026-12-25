/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Task Watchdog Timer (TWDT) task registry and trampoline.
 */
#ifndef WATCHED_TASK_ALLOW_RAW_CREATE
#define WATCHED_TASK_ALLOW_RAW_CREATE
#endif

#include "watched_task.h"

#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdlib.h>

#include "board_pins.h"
#include "esp_attr.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_task_wdt.h"
#include "hal/gpio_ll.h"
#include "soc/gpio_struct.h"

#if !CONFIG_ESP_TASK_WDT_EN || !CONFIG_ESP_TASK_WDT_INIT || !CONFIG_ESP_TASK_WDT_PANIC
#error "TWDT must be enabled at startup and configured to panic (reset) on timeout"
#endif

static const char *TAG = "watched_task";

/* Positional order must match watched_task_id_t so omitting an entry fails the
 * _Static_assert below rather than silently zero-filling a hole. */
const watched_task_spec_t k_watched_tasks[] = {
    /* WTASK_APP */        {"main", CONFIG_ESP_MAIN_TASK_STACK_SIZE, tskIDLE_PRIORITY + 1u},
    /* WTASK_BUTTON */     {"button", 2048u, 2u},
    /* WTASK_UART_RX */    {"uart_rx", 3072u, 5u},
    /* WTASK_USB_LIB */    {"usb_lib", 4096u, 10u},
    /* WTASK_USB_SERIAL */ {"usb_serial", 4096u, 6u},
    /* WTASK_USB_CLIENT */ {"usb_client", 4096u, 5u},
};

_Static_assert(sizeof(k_watched_tasks) / sizeof(k_watched_tasks[0]) == WTASK_COUNT,
               "k_watched_tasks must have one entry per watched_task_id_t");

typedef struct {
    watched_task_id_t id;
    TaskFunction_t fn;
    void *arg;
    atomic_bool in_use;
} watched_slot_t;

static watched_slot_t s_slots[WTASK_COUNT];
static _Atomic uint32_t s_subscribed_mask = 0u;

/* Override ESP-IDF's weak TWDT ISR hook so PTT closure deasserts immediately
 * inside the timeout interrupt before the 50-150 ms panic backtrace prints.
 * Placed in IRAM with a direct register write (zero flash access, zero locks,
 * zero logging). */
void IRAM_ATTR esp_task_wdt_isr_user_handler(void)
{
    gpio_ll_set_level(&GPIO, BOARD_PTT_GPIO, 0);
}

void watched_task_subscribe_self(watched_task_id_t id)
{
    configASSERT((unsigned)id < (unsigned)WTASK_COUNT);
    esp_err_t st = esp_task_wdt_status(NULL);
    if (st == ESP_ERR_NOT_FOUND) {
        ESP_ERROR_CHECK(esp_task_wdt_add(NULL));
    } else if (st != ESP_OK) {
        ESP_ERROR_CHECK(st);
    }
    atomic_fetch_or_explicit(&s_subscribed_mask, 1u << (unsigned)id, memory_order_release);
}

void watched_task_feed(void)
{
    ESP_ERROR_CHECK(esp_task_wdt_reset());
}

static void watched_trampoline(void *arg)
{
    watched_slot_t *slot = (watched_slot_t *)arg;
    watched_task_id_t id = slot->id;
    TaskFunction_t fn = slot->fn;
    void *fn_arg = slot->arg;

    watched_task_subscribe_self(id);
    fn(fn_arg);

    /* Long-lived tasks must never return; fail-safe reset leaves PTT off. */
    ESP_LOGE(TAG, "watched task '%s' exited unexpectedly; resetting", k_watched_tasks[id].name);
    abort();
}

BaseType_t watched_task_create(watched_task_id_t id, TaskFunction_t fn, void *arg,
                               TaskHandle_t *out_handle)
{
    if ((unsigned)id >= (unsigned)WTASK_COUNT || id == WTASK_APP || fn == NULL) {
        return pdFAIL;
    }
    const watched_task_spec_t *spec = &k_watched_tasks[id];
    if (spec->name == NULL || spec->stack_bytes == 0u) {
        return pdFAIL;
    }
    watched_slot_t *slot = &s_slots[id];
    if (atomic_exchange_explicit(&slot->in_use, true, memory_order_acq_rel)) {
        return pdFAIL;
    }
    slot->id = id;
    slot->fn = fn;
    slot->arg = arg;

    BaseType_t rc = xTaskCreate(watched_trampoline, spec->name, spec->stack_bytes, slot,
                                spec->priority, out_handle);
    if (rc != pdPASS) {
        atomic_store_explicit(&slot->in_use, false, memory_order_release);
    }
    return rc;
}

uint32_t watched_task_subscribed_mask(void)
{
    return atomic_load_explicit(&s_subscribed_mask, memory_order_acquire);
}
