/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * The device core: sessions and message dispatch (SPEC §4). See app.h.
 */
#include "app.h"

#include <string.h>

#include "ble_power.h"
#include "fw_version.h"
#include "security.h"

#define US_PER_MS 1000u

static uint64_t ms(uint64_t us)
{
    return us / US_PER_MS;
}

/* --- Sending --- */

static void send_on(app_t *app, uint8_t transport, const proto_msg_t *m)
{
    uint8_t wire[PROTO_MAX_WIRE];
    /* Every message the app builds fits PROTO_MAX_WIRE, and it sends only
     * with a session; a HAL ignores transport 0 and an empty send anyway. */
    size_t n = proto_encode(m, wire, sizeof(wire));
    hal_transport_send(transport, wire, n);
    (void)app;
}

static void send(app_t *app, const proto_msg_t *m)
{
    send_on(app, app->active, m);
}

static void send_result_on(app_t *app, uint8_t transport, uint8_t type, uint8_t token,
                           uint8_t code)
{
    proto_msg_t m = {.type = PROTO_RESULT, .token = token};
    m.u.result.request_type = type;
    m.u.result.code = code;
    send_on(app, transport, &m);
}

/* The one reply to a request (SPEC §4.3): RESULT unless a specific reply was
 * sent. Token 0 gets no reply on success; errors are always reported. */
static void reply_result(app_t *app, uint8_t type, uint8_t token, int code)
{
    if (code == PROTO_OK && token == 0) {
        return;
    }
    send_result_on(app, app->active, type, token, (uint8_t)code);
}

static void send_ptt_status(app_t *app, uint8_t token, const ptt_status_t *st)
{
    proto_msg_t m = {.type = PROTO_PTT_STATUS, .token = token};
    m.u.ptt_status.state = st->state;
    m.u.ptt_status.sources = st->sources;
    m.u.ptt_status.reason = st->reason;
    m.u.ptt_status.remaining_s = st->remaining_s;
    send(app, &m);
}

/* --- PTT controller glue --- */

static void ptt_closure_cb(void *ctx, bool on)
{
    (void)ctx;
    hal_ptt_closure_set(on);
}

static void ptt_radio_lines_cb(void *ctx, uint8_t port, uint8_t lines)
{
    (void)ctx;
    hal_radio_lines_set(port, lines);
}

static bool reason_sticky(uint8_t reason)
{
    return reason == PTT_R_WATCHDOG || reason == PTT_R_FAULT || reason == PTT_R_MAX_TX;
}

/* PTT_STATUS notifications: on the session's transport, or kept until the
 * next session starts, so a watchdog reset reaches the next session (§8.5).
 * A later routine status doesn't hide a pending WATCHDOG, FAULT or MAX_TX. */
static void ptt_status_cb(void *ctx, const ptt_status_t *st)
{
    app_t *app = (app_t *)ctx;
    if (app->active) {
        send_ptt_status(app, 0, st);
        return;
    }
    if (!app->status_pending || !reason_sticky(app->pending.reason) || reason_sticky(st->reason)) {
        app->pending = *st;
        app->status_pending = true;
    }
}

static void ptt_sources_dropped_cb(void *ctx, uint8_t sources, uint8_t reason)
{
    /* A device-keyed tone sequence would be cancelled here (#17). */
    (void)ctx;
    (void)sources;
    (void)reason;
}

static void apply_ptt_config(app_t *app)
{
    ptt_config_t pc;
    cfg_to_ptt(&app->cfg, app->board, &pc);
    ptt_configure(&app->ptt, &pc, ms(app->now_us));
}

/* --- Sessions (SPEC §4.2, §8.7) --- */

static void session_end(app_t *app, uint8_t reason)
{
    if (!app->active) {
        return;
    }
    uint64_t now = ms(app->now_us);
    ptt_all_off(&app->ptt, reason, now); /* PTT off, every line BLOCKED */
    audio_session_end(&app->audio);      /* stop audio */
    cat_close_all(&app->cat, &app->ptt, now); /* close ports, forget credit */
    /* A tone sequence would be cancelled here (#17). Config and the UTC
     * mapping are kept. */
    proto_rx_reset(&app->rx[app->active]);
    app->active = 0;
    app->authorized = false;
    app->version_ok = false;
}

static void send_device_info_on(app_t *app, uint8_t transport, uint8_t token)
{
    proto_msg_t r = {.type = PROTO_DEVICE_INFO, .token = token};
    proto_device_info_t *d = &r.u.device_info;
    d->proto_major = PROTO_VERSION_MAJOR;
    d->proto_minor = PROTO_VERSION_MINOR;
    d->proto_patch = PROTO_VERSION_PATCH;
    d->fw_major = FW_VERSION_MAJOR;
    d->fw_minor = FW_VERSION_MINOR;
    d->fw_patch = FW_VERSION_PATCH;
    d->variant = app->board->variant;
    d->hw_revision = app->board->hw_revision;
    d->max_payload = PROTO_MAX_PAYLOAD;
    /* fw_version.cmake truncates the build string to PROTO_BUILD_MAX. */
    _Static_assert(sizeof(FW_VERSION_BUILD) - 1u <= PROTO_BUILD_MAX, "DEVICE_INFO.build too long");
    d->build.data = (const uint8_t *)FW_VERSION_BUILD;
    d->build.len = (uint16_t)(sizeof(FW_VERSION_BUILD) - 1u);
    send_on(app, transport, &r);
}

