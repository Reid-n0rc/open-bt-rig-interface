/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Radio USB port in Bluetooth mode (#43). See radio_usb.h.
 *
 * Tasks:
 *   usb_lib    the USB Host Library's events (hubs included).
 *   usb_client a host client that opens every new device to read its
 *              descriptors and keeps it open until it goes, so it hears
 *              DEV_GONE; both are posted to the app task.
 *   usb_serial the worker: opens, closes and configures ports 1-4, sets
 *              their RTS/DTR, and drains their TX buffers.
 * The esp-usb CDC-ACM driver runs its own task and calls data_cb with the
 * radio's bytes.
 */
#include "radio_usb.h"

#include <inttypes.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <string.h>

#include "esp_intr_alloc.h"
#include "esp_log.h"
#include "events.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/stream_buffer.h"
#include "freertos/task.h"
#include "proto.h"
#include "usb/cdc_acm_host.h"
#include "usb/usb_host.h"
#include "usb/vcp_ch34x.h"
#include "usb/vcp_cp210x.h"
#include "usb/vcp_ftdi.h"
#include "watched_task.h"

static const char *TAG = "radio_usb";

_Static_assert(sizeof(usb_radio_desc_t) <= EVT_DATA_MAX, "a device summary fits one event");

/* SERIAL_OPEN / SERIAL_SET wait this long for the worker. A USB control
 * transfer can take up to 5 s to time out; the app task must not. */
#define OPEN_WAIT_MS 300u
#define TX_BUF 512u   /* per port, like the SERIAL jack's UART ring buffer */
#define TX_CHUNK 64u  /* one full-speed bulk packet */
#define TX_TIMEOUT_MS 50u
#define TX_MAX_RETRIES 5u     /* absorb transient bulk-OUT NAK stalls (~360 ms) */
#define TX_RETRY_DELAY_MS 10u /* backoff between retries; wakes immediately on PTT/close */
#define MAX_DEVICES USB_RADIO_MAX_DEVICES

_Static_assert(TX_TIMEOUT_MS <= WATCHED_TASK_WAIT_MS,
               "USB bulk TX timeout must not exceed WATCHED_TASK_WAIT_MS");
_Static_assert(TX_RETRY_DELAY_MS <= WATCHED_TASK_WAIT_MS,
               "USB TX retry backoff must not exceed WATCHED_TASK_WAIT_MS");

/* Per-port coalesced RTS/DTR request: bit 8 marks a pending update, bits 0-1
 * hold DTR/RTS. Latest-wins so PTT-off overwrites stale assertions and never
 * blocks app_main. */
#define LINES_PENDING_BIT 0x100u
#define LINES_VALUE_MASK 0x03u

/* USB Audio Class bInterfaceProtocol: UAC 1.0 is 0x00; UAC 2.0 is 0x20
 * (not supported by esp-usb, REQ-AUD-002). */
#define USB_AUDIO_PROTO_UAC1 0x00u

/* FTDI SIO_SET_MODEM_CTRL: request 1, wValue = mask << 8 | state, bit 0 DTR,
 * bit 1 RTS (Linux ftdi_sio.h, facts only; THIRD_PARTY.md). esp-usb's FTDI
 * driver sends request 2 with other values, so the lines are set here. */
#define FTDI_REQ_MODEM_CTRL 0x01u
#define FTDI_MODEM_MASK_DTR_RTS 0x0300u

static const usb_radio_t *s_map;

/* --- Worker --- */

typedef struct {
    uint8_t port;
    bool was_open;
    uint32_t seq; /* matches its open_result_t */
    uint32_t gen; /* per-port generation: skips opens cancelled by timeout/close */
    usb_radio_port_t where;
    hal_uart_cfg_t cfg;
} open_cmd_t;

typedef struct {
    uint32_t seq;
    int rc;
    bool open;
} open_result_t;

/* Worker-owned, except:
 *   `open`      the app task's view (set on open result, cleared on close);
 *   `gone`      set by the CDC driver's task on disconnect;
 *   `gen`       bumped by app_main on open/close to invalidate stale opens;
 *   `lines_req` coalesced latest-wins RTS/DTR update from app_main. */
typedef struct {
    cdc_acm_dev_hdl_t hdl;
    uint8_t dev, chip, interface;
    StreamBufferHandle_t tx;
    uint8_t tx_buf[TX_CHUNK];
    size_t tx_len;
    uint8_t tx_retries;
    bool tx_retry_wait;
    TickType_t tx_retry_start;
    bool tx_stalled;
    atomic_bool open, gone;
    _Atomic uint32_t gen;
    _Atomic uint32_t lines_req;
} port_t;

static port_t s_port[USB_RADIO_PORTS + 1];
static _Atomic uint32_t s_close_mask; /* bit `port` set when app_main requests close */
static atomic_bool s_open_in_flight;  /* worker is processing an open_cmd_t */
static QueueHandle_t s_open_q;        /* depth-1 open_cmd_t */
static QueueHandle_t s_open_result;   /* depth-1 open_result_t */
static TaskHandle_t s_serial_task;
static uint32_t s_open_seq; /* app task only */

static bool data_cb(const uint8_t *data, size_t len, void *arg)
{
    (void)evt_post(EVT_SERIAL_RX, (uint8_t)(uintptr_t)arg, data, len);
    return true;
}

static void event_cb(const cdc_acm_host_dev_event_data_t *event, void *arg)
{
    uint8_t port = (uint8_t)(uintptr_t)arg;
    if (event->type == CDC_ACM_HOST_DEVICE_DISCONNECTED) {
        /* The handle is closed by the worker when the app closes the port,
         * after usb_client posts the detach. */
        atomic_store_explicit(&s_port[port].gone, true, memory_order_release);
    }
}

static esp_err_t lines_apply(const port_t *p, uint8_t lines)
{
    bool dtr = (lines & 0x01u) != 0, rts = (lines & 0x02u) != 0;
    if (p->chip == USB_CHIP_FTDI) {
        uint16_t v = (uint16_t)(FTDI_MODEM_MASK_DTR_RTS | (dtr ? 0x01u : 0u) | (rts ? 0x02u : 0u));
        return cdc_acm_host_send_custom_request(
            p->hdl, USB_BM_REQUEST_TYPE_TYPE_VENDOR | USB_BM_REQUEST_TYPE_DIR_OUT,
            FTDI_REQ_MODEM_CTRL, v, (uint16_t)(p->interface + 1u), 0, NULL);
    }
    /* CP210x SET_MHS, CH34x MODEM_OUT, CDC SET_CONTROL_LINE_STATE. */
    return cdc_acm_host_set_control_line_state(p->hdl, dtr, rts);
}

static esp_err_t line_coding_apply(const port_t *p, const hal_uart_cfg_t *cfg)
{
    cdc_acm_line_coding_t lc = {
        .dwDTERate = cfg->baud,
        .bCharFormat = cfg->stop_bits, /* 0 one, 1 one and a half, 2 two: as CDC */
        .bParityType = cfg->parity,    /* 0 none, 1 odd, 2 even, 3 mark, 4 space: as CDC */
        .bDataBits = cfg->data_bits,
    };
    return cdc_acm_host_line_coding_set(p->hdl, &lc);
}

static void tx_state_reset(port_t *p)
{
    p->tx_len = 0;
    p->tx_retries = 0;
    p->tx_retry_wait = false;
    p->tx_stalled = false;
    xStreamBufferReset(p->tx); /* unsent bytes are discarded (§7.2) */
}

static void port_close(uint8_t port)
{
    port_t *p = &s_port[port];
    if (p->hdl) {
        if (!atomic_load_explicit(&p->gone, memory_order_acquire)) {
            (void)lines_apply(p, 0); /* closing deasserts RTS and DTR (SPEC §7.2) */
        }
        (void)cdc_acm_host_close(p->hdl);
        p->hdl = NULL;
    }
    p->dev = USB_RADIO_NO_DEVICE;
    tx_state_reset(p);
}

static int port_open(const open_cmd_t *c)
{
    port_t *p = &s_port[c->port];
    if (p->hdl && p->dev == c->where.dev && p->chip == c->where.chip &&
        p->interface == c->where.interface &&
        !atomic_load_explicit(&p->gone, memory_order_acquire)) {
        /* SERIAL_SET on an open port: new line settings (REQ-CAT-004). */
        return line_coding_apply(p, &c->cfg) == ESP_OK ? PROTO_OK : PROTO_ERR_UNSUPPORTED;
    }
    if (c->was_open) {
        /* app_main still views this port as open (and may call
         * radio_usb_serial_write() concurrently if this open timed out), so
         * avoid port_close()/xStreamBufferReset(p->tx) here; detach will close
         * the port via radio_usb_serial_close(). */
        return PROTO_ERR_UNSUPPORTED;
    }
    port_close(c->port);
    atomic_store_explicit(&p->gone, false, memory_order_release);

    cdc_acm_host_device_config_t dc = {
        .connection_timeout_ms = 100, /* it has enumerated already */
        .out_buffer_size = TX_CHUNK,
        .in_buffer_size = 0, /* the IN endpoint's packet size */
        .event_cb = event_cb,
        .data_cb = data_cb,
        .user_arg = (void *)(uintptr_t)c->port,
    };
    const usb_radio_port_t *w = &c->where;
    esp_err_t err;
    switch (w->chip) {
    case USB_CHIP_CP210X:
        err = cp210x_vcp_open(w->pid, w->interface, &dc, &p->hdl);
        break;
    case USB_CHIP_FTDI:
        err = ftdi_vcp_open(w->pid, w->interface, &dc, &p->hdl);
        break;
    case USB_CHIP_CH34X:
        err = ch34x_vcp_open(w->pid, w->interface, &dc, &p->hdl);
        break;
    case USB_CHIP_CDC_ACM: {
        cdc_acm_host_open_config_t oc = {
            .vid = w->vid,
            .pid = w->pid,
            .interface_idx = w->interface,
            .dev_addr = w->dev, /* the device handle is its USB address */
            .connection_timeout_ms = dc.connection_timeout_ms,
            .out_buffer_size = dc.out_buffer_size,
            .in_buffer_size = dc.in_buffer_size,
            .event_cb = dc.event_cb,
            .data_cb = dc.data_cb,
            .user_arg = dc.user_arg,
        };
        err = cdc_acm_host_open_v2(&oc, &p->hdl);
        break;
    }
    default:
        err = ESP_ERR_NOT_SUPPORTED;
        break;
    }
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "port %u: open failed: %s", c->port, esp_err_to_name(err));
        p->hdl = NULL;
        return PROTO_ERR_UNSUPPORTED;
    }
    p->dev = w->dev;
    p->chip = w->chip;
    p->interface = w->interface;
    /* RTS and DTR inactive on open, whatever the chip did (ADR-0003 §8):
     * the PTT controller drives them from here on. */
    if (lines_apply(p, 0) != ESP_OK || line_coding_apply(p, &c->cfg) != ESP_OK) {
        ESP_LOGW(TAG, "port %u: setup failed", c->port);
        port_close(c->port);
        return PROTO_ERR_UNSUPPORTED;
    }
    tx_state_reset(p);
    ESP_LOGI(TAG, "port %u: chip %u %04x:%04x interface %u at %" PRIu32 " baud", c->port,
             w->chip, w->vid, w->pid, w->interface, c->cfg.baud);
    return PROTO_OK;
}

