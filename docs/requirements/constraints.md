<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Design constraints

The hard constraints every hardware, firmware and enclosure decision must meet.
Values marked **(verify)** are not yet confirmed. Each one belongs to a research
issue and must be confirmed (or corrected here) before a design depends on it.
Decisions that settle an open point are recorded in [`../decisions/`](../decisions/).
The numbered, testable form of these constraints is
[`requirements.md`](requirements.md).

## 1. What the device is

An interface between an amateur-radio transceiver and a host (phone, tablet or
computer), over Bluetooth LE or a wired USB-C connection (§2). It carries:

- **CAT serial:** transparent byte passthrough. The device never interprets the
  radio's command set.
- **PTT:** a dedicated PTT output, plus RTS/DTR-style control lines.
- **Audio:** RX audio from the radio to the host, and TX audio from the host to the radio.

## 2. Host compatibility

The device has two host links ([ADR-0008](../decisions/ADR-0008-host-links-esp32-s3.md)):
**Bluetooth LE**, using this project's versioned protocol
([`../../protocol/`](../../protocol/)), and **wired USB-C**, using standard USB
classes. The radio side works the same in both (§7).

| Host | Wired USB-C | Bluetooth LE |
|---|---|---|
| Windows, macOS, Linux | Native serial port (USB CDC-ACM) and sound card (USB Audio Class); no drivers. The protocol also runs over a USB network interface (CDC-NCM; not in-box on Windows 10) | Apps or host software that implement the protocol |
| Android | Sound card natively; serial through apps (USB CDC-ACM); the protocol over the USB network interface **(verify)** | Apps that implement the protocol |
| iOS / iPadOS | Sound card natively (USB-C devices); no app access to USB serial, so CAT, PTT and configuration go through apps that use the protocol over the USB network interface **(verify NCM on iOS)**; no CAT with radios whose serial is USB | Apps that implement the protocol |

Consequences:

- **No Bluetooth Classic.** SPP, HFP and RFCOMM are not used. Revision A uses the
  ESP32-S3-MINI-1 (§4, §10).
- **Wired mode is selected automatically** when a USB host enumerates the device
  on USB-C, Bluetooth mode otherwise, with a setting to force either. The
  Bluetooth radio is off in wired mode.