static void flush_status_pending(app_t *app)
{
    if (app->status_pending) {
        app->status_pending = false;
        send_ptt_status(app, 0, &app->pending);
    }
}

static uint16_t clamp_max_payload(uint16_t mp)
{
    if (mp < PROTO_MIN_PAYLOAD_LIMIT) {
        return PROTO_MIN_PAYLOAD_LIMIT;
    }
    if (mp > PROTO_MAX_PAYLOAD) {
        return PROTO_MAX_PAYLOAD;
    }
    return mp;
}

static void handle_hello(app_t *app, uint8_t transport, const proto_msg_t *m)
{
    const proto_hello_t *h = &m->u.hello;
    bool ver_ok;
    if (PROTO_VERSION_MAJOR == 0) {
        ver_ok = h->proto_major == 0 && h->proto_minor == PROTO_VERSION_MINOR;
    } else {
        ver_ok = h->proto_major == PROTO_VERSION_MAJOR;
    }
    /* A Bluetooth host is authorized by its bond (the BLE layer delivers RX
     * only from bonded, encrypted links); a wired host needs AUTH (§15.2). */
    bool preauth = transport == HAL_TRANSPORT_GATT || transport == HAL_TRANSPORT_L2CAP;
    uint16_t mp = clamp_max_payload(h->max_payload);

    /* Protect an active authorized session from takeover by an incompatible
     * version or an unauthenticated wired transport (§4.2, §15.2). Always
     * answer DEVICE_INFO on HELLO regardless of version (§4.2). */
    if (app->active && app->authorized) {
        if (!ver_ok) {
            if (transport == app->pending_transport) {
                app->pending_transport = 0;
            }
            send_device_info_on(app, transport, m->token);
            return;
        }
        if (transport != app->active && !preauth) {
            app->pending_transport = transport;
            app->pending_max_payload = mp;
            send_device_info_on(app, transport, m->token);
            return;
        }
    }

    app->pending_transport = 0;
    session_end(app, PTT_R_LINK_LOST); /* a new HELLO restarts the session */

    app->active = transport;
    app->authorized = preauth;
    app->version_ok = ver_ok;
    app->peer_max_payload = mp;
    app->frame_error_reported = false;

    send_device_info_on(app, transport, m->token);
    flush_status_pending(app);
}

/* --- CAPS (SPEC §5) --- */

static void send_caps_on(app_t *app, uint8_t transport, uint8_t token)
{
    const board_t *b = app->board;
    uint8_t buf[PROTO_MAX_PAYLOAD];
    size_t pos = 0;
    proto_tlv_t t;

    memset(&t, 0, sizeof(t));
    t.known = true;
    t.tag = PROTO_TLV_FEATURES;
    t.v.features.features = b->features & ~(uint32_t)PROTO_F_FIRMWARE_UPDATE;
    (void)proto_tlv_put(&t, buf, sizeof(buf), &pos);

    if (b->features & PROTO_F_CAT) {
        memset(&t, 0, sizeof(t));
        t.known = true;
        t.tag = PROTO_TLV_SERIAL_JACK;
        t.v.serial_jack.port = 0;
        t.v.serial_jack.modes = b->serial_modes;
        t.v.serial_jack.min_baud = b->serial_min_baud;
        t.v.serial_jack.max_baud = b->serial_max_baud;
        t.v.serial_jack.tx_buffer = cat_initial_credit(b);
        (void)proto_tlv_put(&t, buf, sizeof(buf), &pos);
    }

    for (uint8_t port = 1; port <= USB_RADIO_PORTS; port++) {
        const usb_radio_port_t *rp = usb_radio_port(&app->radio_usb, port);
        if (!rp) {
            continue;
        }
        memset(&t, 0, sizeof(t));
        t.known = true;
        t.tag = PROTO_TLV_RADIO_USB_SERIAL;
        t.v.radio_usb_serial.port = port;
        t.v.radio_usb_serial.chip = rp->chip;
        t.v.radio_usb_serial.vid = rp->vid;
        t.v.radio_usb_serial.pid = rp->pid;
        t.v.radio_usb_serial.interface = rp->interface;
        t.v.radio_usb_serial.tx_buffer = cat_initial_credit(b);
        (void)proto_tlv_put(&t, buf, sizeof(buf), &pos);
    }

    memset(&t, 0, sizeof(t));
    t.known = true;
    t.tag = PROTO_TLV_PTT;
    t.v.ptt.outputs = b->ptt_outputs;
    t.v.ptt.keepalive_min_ms = PTT_KEEPALIVE_MIN_MS;
    t.v.ptt.keepalive_max_ms = PTT_KEEPALIVE_MAX_MS;
    t.v.ptt.max_tx_min_s = PTT_MAX_TX_MIN_S;
    (void)proto_tlv_put(&t, buf, sizeof(buf), &pos);

    if (b->features & PROTO_F_BLE_TX_POWER) {
        memset(&t, 0, sizeof(t));
        t.known = true;
        t.tag = PROTO_TLV_BLE_TX_POWER;
        t.v.ble_tx_power.min_dbm = BLE_TX_POWER_MIN_DBM;
        t.v.ble_tx_power.max_dbm = ble_power_cap_dbm(); /* the region's cap */
        (void)proto_tlv_put(&t, buf, sizeof(buf), &pos);
    }
    if (b->features & PROTO_F_PAIRING_WINDOW) {
        memset(&t, 0, sizeof(t));
        t.known = true;
        t.tag = PROTO_TLV_PAIRING;
        t.v.pairing.triggers = b->pairing_triggers;
        t.v.pairing.window_min_s = CFG_PAIRING_WINDOW_MIN_S;
        t.v.pairing.window_max_s = CFG_PAIRING_WINDOW_MAX_S;
        t.v.pairing.max_bonds = b->max_bonds;
        t.v.pairing.max_wired_hosts = b->max_wired_hosts;
        (void)proto_tlv_put(&t, buf, sizeof(buf), &pos);
    }

    proto_msg_t r = {.type = PROTO_CAPS, .token = token};
    r.u.caps.tlvs.data = buf;
    r.u.caps.tlvs.len = (uint16_t)pos;
    send_on(app, transport, &r);
}