static bool has_close_or_ptt_off(void)
{
    if (atomic_load_explicit(&s_close_mask, memory_order_acquire) != 0u) {
        return true;
    }
    for (uint8_t port = 1; port <= USB_RADIO_PORTS; port++) {
        uint32_t req = atomic_load_explicit(&s_port[port].lines_req, memory_order_acquire);
        if ((req & LINES_PENDING_BIT) && (req & LINES_VALUE_MASK) == 0u) {
            return true;
        }
    }
    return false;
}

static bool has_urgent_work(void)
{
    if (atomic_load_explicit(&s_close_mask, memory_order_acquire) != 0u) {
        return true;
    }
    for (uint8_t port = 1; port <= USB_RADIO_PORTS; port++) {
        if (atomic_load_explicit(&s_port[port].lines_req, memory_order_acquire) != 0u) {
            return true;
        }
    }
    return false;
}

static void service_close_and_ptt_off(void)
{
    while (has_close_or_ptt_off()) {
        /* Deassert PTT (lines == 0) on open ports first so a PTT-off is never
         * queued behind closing another port. */
        for (uint8_t port = 1; port <= USB_RADIO_PORTS; port++) {
            port_t *p = &s_port[port];
            uint32_t req = atomic_load_explicit(&p->lines_req, memory_order_acquire);
            if ((req & LINES_PENDING_BIT) && (req & LINES_VALUE_MASK) == 0u) {
                if (atomic_compare_exchange_strong_explicit(&p->lines_req, &req, 0u,
                                                            memory_order_acq_rel,
                                                            memory_order_acquire)) {
                    if (p->hdl && !atomic_load_explicit(&p->gone, memory_order_acquire)) {
                        esp_err_t err = lines_apply(p, 0u);
                        if (err != ESP_OK) {
                            ESP_LOGW(TAG, "port %u: PTT-off (RTS/DTR=0) failed: %s", port,
                                     esp_err_to_name(err));
                        }
                        watched_task_feed();
                    }
                }
            }
        }
        uint32_t close_mask = atomic_exchange_explicit(&s_close_mask, 0u, memory_order_acq_rel);
        for (uint8_t port = 1; port <= USB_RADIO_PORTS; port++) {
            if (close_mask & ((uint32_t)1u << port)) {
                port_close(port);
                watched_task_feed();
            }
        }
    }
}

