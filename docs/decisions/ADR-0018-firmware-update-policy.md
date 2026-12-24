<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# ADR-0018: Firmware update policy: open USB flashing for owner firmware, authorized Bluetooth updates, no signing or locked units for now

- **Status:** accepted (2026-12-24, maintainer direction on #186)
- **Date:** 2026-12-24
- **Issue:** #186
- **Supersedes in part:**
  - [ADR-0017](ADR-0017-update-signing-deferred.md), Decision: "enable signing
    … before any unit is placed on the EU market". Signing is now enabled only
    when the risk assessment or a harmonised standard calls for it.
  - [ADR-0014](ADR-0014-rev-a-regulatory-scope.md) §5: a production-locked
    (class P) unit is no longer an expected way to ship.

## Maintainer decisions (2026-12-24)

1. **Owners may install their own firmware.** A buyer should be able to build
   and flash custom firmware.
2. **Do the minimum the EU requires, sized to the product's real risk.** The
   device is niche and low risk. It has no internet connection, and its
   updates come over USB or Bluetooth only.
3. The maintainer's impact judgements are recorded in the
   [risk assessment](../security/risk-assessment.md) §6:
   - radios block off-band transmission;
   - an unidentified transmission is low impact;
   - a stuck transmitter risks only the radio's own finals.

## Context

ADR-0017 kept update signing designed in and off for now, but required it
before EU sales. The maintainer then asked what the CRA actually requires.

- The CRA asks for an appropriate level of cybersecurity **based on the
  risks** (Annex I Part I (1)), set by the manufacturer's own risk assessment
  (Art. 13(2)–(3)).
- For integrity, it asks that programs and configuration be protected
  "against any manipulation or modification **not authorised by the user**"
  (Annex I Part I (2)(f)).
- It does not prescribe code signing, secure boot or locking. Firmware the
  owner chooses to install is, by that wording, authorised by the user.

The [risk assessment](../security/risk-assessment.md) rates update-related
risks low, provided remote updates are limited to authorized hosts with a
local confirmation. Physical access is treated as the owner's consent, as the
plain USB ports already are (maintainer decision 2026-09-25, SPEC §15.2).

## Options considered

| Option | Pros | Cons | Sources |
|---|---|---|---|
| A. Keep ADR-0017: sign releases before EU sales | Cryptographic authenticity of official images | Key custody and release steps with little added protection for this product; no CRA text requires it | ADR-0017 |
| **B. Authorized, user-confirmed updates; USB open; signing optional** | Meets Annex I (2)(c), (d), (f) for this risk level; owners keep custom firmware; nothing to lock or manage | No cryptographic proof that an image came from the project; a compromised bonded host plus a local button press could install modified firmware | [CRA](../references/index.md#eu-cra-2024-2847) Annex I; risk assessment |
| C. Secure boot and locking (class P) | Strongest | Blocks custom firmware; servicing problems (#184); disproportionate here | ADR-0014 §5, #174 review |

## Decision

Option B. For all units, public releases and self-builds:

1. **USB flashing stays open.** The ESP32-S3 ROM download mode and the update
   path over a USB cable accept any image, so owners can install custom
   firmware. Physical access is the owner's consent.
2. **Bluetooth (and any other non-cable) updates:**
   - only from a **bonded, authorized host** (SPEC §15);
   - only after a **local confirmation on the device** (a button press, or the
     local action that opens the pairing window). A host alone, even a
     bonded one, cannot start an update.
   - PTT is off and stays off throughout (AGENTS.md PTT fail-safe).
3. **Integrity on every update path:**
   - the image is checked with a SHA-256 digest before it is activated, and a
     corrupt or truncated image is rejected;
   - two OTA slots with **rollback**: an image that fails to boot or to
     confirm itself returns to the previous one;
   - the result is reported to the host (Annex I (2)(f): "report on
     corruptions").
4. **No code signing for now.** The image format and update path keep room
   for an optional signature check (ADR-0017), switched on by a build option.
   It is enabled if the risk assessment, a published harmonised standard or a
   market-surveillance finding calls for it.
5. **No locked units.** Secure boot and flash encryption are not used. The
   production eFuse profile (#174) stays an optional build that the project
   never requires. A commercial licensee may lock its own units only if it
   provides signed OTA and states that owners can't install custom firmware.
6. **Firmware the owner installs** is the owner's responsibility, and the user
   documentation says so. The project's CRA-facing statements cover only the
   firmware the project (or a manufacturer) ships.

## Consequences

- **Requirement edits** (to apply in a requirements PR):
  - **REQ-FW-006** reworded: "Updates over a non-cable link shall be accepted
    only from an authorized host after a local confirmation on the device;
    every update shall be integrity-checked (SHA-256) with rollback; USB
    flashing shall stay open; image signing shall be optional (build option),
    off by default."
  - **REQ-REG-017**: replace "and a signed image" with "and a published
    SHA-256 digest".
- **SPEC §15.4** ("accepts only signed images") must change when the update
  extension (0xE0–0xEF) is specified. That is a protocol change with a version
  bump (#14, #64).
- **#44 / #64 part 2:** design the update path to this ADR (local confirmation,
  digest, rollback, optional signature), with host tests for each path.
- **#174:** the production profile stays optional, with the warning already
  requested.
- **User guide (#65):** explain custom firmware, that the owner is responsible
  for it, and how to return to official firmware over USB.
- **Release workflow:** publish SHA-256 digests and the SBOM with each
  release, over HTTPS (GitHub releases).
- **Risk to watch:** if a harmonised CRA standard published in the Official
  Journal expects authenticated updates for this class of product, enable
  signing (point 4) before EU sales.