static void send_caps(app_t *app, uint8_t token)
{
    send_caps_on(app, app->active, token);
}

static void handle_ping_on(app_t *app, uint8_t transport, const proto_msg_t *m)
{
    if (m->u.ping.data.len > PROTO_PING_MAX) {
        send_result_on(app, transport, m->type, m->token, PROTO_ERR_BAD_LENGTH);
        return;
    }
    proto_msg_t r = {.type = PROTO_PONG, .token = m->token};
    r.u.pong.data = m->u.ping.data;
    send_on(app, transport, &r);
}

/* --- STATUS (SPEC §16.1) --- */

#define STATUS_F_UTC_FRESH (1u << 3)
#define STATUS_F_AUDIO_RUNNING (1u << 5)
#define STATUS_F_PAIRING_OPEN (1u << 6)
#define STATUS_F_AUTHORIZED (1u << 7)
#define STATUS_F_HW_MASK (1u << 4) /* bits 0-2 come from the radio USB port */

static void send_status(app_t *app, uint8_t token)
{
    hal_link_status_t link;
    memset(&link, 0, sizeof(link));
    hal_link_status(&link);

    proto_msg_t r = {.type = PROTO_STATUS, .token = token};
    proto_status_t *s = &r.u.status;
    s->host_link = link.host_link;
    s->transport = app->active;
    s->phy = link.phy;
    s->conn_interval_us = link.conn_interval_us;
    s->att_mtu = link.att_mtu;
    s->coc_mtu = link.coc_mtu;
    s->flags = (uint16_t)((link.flags & STATUS_F_HW_MASK) |
                          usb_radio_status_flags(&app->radio_usb));
    if (clock_sync_fresh(&app->clock, app->now_us)) {
        s->flags |= STATUS_F_UTC_FRESH;
    }
    if (app->audio.running) {
        s->flags |= STATUS_F_AUDIO_RUNNING;
    }
    if (pairing_is_open(&app->pairing)) {
        s->flags |= STATUS_F_PAIRING_OPEN;
    }
    if (app->authorized) {
        s->flags |= STATUS_F_AUTHORIZED;
    }
    s->audio_path = link.audio_path;
    s->supply_mv = link.supply_mv;
    s->frame_errors = app->frame_errors;
    s->cat_overflows = app->cat.overflows;
    send(app, &r);
}

/* --- Configuration (SPEC §6) --- */

static bool persist_allowed(app_t *app)
{
    uint64_t now = ms(app->now_us);
    if (app->persisted && now - app->persist_ms < 1000u) {
        return false; /* at most one persisted write per second (§6, §12.2) */
    }
    return true;
}

static int persist(app_t *app)
{
    uint8_t blob[CFG_BLOB_MAX];
    size_t n = cfg_serialize(&app->cfg, blob, sizeof(blob));
    app->persisted = true;
    app->persist_ms = ms(app->now_us);
    /* CFG_BLOB_MAX holds every record (test_cfg checks), so n is never 0. */
    if (hal_config_save(blob, n) != 0) {
        return PROTO_ERR_INTERNAL;
    }
    return PROTO_OK;
}

static bool is_ptt_key(uint8_t key)
{
    return key == PROTO_KEY_PTT_TARGETS || key == PROTO_KEY_LINE_MAP ||
           key == PROTO_KEY_PTT_KEEPALIVE_MS || key == PROTO_KEY_MAX_TX_S ||
           key == PROTO_KEY_WIRED_PORT_LOCK;
}

