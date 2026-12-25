/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * hal.h on ESP-IDF v6.0.3 (ESP32-S3): GPIO, UART, I2S, esp_timer and NVS.
 * The Bluetooth parts (transport, link status, TX power) are in ble.c and
 * the status LED in status_led.c.
 */
#include <string.h>

#include "board_pins.h"
#include "driver/gpio.h"
#include "driver/i2s_std.h"
#include "driver/uart.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "events.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "hal.h"
#include "hal_esp.h"
#include "nvs.h"
#include "proto.h"
#include "radio_usb.h"
#include "watched_task.h"

static const char *TAG = "hal";

#define BUTTON_POLL_MS 50u
#define UART_IDLE_DELAY_MS 20u

_Static_assert(BUTTON_POLL_MS <= WATCHED_TASK_WAIT_MS,
               "button poll interval must not exceed WATCHED_TASK_WAIT_MS");
_Static_assert(UART_IDLE_DELAY_MS <= WATCHED_TASK_WAIT_MS,
               "UART idle delay must not exceed WATCHED_TASK_WAIT_MS");

/* --- Time --- */

uint64_t hal_time_us(void)
{
    return (uint64_t)esp_timer_get_time();
}

/* --- PTT --- */

void hal_esp_ptt_init(void)
{
    /* Low first, then output: the pin never goes high on the way. */
    gpio_set_level(BOARD_PTT_GPIO, 0);
    gpio_config_t io = {
        .pin_bit_mask = 1ull << BOARD_PTT_GPIO,
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_ENABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&io));
    gpio_set_level(BOARD_PTT_GPIO, 0);
}

void hal_ptt_closure_set(bool on)
{
    gpio_set_level(BOARD_PTT_GPIO, on ? 1 : 0);
}

void hal_radio_lines_set(uint8_t port, uint8_t lines)
{
    radio_usb_lines_set(port, lines); /* the radio's USB-serial chip (#43) */
}

/* --- Pairing button --- */

static void button_task(void *arg)
{
    (void)arg;
    int last = 1;
    for (;;) {
        int level = gpio_get_level(BOARD_PAIR_BUTTON_GPIO);
        if (level == 0 && last == 1) {
            (void)evt_post(EVT_PAIR_BUTTON, 0, NULL, 0);
        }
        last = level;
        watched_task_feed();
        vTaskDelay(pdMS_TO_TICKS(BUTTON_POLL_MS));
    }
}

void hal_esp_button_init(void)
{
    gpio_config_t io = {
        .pin_bit_mask = 1ull << BOARD_PAIR_BUTTON_GPIO,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&io));
    ESP_ERROR_CHECK(watched_task_create(WTASK_BUTTON, button_task, NULL, NULL) == pdPASS
                        ? ESP_OK
                        : ESP_ERR_NO_MEM);
}

/* --- SERIAL-jack UART (port 0) --- */

/* The driver is installed while port 0 is open and deleted when it closes,
 * which discards bytes still in its TX ring buffer (SPEC §7.2): a command
 * the host queued must not reach the radio after the session ended. The
 * lock keeps the RX task out of the driver while it is installed or deleted;
 * reads, writes, open and close otherwise run in their own tasks as before
 * (writes, open and close all in the app task). */
static bool s_uart_installed;
static SemaphoreHandle_t s_uart_lock;

static void uart_rx_task(void *arg)
{
    (void)arg;
    static uint8_t buf[EVT_DATA_MAX];
    for (;;) {
        int n = 0;
        bool installed = false;
        bool got_lock = xSemaphoreTake(s_uart_lock, pdMS_TO_TICKS(WATCHED_TASK_WAIT_MS)) == pdTRUE;
        if (got_lock) {
            installed = s_uart_installed;
            if (installed) {
                /* Reads return after a 1 ms gap; the app batches into frames (SPEC §7.3). */
                n = uart_read_bytes(BOARD_SERIAL_UART, buf, sizeof(buf), pdMS_TO_TICKS(1));
            }
            xSemaphoreGive(s_uart_lock);
        } else {
            ESP_LOGW(TAG, "uart_rx: lock wait timed out");
        }
        if (n > 0) {
            (void)evt_post(EVT_SERIAL_RX, 0, buf, (size_t)n);
        } else if (got_lock && !installed) {
            vTaskDelay(pdMS_TO_TICKS(UART_IDLE_DELAY_MS));
        } else if (n < 0) {
            vTaskDelay(pdMS_TO_TICKS(1)); /* a driver error: don't spin */
        }
        if (got_lock) {
            watched_task_feed();
        }
    }
}