static void service_urgent(void)
{
    /* Close requests and PTT-off (lines == 0) always take highest priority. */
    service_close_and_ptt_off();

    /* One coalesced pass for any remaining line assertions, preempting
     * immediately if a close or PTT-off arrives between ports. */
    for (uint8_t port = 1; port <= USB_RADIO_PORTS; port++) {
        if (has_close_or_ptt_off()) {
            service_close_and_ptt_off();
        }
        port_t *p = &s_port[port];
        uint32_t req = atomic_exchange_explicit(&p->lines_req, 0u, memory_order_acq_rel);
        if (!(req & LINES_PENDING_BIT)) {
            continue;
        }
        uint8_t lines = (uint8_t)(req & LINES_VALUE_MASK);
        if (lines != 0u &&
            (atomic_load_explicit(&s_close_mask, memory_order_acquire) & ((uint32_t)1u << port))) {
            continue; /* close arrived concurrently; don't assert lines */
        }
        if (p->hdl && !atomic_load_explicit(&p->gone, memory_order_acquire)) {
            esp_err_t err = lines_apply(p, lines);
            if (err != ESP_OK) {
                ESP_LOGW(TAG, "port %u: RTS/DTR (0x%02x) not set: %s", port, lines,
                         esp_err_to_name(err));
            }
            watched_task_feed();
        }
    }

    service_close_and_ptt_off();
}