static void apply_side_effects(app_t *app, uint8_t key)
{
    if (is_ptt_key(key)) {
        apply_ptt_config(app); /* never asserts PTT; a map or target change releases it */
    } else if (key == PROTO_KEY_SERIAL_JACK_MODE) {
        hal_serial_jack_mode(app->cfg.serial_jack_mode); /* never asserts PTT (§6.2) */
    } else if (key == PROTO_KEY_BLE_TX_POWER) {
        hal_ble_tx_power_set(ble_power_step_dbm(app->cfg.ble_tx_power));
    } else if (key == PROTO_KEY_WIRED_PROFILE && app->host_link == HAL_LINK_WIRED &&
               app->cfg.wired_profile != 1 && app->ptt.port[0].origin == PTT_ORIGIN_NATIVE) {
        /* Leaving the serial profile closes native port 0 (dropping active key
         * while preserving any MAX_TX lockout) before app_native_lines() stops
         * forwarding port 0. Never touch a protocol-opened port 0. */
        ptt_port_closed(&app->ptt, 0, ms(app->now_us));
    }
    /* HOST_MODE, WIRED_PROFILE and USB_NET_SUBNET take effect at the next
     * mode evaluation or enumeration (#44); PAIRING_WINDOW_S the next time
     * the window opens; audio keys with #16. */
}

static void handle_config_set(app_t *app, const proto_msg_t *m)
{
    const proto_config_set_t *cs = &m->u.config_set;
    bool want_persist = (cs->flags & 0x01u) != 0;
    if (want_persist && !persist_allowed(app)) {
        reply_result(app, m->type, m->token, PROTO_ERR_RATE_LIMITED);
        return;
    }
    int rc = cfg_set(&app->cfg, app->board, &cs->config);
    if (rc != PROTO_OK) {
        reply_result(app, m->type, m->token, rc);
        return;
    }
    apply_side_effects(app, cs->config.key);
    if (want_persist && persist(app) != PROTO_OK) {
        reply_result(app, m->type, m->token, PROTO_ERR_INTERNAL);
        return;
    }
    if (m->token) {
        proto_msg_t r = {.type = PROTO_CONFIG, .token = m->token};
        (void)cfg_get(&app->cfg, cs->config.key, cs->config.selector, &r.u.config.config);
        send(app, &r);
    }
}

static void handle_config_reset(app_t *app, const proto_msg_t *m)
{
    bool want_persist = (m->u.config_reset.flags & 0x01u) != 0;
    if (want_persist && !persist_allowed(app)) {
        reply_result(app, m->type, m->token, PROTO_ERR_RATE_LIMITED);
        return;
    }
    cfg_defaults(&app->cfg, app->board);
    apply_ptt_config(app);
    hal_serial_jack_mode(app->cfg.serial_jack_mode);
    hal_ble_tx_power_set(ble_power_step_dbm(app->cfg.ble_tx_power));
    int rc = want_persist ? persist(app) : PROTO_OK;
    reply_result(app, m->type, m->token, rc);
}

/* --- Security (SPEC §15). The stores behind it are #64. --- */

#define AUTH_APPROVED 0u
#define AUTH_NOT_APPROVED 1u
#define AUTH_REFUSED 2u
#define AUTH_NO_SLOT 0xFFu

static void handle_auth_on(app_t *app, uint8_t transport, const proto_msg_t *m)
{
    proto_msg_t r = {.type = PROTO_AUTH_STATUS, .token = m->token};
    r.u.auth_status.state = AUTH_NOT_APPROVED;
    r.u.auth_status.slot = AUTH_NO_SLOT;
    sec_host_id_t id;
    memcpy(id.id, m->u.auth.host_token, sizeof(id.id));

    bool approved = false;
    if (transport == HAL_TRANSPORT_GATT || transport == HAL_TRANSPORT_L2CAP) {
        r.u.auth_status.state = AUTH_APPROVED; /* the bond already authorizes */
    } else if (sec_wired_host_approved(&id)) {
        approved = true;
    } else if (pairing_is_open(&app->pairing)) {
        /* Only the local action that opened the window approves a new host. */
        int rc = sec_wired_host_approve(&id, true);
        if (rc == PROTO_OK) {
            pairing_bond_added(&app->pairing); /* the approval closes the window */
            approved = true;
        } else if (rc == PROTO_ERR_OVERFLOW) {
            r.u.auth_status.state = AUTH_REFUSED; /* no free slot */
        }
    }

    if (approved) {
        r.u.auth_status.state = AUTH_APPROVED;
        if (transport == app->pending_transport) {
            uint16_t mp = app->pending_max_payload;
            app->pending_transport = 0;
            session_end(app, PTT_R_LINK_LOST);
            app->active = transport;
            app->authorized = true;
            app->version_ok = true;
            app->peer_max_payload = mp;
            app->frame_error_reported = false;
            send_on(app, transport, &r);
            flush_status_pending(app);
            return;
        }
        app->authorized = true;
    }
    send_on(app, transport, &r);
}