void hal_esp_serial_init(void)
{
    s_uart_lock = xSemaphoreCreateMutex();
    configASSERT(s_uart_lock);
    ESP_ERROR_CHECK(watched_task_create(WTASK_UART_RX, uart_rx_task, NULL, NULL) == pdPASS
                        ? ESP_OK
                        : ESP_ERR_NO_MEM);
}

int hal_serial_open(uint8_t port, const hal_uart_cfg_t *cfg)
{
    if (port != 0) {
        return radio_usb_serial_open(port, cfg); /* radio USB-serial (#43) */
    }
    uart_config_t u = {
        .baud_rate = (int)cfg->baud,
        .data_bits = cfg->data_bits == 7 ? UART_DATA_7_BITS : UART_DATA_8_BITS,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    switch (cfg->parity) {
    case 0: u.parity = UART_PARITY_DISABLE; break;
    case 1: u.parity = UART_PARITY_ODD; break;
    case 2: u.parity = UART_PARITY_EVEN; break;
    default: return PROTO_ERR_UNSUPPORTED; /* mark/space: not in the ESP32-S3 UART */
    }
    switch (cfg->stop_bits) {
    case 0: u.stop_bits = UART_STOP_BITS_1; break;
    case 1: u.stop_bits = UART_STOP_BITS_1_5; break;
    default: u.stop_bits = UART_STOP_BITS_2; break;
    }
    int rc = PROTO_OK;
    /* uart_rx_task holds s_uart_lock for at most ~1 ms (uart_read_bytes with a
     * 1 ms timeout). This unbounded wait is an intentional TWDT tripwire: if
     * uart_rx_task ever stalls while holding the mutex, blocking app_main
     * forces a fail-safe TWDT reset rather than corrupting UART driver state. */
    xSemaphoreTake(s_uart_lock, portMAX_DELAY);
    if (!s_uart_installed) {
        if (uart_driver_install(BOARD_SERIAL_UART, 1024, 1024, 0, NULL, 0) == ESP_OK) {
            s_uart_installed = true;
        } else {
            rc = PROTO_ERR_INTERNAL;
        }
    }
    if (rc == PROTO_OK &&
        (uart_param_config(BOARD_SERIAL_UART, &u) != ESP_OK ||
         uart_set_pin(BOARD_SERIAL_UART, BOARD_SERIAL_TX_GPIO, BOARD_SERIAL_RX_GPIO,
                      UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE) != ESP_OK)) {
        rc = PROTO_ERR_INTERNAL;
    }
    xSemaphoreGive(s_uart_lock);
    return rc;
}

void hal_serial_close(uint8_t port)
{
    if (port != 0) {
        radio_usb_serial_close(port);
        return;
    }
    /* uart_rx_task holds s_uart_lock for at most ~1 ms (uart_read_bytes with a
     * 1 ms timeout). This unbounded wait is an intentional TWDT tripwire: if
     * uart_rx_task ever stalls while holding the mutex, blocking app_main
     * forces a fail-safe TWDT reset rather than deleting the UART driver out
     * from under it. */
    xSemaphoreTake(s_uart_lock, portMAX_DELAY);
    if (s_uart_installed) {
        /* Deleting the driver discards both ring buffers (SPEC §7.2). */
        (void)uart_driver_delete(BOARD_SERIAL_UART);
        s_uart_installed = false;
    }
    xSemaphoreGive(s_uart_lock);
}

size_t hal_serial_write(uint8_t port, const uint8_t *data, size_t len)
{
    if (port != 0) {
        return radio_usb_serial_write(port, data, len);
    }
    if (!s_uart_installed) {
        return 0;
    }
    /* Only what fits in the driver's TX ring buffer, so this never blocks;
     * the rest stays queued in the app and is offered again (SPEC §7.4). */
    size_t room = 0;
    if (uart_get_tx_buffer_free_size(BOARD_SERIAL_UART, &room) != ESP_OK || room == 0) {
        return 0;
    }
    size_t n = len < room ? len : room;
    int w = uart_write_bytes(BOARD_SERIAL_UART, (const char *)data, n);
    return w > 0 ? (size_t)w : 0;
}

void hal_serial_jack_mode(uint8_t mode)
{
    /* The mode switches are on the custom board (#9, #15). Changing them must
     * never assert PTT; the dev kit has none. */
    ESP_LOGI(TAG, "SERIAL-jack mode %u (no switches on the dev kit)", mode);
}

/* --- Audio (I2S), hooks for #16 --- */

static i2s_chan_handle_t s_i2s_tx, s_i2s_rx;

int hal_audio_open(uint32_t sample_rate_hz)
{
    if (s_i2s_tx) {
        return PROTO_ERR_BUSY;
    }
    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_AUTO, I2S_ROLE_MASTER);
    if (i2s_new_channel(&chan, &s_i2s_tx, &s_i2s_rx) != ESP_OK) {
        return PROTO_ERR_INTERNAL;
    }
    i2s_std_config_t std = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(sample_rate_hz),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg =
            {
                .mclk = I2S_GPIO_UNUSED,
                .bclk = BOARD_I2S_BCLK_GPIO,
                .ws = BOARD_I2S_WS_GPIO,
                .dout = BOARD_I2S_DOUT_GPIO,
                .din = BOARD_I2S_DIN_GPIO,
            },
    };
    if (i2s_channel_init_std_mode(s_i2s_tx, &std) != ESP_OK ||
        i2s_channel_init_std_mode(s_i2s_rx, &std) != ESP_OK) {
        hal_audio_close();
        return PROTO_ERR_INTERNAL;
    }
    return PROTO_OK;
}