static void handle_open(const open_cmd_t *c)
{
    port_t *p = &s_port[c->port];
    int rc = PROTO_ERR_BUSY;
    bool is_open = p->hdl != NULL;

    if (c->gen == atomic_load_explicit(&p->gen, memory_order_acquire)) {
        rc = port_open(c);
        /* If app_main timed out and closed this port while port_open() ran,
         * undo the freshly opened handle before publishing completion. */
        if (!c->was_open && p->hdl &&
            c->gen != atomic_load_explicit(&p->gen, memory_order_acquire)) {
            port_close(c->port);
        }
        is_open = p->hdl != NULL;
    }

    /* Clear s_open_in_flight before writing s_open_result so app_main sees it
     * clear as soon as it receives the matching result. */
    atomic_store_explicit(&s_open_in_flight, false, memory_order_release);
    open_result_t r = {.seq = c->seq, .rc = rc, .open = is_open};
    (void)xQueueOverwrite(s_open_result, &r);
}

typedef enum {
    TX_WORK_IDLE = 0,
    TX_WORK_BACKOFF = 1,
    TX_WORK_READY = 2,
} tx_work_t;

static tx_work_t drain_tx(void)
{
    tx_work_t work = TX_WORK_IDLE;
    for (uint8_t port = 1; port <= USB_RADIO_PORTS; port++) {
        if (has_urgent_work() || uxQueueMessagesWaiting(s_open_q) > 0) {
            return TX_WORK_READY;
        }
        port_t *p = &s_port[port];
        if (!p->hdl || atomic_load_explicit(&p->gone, memory_order_acquire)) {
            continue;
        }
        if (p->tx_retry_wait) {
            if ((TickType_t)(xTaskGetTickCount() - p->tx_retry_start) <
                pdMS_TO_TICKS(TX_RETRY_DELAY_MS)) {
                if (work < TX_WORK_BACKOFF) {
                    work = TX_WORK_BACKOFF;
                }
                continue;
            }
            p->tx_retry_wait = false;
        }
        if (p->tx_len == 0) {
            p->tx_len = xStreamBufferReceive(p->tx, p->tx_buf, sizeof(p->tx_buf), 0);
            p->tx_retries = 0;
        }
        if (p->tx_len == 0) {
            continue;
        }
        esp_err_t err = cdc_acm_host_data_tx_blocking(p->hdl, p->tx_buf, p->tx_len, TX_TIMEOUT_MS);
        watched_task_feed();
        if (err == ESP_OK) {
            p->tx_len = 0;
            p->tx_retries = 0;
            if (p->tx_stalled) {
                p->tx_stalled = false;
                ESP_LOGI(TAG, "port %u: TX recovered", port);
            }
            if (xStreamBufferBytesAvailable(p->tx) > 0) {
                work = TX_WORK_READY;
            }
        } else if (err == ESP_ERR_TIMEOUT) {
            p->tx_retries++;
            if (p->tx_retries <= TX_MAX_RETRIES) {
                /* Retain chunk for retry; back off briefly without blocking
                 * PTT-off/close or other healthy ports. */
                p->tx_retry_wait = true;
                p->tx_retry_start = xTaskGetTickCount();
                if (work < TX_WORK_BACKOFF) {
                    work = TX_WORK_BACKOFF;
                }
            } else {
                size_t dropped = p->tx_len;
                p->tx_len = 0;
                p->tx_retries = 0;
                if (!p->tx_stalled) {
                    p->tx_stalled = true;
                    ESP_LOGW(TAG, "port %u: TX stalled after %u retries, dropping %u bytes", port,
                             (unsigned)TX_MAX_RETRIES, (unsigned)dropped);
                }
                if (xStreamBufferBytesAvailable(p->tx) > 0) {
                    p->tx_retry_wait = true;
                    p->tx_retry_start = xTaskGetTickCount();
                    if (work < TX_WORK_BACKOFF) {
                        work = TX_WORK_BACKOFF;
                    }
                }
            }
        } else {
            ESP_LOGW(TAG, "port %u: TX error %s, dropping %u bytes", port, esp_err_to_name(err),
                     (unsigned)p->tx_len);
            p->tx_len = 0;
            p->tx_retries = 0;
            if (xStreamBufferBytesAvailable(p->tx) > 0) {
                p->tx_retry_wait = true;
                p->tx_retry_start = xTaskGetTickCount();
                if (work < TX_WORK_BACKOFF) {
                    work = TX_WORK_BACKOFF;
                }
            }
        }
    }
    return work;
}

