<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
-->

# firmware/app

Portable firmware logic in C11 with no SDK includes. It reaches the hardware
only through [`include/hal.h`](include/hal.h). Every code path is covered by
the host tests in [`../test/`](../test/).

| Module | Header | What |
|---|---|---|
| Protocol codec | [`proto.h`](include/proto.h) | COBS framing, CRC-16/IBM-3740, the stream receiver, and every message, config key, CAPS TLV and trust record of SPEC 0.2.0, table-driven like the reference codec in `tools/protocol/`. Checked against every golden vector |
| PTT controller | [`ptt.h`](include/ptt.h) | SPEC §8: sources, keepalive, RTS/DTR arming, max TX with lockout, every PTT-off event and reason. Pure logic; outputs through callbacks |
| Configuration | [`cfg.h`](include/cfg.h) | Every SPEC §6.1 key with its default and range, and the storage format (every stored value is checked again on load) |
| BLE TX power | [`ble_power.h`](include/ble_power.h) | Caps per region (#128): US +9 dBm (FCC grant), EU +6 dBm (EU certificate e.i.r.p. − 3.96 dBi), with static assertions against both limits. The region comes from the board's jumper (`hal_region_jumper()`, read once in `app_init`); open, unreadable or absent selects EU. The clamp never exceeds the active cap |
| Core | [`app.h`](include/app.h) | Sessions (SPEC §4), dispatch, CAPS, STATUS, the watchdog/boot reason, the status LED pattern |
| CAT bridge | [`cat.h`](include/cat.h) | SPEC §7: serial ports, a per-port queue toward the radio with credit returned as bytes leave, radio-side batching (full frame or 2 ms), RTS/DTR. Port 0 is the SERIAL jack; radio USB-serial ports 1–4 exist while their chip is enumerated |
| Radio USB port | [`usb_radio.h`](include/usb_radio.h) | Bluetooth mode (#43): from each enumerated device's descriptors, which interfaces are serial ports (CP210x, FTDI, CH34x by VID; CDC-ACM by class) and which is a sound card; ports 1–4 in interface-number order; `STATUS.flags` bits 0–2. Pure logic; the platform's USB host task feeds it |
| Clock sync | [`clock_sync.h`](include/clock_sync.h) | `TIME_REQ`/`TIME_SET` and the UTC mapping (SPEC §10): drift estimated from successive `TIME_SET`s, fresh while the predicted error stays within ±20 ms (REQ-TIM-002) |
| Send queue | [`txq.h`](include/txq.h) | Outbound priority queue (SPEC §3.5): control before CAT before audio, whole frames only, partial sends resumed; audio drops oldest when full. Wired into the BLE transport in #111 part B |
| Pairing window | [`pairing.h`](include/pairing.h) | SPEC §13.5: opened only by a local action |
| Audio | [`audio.h`](include/audio.h) | `AUDIO_START` format checks and frame sizing (one `AUDIO_FRAME` per ATT PDU, SPEC §9.4); streaming `UNSUPPORTED` until #16 |
| Security | [`security.h`](include/security.h) | Hooks for #64 (wired-host approval, bond store, factory reset); they fail closed |
| Board | [`board.h`](include/board.h) | What the hardware can do, filled in by the platform |
| Version | [`fw_version.h`](include/fw_version.h) | Set at build time from the `fw-v*` tags |