static void handle_factory_reset(app_t *app, const proto_msg_t *m)
{
    if (m->u.factory_reset.confirm != PROTO_FACTORY_RESET_CONFIRM) {
        reply_result(app, m->type, m->token, PROTO_ERR_BAD_VALUE);
        return;
    }
    int rc = sec_factory_reset();
    if (rc != PROTO_OK) {
        reply_result(app, m->type, m->token, rc);
        return;
    }
    cfg_defaults(&app->cfg, app->board);
    int save_rc = persist(app);
    reply_result(app, m->type, m->token, save_rc);
    app->pending_transport = 0;
    session_end(app, PTT_R_LINK_LOST); /* drops PTT, closes ports, stops audio */
    apply_ptt_config(app);
    hal_serial_jack_mode(app->cfg.serial_jack_mode);
    hal_ble_tx_power_set(ble_power_step_dbm(app->cfg.ble_tx_power));
    clock_sync_init(&app->clock);
    pairing_init(&app->pairing);
    hal_restart();
}

/* --- Wired-mode availability (SPEC §14) --- */

static bool serial_allowed(const app_t *app, uint8_t port)
{
    if (app->host_link != HAL_LINK_WIRED) {
        return true;
    }
    /* Only port 0, only over the USB network in the network profile. */
    return port == 0 && app->cfg.wired_profile == 0 && app->active == HAL_TRANSPORT_TCP;
}

/* --- CAT bridge service (SPEC §7.3, §7.4) --- */

/* Hands queued host bytes to the radio side and returns the credit for what
 * left; sends the radio's bytes that are due as CAT_DATA. */
static void cat_service(app_t *app, uint8_t port)
{
    if (!app->active || !cat_is_open(&app->cat, port)) {
        return;
    }
    uint16_t out = cat_pump(&app->cat, port);
    if (out) {
        proto_msg_t r = {.type = PROTO_CAT_CREDIT, .token = 0};
        r.u.cat_credit.port = port;
        r.u.cat_credit.credit = out;
        send(app, &r);
    }
    static uint8_t chunk[PROTO_MAX_PAYLOAD];
    size_t chunk_max = (size_t)app->peer_max_payload - 1u; /* CAT_DATA: port + data */
    size_t n;
    while ((n = cat_rx_next(&app->cat, port, chunk_max, app->now_us, chunk)) != 0) {
        proto_msg_t m = {.type = PROTO_CAT_DATA, .token = 0};
        m.u.cat_data.port = port;
        m.u.cat_data.data.data = chunk;
        m.u.cat_data.data.len = (uint16_t)n;
        send(app, &m);
    }
}

/* --- Radio USB port (#43) --- */

/* Resends CAPS when the ports changed and STATUS when its flags did, both
 * with token 0 (SPEC §5, §16.1). */
static void radio_usb_changed(app_t *app, bool ports_changed, uint16_t old_flags)
{
    if (!app->active) {
        return; /* a session asks for CAPS when it starts */
    }
    if (ports_changed) {
        send_caps(app, 0);
    }
    if (usb_radio_status_flags(&app->radio_usb) != old_flags) {
        send_status(app, 0);
    }
}

static void radio_usb_remove(app_t *app, uint8_t dev)
{
    uint16_t flags = usb_radio_status_flags(&app->radio_usb);
    uint8_t ports[USB_RADIO_PORTS];
    size_t n = usb_radio_detach(&app->radio_usb, dev, ports);
    for (size_t i = 0; i < n; i++) {
        /* Closes the port: PTT from it drops with PORT_CLOSED (§7.2). */
        cat_radio_port_removed(&app->cat, &app->ptt, ports[i], ms(app->now_us));
    }
    radio_usb_changed(app, n != 0, flags);
}

/* --- Dispatch --- */