static void serial_task(void *arg)
{
    (void)arg;
    for (;;) {
        /* Feed at loop top and between service passes. Idle waits are bounded
         * to WATCHED_TASK_WAIT_MS; if a radio USB control transfer hangs longer
         * than CONFIG_ESP_TASK_WDT_TIMEOUT_S inside usb_host_cdc_acm's 5 s
         * timeout, the TWDT intentionally resets the chip with PTT off. */
        watched_task_feed();
        service_urgent();

        open_cmd_t c;
        if (xQueueReceive(s_open_q, &c, 0) == pdTRUE) {
            watched_task_feed();
            handle_open(&c);
            watched_task_feed();
            service_urgent();
        }

        tx_work_t tx = drain_tx();
        watched_task_feed();
        if (tx == TX_WORK_READY || has_urgent_work() || uxQueueMessagesWaiting(s_open_q) > 0) {
            continue;
        }
        uint32_t wait_ms = tx == TX_WORK_BACKOFF ? TX_RETRY_DELAY_MS : WATCHED_TASK_WAIT_MS;
        if (wait_ms > WATCHED_TASK_WAIT_MS) {
            wait_ms = WATCHED_TASK_WAIT_MS;
        }
        (void)ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(wait_ms));
    }
}

/* --- App-task side (hal.h) --- */

