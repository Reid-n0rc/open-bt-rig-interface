/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * ESP32-S3 firmware entry point. Order matters:
 *   1. PTT output low (already low from the bootloader hook; the board's
 *      pull-down covered the ROM boot).
 *   2. Why did we reset? A watchdog reset is reported to the next session.
 *   3. The app core, then the drivers and Bluetooth.
 * The app task owns the app state and feeds the task watchdog; the
 * watchdogs themselves are set in sdkconfig.defaults and never disabled.
 */
#include <inttypes.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>

#include "app.h"
#include "ble.h"
#include "board_pins.h"
#include "esp_app_desc.h"
#include "esp_idf_version.h"
#include "esp_log.h"
#include "esp_system.h"
#include "events.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "fw_version.h"
#include "hal_esp.h"
#include "nvs_flash.h"
#include "radio_usb.h"
#include "sdkconfig.h"
#include "status_led.h"
#include "watched_task.h"

/* The watchdogs must stay on and must reset the chip (maintainer decision,
 * 2026-09-25; SPEC §8.5). */
#if !CONFIG_ESP_TASK_WDT_EN || !CONFIG_ESP_TASK_WDT_INIT || !CONFIG_ESP_TASK_WDT_PANIC
#error "The task watchdog must be enabled at startup and must panic (reset) on timeout"
#endif
#if !CONFIG_ESP_TASK_WDT_CHECK_IDLE_TASK_CPU0 || !CONFIG_ESP_TASK_WDT_CHECK_IDLE_TASK_CPU1
#error "The task watchdog must monitor both CPU idle tasks"
#endif
#if !CONFIG_ESP_INT_WDT
#error "The interrupt watchdog must be enabled"
#endif
#if !CONFIG_BOOTLOADER_WDT_ENABLE
#error "The RTC watchdog must cover the boot"
#endif
#if CONFIG_ESP_TASK_WDT_TIMEOUT_S > 5
#error "Task watchdog timeout must be a few seconds at most"
#endif

_Static_assert(WTASK_COUNT == 6,
               "update main.c and docs when adding or removing a watched task");
#define APP_LOOP_WAIT_MS 10u
_Static_assert(APP_LOOP_WAIT_MS <= WATCHED_TASK_WAIT_MS,
               "app_main loop wait must not exceed WATCHED_TASK_WAIT_MS");

static const char *TAG = "main";

static const board_t s_board = {
    .variant = BOARD_VARIANT,
    .hw_revision = BOARD_HW_REVISION,
    .features = PROTO_F_CAT | PROTO_F_PTT_CLOSURE | PROTO_F_CLOCK_SYNC | PROTO_F_BLE_TX_POWER |
                PROTO_F_CONFIG_PERSIST | PROTO_F_PAIRING_WINDOW | PROTO_F_RADIO_USB_HOST,
    .serial_modes = 0x01, /* 3.3 V logic only on the dev kit */
    .serial_min_baud = 4800,
    .serial_max_baud = 115200,
    .cat_tx_buffer = 256,
    .ptt_outputs = 0x07, /* AUDIO-jack closure (a GPIO), RTS and DTR on a radio USB port */
    .pairing_triggers = BOARD_PAIR_POWER_ON | BOARD_PAIR_BUTTON,
    .max_bonds = CONFIG_BT_NIMBLE_MAX_BONDS,
    .max_wired_hosts = 0,          /* the wired-host store is #64 */
    .radio_port_isolation = false, /* the dev kit's USB OTG port: not isolated */
    .l2cap_psm = 0,
};

static app_t s_app;
static QueueHandle_t s_queue;
static _Atomic uint32_t s_ctrl_events = 0;

bool evt_post_gen(evt_type_t type, uint8_t transport, uint32_t gen, const uint8_t *data, size_t len)
{
    bool ok = true;
    do {
        evt_t e;
        size_t n = len < EVT_DATA_MAX ? len : EVT_DATA_MAX;
        e.type = (uint8_t)type;
        e.transport = transport;
        e.len = (uint16_t)n;
        e.gen = gen;
        if (n) {
            memcpy(e.data, data, n);
        }
        ok = xQueueSend(s_queue, &e, pdMS_TO_TICKS(20)) == pdTRUE && ok;
        data += n;
        len -= n;
    } while (len);
    return ok;
}