static void dispatch(app_t *app, const proto_msg_t *m)
{
    uint64_t now = ms(app->now_us);
    int rc = PROTO_OK;

    if (!app->version_ok && m->type != PROTO_CAPS_GET && m->type != PROTO_PING) {
        reply_result(app, m->type, m->token, PROTO_ERR_VERSION_MISMATCH);
        return;
    }
    if (!app->authorized && m->type != PROTO_CAPS_GET && m->type != PROTO_PING &&
        m->type != PROTO_AUTH) {
        reply_result(app, m->type, m->token, PROTO_ERR_NOT_AUTHORIZED); /* §15.2 */
        return;
    }
    switch (m->type) {
    case PROTO_CAPS_GET:
        send_caps(app, m->token);
        return;
    case PROTO_PING:
        handle_ping_on(app, app->active, m);
        return;
    case PROTO_STATUS_GET:
        send_status(app, m->token);
        return;
    case PROTO_CONFIG_GET: {
        proto_msg_t r = {.type = PROTO_CONFIG, .token = m->token};
        rc = cfg_get(&app->cfg, m->u.config_get.key, m->u.config_get.selector, &r.u.config.config);
        if (rc == PROTO_OK) {
            send(app, &r);
            return;
        }
        break;
    }
    case PROTO_CONFIG_SET:
        handle_config_set(app, m);
        return;
    case PROTO_CONFIG_RESET:
        handle_config_reset(app, m);
        return;
    case PROTO_SERIAL_OPEN:
        rc = serial_allowed(app, m->u.serial_open.port)
                 ? cat_open(&app->cat, &app->ptt, app->board, &app->cfg, m->u.serial_open.port,
                            m->u.serial_open.open, now)
                 : PROTO_ERR_UNSUPPORTED;
        break;
    case PROTO_SERIAL_SET:
        rc = serial_allowed(app, m->u.serial_set.port)
                 ? cat_set(&app->cat, app->board, &m->u.serial_set)
                 : PROTO_ERR_UNSUPPORTED;
        break;
    case PROTO_CAT_DATA: {
        uint8_t port = m->u.cat_data.port;
        rc = serial_allowed(app, port)
                 ? cat_from_host(&app->cat, port, m->u.cat_data.data.data, m->u.cat_data.data.len)
                 : PROTO_ERR_UNSUPPORTED;
        cat_service(app, port); /* send what the radio side takes now */
        break;
    }
    case PROTO_MODEM_LINES:
        rc = serial_allowed(app, m->u.modem_lines.port)
                 ? cat_modem_lines(&app->cat, &app->ptt, m->u.modem_lines.port,
                                   m->u.modem_lines.lines, now)
                 : PROTO_ERR_UNSUPPORTED;
        break;
    case PROTO_PTT_SET: {
        if (m->u.ptt_set.state > 1) {
            rc = PROTO_ERR_BAD_VALUE;
            break;
        }
        ptt_status_t st;
        bool changed = ptt_set(&app->ptt, m->u.ptt_set.state == 1, now, &st);
        if (m->token || changed) {
            send_ptt_status(app, m->token, &st); /* the reply, or a change with token 0 */
        }
        return;
    }
    case PROTO_KEEPALIVE:
        ptt_keepalive(&app->ptt, now);
        break;
    case PROTO_AUDIO_START:
    case PROTO_AUDIO_STOP: {
        proto_msg_t r = {.type = PROTO_AUDIO_STATUS, .token = m->token};
        if (app->host_link == HAL_LINK_WIRED) {
            rc = PROTO_ERR_UNSUPPORTED; /* wired audio is USB Audio Class */
            break;
        }
        rc = m->type == PROTO_AUDIO_START
                 ? audio_start(&app->audio, app->board, &m->u.audio_start, &r.u.audio_status)
                 : audio_stop(&app->audio, app->board, m->u.audio_stop.direction,
                              &r.u.audio_status);
        if (rc == PROTO_OK) {
            send(app, &r);
            return;
        }
        break;
    }
    case PROTO_AUDIO_FRAME:
        rc = app->host_link == HAL_LINK_WIRED ? PROTO_ERR_UNSUPPORTED
                                              : audio_frame(&app->audio, app->board,
                                                            &m->u.audio_frame);
        break;
    case PROTO_TIME_REQ: {
        proto_msg_t r = {.type = PROTO_TIME_RESP, .token = m->token};
        clock_sync_resp(&m->u.time_req, app->now_us, hal_time_us(), &r.u.time_resp);
        send(app, &r);
        return;
    }
    case PROTO_TIME_SET:
        rc = clock_sync_set(&app->clock, &m->u.time_set, app->now_us);
        break;
    case PROTO_TONE_SETUP:
    case PROTO_TONE_DATA:
    case PROTO_TONE_START:
    case PROTO_TONE_CANCEL:
        rc = PROTO_ERR_UNSUPPORTED; /* optional module, #17 */
        break;
    case PROTO_AUTH:
        handle_auth_on(app, app->active, m);
        return;
    case PROTO_TRUST_LIST_GET:
    case PROTO_TRUST_REMOVE:
        rc = PROTO_ERR_UNSUPPORTED; /* the bond and host stores are #64 */
        break;
    case PROTO_FACTORY_RESET:
        handle_factory_reset(app, m);
        return;
    default: /* a device -> host message sent to the device */
        rc = PROTO_ERR_UNKNOWN_TYPE;
        break;
    }
    reply_result(app, m->type, m->token, rc);
}

static void on_frame(void *ctx, uint8_t type, uint8_t token, const uint8_t *payload, size_t len)
{
    app_t *app = (app_t *)ctx;
    uint8_t transport = app->rx_transport;
    proto_msg_t m;
    int rc = proto_decode_payload(type, token, payload, len, &m);

    if (type == PROTO_HELLO) {
        if (rc == PROTO_OK) {
            handle_hello(app, transport, &m);
        } else {
            send_result_on(app, transport, type, token, (uint8_t)rc);
        }
        return;
    }
    if (transport != app->active) {
        if (transport != app->pending_transport) {
            return; /* no session on this transport: only HELLO is handled */
        }
        if (rc != PROTO_OK) {
            send_result_on(app, transport, type, token, (uint8_t)rc);
            return;
        }
        switch (m.type) {
        case PROTO_AUTH:
            handle_auth_on(app, transport, &m);
            return;
        case PROTO_CAPS_GET:
            send_caps_on(app, transport, m.token);
            return;
        case PROTO_PING:
            handle_ping_on(app, transport, &m);
            return;
        default:
            send_result_on(app, transport, m.type, m.token, PROTO_ERR_NOT_AUTHORIZED);
            return;
        }
    }
    if (rc != PROTO_OK) {
        reply_result(app, type, token, rc);
        return;
    }
    dispatch(app, &m);
}

