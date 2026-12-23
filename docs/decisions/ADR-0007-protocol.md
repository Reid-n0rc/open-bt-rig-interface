<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# ADR-0007: One framed message stream over BLE GATT, L2CAP CoC and wired USB (network and serial)

- **Status:** proposed
- **Date:** 2026-09-24
- **Issue:** #13

## Context

[ADR-0008](ADR-0008-host-links-esp32-s3.md) (accepted) gives the device two
host links: **Bluetooth LE** and **wired USB-C**, with no Bluetooth Classic.
The issue text for #13 still describes SPP, HFP and RFCOMM modem-status
messages. Those are obsolete and are replaced here.

What the protocol has to work with ([host compatibility](../research/host-compatibility.md),
[`constraints.md`](../requirements/constraints.md) §2, §6, §9):

- No OS shows a BLE device as a serial port or sound card, so every Bluetooth
  host needs an app that implements this protocol.
- L2CAP CoC is available to apps on iOS/iPadOS, macOS, Android API 29+ and
  Linux, but **Windows has no public L2CAP CoC API**, so the protocol must also
  work over GATT alone. iOS and Android expose L2CAP channels as byte streams.
- 12 kHz / 16-bit audio (192 kbit/s) needs about 98 full 2M-PHY packets per
  second. The ESP32-S3 needs NimBLE for L2CAP CoC.
- Linux asserts RTS and DTR when a serial port opens, so line-based PTT must not
  key on a port open.
- PTT must fail safe: keepalive, maximum TX time, off on any disconnect.
- The module's FCC grant covers BLE at 10.3 dBm conducted at most
  ([`fcc.md`](../compliance/fcc.md)).
- iOS/iPadOS apps can't open USB serial ports, so ADR-0008's wired CDC-ACM
  ports give iPhone and iPad no CAT, PTT or configuration.

## Options considered

### Transport and framing