bool evt_post(evt_type_t type, uint8_t transport, const uint8_t *data, size_t len)
{
    return evt_post_gen(type, transport, 0u, data, len);
}

void evt_post_ctrl(uint32_t mask)
{
    if (!mask) {
        return;
    }
    atomic_fetch_or_explicit(&s_ctrl_events, mask, memory_order_release);
    if (s_queue != NULL) {
        /* Non-blocking wake poke at the front of the queue: if app_main is
         * blocked in xQueueReceive it wakes immediately; if the queue is full,
         * app_main is already awake and drains s_ctrl_events before handling
         * the next queued event. */
        evt_t wake = {.type = (uint8_t)EVT_CTRL_WAKE};
        (void)xQueueSendToFront(s_queue, &wake, 0);
    }
}

uint32_t evt_take_ctrl(void)
{
    return atomic_exchange_explicit(&s_ctrl_events, 0u, memory_order_acq_rel);
}

static app_reset_t reset_cause(void)
{
    switch (esp_reset_reason()) {
    case ESP_RST_POWERON:
    case ESP_RST_EXT:
    case ESP_RST_SW:
    case ESP_RST_USB:
    case ESP_RST_JTAG:
        return APP_RESET_POWER_ON;
    case ESP_RST_TASK_WDT:
    case ESP_RST_INT_WDT:
    case ESP_RST_WDT:
        return APP_RESET_WATCHDOG;
    case ESP_RST_BROWNOUT:
    case ESP_RST_PWR_GLITCH:
        return APP_RESET_BROWNOUT;
    case ESP_RST_PANIC:
    case ESP_RST_CPU_LOCKUP:
        return APP_RESET_PANIC;
    default:
        return APP_RESET_OTHER;
    }
}

static void drain_ctrl(void)
{
    uint32_t mask = evt_take_ctrl();
    if (!mask) {
        return;
    }
    uint64_t now = hal_time_us();
    if (mask & CTRL_EVT_TRANSPORT_CLOSED) {
        /* Drops PTT and tears down the GATT session immediately. */
        app_transport_closed(&s_app, HAL_TRANSPORT_GATT, now);
    }
    if (mask & CTRL_EVT_BOND_ADDED) {
        app_bond_added(&s_app);
        uint8_t info[PROTO_INFO_LEN];
        app_info(&s_app, info);
        ble_publish(info, app_pairing_open(&s_app));
    }
}

static void handle(const evt_t *e)
{
    uint64_t now = hal_time_us();
    switch (e->type) {
    case EVT_RX:
        if (e->transport == HAL_TRANSPORT_GATT && !ble_gatt_session_matches(e->gen)) {
            break; /* discard stale queued GATT chunks after disconnect/unsubscribe */
        }
        app_rx(&s_app, e->transport, e->data, e->len, now);
        break;
    case EVT_TRANSPORT_CLOSED:
        app_transport_closed(&s_app, e->transport, now);
        break;
    case EVT_BOND_ADDED:
        app_bond_added(&s_app);
        break;
    case EVT_PAIR_BUTTON:
        app_pairing_button(&s_app, now);
        ESP_LOGI(TAG, "pairing window open");
        break;
    case EVT_SERIAL_RX:
        app_cat_from_radio(&s_app, e->transport, e->data, e->len, now);
        break;
    case EVT_RADIO_USB_ATTACH: {
        usb_radio_desc_t d;
        memcpy(&d, e->data, sizeof(d));
        size_t n = app_radio_usb_attached(&s_app, e->transport, &d, now);
        ESP_LOGI(TAG, "radio USB device %u: %u serial port(s)", e->transport, (unsigned)n);
        break;
    }
    case EVT_RADIO_USB_DETACH:
        app_radio_usb_detached(&s_app, e->transport, now);
        break;
    case EVT_CTRL_WAKE:
        break; /* control bits already drained by drain_ctrl() */
    default:
        break;
    }
}