static void on_frame_error(void *ctx)
{
    app_t *app = (app_t *)ctx;
    uint64_t now = ms(app->now_us);
    if (app->frame_errors < 0xFFFFu) {
        app->frame_errors++;
    }
    if (app->rx_transport != app->active) { /* never 0 here (app_rx) */
        return;
    }
    /* RESULT FRAME_ERROR, token 0, at most once per second (SPEC §3.4). */
    if (!app->frame_error_reported || now - app->frame_error_report_ms >= 1000u) {
        app->frame_error_reported = true;
        app->frame_error_report_ms = now;
        send_result_on(app, app->active, 0, 0, PROTO_ERR_FRAME);
    }
}

/* --- Public API --- */

uint8_t app_boot_reason(app_reset_t reset)
{
    switch (reset) {
    case APP_RESET_POWER_ON:
        return PTT_R_BOOT;
    case APP_RESET_WATCHDOG:
        return PTT_R_WATCHDOG;
    default: /* brownout, panic, anything else */
        return PTT_R_FAULT;
    }
}

void app_init(app_t *app, const board_t *board, uint8_t host_link, uint8_t boot_reason,
              uint64_t now_us)
{
    memset(app, 0, sizeof(*app));
    app->board = board;
    app->host_link = host_link;
    app->now_us = now_us;
    ble_power_init(hal_region_jumper()); /* an input, read once; the defaults use it (#128) */

    /* PTT first: every output off before anything else runs. */
    cfg_defaults(&app->cfg, board);
    ptt_config_t pc;
    cfg_to_ptt(&app->cfg, board, &pc);
    ptt_ops_t ops = {ptt_closure_cb, ptt_radio_lines_cb, ptt_status_cb, ptt_sources_dropped_cb,
                     app};
    ptt_init(&app->ptt, &pc, &ops, ms(now_us), boot_reason);

    /* Stored configuration, checked key by key. */
    uint8_t blob[CFG_BLOB_MAX];
    size_t n = hal_config_load(blob, sizeof(blob));
    if (n) {
        (void)cfg_deserialize(&app->cfg, board, blob, n);
        apply_ptt_config(app);
    }
    hal_serial_jack_mode(app->cfg.serial_jack_mode);
    hal_ble_tx_power_set(ble_power_step_dbm(app->cfg.ble_tx_power));

    pairing_init(&app->pairing);
    clock_sync_init(&app->clock);
    cat_init(&app->cat);
    audio_init(&app->audio);
    for (unsigned i = 0; i <= HAL_TRANSPORT_MAX; i++) {
        proto_rx_init(&app->rx[i], on_frame, on_frame_error, app);
    }
    /* Power-on opens the pairing window when factory-fresh (no stored bonds,
     * SPEC §13.5), or on a buttonless board that has no other local trigger. */
    if ((board->pairing_triggers & BOARD_PAIR_POWER_ON) &&
        (sec_bond_count() == 0 || !(board->pairing_triggers & BOARD_PAIR_BUTTON))) {
        pairing_open_local(&app->pairing, app->cfg.pairing_window_s, ms(now_us));
    }
}

void app_rx(app_t *app, uint8_t transport, const uint8_t *data, size_t len, uint64_t now_us)
{
    if (transport == 0 || transport > HAL_TRANSPORT_MAX) {
        return;
    }
    app->now_us = now_us;
    app->rx_transport = transport;
    proto_rx_feed(&app->rx[transport], data, len);
    app->rx_transport = 0;
}

void app_transport_closed(app_t *app, uint8_t transport, uint64_t now_us)
{
    if (transport == 0 || transport > HAL_TRANSPORT_MAX) {
        return;
    }
    app->now_us = now_us;
    proto_rx_reset(&app->rx[transport]);
    if (transport == app->pending_transport) {
        app->pending_transport = 0;
    }
    if (transport == app->active) {
        session_end(app, PTT_R_LINK_LOST); /* loss of the active transport (§8.5) */
    }
}

void app_tick(app_t *app, uint64_t now_us)
{
    app->now_us = now_us;
    ptt_tick(&app->ptt, ms(now_us));
    pairing_tick(&app->pairing, ms(now_us));
    for (uint8_t port = 0; port < CAT_PORTS; port++) {
        cat_service(app, port);
    }
}

uint64_t app_next_deadline_us(const app_t *app, uint64_t now_us)
{
    return app->active ? cat_next_deadline_us(&app->cat, now_us) : UINT64_MAX;
}