int radio_usb_serial_open(uint8_t port, const hal_uart_cfg_t *cfg)
{
    const usb_radio_port_t *w = s_map ? usb_radio_port(s_map, port) : NULL;
    if (!w || !s_open_q || !s_serial_task) {
        return PROTO_ERR_UNSUPPORTED;
    }
    /* Don't stack another OPEN_WAIT_MS block on app_main while the worker is
     * still stuck inside a previous timed-out USB open/setup transfer. */
    if (atomic_load_explicit(&s_open_in_flight, memory_order_acquire)) {
        return PROTO_ERR_BUSY;
    }
    port_t *p = &s_port[port];
    bool was_open = atomic_load_explicit(&p->open, memory_order_relaxed);
    uint32_t gen = atomic_load_explicit(&p->gen, memory_order_relaxed) + 1u;
    atomic_store_explicit(&p->gen, gen, memory_order_release);

    open_cmd_t c = {
        .port = port,
        .was_open = was_open,
        .seq = ++s_open_seq,
        .gen = gen,
        .where = *w,
        .cfg = *cfg,
    };
    atomic_store_explicit(&s_open_in_flight, true, memory_order_release);
    (void)xQueueOverwrite(s_open_q, &c);
    xTaskNotifyGive(s_serial_task);

    TickType_t start = xTaskGetTickCount();
    TickType_t wait_ticks = pdMS_TO_TICKS(OPEN_WAIT_MS);
    for (;;) {
        TickType_t elapsed = xTaskGetTickCount() - start;
        if (elapsed >= wait_ticks) {
            break;
        }
        open_result_t r;
        if (xQueueReceive(s_open_result, &r, wait_ticks - elapsed) != pdTRUE) {
            break;
        }
        if (r.seq == c.seq) {
            atomic_store_explicit(&p->open, r.open, memory_order_release);
            return r.rc;
        }
    }

    /* Timed out: cancel the open. If the port was not already open, request a
     * close so a late open in the worker is undone immediately. */
    if (!was_open) {
        radio_usb_serial_close(port);
    } else {
        uint32_t cancel_gen = atomic_load_explicit(&p->gen, memory_order_relaxed) + 1u;
        atomic_store_explicit(&p->gen, cancel_gen, memory_order_release);
    }
    return PROTO_ERR_BUSY;
}

void radio_usb_serial_close(uint8_t port)
{
    if (port < 1 || port > USB_RADIO_PORTS || !s_serial_task) {
        return;
    }
    port_t *p = &s_port[port];
    atomic_store_explicit(&p->open, false, memory_order_release);
    /* Cancel any queued line assertion; port_close() deasserts RTS/DTR. */
    atomic_store_explicit(&p->lines_req, 0u, memory_order_release);
    uint32_t gen = atomic_load_explicit(&p->gen, memory_order_relaxed) + 1u;
    atomic_store_explicit(&p->gen, gen, memory_order_release);
    atomic_fetch_or_explicit(&s_close_mask, (uint32_t)1u << port, memory_order_release);
    xTaskNotifyGive(s_serial_task);
}

size_t radio_usb_serial_write(uint8_t port, const uint8_t *data, size_t len)
{
    if (port < 1 || port > USB_RADIO_PORTS || !s_serial_task ||
        !atomic_load_explicit(&s_port[port].open, memory_order_acquire)) {
        return 0;
    }
    /* What fits now; the app keeps the rest and offers it again (§7.4). */
    size_t n = xStreamBufferSend(s_port[port].tx, data, len, 0);
    if (n > 0) {
        xTaskNotifyGive(s_serial_task);
    }
    return n;
}

void radio_usb_lines_set(uint8_t port, uint8_t lines)
{
    if (port < 1 || port > USB_RADIO_PORTS || !s_serial_task) {
        return;
    }
    /* Coalesced latest-wins update; never blocks app_main (SPEC §8.5). */
    uint32_t req = LINES_PENDING_BIT | ((uint32_t)lines & LINES_VALUE_MASK);
    atomic_store_explicit(&s_port[port].lines_req, req, memory_order_release);
    xTaskNotifyGive(s_serial_task);
}

/* --- USB host and devices --- */

static usb_host_client_handle_t s_client;
static struct {
    uint8_t addr;
    usb_device_handle_t hdl;
} s_dev[MAX_DEVICES];
static uint8_t s_new[MAX_DEVICES]; /* addresses waiting to be opened */
static size_t s_new_n;
static usb_device_handle_t s_gone[MAX_DEVICES];
static size_t s_gone_n;