| Option | Pros | Cons | Sources |
|---|---|---|---|
| **A. One COBS-framed, CRC-checked message stream, carried unchanged by GATT (write without response + notify), L2CAP CoC, a TCP connection over a USB network interface, and a CDC-ACM control port** | One message set and one set of golden vectors for every transport; works on Windows (GATT); faster where L2CAP exists; resynchronizes after loss; byte-stream semantics match iOS/Android L2CAP and TCP | Custom framing; audio shares the stream with control (solved by send priority and small audio frames) | [COBS](../references/index.md#cobs-paper), [CRC catalogue](../references/index.md#crc-catalogue-16), [host compatibility §3](../research/host-compatibility.md#3-bluetooth-le) |
| B. GATT only, one characteristic per function (PTT, CAT, audio, config) | Common BLE style; OS stacks handle attribute boundaries | Per-write overhead and the 512-byte attribute limit; no path to L2CAP's throughput and flow control; a different design for the wired link | [host compatibility §3.2](../research/host-compatibility.md#32-gatt-vs-l2cap-coc) |
| C. L2CAP CoC only | Best throughput and flow control | **No Windows support** | [host compatibility §3.1](../research/host-compatibility.md#31-capabilities-per-os) |
| D. LE Audio (LC3 over isochronous channels) for audio | Standard profile | ESP32-S3 has no isochronous channels; not on Apple; hardware-dependent elsewhere; brings OS voice processing back; no CAT or PTT | [host compatibility §4](../research/host-compatibility.md#4-le-audio) |
| E. Bluetooth Classic SPP + HFP | Native COM port and headset on four OSes | Rejected by ADR-0008 (module choice, HFP audio quality) | [ADR-0008](ADR-0008-host-links-esp32-s3.md) |
| F. Reuse a third-party UUID set (for example a vendor "UART" service) | Existing app support | Not ours; clashes with other devices that use it; the issue requires new UUIDs | — |
| G. Length-prefixed frames without a delimiter | Slightly simpler | No resynchronization after a lost or joined chunk, or junk on the wired serial port | — |
| H. CBOR or Protocol Buffers payloads | Self-describing, extensible | Extra firmware dependencies; variable encodings make exact golden bytes harder; fixed little-endian fields plus TLV capabilities are enough | — |

### iPhone and iPad CAT/PTT in wired mode (maintainer decision, 2026-09-24)

| Option | Pros | Cons | Sources |
|---|---|---|---|
| **W1. A USB network interface (CDC-NCM) in wired mode, carrying the protocol over TCP** | Driverless on Windows 11, Linux and Android 14 GKI kernels; Apple recommends Ethernet over USB for iPhone accessories; same protocol and framing | Endpoint budget (below); Windows 10 has no in-box NCM driver; NCM on iOS/iPadOS/macOS and Android bring-up unconfirmed; needs a TCP/IP stack in the firmware | [ms-usb-classes](../references/index.md#ms-usb-classes), [apple-forum-747847](../references/index.md#apple-forum-747847), [apple-forum-802640](../references/index.md#apple-forum-802640), [android-kconfig-cdc-ncm](../references/index.md#android-kconfig-cdc-ncm), [linux-cdc-ncm](../references/index.md#linux-cdc-ncm) |
| W2. Keep Bluetooth LE on for control while wired | No new USB function | Contradicts ADR-0008 (radio off in wired mode); two links to keep safe at once | [host compatibility §6.4](../research/host-compatibility.md#64-open-design-question-catptt-for-iphone-and-ipad-in-wired-mode) |
| W3. Accept audio-only wired mode on iOS | Simplest | No CAT or PTT for iPhone/iPad users when wired | — |
| W4. RNDIS or CDC-ECM instead of NCM | ECM is simpler | Microsoft recommends NCM over RNDIS, and Windows ships no in-box ECM driver | [ms-usb-classes](../references/index.md#ms-usb-classes) |

## Decision

**Option A with W1.** The protocol ([`protocol/SPEC.md`](../../protocol/SPEC.md),
version 0.1.0) is one framed byte stream:

- **Framing:** `type | token | payload | CRC-16/IBM-3740`, COBS-encoded, 0x00
  delimited. Little-endian fixed fields; capabilities as TLVs.
- **Transports:** GATT (a project-owned service with new random 128-bit UUIDs:
  RX write-without-response, TX notify, and an Info characteristic readable
  before pairing that carries the version and the L2CAP PSM); optional L2CAP
  CoC; TCP over a CDC-NCM USB network interface in wired mode (DHCP on
  10.169.160.0/30, DNS-SD `_rig-interface._tcp`, TCP port 51621); and the
  CDC-ACM control port where the endpoint budget allows.
- **PTT safety in the protocol:** a keepalive for every protocol-originated
  PTT source; a user-configurable maximum TX time, with lockout until every
  source is released; an arming rule so that a port open that raises
  RTS and DTR together never keys; PTT off at every session end.
- **SPEC §8 (PTT rules) approved by the maintainer, 2026-09-24**, together
  with three user-facing notes in §8.5: wired CDC-ACM RTS/DTR needs no
  keepalive, so a hung desktop program can hold PTT until `MAX_TX_S` or a
  USB disconnect; CAT-command keying is invisible to
  the device and guarded only by the radio's timers; RTS and DTR rising
  together count as a port open and don't key (map only one line to PTT).
- **Max TX and lock-ups** (maintainer decisions, 2026-09-25, changing the
  approved §8): `MAX_TX_S` defaults to 300 s, has **no upper bound**, and
  **the user can disable it** with 0. This relaxes the earlier rule (in
  `constraints.md` §6, REQ-PTT-007 and `AGENTS.md`) that the timer couldn't
  be disabled; those are updated to match. There is **no external hardware PTT
  timer**: the ESP32-S3's internal watchdog resets the device after a
  firmware lock-up, PTT is off during and after the reset, and `PTT_STATUS`
  reason `WATCHDOG` reports it afterwards.
- **RTS/DTR on radio ports** (maintainer approval of the SPEC §8.3 wording,
  2026-09-28): a radio with its own USB-serial chip handles RTS/DTR keying
  itself, so forwarding the host's RTS/DTR to that chip (`LINE_MAP` action 2,
  pass-through) is the default for radio ports 1–4 and does **not** also key
  the AUDIO-jack PTT closure. The device's own hardware PTT stays available:
  `LINE_MAP` action 1 on a radio port's line keys the `PTT_TARGETS` outputs
  instead. Pass-through lines still count toward the keepalive, max TX and
  session end.
- **Keepalive scope and native port close** (maintainer approval of the SPEC
  §8.2 and §8.4 wording, 2026-09-28): the keepalive timeout releases only
  protocol-driven sources (for example BLE `MODEM_LINES`), not native wired
  CDC-ACM RTS/DTR; on a native wired port, RTS and DTR dropping together is a
  port close, so PTT goes off (`PORT_CLOSED`) and both lines are BLOCKED until
  re-armed.
- **Auto power-down** (maintainer decisions, 2026-09-25): `POWER_DOWN_DELAY_S`,
  default 30 s after the radio or ignition turns off, 0 = never (the user's
  choice, even though variant M may then exceed its off-state drain target).
  The delay runs only while no USB host is connected; the device stays
  awake in wired mode.
- **Audio:** PCM16 at 12 or 16 kHz (LC3 optional), frames sized to fit one
  ATT PDU (8 ms at 12 kHz since protocol 0.2.0, SPEC §9.4) with a
  sequence number and a sample timestamp, one direction at a time, the
  device's sample clock as the stream clock, and optional scheduled start.
- **Clock sync:** NTP-style exchanges with min-RTT filtering, then a UTC
  mapping for scheduled audio and the optional tone-sequence module.
- **BLE TX power** can only be lowered through the protocol; the firmware cap
  (at or below the grant's 10.3 dBm) can't be exceeded.
- **OTA transport:** deferred to #14 and #64. Message types 0xE0–0xEF and a
  feature bit are reserved; only signed images are accepted; wired mode may
  use USB DFU (ADR-0008).
- **Security to the Cyber Resilience Act level** (maintainer decision,
  2026-09-25, [#64](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/64);
  EU compliance research in [PR #62](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/62)),
  SPEC §15:
  - Bluetooth: LE Secure Connections bonding is required, and unbonded
    centrals get only the Info characteristic.
  - Wired hosts (USB-network TCP and the CDC-ACM control port) must be
    **approved** by the same local action on the device that opens the BLE
    pairing window. A host identifies itself with a random 128-bit host
    token it generates once and sends in `AUTH`. The device remembers
    approved hosts. There is no default password. Until approval the device
    answers only `HELLO`, `CAPS_GET`, `PING` and `AUTH`, and refuses the rest
    with `NOT_AUTHORIZED`.
  - `TRUST_LIST_GET` / `TRUST_LIST` / `TRUST_REMOVE` list and remove bonds and
    approved hosts, and `FACTORY_RESET` erases them with all configuration.
  - Firmware accepts only signed images.
  - **Plain USB ports stay open** (maintainer decision, 2026-09-25): the
    device's native CDC-ACM serial ports (data and RTS/DTR) and the radio's
    own USB devices behind the hub need no approval. Rationale: a physical
    cable connection counts as the owner's consent, and legacy radio
    software must keep working with no protocol support. Only the USB network
    (IP) and protocol control need approval. An approved host can close the
    plain ports with `WIRED_PORT_LOCK`: 1 = native RTS/DTR never key PTT,
    2 = no native serial ports, 3 = also isolate the radio's USB devices
    (if the radio-port switch can disconnect, **(verify, #9)**). The risk
    assessment behind this belongs to #64.
  - **Not specified here:** the EN 18031-1 level (for example an encrypted
    TCP transport) is planned and costed in #64.
- **Pairing window** (maintainer decision, 2026-09-24): new BLE bonds are
  accepted only during a window opened by a local action on the device
  (power-on or a pairing button; the exact trigger is for #14 and the
  hardware **(verify)**). It closes after `PAIRING_WINDOW_S` (default 120 s),
  after the first new bond or wired-host approval, or on a host-mode
  change. Outside the window
  only bonded hosts can use the device. Info `flags` bit 1 and `STATUS.flags`
  bit 6 show the window; the `PAIRING` capability reports the triggers, the
  allowed window lengths and the bond capacity. Only a local action opens
  the window: no protocol message, and neither the wired control port nor
  the USB network, can open it (maintainer decision, 2026-09-24).
- **Configurable defaults** (maintainer decision, 2026-09-24): keepalive
  3000 ms (500–10 000), max TX 300 s (at least 10 s, no upper bound, 0
  disables it), serial
  9600 8N1 (`SERIAL_DEFAULT`), `LINE_MAP` (SERIAL-jack and control-port RTS →
  PTT, DTR ignored; radio ports pass-through), `WIRED_PROFILE` serial, USB
  network subnet 10.169.160.0/30 (`USB_NET_SUBNET`), pairing window 120 s.
  Each has a config key with a documented range (SPEC §6.1).

### Relationship to ADR-0008

This ADR **extends ADR-0008's wired link** with the USB network interface, and
**supersedes ADR-0008's wired function list**: the "Wired USB-C mode: the
computer sees" column of its radio-side table, and its statement that the
device "always adds its own USB serial port in wired mode for configuration
and for PTT on the AUDIO jack". That list doesn't fit the ESP32-S3 (next
section) and is replaced by the four function sets below. The rest of
ADR-0008 stands. ADR-0008 itself is not edited (accepted ADRs are never
changed, [`README.md`](README.md)); the maintainer accepted this change on
2026-09-24.

### Endpoint budget (checked for W1)

The ESP32-S3 USB OTG has endpoint 0 plus 6 endpoints configurable as IN or
OUT, **at most 5 IN endpoints including endpoint 0**
([esp-usb device guide](../references/index.md#esp-usb-device-s3)). TinyUSB's
descriptor templates use 2 IN + 1 OUT for CDC-ACM and for CDC-NCM (notification,
bulk IN, bulk OUT), and UAC1 speaker + microphone needs 1 IN + 1 OUT with an
adaptive OUT endpoint ([`usbd.h`](../references/index.md#tinyusb-usbd-h)).
`esp_tinyusb` documents composite devices, CDC-ACM and a network driver
(ECM/NCM/RNDIS) ([esp-usb device guide](../references/index.md#esp-usb-device-s3)).
Its guide doesn't list audio; UAC1 comes from TinyUSB's own audio class
([TinyUSB README](../references/index.md#tinyusb-readme)). That the TinyUSB
version `esp_tinyusb` pulls in builds NCM + UAC1 (or NCM + CDC-ACM) in one
full-speed composite is **(verify, #44)**.

- ADR-0008's full wired set (SERIAL-jack bridge + control port + UAC1) needs
  5 IN + 3 OUT: **it already doesn't fit.** Adding NCM would need 7 IN.
- So the device enumerates one of four function sets, chosen from the radio
  it finds on the radio port before switching to wired mode (SPEC §14.1):
  NCM + control port (USB-serial + USB-audio radios), NCM + UAC1 (USB-serial +
  analog audio), and, for SERIAL-jack radios, either NCM + UAC1 (profile
  *network*, CAT over TCP) or CDC-ACM bridge + UAC1 (profile *serial*, native
  COM port and RTS/DTR PTT). Each uses at most 4 IN and 2 OUT endpoints.
- A new `WIRED_PROFILE` setting picks the SERIAL-jack profile. The default is
  *serial* (maintainer decision, 2026-09-24), so desktop radio software gets a
  native COM port. iPhone and iPad users set *network*.
- The maintainer accepted these four function sets on 2026-09-24.

## Consequences

- One reference codec and one set of golden vectors (`protocol/vectors/`)
  cover every transport. CI checks them (`Protocol vectors` job).
- **iPhone and iPad in wired mode** get CAT, PTT and configuration over the
  network interface with SERIAL-jack radios.
- **Known limitation (accepted by the maintainer, 2026-09-24):** with radios
  whose serial is USB, the radio's chip sits behind the hub where iOS apps
  can't reach it. iOS gets audio, AUDIO-jack PTT and configuration, but **no
  CAT**, in wired mode. Bluetooth mode has full CAT (REQ-HOST-003).
- **ADR-0008's "always a USB serial port for configuration and AUDIO-jack PTT"
  no longer holds** for every radio type: with USB-serial + analog-audio
  radios, and with SERIAL-jack radios in the network profile, configuration
  and PTT use the network interface. `constraints.md` §2 and REQ-HOST-003,
  REQ-HOST-010, REQ-HOST-013, REQ-HOST-014 and REQ-FW-005 are updated to
  match.
- **Windows 10** has no in-box NCM driver; it uses the serial profile, the
  control port where present, or Bluetooth.
- Firmware (#44) needs a TCP/IP stack (lwIP in ESP-IDF), a DHCP server and
  mDNS on the NCM interface, and must probe the radio port before
  enumerating. Their licenses go in `THIRD_PARTY.md` when pulled in, and RAM
  use without PSRAM (-N8) is **(verify)**.
- To verify on hardware (#18): NCM on iOS, iPadOS, macOS and Android;
  Windows and macOS RTS/DTR behavior at port open; BLE throughput per OS; the
  clock-sync accuracy against ±20 ms.
- Firmware (#14, #64) needs a pairing-window state machine and a trigger, a
  trusted-host store and a local factory-reset action; the hardware (#9)
  decides whether there is a pairing button.
- Open: EU conformity (RED Delegated Regulation 2022/30, EN 18031-1) may
  add access-control or authentication requirements to the wired control
  port and the USB-network TCP transport; #59 will report back.