- **In wired mode, radios with their own USB port appear to the computer
  directly** (through an on-board USB hub): their USB-serial chip, and their
  sound card if they have one. The device adds its own USB sound card when the
  radio's audio is analog, and a **USB network interface** (CDC-NCM) that
  carries the protocol over TCP, so hosts without USB serial (iPhone, iPad)
  get CAT, PTT and configuration
  ([ADR-0007](../decisions/ADR-0007-protocol.md), maintainer decision
  2026-09-24, extending ADR-0008). The ESP32-S3's USB endpoints don't fit
  every function at once, so the device picks a function set per radio type:
  a USB serial port for configuration and AUDIO-jack PTT only with
  USB-serial + USB-audio radios, and, for SERIAL-jack radios, either the
  network interface or a USB serial port bridged to the SERIAL jack
  (a setting; the serial port by default) ([protocol §14.1](../../protocol/SPEC.md#141-usb-functions-and-the-endpoint-budget)).
- **No OS shows a Bluetooth LE device as a serial port or audio device
  natively.** Over Bluetooth, hosts need apps or host software that implement
  the protocol. User documentation must state this plainly.
- **Audio over Bluetooth LE:** at least 12 kHz / 16-bit mono, one direction at a
  time (192 kbit/s), over an L2CAP connection-oriented channel or GATT, using the
  2M PHY where the host supports it. Throughput to each OS **(verify)**,
  especially iOS. LC3 compression (permissively licensed implementation) is the
  fallback if raw PCM doesn't fit.
- **Audio over USB:** 48 kHz / 16-bit, USB Audio Class (UAC1 or UAC2, whichever
  every target OS supports without drivers **(verify)**).
- **RTS/DTR:** native in wired mode (USB CDC-ACM line state); protocol messages
  over Bluetooth and the USB network interface. PTT through the protocol's control channel, or through the
  radio's CAT command, must work regardless.
- Not required: Hamlib/FLrig-specific features, Wi-Fi, LE Audio (LC3 as a
  Bluetooth profile).

## 3. Power

### 3.1 Sources

- **The radio's USB port provides no power, and receives switched,
  current-limited 5 V.** Transceivers such as the FT-891, FT-710, FT-991A and
  IC-7300 have USB *device* ports (their internal USB-serial and codec chips),
  many of which sense VBUS to attach. The device supplies **switched,
  current-limited 5 V** (`5V_RADIO`, from a `TPS7B8250-Q1` linear regulator
  through a `TPS2553DBVR-1` switch: 110–150 mA limit, latch-off on fault,
  reverse-blocking, off at power-on, reset and MCU power loss;
  [ADR-0011](../decisions/ADR-0011-power-revision.md),
  [ADR-0012](../decisions/ADR-0012-safety-isolation-audio-radio-usb.md)) only
  when the active power source can support it (vehicle or radio DC, a BC 1.2
  charger, a Type-C 1.5 A / 3.0 A source, or a configured USB host). It never
  powers a radio transceiver or charges a radio battery. Full 5.0 V is
  guaranteed on vehicle or radio DC; on USB-C power the linear regulator is in
  dropout (3.65–4.5 V at the connector, bench-verified per radio in `#115`).
- **Radio accessory DC (preferred where available).** Some radios provide DC on
  an accessory jack. Documented limits: IC-7300 ACC 1 A, TS-590SG EXT.AT 4 A,
  K3 0.5 A, K3S 1 A, K4 1.5 A, all switched with the radio. The Yaesu "+13V"
  pins have no documented limit **(verify)**. Per-radio table:
  [`radio-interfaces.md`](../research/radio-interfaces.md#can-the-radio-power-the-interface).
- **USB-C 5 V sink (both variants):** phone charger, power bank or computer;
  Variant M also accepts USB-C power through its own reverse-blocking
  `TPS26600` eFuse ([ADR-0011](../decisions/ADR-0011-power-revision.md)).
- **12 V vehicle or station supply:** the automotive variant (§3.2).

### 3.2 Automotive 12 V input (variant M)

Must survive a harsh automotive environment. Target the 12 V-system levels of
**ISO 16750-2:2023** and **ISO 7637-2:2011** (level IV), confirmed in
[`power-automotive.md`](../research/power-automotive.md#1-test-levels) (#10;
clauses and sources there). The design is in
[ADR-0004](../decisions/ADR-0004-power-automotive.md) and
[ADR-0011](../decisions/ADR-0011-power-revision.md):

| Condition | Target |
|---|---|
| Normal operating range | 9–16 V |
| Cold crank | Operate down to about 6 V (4.5 V desirable), **or** brown out safely with PTT off ("normal" profile 4.5 V then 6.5 V; "severe" 3 V then 5 V) |
| Load dump | Test A (unsuppressed): 79–101 V, Ri 0.5–4 Ω, 40–400 ms, 10 pulses; test B (centrally suppressed): up to 35 V |
| Reverse battery | −14 V for 60 s, no damage |
| Jump start | 26 V for 60 s (ISO 16750-2:2023; 24 V in the 2012 edition) |
| ISO 7637-2 transients | Pulse 1 about −150 V; pulse 2a about +112 V; pulses 3a/3b about −220 V / +150 V |
| ESD | ±15 kV air (ISO 10605) **(verify)** |
| Temperature | −40 °C to +85 °C operating |
| Off-state drain | < 1 mA from the vehicle supply when off; auto power-down when the radio or ignition is off, drawing no operating current from the vehicle supply with the ignition off whether or not a USB source is connected ([ADR-0011](../decisions/ADR-0011-power-revision.md)) |

Design guidance (confirmed in the power-front-end issues, `#10` and `#105`):

- 125 V input fuse (`0452002.MRL`), ideal-diode / reverse-polarity controller
  (`LM74800-Q1` with depletion-FET VS pre-regulator), and high-pulsed-current
  blocking FETs;
- load-dump / transient TVS stack (`TPSMB91A` + `SMBJ26CA`) plus a low-ESR
  hybrid absorber capacitor with an `SMBJ36A` backstop ahead of the choke;
- reverse-blocking USB-C power stage (`TPS26600` eFuse, 0.56 A limit, soft
  start) joining the rail between the choke and pi filter so variant M runs
  from USB-C without drawing from the vehicle battery when ignition is off;
- AEC-Q100 wide-input buck converter with the unified **2.2 µH** buck inductor
  (shared with variant R);
- input common-mode choke plus damped pi filter;
- **low-EMI conversion** (silent-switcher or spread-spectrum), with the switching
  frequency chosen and filtered so it doesn't land on HF amateur bands;
- CISPR 25 **Class 3** as the pass level (pre-scan) for conducted and radiated
  emissions, with **Class 5** as the conducted design target at the supply input
  (margin reported; `#80`, [ADR-0014](../decisions/ADR-0014-rev-a-regulatory-scope.md));
- vibration-rated, locking connectors.

### 3.3 Radio-sourced / USB-C input (variant R)

- **13.8 V accessory input:** operates up to 15.9 V, protected by a 0.75 A
  board-level fuse (`0466.750NRHF`), bidirectional `SMBJ18CA` TVS, and
  `TPS26600` eFuse (0.40 A nominal / ≤ 0.45 A max current limit, 17.5 V
  overvoltage cut-off, reverse-polarity and reverse-current blocking) into the
  `TPS2121` power mux; stays within each radio's accessory-pin current limit
  and shares the unified **2.2 µH** buck inductor with variant M
  ([ADR-0011](../decisions/ADR-0011-power-revision.md)).
- **USB-C:** 5 V sink on both variants (USB PD not required; `TPS2121` mux on
  variant R, `TPS26600` eFuse on variant M, `BQ24392` BC 1.2 charger detector
  and −40 to +85 °C `USB4105-GF-A` receptacle on both).

### 3.4 Power budget **(verify)**

| Load | Estimate |
|---|---|
| Radio module (ESP32-S3-MINI-1), BLE active | about 0.1 A typical, 0.34 A peak (BLE TX at +20 dBm, datasheet) @ 3.3 V |
| USB hub (wired mode) | about 50–89 mA @ 3.3 V |
| Audio codec | about 20–50 mA @ 3.3 V |
| Radio USB VBUS (`5V_RADIO`, when enabled) | about 20 mA typical (VBUS sense), up to 150 mA max @ 5 V (0.75 W max; [ADR-0011](../decisions/ADR-0011-power-revision.md), [ADR-0012](../decisions/ADR-0012-safety-isolation-audio-radio-usb.md)) |
| Target total | about 1.5 W typical, 3 W peak (no isolated-supply load) |

The device supplies switched, current-limited 5 V (`110–150 mA`, latch-off on
fault) to the radio USB-A port only when the active power source can support it
(§3.1); it never powers a radio transceiver or charges a radio battery.

**USB-C budget (both variants):** draw at most **100 mA** before USB
configuration and **2.5 mA** average in USB suspend; draw more than 100 mA only
from a host that has configured the device (up to 500 mA), a BC 1.2 charger
(`BQ24392`), or a Type-C source advertising 1.5 A or 3.0 A on CC
([ADR-0011](../decisions/ADR-0011-power-revision.md)). In wired mode, the
device, hub and 150 mA radio VBUS limit fit within a 500 mA USB 2.0 host
budget (≤ 372 mA at 4.4 V). Report input droop or radio VBUS overcurrent faults
to the host rather than browning out.

## 4. Regulatory

- **Revision A scope ([ADR-0014](../decisions/ADR-0014-rev-a-regulatory-scope.md)):**
  Revision A is a non-commercial reference design for self-build. The project
  does not place units on any market, does not CE-mark or apply WEEE markings in
  project artwork or silkscreen, and makes no compliance claim.
- **FCC-certified radio module required** (`2AC7Z-ESPS3MINI1`, ESP32-S3-MINI-1-N8;
  [`../compliance/fcc.md`](../compliance/fcc.md)): use only the module's integral
  PCB antenna (no antenna change), follow keep-out and enclosure clearance
  (`fcc.md` §1.1–1.2), keep Wi-Fi off, observe 20 cm separation (fixed or mobile
  use only), and place no metal over the module antenna (unless certified with an
  external antenna). Project regulatory label artwork carries only the "Contains
  FCC ID: 2AC7Z-ESPS3MINI1" label, and neither project artwork nor PCB silkscreen
  carries a CE mark or WEEE symbol.
- **Regional BLE TX-power jumper (`#128`, ADR-0014):** the board carries a US/EU
  region jumper read at boot. **US** is capped at **+9 dBm** (highest ESP-IDF step
  ≤ 10.3 dBm conducted FCC grant limit); **EU** is capped at **+6 dBm** on the
  **3.96 dBi (verify, `#115`)** integral PCB antenna gain basis (≤ 9.96 dBm e.i.r.p.
  module EU test and below EN 300 328's 10 dBm adaptivity threshold), falling to
  **+3 dBm** if `#115` confirms 4.54 dBi. The host protocol can only lower BLE TX
  power below the active regional cap, never raise it. Commercial EU units must
  make the region setting non-user-changeable and verify e.i.r.p. by measurement.
- **Design hooks kept for a commercial manufacturer:**
  - **Parts:** every part is RoHS-compliant with the distributor's RoHS status
    in the BOM notes, and REACH SVHC status recorded where published.
  - **Enclosure label space:** sized for the FCC ID label and for EU markings
    (CE, WEEE, type/serial number, manufacturer and EU economic operator address);
    EU markings are applied only by a manufacturer.
  - **EMC and firmware security design targets:** FCC Part 15B Class B,
    EN 55032 Class B, EN 301 489-1/-17, variant M CISPR 25 (§3.2), and CRA Annex I
    Part I firmware and protocol controls (`#64`) as engineering design targets,
    plus a build option to remove the USB network function (ADR-0014 §3.4).
  - **Firmware security profiles and eFuses:** the unlocked development profile is
    the default (burns no eFuses; public releases carry only the development-profile
    image, with signed release images checked on update and UART0 download open);
    production security options (Secure Boot v2, flash encryption, JTAG and
    direct-boot disable, secure download mode, anti-rollback) live in a separate
    opt-in configuration (ADR-0014 §5).
  - **Engineering tests (measurements, not compliance claims):** FCC Part 15B
    Class B pre-scan and KDB 996369 D04 spot check (`#81`), and variant M bench
    robustness and pre-scan (`#80`), recorded when equipment or a lab is available.
- **Market obligations sit with any commercial licensee or manufacturer**
  ([`../compliance/commercial-licensee.md`](../compliance/commercial-licensee.md),
  [`COMMERCIAL.md`](../../COMMERCIAL.md)): FCC Part 15B SDoC (47 CFR 15.101) and
  KDB 996369 D04 spot check for marketed US units; and for EU market placement,
  Radio Equipment Directive (RED) conformity assessment, EU declaration of
  conformity and CE marking, RoHS technical documentation (EN IEC 63000), WEEE
  marking and registration, EU economic operator, GPSR, CRA conformity, Art. 14
  reporting and ≥ 5-year support period, and any UN R10 applicability reading and
  vehicular declaration.
- **ISED:** optional, later.

## 5. RF environment

The device operates next to HF transmitters of 100 W or more.

- PTT must **never** assert from RF pickup.
- Filter audio, CAT and PTT lines (ferrites and RC). The board uses one shared
  ground across both jacks and USB ports (§6); document the ground loops this
  allows, use ground-sensed RX audio (§8), and leave wired-USB ground loops to
  an external USB isolator or Bluetooth mode
  ([ADR-0012](../decisions/ADR-0012-safety-isolation-audio-radio-usb.md)).
- The device must not raise the receiver's noise floor: no switching harmonics
  or digital noise in the HF bands.

## 6. Safety and fail-safe

- PTT is **off** at power-on, reset, brownout, Bluetooth disconnect and
  watchdog timeout. At power-on, reset and MCU power loss, radio USB VBUS is
  also off and the radio USB data lines are disconnected
  ([ADR-0012](../decisions/ADR-0012-safety-isolation-audio-radio-usb.md)).
- **Layered hardware fail-safe ([ADR-0012](../decisions/ADR-0012-safety-isolation-audio-radio-usb.md)):**
  PTT switches through an optically isolated PhotoMOS relay (`AQY212EHAX`, off
  unless its LED is actively driven), gated by two switches in series: an AND
  gate with low-Z `PTT_REQ` drive (≤ 4.7 kΩ pull-down plus RF filter) and a
  low-side series FET controlled only by a unified **2.93 V** open-drain supply
  supervisor (`TLV803EA29`, valid down to 0.7 V, ≥ 130 ms recovery delay) on
  **both variants** (the earlier variant M 7.0 V `TPS3710` inhibit is removed
  so variant M can key PTT on USB-C power;
  [ADR-0011](../decisions/ADR-0011-power-revision.md)). No user control
  connects to an MCU strapping pin, and safety/USB-switch enables avoid
  strapping and power-up-glitch pins. Footprints for an optional AC-coupled
  dead-man stage are reserved (DNP in Revision A).
- The firmware enforces a maximum continuous TX time: user-configurable,
  default 5 minutes, no upper limit, and the user can disable it
  ([ADR-0007](../decisions/ADR-0007-protocol.md), maintainer decision 2026-09-25).
- **Firmware lock-up:** an ESP32-S3 internal watchdog resets the MCU within a
  few seconds, and PTT is off during and after the reset (hardware default).
  There is no hardware max-TX backstop
  ([ADR-0003](../decisions/ADR-0003-radio-interface-circuits.md)).
- **No galvanic isolation on either variant
  ([ADR-0012](../decisions/ADR-0012-safety-isolation-audio-radio-usb.md),
  [ADR-0013](../decisions/ADR-0013-pcb-stackup-and-tooling.md)):** the AUDIO
  and SERIAL jack sleeves, the radio USB-A ground and the host USB-C ground
  share one board ground. Audio transformers, serial digital isolators,
  isolated jack supplies and the ADuM4160 USB-isolator option are removed
  (`REQ-ISO-001`, `REQ-ISO-002` and `REQ-ISO-003`'s isolator option are
  withdrawn). PTT still switches through the optically isolated PhotoMOS relay
  above. Wired-USB ground loops and RF common-mode currents are left to an
  external USB isolator (or Bluetooth mode) when needed, and user documentation
  must state this plainly (`ADR-0012` Decision 10).
- **Variant M high-voltage spacing
  ([ADR-0013](../decisions/ADR-0013-pcb-stackup-and-tooling.md) Decision 2):**
  ≥ 0.8 mm clearance and creepage on every layer for nets exceeding 50 V (pads
  of unfitted parts included), with **0805** minimum part size (1206 preferred;
  no 0402 or 0603 between such a net and any other), and ≥ 0.5 mm on the
  protected input rail (≤ 40 V).

## 7. Radio interfaces

- **CAT:** TTL 3.3/5 V, RS-232 levels, Icom CI-V (single-wire open-collector
  bus); 4800–115200 baud. The mode is selected in firmware, and **every mode must
  survive any cable**: RS-232 levels (±15 V) on any SERIAL-jack contact must not
  damage the logic or CI-V paths, and vice versa. Use high-voltage analog
  switches (`MAX14778`) and an RS-232 transceiver (`TRS3221E`) whose drivers go
  high-impedance when disabled, running on the shared ground and 3.3 V rail
  with supply π-filters (no serial digital isolators). The ring-2 3.3 V output
  is protected against ±15 V faults without relying on firmware (Schottky clamp
  plus 100 mA PTC; [ADR-0012](../decisions/ADR-0012-safety-isolation-audio-radio-usb.md)
  Decisions 6, 12–13). Power-on default: 3.3 V logic.
- **PTT:** closure to the shared ground (AUDIO-jack sleeve) switched by an
  optically isolated PhotoMOS relay (`AQY212EHAX`, either polarity; §6,
  [ADR-0012](../decisions/ADR-0012-safety-isolation-audio-radio-usb.md)). Host
  RTS/DTR (native in wired mode, protocol messages over Bluetooth) map to this
  closure, or to the radio's USB-serial chip when the radio has one. The SERIAL
  jack has no RS-232 RTS/DTR contacts
  ([`radio-connectors.md`](radio-connectors.md)).
- **USB host:** for radios with their own USB port. The device is the USB host to
  the radio's USB-serial chip (CP210x including dual-port CP2105, FTDI, CH34x,
  CDC-ACM) **and** its built-in USB sound card (USB Audio Class 1.0), including
  through a USB hub inside the radio. Full speed (12 Mbit/s) is enough. It
  supplies **switched, current-limited 5 V VBUS** (`110–150 mA`,
  `TPS2553DBVR-1`, latch-off on fault, reverse-blocking; off at power-on, reset
  and MCU power loss, and enabled only when the power source allows, §3.1,
  [ADR-0011](../decisions/ADR-0011-power-revision.md),
  [ADR-0012](../decisions/ADR-0012-safety-isolation-audio-radio-usb.md)). Its
  data lines default to disconnected at power-on, in reset and when unpowered
  until firmware applies the host-mode and port-lock settings. In wired mode
  the same port is routed to the on-board hub so the computer reaches the
  radio's chips directly (§2).
- **Radio-type coverage, in both host modes:** radios with USB serial + USB
  audio; USB serial + analog audio; RS-232, 3.3 V logic or CI-V serial + analog
  audio.
- **Connectors:** two 3.5 mm TRRS jacks (AUDIO and SERIAL) with a fixed pinout
  that is compatible with existing cables made for that convention, plus a USB-A
  host port. Per-radio cables or harnesses (mini-DIN, 3.5 mm, DB9, USB), not
  per-radio boards. See [`radio-connectors.md`](radio-connectors.md).

## 8. Audio

- **Two radio audio paths, both on every board:** analog (the internal
  `TLV320AIC3104` codec, line level, transformerless, AC-coupled single-ended
  on the shared ground (not isolated) — `HPLOUT` headphone driver into ≥ 600 Ω
  (up to 2.0 Vpp full scale / 1.85 Vpp into 600 Ω), plus ground-sensed
  differential RX at the codec with a PhotoMOS-switched ~19.6 dB attenuator up
  to 6.8 Vrms;
  [ADR-0012](../decisions/ADR-0012-safety-isolation-audio-radio-usb.md)
  Decisions 8–9) and USB (the radio's built-in USB sound card, §7).
  The firmware uses USB audio when a radio sound card enumerates, with a manual
  override. In wired mode with a radio USB sound card, the computer uses that
  sound card directly and the device's audio path is idle.
- The internal codec runs at 48 kHz. The host path is at least 12 kHz / 16-bit (§2).
- **Rate matching:** a radio's USB sound card runs on its own clock. The firmware
  matches rates between it and the Bluetooth LE stream without audible artifacts
  or tone shift.
- ADC SNR ≥ 90 dB (A-weighted) **(verify with codec choice)**.
- Sample clock accuracy ±50 ppm or better (no tone shift).
- No automatic gain control, noise suppression or voice processing in the
  device path. Adjustable TX level.
- Fixed, measured latency.

## 9. Timing

- Clock sync from the host over Bluetooth. Scheduled TX starts within about ±20 ms
  of UTC.
- Optional firmware module: generate scheduled tone sequences on the device
  (FT8/FT4/WSPR/JS8-class modes). This isn't part of the core.

## 10. Firmware

- SDK and all firmware dependencies under permissive licenses (MIT, BSD,
  Apache-2.0, or similar). NDA-only SDKs are excluded. Permissive
  dependencies keep the project's own firmware licensable under both the
  non-commercial and the commercial terms ([`COMMERCIAL.md`](../../COMMERCIAL.md)).
  Dependencies keep their own licenses, with their notices in
  [`THIRD_PARTY.md`](../../THIRD_PARTY.md).
- No radio-specific logic in the core (transparent CAT).
- The protocol is versioned, with capability discovery. Configuration happens
  over Bluetooth.
- Every release image is signed and verified by the firmware before accepting an
  update, targeting the Cyber Resilience Act design controls
  ([ADR-0014](../decisions/ADR-0014-rev-a-regulatory-scope.md)); OTA remains
  optional. The default development build burns no eFuses; production security
  options (Secure Boot v2, flash encryption, secure download mode) live in a
  separate opt-in configuration.

## 11. Environmental and mechanical

| | Variant R | Variant M |
|---|---|---|
| Operating temperature | −20 °C to +60 °C | −40 °C to +85 °C |
| Enclosure material | PETG (3D printed) | **ASA** (or ABS), 3D printed; PLA/PETG soften in a parked car |

- **3D-printed enclosure:** parametric CAD source in `hardware/enclosure/`,
  printable without supports where possible, antenna keep-out respected, mounting
  and strain relief, space for the FCC ID label and the EU markings (CE,
  WEEE, type or serial number, manufacturer and EU operator address; EU markings
  are applied only by a manufacturer). STL/3MF are generated and
  attached to releases.
- Size target: **TBD by maintainer.**

## 12. Manufacturing and sourcing

- PCB and passive components follow [`pcb-fabrication.md`](pcb-fabrication.md)
  and [ADR-0013](../decisions/ADR-0013-pcb-stackup-and-tooling.md): JLCPCB
  standard **4-layer** stack-up (**`JLC04161H-7628`**, 1.6 mm nominal; 1 oz
  outer copper, 0.5 oz inner copper; L1 parts and critical signals, L2 unbroken
  `GND` plane cut only by the antenna keep-out, L3 power pours and non-critical
  signals, L4 non-critical signals and ground flood), **90 Ω ± 10 %** USB
  differential pairs on L1 over unbroken L2, 0402 resistors by default (0805
  minimum / 1206 preferred on variant M > 50 V nets per §6), MLCC capacitors
  rated at least 2× the node's nominal DC voltage with DC-bias derating
  checked, and DNP solder-paste stripping per variant in release fabrication
  outputs.
- At least two distributor sources for each key part (e.g. Digi-Key, Mouser, LCSC), with an
  active lifecycle status.
- BOM cost target: **TBD by maintainer.**

## 13. Tooling and documentation

- **KiCad ≥ 10.0.6.** The documented version must match the checked-in files
  ([`KICAD_VERSION`](../../KICAD_VERSION)), enforced by CI.
- **PCB placement, routing and QA gates
  ([ADR-0013](../decisions/ADR-0013-pcb-stackup-and-tooling.md)):** critical
  nets (`CRIT_*`) are placed and routed by hand in the KiCad GUI and locked
  before autorouting; [`KiCadRoutingTools`](https://github.com/drandyhaas/KiCadRoutingTools)
  at the pinned version in
  [`KICADROUTINGTOOLS_VERSION`](../../KICADROUTINGTOOLS_VERSION) routes only
  the remaining non-critical nets. **Schematics and project libraries** are
  edited directly, via scripts, or in the KiCad GUI. All KiCad changes are
  verified through `kicad-cli` ERC/DRC (see
  [`CONTRIBUTING.md`](../../CONTRIBUTING.md#hardware-contributions)), the
  critical-net lock gate
  ([`check_critical_locks.py`](../../tools/kicad_ci/check_critical_locks.py)),
  the datasheet pin-map gate
  ([`check_pinmap.py`](../../tools/kicad_ci/check_pinmap.py), where every
  non-exempt part's pin map is entered from the datasheet and checked by a
  second person or different agent), and per-variant DNP netlist checks.
- **PCB silkscreen:** project name, variant, `${REVISION}`, `${ISSUE_DATE}`,
  "Designed by Reid Crowe, N0RC", and the license mark. The revision is never
  hard-coded.
- Board variants (R = radio/USB-powered, M = mobile/automotive; others possible)
  share one core design
  ([ADR-0006](../decisions/ADR-0006-variants-and-board-strategy.md),
  [ADR-0013](../decisions/ADR-0013-pcb-stackup-and-tooling.md)): one board with
  KiCad 10 design variants `R` and `M`, differing only in the power input chain
  and field overrides (no isolation fitting differences,
  [ADR-0012](../decisions/ADR-0012-safety-isolation-audio-radio-usb.md)).
