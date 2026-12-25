<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Cybersecurity risk assessment (Cyber Resilience Act)

| | |
|---|---|
| Product | open-bt-rig-interface, revision A, variants R and M (hardware and firmware) |
| Legal basis | [Regulation (EU) 2024/2847 (CRA)](../references/index.md#eu-cra-2024-2847), Art. 13(2)–(4), Annex I, Annex VII point 3 |
| Version | 1.0, 2026-12-24 (design stage) |
| Owner | Reid Crowe, N0RC (maintainer) |
| Related | [ADR-0014](../decisions/ADR-0014-rev-a-regulatory-scope.md) (regulatory scope), [ADR-0018](../decisions/ADR-0018-firmware-update-policy.md) (update policy), [`SECURITY.md`](../../SECURITY.md), [`protocol/SPEC.md`](../../protocol/SPEC.md) §13.5 and §15 |

## 1. Purpose and status

The CRA requires a manufacturer to assess the product's cybersecurity risks,
document the assessment, keep it up to date during the support period, and
include it in the technical documentation (Art. 13(2)–(4); Annex VII point 3).
The assessment must cover:

- the intended purpose and reasonably foreseeable use;
- the conditions of use, including the operational environment and the assets
  to protect;
- the time the product is expected to be in use;
- whether, and how, each requirement of Annex I Part I point (2) applies, with
  a clear justification where one does not;
- how Annex I Part I point (1) and the Part II vulnerability handling
  requirements are applied.

**Status.** Revision A is a non-commercial reference design, and the project
places no units on the EU market (ADR-0014). The CRA's obligations apply only
to products placed on the market from 2027-12-11 (Art. 71(2)). This document
is the design-stage assessment: it drives the firmware and protocol design
now. Whoever places units on the EU market adopts it as its own, completes the
items marked **manufacturer** in §9, and keeps it up to date. This includes a
commercial licensee, or the maintainer if the maintainer sells units.

**Review triggers.** Review the assessment:

- before any unit is placed on the EU market;
- when a new interface, transport or update path is added;
- when a vulnerability is reported (Art. 13(7));
- when a harmonised standard for the CRA is published in the Official
  Journal;
- at least once a year during the support period.

## 2. Product description

The device sits between an amateur-radio transceiver and a computer, phone or
tablet (the **host**). It carries three things between them:

- **receive and transmit audio**;
- **CAT** (serial radio control): frequency, mode, power and similar;
- **PTT** (keying the transmitter).

**Host links:**

- **Bluetooth LE**: GATT and an L2CAP channel. The device has no Wi-Fi; Wi-Fi
  stays off in firmware and a build test checks it (REQ-REG-016).
- **Wired USB-C**:
  - native USB serial ports;
  - a USB sound card;
  - an optional USB network interface to the host only (CDC-NCM, which can be
    removed by a build option; REQ-HOST-013);
  - the radio's own USB devices passed through a hub.

**Radio links:**

- AUDIO and SERIAL jacks: analog audio, PTT closure, CAT at TTL, RS-232 or
  CI-V levels;
- a USB host port for radios with built-in USB.

**Platform:** an ESP32-S3-MINI-1 module (FCC-certified, integral antenna)
running the project firmware (ESP-IDF v6.0.3, NimBLE). There is no internet
connection, cloud service or user account.

**Product category.** The product's core functionality is a radio
audio/control interface. In this assessment's reading it is not in any Annex III (important)
or Annex IV (critical) category, so conformity is by internal control
(Module A). The category closest to it is Annex III class I item 10, "physical
and virtual network interfaces". Commission Implementing Regulation (EU)
2025/2392 describes that category as products that "directly connect a device
to a network", including USB and Bluetooth adapters
([2025/2392](../references/index.md#eu-cra-2025-2392)). This device doesn't
connect the host to a network: its USB network interface reaches only the
device itself. Art. 7(1) applies the category by **core** functionality.

Maintainer position (2026-12-24): the device is not a network adapter. It
doesn't connect a host to the internet or to any IP network; it provides PTT,
CAT and a sound card for a radio. The optional USB network interface is a
point-to-point link between the host and the device itself, used only to carry
the control protocol (for hosts such as iPadOS that have no other wired
control path). It routes no traffic to other networks, and a build option can
remove it (REQ-HOST-013).
**Manufacturer:** confirm this classification before placing units on the
market. If it were class I, Module A would be allowed only with harmonised
standards applied in full (Art. 32(2)).

## 3. Intended purpose, foreseeable use and environment

**Intended purpose.** Licensed amateur-radio operators connect a transceiver
to a host so that host software can run:

- digital data modes;
- image modes;
- radio messaging and email systems;
- rig control.

Sessions are often long. Some stations run unattended, for example automated
digital-mode operation or scheduled message checks.

**Reasonably foreseeable use and misuse:**

- operation in a vehicle (variant M);
- several hosts bonded to one device;
- use by unlicensed people;
- owner-built or owner-modified firmware (ADR-0018);
- radios modified to transmit outside the amateur bands (an owner choice,
  outside this product's control).

**Operational environment:**

- a home station, a vehicle or a portable field setup;
- a Bluetooth range of tens of metres;
- physical access is limited to the owner and people near the station.

**Expected time in use:** about 10 years. Radios and stations last a long
time, so the support period a manufacturer sets (at least 5 years,
Art. 13(8)) should reflect this.

## 4. Assets

| ID | Asset | Why it matters |
|---|---|---|
| A1 | **Control of the transmitter (PTT)** | Keying sends a signal on air under the operator's licence and callsign |
| A2 | **Radio configuration via CAT** | Frequency, mode and power decide what is transmitted |
| A3 | **Audio paths** | Transmit audio is what is sent on air; receive audio is what is heard |
| A4 | **Firmware image** | Controls everything above |
| A5 | **Trust records**: Bluetooth bond keys, approved wired-host token hashes | Gate access to A1 to A3 |
| A6 | **Device configuration** (PTT timers, line maps, port locks) | Includes the safety timers |
| A7 | **Availability of the link** | Losing it interrupts operation; PTT must drop |
| A8 | **The host and the radio** as connected equipment | The device must not harm them (Annex I (2)(i)) |

There is **no personal data** beyond the bond identity addresses and token
hashes. There are no accounts, passwords, location, logs of user content or
network credentials.

## 5. Interfaces (attack surface) and threat actors

**Interfaces:**

- **I1 Bluetooth LE.** An unbonded central can read only the Info
  characteristic. Everything else needs an encrypted, LE Secure Connections
  bonded link (SPEC §13.5, §15.1).
- **I2 USB protocol control:** the CDC-ACM control port and TCP over the USB
  network. A host must be approved with a token during the pairing window
  (SPEC §15.2).
- **I3 Plain USB ports:**
  - native serial (data and RTS/DTR);
  - the radio's own USB devices.

  These are open by cable consent and can be restricted by `WIRED_PORT_LOCK`
  (SPEC §15.2).
- **I4 Firmware update paths:**
  - USB: ROM download mode and the update path over the cable;
  - Bluetooth: the update extension (planned, ADR-0018).
- **I5 Radio-side jacks and the radio USB port:** inputs from the radio
  (audio, CAT replies, USB devices).
- **I6 Physical:** the board, the flash and the JTAG/UART pads.

**Threat actors:**

- **T1 Nearby attacker** within Bluetooth range, without a bond.
- **T2 Malicious or compromised host software** on a bonded or approved host.
- **T3 Person with physical access** to the device.
- **T4 Malicious radio-side device** on the radio USB port or the jacks.
- **T5 Supply-chain compromise** of the project's dependencies, build or
  releases.

**Assumptions:**

- The owner controls who has physical access and which hosts are bonded.
- A host the owner has bonded or approved is trusted to the same degree as a
  USB cable plugged into it.

## 6. Method and impact judgements

**Method.** There is no harmonised standard for the CRA yet. This assessment
uses:

- a qualitative likelihood × impact rating (low, medium, high);
- threat enumeration per interface, in STRIDE style;
- the Annex I requirements as the control checklist.

When a harmonised standard is published in the Official Journal, map this
assessment to it and record the result in Annex VII point 5.

**Impact judgements** (maintainer, 2026-12-24):

- **Off-band transmission:** most radios refuse to transmit outside the
  amateur bands. That is a control in the radio, which this assessment relies
  on.
- **An unwanted or unidentified transmission inside the bands:** low impact.
  It is unlawful but causes no lasting harm, and enforcement is rare. A stuck
  carrier also blocks a frequency for other users while it lasts; the
  maximum-TX timer bounds that.
- **A transmitter left on too long:** the worst case is damage to the radio's
  final amplifier. That costs the owner money but harms no one else. Many
  radios also protect themselves (thermal and SWR limits).
- **No safety-of-life function** depends on the device. It carries no
  personal data of value, and it has no internet path to other systems.

Likelihood is rated low unless stated otherwise. An attacker needs to be
nearby (T1), to control the owner's own host (T2), or to have the device in
hand (T3). In each case they gain no more than the owner's own computer
already has: control of one amateur station.

## 7. Risk register

Columns: L = likelihood, I = impact, R = residual risk after the controls. The
status of each control is in §8.

| ID | Threat | Interface, actor | Assets | L | I | Controls | R |
|---|---|---|---|---|---|---|---|
| R1 | Unauthorized keying or CAT control over Bluetooth | I1, T1 | A1, A2, A3 | L | M | LE Secure Connections bonding only; legacy pairing refused; unbonded centrals see only Info; new bonds only in a 120 s pairing window opened by a local action (SPEC §13.5) | L |
| R2 | Active attacker pairs during the pairing window ("Just Works" offers no MITM protection) | I1, T1 | A1, A2, A5 | L | M | The window is short and opened only locally; it closes after the first new bond; `TRUST_LIST` lets the owner see and remove bonds (SPEC §15.3) | L |
| R3 | A host keys the transmitter and doesn't release it (bug, crash, lost link, malicious) | I1, I2, T2 | A1, radio | M | M | PTT off at boot, reset, brownout, disconnect, keepalive expiry (default 3 s) and watchdog reset; user-configurable maximum-TX timer (default 300 s); hardware default off (AGENTS.md, SPEC §8) | L |
| R4 | Malicious host software sends harmful CAT commands (frequency, power) | I1 to I3, T2 | A2 | L | L | Only bonded or approved hosts; the radio's own band limits; the owner chooses host software. The device passes CAT through and can't judge commands (accepted) | L |
| R5 | Unapproved wired host uses protocol control | I2, T3 | A1, A2, A6 | L | M | Token approval only during the locally opened window; until approved, only `HELLO`, `CAPS_GET`, `PING`, `AUTH` (SPEC §15.2) | L |
| R6 | Plain USB serial RTS/DTR keys PTT without approval | I3, T3 | A1 | L | L | Physical cable = owner consent (maintainer decision 2026-09-25); `WIRED_PORT_LOCK` levels 1–3 restrict it | L |
| R7 | Malicious firmware installed remotely | I4, T1, T2 | A4 → all | L | M | Non-cable updates only from a bonded, authorized host **and** after a local button press; SHA-256 check; rollback (ADR-0018) | L |
| R8 | Corrupt or interrupted update leaves a dead or unsafe device | I4 | A4, A7, A1 | M | M | Digest check before activation; two slots with rollback; PTT off during update (ADR-0018) | L |
| R9 | Firmware modified or flash read with physical access (bond keys extracted) | I4, I6, T3 | A4, A5 | L | L | Accepted: physical access is the owner's domain, and owners may install custom firmware (ADR-0018). Remove bonds or factory-reset a lost or sold device (SPEC §15.3) | L |
| R10 | Malformed protocol input crashes the device or corrupts memory | I1, I2, T1, T2 | A7, A1 | M | M | Bounded COBS/CRC framing; table-driven decoder; fuzzing in CI (#114); 100% line/branch test coverage gate; ASan/UBSan host tests; watchdog → PTT off | L |
| R11 | Bluetooth or USB flooding (denial of service) | I1, I2, T1, T2 | A7 | M | L | Send-priority queue (control before CAT before audio, SPEC §3.5); bounded queues; disconnect → PTT off. Radio jamming is out of scope | L |
| R12 | Malicious radio-side USB device or jack signals | I5, T4 | A7, A8 | L | L | Only the supported USB serial and audio classes are bound; unsupported devices are reported, not used; electrical protection on jacks (ADR-0012) | L |
| R13 | Device harms the host or the radio (bad USB descriptors, VBUS) | I2, I3, I5 | A8 | L | M | Standard USB classes; switched, current-limited radio VBUS off by default (ADR-0011, ADR-0012) | L |
| R14 | Vulnerable third-party component (ESP-IDF, NimBLE, mbedTLS, USB drivers) | T5 | A4 | M | M | Pinned versions; SBOM per release (#174); `THIRD_PARTY.md` ledger; vulnerability handling per §9 | L |
| R15 | Compromised build or release | T5 | A4 | L | M | CI builds from tagged source; release SHA-256 digests and SBOM over HTTPS; reviewed PRs, protected `dev`/`main` | L |
| R16 | Information leakage over Bluetooth before bonding (Info characteristic) | I1, T1 | — | L | L | Info carries only protocol and firmware version and capability flags; no user data | L |
| R17 | Lost or resold device keeps trust records | I6, T3 | A5 | L | L | `FACTORY_RESET` (protocol) and a local reset action erase configuration, bonds and approved hosts (SPEC §15.3) | L |

All residual risks are low. The product needs no further controls beyond
those listed, and no secure boot, flash encryption or code signing
(ADR-0018).

## 8. Annex I Part I: applicability and implementation

The requirement text is paraphrased from Annex I Part I. Status values:

- **implemented**: in firmware on `dev`, with tests;
- **specified**: in the protocol spec or an ADR, implementation tracked;
- **planned**: issue open.

| Req. | Requirement (paraphrased) | Applies | How it is met | Status |
|---|---|---|---|---|
| (1) | Appropriate cybersecurity level based on the risks | Yes | This assessment; controls in §7 | specified |
| (2)(a) | No known exploitable vulnerabilities at release | Yes | Release gate: check the SBOM against vulnerability databases and resolve open private reports before tagging; CI tests, fuzzing, reviews | planned (release workflow, #64) |
| (2)(b) | Secure by default; reset to original state | Yes | No default password anywhere; new bonds and wired hosts only in a locally opened window; plain ports open only by physical cable (justified, R6); PTT off by default; factory reset by protocol and local action | specified (SPEC §15); firmware partly implemented (#109, #148) |
| (2)(c) | Vulnerabilities addressable by security updates; automatic updates with opt-out, notification and postponement where applicable | Yes, partly | Updates over USB and authorized Bluetooth (ADR-0018). **Automatic installation doesn't apply:** the device has no internet connection and must not change firmware without a local confirmation, because it keys a transmitter. Notification is a host-app function: the device reports its firmware version in `DEVICE_INFO` and Info, so host apps can tell the user an update is available | specified (ADR-0018); planned (#44, #64) |
| (2)(d) | Protection from unauthorized access; report possible unauthorized access | Yes | Bonding and window rules (R1, R2, R5). Reporting: refused pairing and approval attempts are counted and shown to an authorized host, and `TRUST_LIST` shows every trusted host | specified; counters **planned** (#64) |
| (2)(e) | Confidentiality of stored and transmitted data | Yes, partly | In transit: Bluetooth LE Secure Connections encryption (AES-CCM). The USB cable is physical (owner's domain). At rest: bond keys and token hashes are not encrypted in flash; justified by R9 (physical access is trusted, there is no personal data of value, and encryption would block owner firmware) | implemented (Bluetooth); justified (at rest) |
| (2)(f) | Integrity of data, commands, programs and configuration against unauthorized change; report corruption | Yes | Commands: encrypted, authenticated links and CRC-16 framing. Programs: authorized, locally confirmed updates with a SHA-256 check and rollback; owner-installed firmware is by definition authorized by the user (ADR-0018). Configuration: stored with an integrity check, invalid blobs fall back to defaults (fuzz-tested). Corruption is reported to the host (`RESULT`, update status) | implemented (framing, config); specified (updates) |
| (2)(g) | Data minimisation | Yes | Stores only bonds, token hashes (not tokens), configuration and the UTC mapping; no user content kept | specified |
| (2)(h) | Availability of essential functions, also after an incident; DoS resilience | Yes | Watchdog reset; bounded queues and priority; rollback after a failed update; the device returns to a safe state (PTT off) on any fault | implemented (watchdog, PTT); specified (rest) |
| (2)(i) | Minimise impact on other devices or networks | Yes | Maximum-TX timer limits a stuck carrier on air; no internet traffic; the USB network reaches only the device; radio VBUS current-limited | implemented (TX timer); specified (rest) |
| (2)(j) | Limit attack surfaces, including external interfaces | Yes | No Wi-Fi (build-checked); minimal GATT (Info only before bonding); the USB network is optional and can be removed by a build option; plain ports can be locked; no debug services in releases; RF test mode only in a separate test image | specified; Wi-Fi check implemented (#174) |
| (2)(k) | Reduce incident impact with exploitation mitigations | Yes | ESP-IDF stack protection and memory-safe parsing patterns; the PTT hardware default is off, so a firmware compromise can't hold PTT through a reset; watchdog | specified (verify ESP-IDF options in the release build) |
| (2)(l) | Record and monitor relevant internal activity, with user opt-out | Yes, minimal | The device keeps reset reasons, PTT release reasons, counters of refused pairing and approval attempts, and update results, readable by an authorized host. No content logging. **Opt-out:** the counters hold no personal data, and a factory reset clears them; a configuration switch to disable them is planned | planned (#64) |
| (2)(m) | Securely remove all data and settings; secure transfer where applicable | Yes (removal); transfer doesn't apply | Factory reset erases configuration, bonds, approved hosts and the UTC mapping. There is no user data to transfer to another product | specified (SPEC §15.3); firmware in #148 |

## 9. Annex I Part II: vulnerability handling

The project's own commitment is best effort (ADR-0014, [`SECURITY.md`](../../SECURITY.md)).
Rows marked **manufacturer** are duties a manufacturer placing units on the
EU market must take on itself.

| Req. | Requirement (paraphrased) | How it is met | Who |
|---|---|---|---|
| (1) | Identify vulnerabilities and components; SBOM covering at least top-level dependencies | CycloneDX SBOM generated per firmware release (#174); `THIRD_PARTY.md` | Project (tooling); manufacturer (per product release) |
| (2) | Remediate without delay; security updates separate from feature updates where feasible | Patch releases on the release branch; tags `fw-v<semver>` | Project best effort; **manufacturer** commits to timelines |
| (3) | Effective, regular security tests and reviews | CI on every PR: host tests with ASan/UBSan, 100% coverage gate, fuzzing (#114), REUSE, reviews of safety and security PRs (GOVERNANCE.md); this assessment reviewed per §1 | Project |
| (4) | Publicly disclose fixed vulnerabilities, with severity and remediation | GitHub security advisories | Project; **manufacturer** for its products |
| (5) | Coordinated vulnerability disclosure policy | [`SECURITY.md`](../../SECURITY.md) | Project; **manufacturer** adds its own contact |
| (6) | Facilitate sharing; contact address for reports | GitHub private vulnerability reporting (`SECURITY.md`); Art. 13(6) upstream reporting to component maintainers | Project; **manufacturer** |
| (7) | Secure distribution of updates | Releases over HTTPS from GitHub with SHA-256 digests and an SBOM; on the device, authorized and locally confirmed updates with integrity check and rollback (ADR-0018) | Project; **manufacturer** for its channel |
| (8) | Disseminate security updates without delay, free of charge, with advisories | Free public releases and advisories | Project; **manufacturer** for the support period |

**Other manufacturer duties** (not part of this assessment, listed for
completeness):

- support period of at least 5 years (Art. 13(8)), with each update kept
  available for 10 years (Art. 13(9));
- reporting actively exploited vulnerabilities and severe incidents (Art. 14,
  applicable from 2026-09-11);
- user information (Annex II);
- technical documentation (Annex VII);
- EU declaration of conformity and CE marking.

See [`commercial-licensee.md`](../compliance/commercial-licensee.md).

## 10. Open items

- **Classification** (§2): a manufacturer confirms "not Annex III class I
  item 10".
- **(2)(d) and (2)(l):** refused-attempt counters, event reporting and the
  opt-out switch (#64).
- **(2)(c) and (2)(f):** the update path to ADR-0018: local confirmation,
  digest, rollback and status reporting (#44, #64). SPEC §15.4 still says
  "only signed images" and changes with the update extension.
- **(2)(a):** a release-gate step that checks the SBOM against vulnerability
  databases (release workflow).
- **(2)(k):** confirm the ESP-IDF hardening options used in release builds.
- **Requirements:** REQ-FW-006 and REQ-REG-017 wording per ADR-0018.
- When a CRA harmonised standard is cited in the Official Journal: map this
  assessment to it and revisit ADR-0018 point 4 (signing).