static void post_until_queued(evt_type_t type, uint8_t dev, const void *data, size_t len)
{
    /* Attach and detach must reach the app, or a port outlives its chip.
     * Feed TWDT while waiting for queue space under heavy CAT RX bursts so
     * usb_client does not trip a false-positive reset; app_main is itself
     * TWDT-watched, so a genuinely stuck consumer still triggers a reset. */
    while (!evt_post(type, dev, data, len)) {
        watched_task_feed();
        vTaskDelay(pdMS_TO_TICKS(5));
    }
}

static void client_cb(const usb_host_client_event_msg_t *msg, void *arg)
{
    (void)arg;
    if (msg->event == USB_HOST_CLIENT_EVENT_NEW_DEV && s_new_n < MAX_DEVICES) {
        s_new[s_new_n++] = msg->new_dev.address;
    } else if (msg->event == USB_HOST_CLIENT_EVENT_DEV_GONE && s_gone_n < MAX_DEVICES) {
        s_gone[s_gone_n++] = msg->dev_gone.dev_hdl;
    }
}

static void device_new(uint8_t addr)
{
    int slot = -1;
    for (int i = 0; i < MAX_DEVICES; i++) {
        if (!s_dev[i].hdl) {
            slot = i;
            break;
        }
    }
    usb_device_handle_t hdl;
    if (slot < 0 || usb_host_device_open(s_client, addr, &hdl) != ESP_OK) {
        ESP_LOGW(TAG, "device %u: not opened", addr);
        return;
    }
    const usb_device_desc_t *dd;
    const usb_config_desc_t *cd;
    if (usb_host_get_device_descriptor(hdl, &dd) != ESP_OK ||
        usb_host_get_active_config_descriptor(hdl, &cd) != ESP_OK) {
        (void)usb_host_device_close(s_client, hdl);
        return;
    }
    if (dd->bDeviceClass == USB_CLASS_HUB) {
        /* The radio's own hub: the hub driver handles it, its devices
         * enumerate on their own. */
        (void)usb_host_device_close(s_client, hdl);
        return;
    }
    usb_radio_desc_t d = {.vid = dd->idVendor, .pid = dd->idProduct};
    int offset = 0;
    const usb_standard_desc_t *cur = (const usb_standard_desc_t *)cd;
    while ((cur = usb_parse_next_descriptor_of_type(cur, cd->wTotalLength,
                                                    USB_B_DESCRIPTOR_TYPE_INTERFACE, &offset))) {
        const usb_intf_desc_t *i = (const usb_intf_desc_t *)cur;
        if (i->bAlternateSetting != 0) {
            continue;
        }
        if (i->bInterfaceClass == USB_RADIO_CLASS_AUDIO &&
            i->bInterfaceSubClass == USB_RADIO_SUBCLASS_AUDIO_STREAMING &&
            i->bInterfaceProtocol != USB_AUDIO_PROTO_UAC1) {
            ESP_LOGW(TAG, "device %u: ignoring non-UAC1 audio interface %u (proto 0x%02x)", addr,
                     i->bInterfaceNumber, i->bInterfaceProtocol);
            continue;
        }
        if (d.n_ifaces >= USB_RADIO_MAX_IFACES) {
            continue;
        }
        d.iface[d.n_ifaces++] = (usb_radio_iface_t){i->bInterfaceNumber, i->bInterfaceClass,
                                                     i->bInterfaceSubClass,
                                                     i->bInterfaceProtocol};
    }
    s_dev[slot].addr = addr;
    s_dev[slot].hdl = hdl;
    ESP_LOGI(TAG, "device %u: %04x:%04x, %u interfaces", addr, d.vid, d.pid, d.n_ifaces);
    post_until_queued(EVT_RADIO_USB_ATTACH, addr, &d, sizeof(d));
}

static void device_gone(usb_device_handle_t hdl)
{
    for (int i = 0; i < MAX_DEVICES; i++) {
        if (s_dev[i].hdl == hdl) {
            uint8_t addr = s_dev[i].addr;
            (void)usb_host_device_close(s_client, hdl);
            s_dev[i].hdl = NULL;
            s_dev[i].addr = 0;
            ESP_LOGI(TAG, "device %u: gone", addr);
            post_until_queued(EVT_RADIO_USB_DETACH, addr, NULL, 0);
            return;
        }
    }
}