void hal_audio_close(void)
{
    if (s_i2s_tx) {
        (void)i2s_del_channel(s_i2s_tx);
        s_i2s_tx = NULL;
    }
    if (s_i2s_rx) {
        (void)i2s_del_channel(s_i2s_rx);
        s_i2s_rx = NULL;
    }
}

/* --- Configuration storage (NVS) --- */

#define NVS_NS "rig"
#define NVS_KEY_CFG "cfg"

size_t hal_config_load(uint8_t *buf, size_t cap)
{
    nvs_handle_t h;
    if (nvs_open(NVS_NS, NVS_READONLY, &h) != ESP_OK) {
        return 0;
    }
    size_t len = cap;
    esp_err_t err = nvs_get_blob(h, NVS_KEY_CFG, buf, &len);
    nvs_close(h);
    return err == ESP_OK ? len : 0;
}

int hal_config_save(const uint8_t *buf, size_t len)
{
    nvs_handle_t h;
    if (nvs_open(NVS_NS, NVS_READWRITE, &h) != ESP_OK) {
        return -1;
    }
    esp_err_t err = nvs_set_blob(h, NVS_KEY_CFG, buf, len);
    if (err == ESP_OK) {
        err = nvs_commit(h);
    }
    nvs_close(h);
    return err == ESP_OK ? 0 : -1;
}

/* --- Secure storage: hooks for #64 (encrypted NVS, flash encryption) --- */

int hal_secure_get(const char *key, uint8_t *buf, size_t cap, size_t *len)
{
    (void)key;
    (void)buf;
    (void)cap;
    *len = 0;
    return -1;
}

int hal_secure_set(const char *key, const uint8_t *buf, size_t len)
{
    (void)key;
    (void)buf;
    (void)len;
    return -1;
}

int hal_secure_erase_all(void)
{
    return -1;
}

/* --- Region jumper (#128): selects the BLE TX power cap (ble_power.h) --- */

#ifdef BOARD_REGION_JUMPER_GPIO
#include "esp_rom_sys.h"

/* A strapping pin's level at reset selects a boot mode (datasheet §3). */
_Static_assert(BOARD_REGION_JUMPER_GPIO != 0 && BOARD_REGION_JUMPER_GPIO != 3 &&
                   BOARD_REGION_JUMPER_GPIO != 45 && BOARD_REGION_JUMPER_GPIO != 46,
               "board_pins.h: the region jumper must not be on a strapping pin");
_Static_assert(BOARD_REGION_JUMPER_US_LEVEL == 0 || BOARD_REGION_JUMPER_US_LEVEL == 1,
               "board_pins.h: BOARD_REGION_JUMPER_US_LEVEL must be 0 or 1");

/* Read once at boot (app_init). The internal pull goes toward EU, so an open
 * jumper reads EU; only a fitted US jumper selects the higher cap. */
hal_region_t hal_region_jumper(void)
{
    gpio_config_t io = {
        .pin_bit_mask = 1ull << BOARD_REGION_JUMPER_GPIO,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = BOARD_REGION_JUMPER_US_LEVEL ? GPIO_PULLUP_DISABLE : GPIO_PULLUP_ENABLE,
        .pull_down_en = BOARD_REGION_JUMPER_US_LEVEL ? GPIO_PULLDOWN_ENABLE : GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    if (gpio_config(&io) != ESP_OK) {
        ESP_LOGW(TAG, "region jumper unreadable: EU cap");
        return HAL_REGION_ABSENT;
    }
    esp_rom_delay_us(100); /* let the pull settle */
    bool us = gpio_get_level(BOARD_REGION_JUMPER_GPIO) == BOARD_REGION_JUMPER_US_LEVEL;
    ESP_LOGI(TAG, "region jumper: %s", us ? "US" : "EU");
    return us ? HAL_REGION_US : HAL_REGION_EU;
}
#else
hal_region_t hal_region_jumper(void)
{
    return HAL_REGION_ABSENT; /* no jumper on this board (dev kit): EU cap */
}
#endif