void app_native_lines(app_t *app, uint8_t port, uint8_t lines, uint64_t now_us)
{
    app->now_us = now_us;
    if (app->host_link != HAL_LINK_WIRED) {
        return;
    }
    /* Native port 0 (SERIAL-jack bridge) exists only in the serial profile
     * (SPEC §14.1); port 0x0F is the wired control port (§14.3).
     * WIRED_PORT_LOCK >= 1 is enforced inside ptt_lines() via native_locked
     * so line deassertions still clear a MAX_TX lockout. */
    if (port == 0) {
        if (app->cfg.wired_profile != 1) {
            return;
        }
    } else if (port != PTT_PORT_CONTROL) {
        return;
    }
    ptt_lines(&app->ptt, port, lines, PTT_ORIGIN_NATIVE, ms(now_us));
}

void app_usb_reset(app_t *app, uint64_t now_us)
{
    app->now_us = now_us;
    app->pending_transport = 0;
    if (app->active == HAL_TRANSPORT_CONTROL || app->active == HAL_TRANSPORT_TCP) {
        session_end(app, PTT_R_LINK_LOST); /* a wired session ends on USB reset (§14) */
    }
    ptt_native_reset(&app->ptt, ms(now_us));
}

void app_host_link_changed(app_t *app, uint8_t host_link, uint64_t now_us)
{
    app->now_us = now_us;
    app->pending_transport = 0;
    session_end(app, PTT_R_MODE_CHANGE);
    ptt_all_off(&app->ptt, PTT_R_MODE_CHANGE, ms(now_us)); /* REQ-PTT-005 */
    app->host_link = host_link;
    pairing_close(&app->pairing); /* a host-mode change closes the window (§13.5) */
    if (host_link == HAL_LINK_WIRED) {
        /* The radio's chips go to the host through the hub: ports 1-4 go away. */
        for (unsigned i = 0; i < USB_RADIO_MAX_DEVICES; i++) {
            uint8_t dev = app->radio_usb.device[i].dev;
            if (dev != USB_RADIO_NO_DEVICE) {
                radio_usb_remove(app, dev);
            }
        }
    } else {
        /* Native USB CDC-ACM ports are gone outside wired mode; drop stale
         * native host_lines while preserving any MAX_TX lockout. */
        ptt_native_reset(&app->ptt, ms(now_us));
    }
}

void app_fault(app_t *app, uint64_t now_us)
{
    app->now_us = now_us;
    ptt_all_off(&app->ptt, PTT_R_FAULT, ms(now_us));
}

void app_pairing_button(app_t *app, uint64_t now_us)
{
    app->now_us = now_us;
    /* The same window allows new bonds and approves wired hosts (§15.2). */
    pairing_open_local(&app->pairing, app->cfg.pairing_window_s, ms(now_us));
}

void app_bond_added(app_t *app)
{
    pairing_bond_added(&app->pairing);
}

bool app_pairing_open(const app_t *app)
{
    return pairing_is_open(&app->pairing);
}

size_t app_radio_usb_attached(app_t *app, uint8_t dev, const usb_radio_desc_t *d,
                              uint64_t now_us)
{
    app->now_us = now_us;
    if (app->host_link != HAL_LINK_BLUETOOTH || !(app->board->features & PROTO_F_RADIO_USB_HOST)) {
        return 0;
    }
    uint16_t flags = usb_radio_status_flags(&app->radio_usb);
    uint8_t ports[USB_RADIO_PORTS];
    size_t n = usb_radio_attach(&app->radio_usb, dev, d, ports);
    for (size_t i = 0; i < n; i++) {
        cat_radio_port_added(&app->cat, ports[i]);
    }
    radio_usb_changed(app, n != 0, flags);
    return n;
}

void app_radio_usb_detached(app_t *app, uint8_t dev, uint64_t now_us)
{
    app->now_us = now_us;
    radio_usb_remove(app, dev);
}

void app_cat_from_radio(app_t *app, uint8_t port, const uint8_t *data, size_t len,
                        uint64_t now_us)
{
    app->now_us = now_us;
    if (!app->active || !cat_is_open(&app->cat, port)) {
        return;
    }
    (void)cat_from_radio(&app->cat, port, data, len, now_us); /* drops are counted */
    cat_service(app, port); /* full frames go now, the rest within CAT_BATCH_US */
}

void app_info(const app_t *app, uint8_t out[PROTO_INFO_LEN])
{
    proto_info_t info = {PROTO_VERSION_MAJOR, PROTO_VERSION_MINOR, PROTO_VERSION_PATCH, 0,
                         app->board->l2cap_psm};
    if (app->board->l2cap_psm) {
        info.flags |= PROTO_INFO_F_L2CAP;
    }
    if (pairing_is_open(&app->pairing)) {
        info.flags |= PROTO_INFO_F_PAIRING_OPEN;
    }
    proto_info_encode(&info, out);
}

bool app_led(const app_t *app, uint64_t now_us)
{
    uint64_t t = ms(now_us);
    if (pairing_is_open(&app->pairing)) {
        return (t / 125u) % 2u == 0; /* 4 Hz */
    }
    if (app->active) {
        return true;
    }
    return (t / 500u) % 2u == 0; /* 1 Hz */
}