static void client_task(void *arg)
{
    (void)arg;
    usb_host_client_config_t cfg = {
        .is_synchronous = false,
        .max_num_event_msg = 8,
        .async = {.client_event_callback = client_cb, .callback_arg = NULL},
    };
    ESP_ERROR_CHECK(usb_host_client_register(&cfg, &s_client));
    watched_task_feed();
    for (;;) {
        esp_err_t err =
            usb_host_client_handle_events(s_client, pdMS_TO_TICKS(WATCHED_TASK_WAIT_MS));
        if (err != ESP_OK && err != ESP_ERR_TIMEOUT) {
            ESP_LOGW(TAG, "usb_host_client_handle_events: %s", esp_err_to_name(err));
            vTaskDelay(pdMS_TO_TICKS(10));
        }
        for (size_t i = 0; i < s_gone_n; i++) {
            device_gone(s_gone[i]);
            watched_task_feed();
        }
        s_gone_n = 0;
        for (size_t i = 0; i < s_new_n; i++) {
            device_new(s_new[i]);
            watched_task_feed();
        }
        s_new_n = 0;
        watched_task_feed();
    }
}

static void usb_lib_task(void *arg)
{
    TaskHandle_t starter = (TaskHandle_t)arg;
    usb_host_config_t hc = {
        .skip_phy_setup = false,
        .intr_flags = ESP_INTR_FLAG_LOWMED,
    };
    ESP_ERROR_CHECK(usb_host_install(&hc));
    watched_task_feed();
    xTaskNotifyGive(starter);
    for (;;) {
        uint32_t flags = 0;
        esp_err_t err = usb_host_lib_handle_events(pdMS_TO_TICKS(WATCHED_TASK_WAIT_MS), &flags);
        if (err == ESP_OK) {
            if (flags & USB_HOST_LIB_EVENT_FLAGS_NO_CLIENTS) {
                (void)usb_host_device_free_all();
            }
        } else if (err != ESP_ERR_TIMEOUT) {
            ESP_LOGW(TAG, "usb_host_lib_handle_events: %s", esp_err_to_name(err));
            vTaskDelay(pdMS_TO_TICKS(10));
        }
        watched_task_feed();
    }
}

esp_err_t radio_usb_start(const usb_radio_t *map)
{
    s_map = map;
    for (uint8_t port = 1; port <= USB_RADIO_PORTS; port++) {
        s_port[port].tx = xStreamBufferCreate(TX_BUF, 1);
        if (!s_port[port].tx) {
            return ESP_ERR_NO_MEM;
        }
    }
    s_open_result = xQueueCreate(1, sizeof(open_result_t));
    s_open_q = xQueueCreate(1, sizeof(open_cmd_t));
    if (!s_open_q || !s_open_result) {
        return ESP_ERR_NO_MEM;
    }
    if (watched_task_create(WTASK_USB_LIB, usb_lib_task, xTaskGetCurrentTaskHandle(), NULL) !=
        pdPASS) {
        return ESP_ERR_NO_MEM;
    }
    /* Wait up to 2 s in WATCHED_TASK_WAIT_MS slices for usb_lib_task to finish
     * usb_host_install(), feeding app_main's TWDT on each timeout. Because
     * usb_lib_task subscribes in watched_trampoline() before usb_host_install(),
     * a hung install still trips TWDT. */
    bool usb_ready = false;
    for (unsigned attempt = 0; attempt < 4u; attempt++) {
        if (ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(WATCHED_TASK_WAIT_MS)) > 0u) {
            usb_ready = true;
            break;
        }
        watched_task_feed();
    }
    if (!usb_ready) {
        ESP_LOGE(TAG, "usb_lib_task did not signal ready within %u ms",
                 4u * (unsigned)WATCHED_TASK_WAIT_MS);
        return ESP_ERR_TIMEOUT;
    }
    watched_task_feed();
    esp_err_t err = cdc_acm_host_install(NULL);
    if (err != ESP_OK) {
        return err;
    }
    if (watched_task_create(WTASK_USB_SERIAL, serial_task, NULL, &s_serial_task) != pdPASS ||
        watched_task_create(WTASK_USB_CLIENT, client_task, NULL, NULL) != pdPASS) {
        return ESP_ERR_NO_MEM;
    }
    return ESP_OK;
}
