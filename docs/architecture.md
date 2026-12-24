<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# System architecture

Issue: [#13](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/13)
(synced with accepted ADR-0011 through ADR-0014 in
[#181](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/181)).
Written 2026-09-24; updated 2026-12-23. Design basis:
[ADR-0008](decisions/ADR-0008-host-links-esp32-s3.md) (ESP32-S3-MINI-1-N8,
Bluetooth LE + wired USB-C, no Bluetooth Classic),
[ADR-0007](decisions/ADR-0007-protocol.md) (the protocol and its transports),
[ADR-0011](decisions/ADR-0011-power-revision.md) (power front-end revision,
USB-C power on both variants, BC 1.2 detection, and `5V_RADIO`),
[ADR-0012](decisions/ADR-0012-safety-isolation-audio-radio-usb.md) (switched
radio USB VBUS, unified 2.93 V PTT supervisor, no galvanic isolation, and
direct-coupled audio),
[ADR-0013](decisions/ADR-0013-pcb-stackup-and-tooling.md) (4-layer
`JLC04161H-7628` PCB and single ground), and
[ADR-0014](decisions/ADR-0014-rev-a-regulatory-scope.md) (Revision A
non-commercial reference scope and regional BLE TX-power jumper).
The byte-level protocol is [`protocol/SPEC.md`](../protocol/SPEC.md).
Background device comparisons are in [`core-devices.md`](research/core-devices.md).

## 1. What connects to what

- **Host side:** Bluetooth LE (any host, through an app that implements the
  protocol), or wired USB-C (standard USB classes).
- **Radio side, the same in both modes:** the AUDIO jack (RX/TX audio, PTT),
  the SERIAL jack (3.3 V logic, RS-232, CI-V), and the radio USB port (USB host
  to the radio's USB-serial chip and sound card)
  ([`radio-connectors.md`](requirements/radio-connectors.md)).

## 2. Block diagram

```text
 HOST SIDE                         DEVICE (single shared ground, 4-layer JLC04161H-7628)     RADIO SIDE

 Bluetooth LE  ~~~~~~~~~~~~~  ESP32-S3-MINI-1-N8
 (GATT, L2CAP CoC)            (NimBLE; regional TX cap: US +9 / EU +6 dBm)
                               │ I2S                   │ UART + I2C / GPIOs    │ PTT_REQ GPIO
                               ▼                       ▼                       ▼
                          TLV320AIC3104 codec     MAX14778 switches,      AND gate + BSS138 +
                          (48 kHz; HPLOUT TX,     TRS3221E RS-232,        PhotoMOS closure
                           ground-sensed RX)      CI-V buffer             (off unless driven)
                               │                       │                       │
                               ▼                       ▼                       ▼
                          AUDIO jack              SERIAL jack             AUDIO jack
                          tip (RX) / ring 1 (TX)  (TRRS)                  ring 2 (PTT)

                               ESP32-S3 USB OTG ── S2 ──┐   ┌── S1 ── radio USB-A port
                                                        │   │         (switched 5 V VBUS,
 USB-C ── 5.1 kΩ Rd ── BQ24392 ── USB2422 hub ── P2 ────┘   │          110–150 mA limit)
 (wired)               (BC 1.2)   (2-port)    └── P1 ───────┘
                                     S2 ◄──── direct link ────► S1  (Bluetooth mode: ESP32-S3 is
                                                                     USB host to the radio;
                                                                     wired mode: S1→P1, S2→P2)

 Switches: S1/S2 (TS3USB221A) default disconnected at boot/reset until firmware selects mode.
 Power:    USB-C 5 V (both variants) │ radio DC 13.8 V (variant R) │ vehicle 12 V (variant M)
           5V_RADIO (TPS7B8250-Q1 → TPS2553DBVR-1) supplies radio USB-A VBUS when source permits.
 Safety:   TLV803EA29 (2.93 V supervisor, both variants) resets MCU and gates PTT_EN;
           ESP32-S3 internal watchdog resets on lock-up (no external hardware watchdog).
```

- **USB switch defaults and host detection ([ADR-0012](decisions/ADR-0012-safety-isolation-audio-radio-usb.md) Decisions 3, 5; [ADR-0011](decisions/ADR-0011-power-revision.md) U1):**
  `S1` and `S2` (`TS3USB221A`) default to disconnected (`OE` pulled high) at
  power-on, in reset, and with the MCU unpowered so the radio USB port is never
  exposed to a host before firmware applies `WIRED_PORT_LOCK`. The `USB2422`
  hub stays in reset until USB-C VBUS is present; firmware distinguishes a
  configured USB host (`SUSP_IND`), a BC 1.2 charger (`BQ24392` `CHG_DET`), and
  a Type-C 1.5 A / 3.0 A source without interrupting Bluetooth or the radio USB
  host.
- **Bluetooth mode:** `S1` and `S2` join the radio USB port to the ESP32-S3,
  which is USB host to the radio's chips. The hub is idle (except when held out
  of reset on USB-C VBUS to detect host configuration via `SUSP_IND`).
- **Wired mode:** `S1` routes the radio port to hub port 1, and `S2` routes the
  ESP32-S3 (now a USB device) to hub port 2. The Bluetooth radio is off.
- **Switched, current-limited radio USB VBUS ([ADR-0012](decisions/ADR-0012-safety-isolation-audio-radio-usb.md) Decision 1; [ADR-0011](decisions/ADR-0011-power-revision.md) U2):**
  the radio USB-A port supplies switched, reverse-blocking 5 V (`5V_RADIO` from
  a `TPS7B8250-Q1` linear regulator on the input rail, gated by a
  `TPS2553DBVR-1` latch-off switch set to 110–150 mA, off at boot, reset, and
  MCU power loss) so VBUS-sensing radio USB-serial bridges can attach. The
  device still never powers a radio transceiver or charges batteries. Firmware
  controls `RADIO_5V_EN` and `RADIO_VBUS_EN`—enabling VBUS only when the active
  power source has headroom (vehicle supply, radio DC, Type-C ≥ 1.5 A, BC 1.2
  charger, or configured active USB host)—and reads the active-low open-drain
  fault output `RADIO_VBUS_FAULT`. On vehicle or radio DC power `5V_RADIO`
  regulates to 5.0 V; on USB-C power the linear regulator operates in dropout
  (3.65–4.5 V at the connector, bench-tested in #115), so radio USB VBUS is
  guaranteed on vehicle or radio DC power only.
- **Single shared ground, no galvanic isolation ([ADR-0012](decisions/ADR-0012-safety-isolation-audio-radio-usb.md) Decisions 6–10; [ADR-0013](decisions/ADR-0013-pcb-stackup-and-tooling.md) Decision 2):**
  Revision A uses a single shared ground plane across the AUDIO and SERIAL jack
  sleeves, radio USB-A port, and host USB-C port on **both variants**. There is
  no galvanic isolation barrier, moat, or `GND_ISO` domain: the audio
  transformers, serial digital isolators, isolated jack supplies, and
  `ADuM4160` are removed. PTT still closes through an optically isolated
  PhotoMOS relay (`AQY212EHAX`, off unless driven). When wired USB-C use forms
  a ground loop or common-mode RF path between a computer and a radio, an
  external USB isolator (or Bluetooth mode) removes it
  ([`constraints.md`](requirements/constraints.md) §6).
- **4-layer PCB and variant differences ([ADR-0013](decisions/ADR-0013-pcb-stackup-and-tooling.md) Decisions 1–2; [ADR-0011](decisions/ADR-0011-power-revision.md)):**
  both variants share one 4-layer PCB on JLCPCB stack-up `JLC04161H-7628` (L1
  parts and locked critical nets including 90 Ω USB pairs and single-ended
  audio with ground returns; L2 unbroken `GND` plane cut only by the antenna
  keep-out; L3 3.3 V, analog, and `5V_RADIO` pours plus non-critical routing;
  L4 non-critical routing and ground flood). Variants R and M differ **only in
  the power input chain**:
  - **Variant R (radio accessory / bench):** `0466.750NRHF` 0.75 A fuse →
    `SMBJ18CA` → `TPS26600` eFuse (0.40 A limit, 17.5 V cut-off) → `TPS2121`
    power mux between radio DC and USB-C 5 V.
  - **Variant M (automotive 12 V):** `0452002.MRL` 125 V fuse → `TPSMB91A` +
    `SMBJ26CA` TVS stack → `LM74800-Q1` with `DMTH15H017SPSWQ` back-to-back
    FETs (38.5 V cut-off; `BSS139` + 51 V zener VS feed) → 100 µF hybrid
    absorber capacitor + `SMBJ36A` backstop → common-mode choke, joined by a
    `TPS26600` eFuse (0.56 A, 4.1 V UVLO, 6.5 V OVP, soft start, reverse
    blocking—same part as variant R's input, one per board) for USB-C 5 V
    power so the vehicle battery is not drained with ignition off.
  - Both variants share the 2.2 µH `LMR43620MC3RPERQ1` 3.3 V buck, `GCT USB4105-GF-A`
    USB-C receptacle, `BQ24392` BC 1.2 detector, `TPS7B8250-Q1` +
    `TPS2553DBVR-1` radio VBUS path, and `TLV803EA29` 2.93 V supervisor.
- **Regional BLE TX-power jumper ([ADR-0014](decisions/ADR-0014-rev-a-regulatory-scope.md)):**
  Revision A is a non-commercial reference design. A hardware region jumper
  selects the firmware BLE TX-power ceiling at boot (US +9 dBm, EU +6 dBm;
  antenna gain and EU margin are bench-verified in #115).

## 3. Host transports per OS

From [host compatibility](research/host-compatibility.md) (#6) and
[ADR-0007](decisions/ADR-0007-protocol.md). The protocol runs over every
transport in the "protocol" columns.

| Host | BLE: GATT | BLE: L2CAP CoC | Wired: USB network (TCP) | Wired: CDC-ACM serial | Wired: USB audio (UAC1) |
|---|---|---|---|---|---|
| iOS / iPadOS | Yes | Yes | Built-in USB Ethernet driver; NCM **(verify, #18)** | **No** app access | Yes |
| macOS | Yes | Yes | NCM **(verify, #18)** | Yes | Yes |
| Android | Yes | API 29+ | NCM in Android 14 GKI kernels; interface bring-up **(verify, #18)** | Apps only (USB host API) | Yes (UAC1 subset) |
| Windows 11 | Yes | **No public API** | Yes (`UsbNcm.sys`) | Yes (`usbser.sys`) | Yes |
| Windows 10 | Yes | **No public API** | **No in-box NCM driver** | Yes | Yes |
| Linux | Yes | Yes (5.10+) | Yes (`cdc_ncm`) | Yes (`cdc_acm`) | Yes |

Which wired USB functions the device enumerates depends on the radio type,
because the ESP32-S3 has only 4 IN endpoints besides endpoint 0
([SPEC §14.1](../protocol/SPEC.md#141-usb-functions-and-the-endpoint-budget)).

## 4. Data paths

### 4.1 Bluetooth mode

| Function | Radio with USB serial + USB audio | Radio with USB serial + analog audio | Radio with SERIAL-jack serial + analog audio |
|---|---|---|---|
| **CAT** | Host `CAT_DATA` (port 1–4) ↔ ESP32-S3 USB host ↔ radio's USB-serial chip | Same | Host `CAT_DATA` (port 0) ↔ UART ↔ mode switches ↔ SERIAL jack |
| **Line settings** | `SERIAL_SET` → radio chip's line coding | Same | `SERIAL_SET` → UART; `SERIAL_JACK_MODE` → switches |
| **PTT** | `PTT_SET` / mapped `MODEM_LINES` → logical PTT → AUDIO-jack closure and/or RTS/DTR on the radio chip (`PTT_TARGETS`); or a CAT command | Same | `PTT_SET` / mapped `MODEM_LINES` → AUDIO-jack closure; or a CAT command |
| **RTS/DTR** | `MODEM_LINES` → radio chip (pass-through, guarded) or → PTT (`LINE_MAP`) | Same | `MODEM_LINES` → PTT only (the SERIAL jack has no RTS/DTR) |
| **RX audio** | Radio USB sound card → USB host → rate matcher → `AUDIO_FRAME` | AUDIO jack tip/sleeve → AC-coupled, ground-sensed input (no transformer, with PhotoMOS attenuator) → codec (48 kHz) → resampler → `AUDIO_FRAME` | Same as middle |
| **TX audio** | `AUDIO_FRAME` → jitter buffer → rate matcher → radio USB sound card | `AUDIO_FRAME` → jitter buffer → resampler → codec `HPLOUT` → AC-coupled TX network → AUDIO jack ring 1 | Same as middle |

Audio runs one direction at a time over Bluetooth, at 12 or 16 kHz, clocked by
the device's sample clock ([SPEC §9](../protocol/SPEC.md#9-audio-over-bluetooth-le)).

### 4.2 Wired mode

| Function | Radio with USB serial + USB audio | Radio with USB serial + analog audio | SERIAL-jack radio, profile network | SERIAL-jack radio, profile serial (default) |
|---|---|---|---|---|
| **USB functions** | Radio's chips (via hub) + NCM + CDC-ACM control port | Radio's serial (via hub) + NCM + UAC1 | NCM + UAC1 | CDC-ACM bridge + UAC1 |
| **CAT** | Host ↔ radio's own USB-serial chip (native driver) | Same | Protocol `CAT_DATA` over TCP ↔ SERIAL jack | Native COM/tty port ↔ SERIAL jack |
| **PTT** | Radio chip RTS/DTR or CAT; or control-port RTS/DTR, or `PTT_SET` → AUDIO-jack closure | Radio chip RTS/DTR or CAT; or `PTT_SET` over TCP → AUDIO-jack closure | `PTT_SET` / `MODEM_LINES` over TCP → AUDIO-jack closure | Bridge-port RTS/DTR → AUDIO-jack closure |
| **Audio** | Radio's own USB sound card (device audio idle) | Device's UAC1 sound card ↔ codec | Device's UAC1 ↔ codec | Device's UAC1 ↔ codec |
| **Configuration** | TCP or control port | TCP | TCP | Bluetooth only (or switch profile) |

iOS/iPadOS apps use only the TCP column; with a USB-serial radio they get no
CAT in wired mode, because the radio's chip is behind the hub
([SPEC §14.1](../protocol/SPEC.md#141-usb-functions-and-the-endpoint-budget)).

## 5. PTT safety state machine

Logical PTT is the OR of its active sources, gated by the fail-safes
([SPEC §8](../protocol/SPEC.md#8-ptt-and-modem-lines)). On both variants, the
hardware keeps the `AQY212EHAX` PhotoMOS closure open unless the MCU actively
drives `PTT_REQ` (held low by 4.7 kΩ) **and** the unified 2.93 V supervisor
(`TLV803EA29`, valid down to 0.7 V) releases `PTT_EN` to enable both the
`SN74LVC1G08` AND gate and the low-side `BSS138` series FET
([ADR-0012](decisions/ADR-0012-safety-isolation-audio-radio-usb.md) Decision 2; the
variant M `TPS3710` 7.0 V inhibit is removed so variant M can key on USB-C
power, [ADR-0011](decisions/ADR-0011-power-revision.md) M4), so a hung,
browned-out, or unpowered MCU cannot key the radio (REQ-PTT-008). RTS/DTR PTT
on a radio's own USB-serial chip is outside this circuit: at power-on, reset,
and MCU power loss `S1` is disconnected and radio VBUS is off, with per-chip
release behavior verified on the bench (#115).

```mermaid
stateDiagram-v2
    [*] --> Off: power-on / reset / brownout / watchdog (reason BOOT or FAULT)
    Off --> Keyed: a source activates\n(PTT_SET 1, armed line rises alone,\ntone sequence lead, pass-through line)
    Keyed --> Keyed: KEEPALIVE / PTT_SET 1 / MODEM_LINES\n(refresh keepalive)
    Keyed --> Off: every source released (RELEASED)
    Keyed --> Off: keepalive expired, protocol sources dropped (KEEPALIVE_TIMEOUT)
    Keyed --> LockedOut: max-TX timer expired (MAX_TX;\nnever, if the user disabled the timer)
    Keyed --> Off: firmware lock-up, internal watchdog resets the device\n(PTT off during and after; WATCHDOG reported afterwards)
    LockedOut --> Off: every source released
    LockedOut --> LockedOut: key attempt refused (LOCKED_OUT)
    Keyed --> Off: session end, link or transport lost,\nUSB unplug/suspend/reset, port closed,\nhost-mode or PTT config change
    LockedOut --> Off: session end / link lost
```

Per line mapped to PTT (RTS or DTR, `LINE_MAP` action 1), the arming rule that
keeps a port open from keying
([SPEC §8.4](../protocol/SPEC.md#84-arming-opening-a-port-must-never-key)):

```mermaid
stateDiagram-v2
    [*] --> Blocked
    Blocked --> Armed: line seen deasserted
    Armed --> Keying: line rises, other line doesn't rise in the same update
    Armed --> Blocked: both lines rise together (a port open)
    Keying --> Armed: line deasserted
    Keying --> Blocked: keepalive timeout / max TX / session start / SERIAL_OPEN / USB reset
    Armed --> Blocked: session start / SERIAL_OPEN / USB reset
```

Timers (defaults accepted by the maintainer, all configurable): keepalive
3000 ms (500–10 000 ms), max TX 300 s (at least 10 s, no upper bound; the
user can disable it). There is no external hardware PTT timer fitted (unfitted
dead-man stage footprints are reserved per
[ADR-0012](decisions/ADR-0012-safety-isolation-audio-radio-usb.md) Decision 2): after a
firmware lock-up the ESP32-S3's internal watchdog resets the device, with PTT
off during and after the reset (REQ-PTT-011). Every fail-safe path gets a
host-run firmware test (REQ-PTT-010, #14, #15).

## 6. Host-link and connection state machine

```mermaid
stateDiagram-v2
    [*] --> Boot: PTT off, S1/S2 disconnected, radio VBUS off
    Boot --> Detect
    Detect --> Wired: HOST_MODE forces wired, or USB-C host configures hub (SUSP_IND asserted)
    Detect --> Bluetooth: HOST_MODE forces Bluetooth (with sufficient power), or no configured host (radio/vehicle DC, detected charger, or Type-C >= 1.5 A)

    state Bluetooth {
        [*] --> Advertising
        Advertising --> Connected: host connects
        Connected --> Secured: encrypted with a bonded host\n(new bonds only inside the pairing window)
        Secured --> Session: HELLO on GATT or L2CAP CoC
        Session --> Session: HELLO again (restart)
        Session --> Advertising: link lost / supervision timeout (PTT off)
        Secured --> Advertising: disconnect
    }

    state Wired {
        [*] --> ProbeRadio: ESP32-S3 as USB host on the radio port
        ProbeRadio --> Enumerated: choose USB functions, switch S1/S2 to the hub, start the USB device stack
        Enumerated --> WiredSession: HELLO over TCP or the control port
        WiredSession --> Enumerated: TCP closed / new HELLO elsewhere (PTT off)
        Enumerated --> Suspended: USB suspend (PTT off)
        Suspended --> Enumerated: resume
    }

    Wired --> Detect: USB-C unplugged or USB reset (PTT off, USB stack restarted)
    Bluetooth --> Detect: a USB host appears on USB-C (auto mode; PTT off)
```

- **Pairing window:** new bonds only during a window opened by power-on or a
  pairing button (moved off strapping pins per
  [ADR-0012](decisions/ADR-0012-safety-isolation-audio-radio-usb.md) Decision 4; default
  120 s, configurable), closed early by the first new bond or by entering wired
  mode. Outside it only bonded hosts get past `Connected`
  ([SPEC §13.5](../protocol/SPEC.md#135-security-and-pairing)).
- **Unrecognized USB-C sources ([ADR-0011](decisions/ADR-0011-power-revision.md) R3, U1):**
  on USB-C power alone, a source with no Type-C ≥ 1.5 A advertisement, no
  BC 1.2 signature (`CHG_DET` low), and no hub configuration (`SUSP_IND`
  negated) stays in the staged ≤ 100 mA state with Bluetooth, codec, and radio
  VBUS off (and ≤ 2.5 mA in USB suspend).
- **Mode switches** restart the USB stack with PTT off throughout
  (REQ-FW-007, REQ-PTT-009). The Bluetooth radio is off in wired mode.
- **Reconnection:** after a Bluetooth link loss the device advertises again at
  once. Bonded hosts reconnect, send `HELLO`, read `CAPS` again, reopen ports
  and resend the time. The device keeps its configuration and the UTC mapping,
  but not session state: PTT, audio, open ports and CAT credit start fresh
  ([SPEC §8.7](../protocol/SPEC.md#87-session-end)).
- **Detection timing** (how long the device waits for enumeration before
  choosing Bluetooth, and how it probes the radio port first) belongs to #44
  **(verify)**.

## 7. Open items

- NCM on iOS/iPadOS/macOS and Android, BLE throughput per OS, and RTS/DTR at
  port open on Windows and macOS: bench tests (#18).
- Whether `esp_tinyusb` builds each wired composite, and RAM for lwIP on the
  -N8 (no PSRAM): #44.
- Wired-host access control and build-time removal of the USB network stack
  (design targets for CRA-level security and commercial licensees,
  [ADR-0014](decisions/ADR-0014-rev-a-regulatory-scope.md) §3.4): #64.
- Revision A bench verification (#115): per-radio USB VBUS enumeration and
  RTS/DTR release behavior, `5V_RADIO` in dropout on USB-C power, ground-loop
  noise without isolation, and antenna gain / EU TX-power ceiling.
- Known limitation (accepted): wired iOS/iPadOS with a USB-serial radio has no
  CAT (§4.2).
