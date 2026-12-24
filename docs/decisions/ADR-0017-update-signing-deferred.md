<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# ADR-0017: Update signing designed in but not enabled until EU sales; no production-locked units before signed OTA

- **Status:** accepted (2026-12-24, maintainer decisions below)
- **Date:** 2026-12-24
- **Issue:** #184
- **Supersedes in part:** [ADR-0014](ADR-0014-rev-a-regulatory-scope.md) §5
  ("Update signature" row of the profile table; "releases are signed and
  verified on update" for unit class D; the claim that production units can
  still be re-flashed for service)

## Maintainer decisions (2026-12-24)

1. **No production-profile (class P) units until signed over-the-air (OTA)
   updates exist.** The production eFuse profile (#174) stays a build option
   only.
2. **Keep planning for signed firmware, but don't use it initially:** update
   signing is not enabled for public releases or self-built (class D) units
   until it is needed, at the latest when units are placed on the EU market.

## Context

ADR-0014 §5 made two statements this ADR replaces:

- Development-profile (class D) releases are signed, and the running
  firmware verifies the signature before accepting an update.
- A production-locked (class P) unit "can still be re-flashed for service".

The #174 review found the second claim false. Release-mode flash encryption
with a device-generated key, plus secure download mode, means the host can't
pre-encrypt an image, so serial re-flash is effectively impossible. Until
signed OTA exists (#64 part 2, #44), a class P unit could never be updated.
For a unit sold in the EU from 2027-12-11, that conflicts with the CRA update
duty (Art. 13(8); [CRA](../references/index.md#eu-cra-2024-2847)).

The CRA applies only to products placed on the EU market in the course of a
commercial activity. Revision A is a non-commercial reference design
(ADR-0014), so the project carries no CRA duty today. Until it does, signing
adds key management and release steps with no user benefit beyond protection
against forged updates.

## Options considered

| Option | Pros | Cons | Sources |
|---|---|---|---|
| A. Keep ADR-0014: sign every release now | Forged-update protection from the first release | Key custody and signing steps before any update path exists; no legal need yet | ADR-0014 §5 |
| **B. Design for signing; enable it when needed (EU sales at the latest)** | No key management until it pays off; the design stays ready | Early releases have no signature check | Maintainer decision 2026-12-24 |
| C. Drop signing | Simplest | A commercial EU product can't meet Annex I without integrity protection for updates | CRA Annex I |

## Decision

Option B.

- **Class D (development and self-build) units and public releases:**
  unsigned. Updates are accepted without a signature check. USB re-flash stays
  open (unchanged).
- **Design for signing now.** The update path (#44, #64 part 2) is designed
  so that a signature check can be switched on without changing the image
  format, partition layout or protocol. Concretely:
  - room for a signature block in the image;
  - a build option that turns the check on;
  - a documented key-custody procedure, written but not yet used.
- **Enable signing** when the maintainer decides, and **before any unit is
  placed on the EU market** (CRA, from 2027-12-11), whether by the project or
  by a commercial licensee for its own units.
- **Class P (production-locked) units:** none until signed OTA exists and
  has been tested. The production profile stays a build option only, carrying
  a warning not to use it for shipping units until then (#174).
- **Secure Boot v2 and flash encryption** stay production-profile (class P)
  features for commercial manufacturers only (ADR-0014, unchanged).

## Consequences

- #174: add the warning to the production profile; it needs no other change
  (it already builds unsigned binaries).
- #44 and #64 part 2: design the update path for an optional signature check;
  tests cover both settings.
- ADR-0014's "bypassing the update signature check is a vulnerability"
  applies only once signing is enabled.
- `COMMERCIAL.md` and the licensee checklist: a licensee placing units on the
  EU market must enable signing with its own keys and must not lock units
  (class P) before signed OTA works.
- **Risk:** until signing is enabled, anyone who can deliver an update (over
  USB, or over Bluetooth once OTA exists) can install modified firmware.
  Bluetooth updates would still require a bonded, authorized host.