void app_main(void)
{
    hal_esp_ptt_init(); /* 1: PTT off before anything else */

    app_reset_t cause = reset_cause(); /* 2 */

    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    /* Subscribe app_main early so hangs during driver/USB/BLE startup also
     * trip the TWDT and reset the chip with PTT off. */
    watched_task_subscribe_self(WTASK_APP);
    watched_task_feed();

    s_queue = xQueueCreate(16, sizeof(evt_t));
    configASSERT(s_queue);

    /* 3: the core. It drives every PTT output off again and reports the
     * reset reason to the first session. */
    app_init(&s_app, &s_board, HAL_LINK_BLUETOOTH, app_boot_reason(cause), hal_time_us());

    const esp_app_desc_t *desc = esp_app_get_description();
    ESP_LOGI(TAG, "rig-interface firmware %s (fw %d.%d.%d, protocol %d.%d.%d, ESP-IDF %s)",
             desc->version, FW_VERSION_MAJOR, FW_VERSION_MINOR, FW_VERSION_PATCH,
             PROTO_VERSION_MAJOR, PROTO_VERSION_MINOR, PROTO_VERSION_PATCH, esp_get_idf_version());
    ESP_LOGI(TAG, "reset cause %d, PTT on GPIO%d", (int)cause, BOARD_PTT_GPIO);

    if (status_led_init() != ESP_OK) {
        ESP_LOGW(TAG, "status LED unavailable");
    }
    hal_esp_button_init();
    hal_esp_serial_init();
    /* The radio USB port (Bluetooth mode). Ports 1-4 are the app's table. */
    watched_task_feed();
    err = radio_usb_start(&s_app.radio_usb);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "radio USB host unavailable: %s", esp_err_to_name(err));
    }

    /* Verify every started long-lived task subscribed to the TWDT. Tasks
     * scheduled on CPU1 may still be entering watched_trampoline(), so poll
     * up to 500 ms before failing closed. */
    uint32_t expected_mask = (1u << WTASK_APP) | (1u << WTASK_BUTTON) | (1u << WTASK_UART_RX);
    if (err == ESP_OK) {
        expected_mask = (1u << WTASK_COUNT) - 1u;
    }
    uint32_t actual_mask = watched_task_subscribed_mask();
    for (unsigned waited_ms = 0u;
         (actual_mask & expected_mask) != expected_mask && waited_ms < 500u; waited_ms += 5u) {
        watched_task_feed();
        vTaskDelay(pdMS_TO_TICKS(5));
        actual_mask = watched_task_subscribed_mask();
    }
    if ((actual_mask & expected_mask) != expected_mask) {
        ESP_LOGE(TAG,
                 "watched tasks failed to subscribe to TWDT (expected 0x%02" PRIx32
                 ", actual 0x%02" PRIx32 "); resetting",
                 expected_mask, actual_mask);
        abort();
    }

    uint8_t info[PROTO_INFO_LEN];
    app_info(&s_app, info);
    ble_publish(info, app_pairing_open(&s_app));
    watched_task_feed();
    ESP_ERROR_CHECK(ble_start("Rig Interface"));

    /* The app task is this one: it must run at least every 50 ms for the PTT
     * timers, and it feeds the task watchdog alongside every other main/ task. */
    watched_task_feed();
    for (;;) {
        evt_t e;
        /* Wake by the CAT batch deadline (SPEC §7.3) or after APP_LOOP_WAIT_MS,
         * always capped at WATCHED_TASK_WAIT_MS so the TWDT is fed on time. */
        uint32_t wait_ms = APP_LOOP_WAIT_MS;
        uint64_t due = app_next_deadline_us(&s_app, hal_time_us());
        if (due != UINT64_MAX) {
            uint64_t t = hal_time_us();
            uint64_t left_ms = due > t ? (due - t + 999u) / 1000u : 0u;
            if (left_ms < wait_ms) {
                wait_ms = (uint32_t)left_ms;
            }
        }
        if (wait_ms > WATCHED_TASK_WAIT_MS) {
            wait_ms = WATCHED_TASK_WAIT_MS;
        }
        TickType_t wait = pdMS_TO_TICKS(wait_ms);
        if (xQueueReceive(s_queue, &e, wait) == pdTRUE) {
            drain_ctrl();
            handle(&e);
            while (xQueueReceive(s_queue, &e, 0) == pdTRUE) {
                drain_ctrl();
                handle(&e);
            }
        }
        drain_ctrl();
        uint64_t now = hal_time_us();
        app_tick(&s_app, now);
        hal_status_led_set(app_led(&s_app, now));
        app_info(&s_app, info);
        ble_publish(info, app_pairing_open(&s_app));
        watched_task_feed();
    }
}
