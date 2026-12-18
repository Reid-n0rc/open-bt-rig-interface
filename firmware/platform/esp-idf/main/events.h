/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Events from the Bluetooth host task and drivers to the app task. One
 * queue keeps stream bytes and link events in order, and only the app task
 * touches the app state.
 */
#ifndef EVENTS_H
#define EVENTS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define EVT_DATA_MAX 244u /* ATT_MTU 247 - 3 */

typedef enum {
    EVT_RX,               /* stream bytes from a transport */
    EVT_TRANSPORT_CLOSED, /* link lost, unsubscribed, ... */
    EVT_BOND_ADDED,       /* a new BLE bond was stored */
    EVT_PAIR_BUTTON,      /* the pairing button was pressed */
    EVT_SERIAL_RX,        /* bytes from the radio on a serial port */
    EVT_RADIO_USB_ATTACH, /* a device on the radio USB port: transport = its address,
                             data = its usb_radio_desc_t (#43) */
    EVT_RADIO_USB_DETACH, /* that device went away: transport = its address */
    EVT_CTRL_WAKE,        /* wake poke for the undroppable control-event bitmask */
} evt_type_t;

/* Control-event bits: coalesced in an atomic bitmask so link-loss and bond
 * transitions can never be dropped even if the stream queue is full. */
#define CTRL_EVT_TRANSPORT_CLOSED (1u << 0) /* GATT transport closed / unsubscribed */
#define CTRL_EVT_BOND_ADDED       (1u << 1) /* new BLE bond persisted */

typedef struct {
    uint8_t type;      /* evt_type_t */
    uint8_t transport; /* HAL_TRANSPORT_*, the serial port or the USB address */
    uint16_t len;
    uint32_t gen;      /* transport session generation (used for GATT EVT_RX) */
    uint8_t data[EVT_DATA_MAX];
} evt_t;

/* Posts an event; copies up to EVT_DATA_MAX bytes per event (longer data is
 * split). Returns false if the queue is full (the bytes are lost and counted
 * as a frame error by the receiver when the frame fails its CRC). */
bool evt_post(evt_type_t type, uint8_t transport, const uint8_t *data, size_t len);

/* Like evt_post(), tagging each queued chunk with a transport session
 * generation so stale chunks from a closed/unsubscribed link can be dropped. */
bool evt_post_gen(evt_type_t type, uint8_t transport, uint32_t gen, const uint8_t *data,
                  size_t len);

/* Atomically sets CTRL_EVT_* bits and pokes the app task without blocking.
 * Control events are never dropped even if the stream queue is full. */
void evt_post_ctrl(uint32_t mask);

/* Atomically reads and clears all pending CTRL_EVT_* bits. */
uint32_t evt_take_ctrl(void);

#endif /* EVENTS_H */
