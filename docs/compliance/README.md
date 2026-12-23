<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# docs/compliance

Regulatory analysis and engineering records for Revision A. Under
[ADR-0014](../decisions/ADR-0014-rev-a-regulatory-scope.md), Revision A is a
source-available, non-commercial reference design: the project builds low-cost
design hooks and records engineering measurements, while any commercial
licensee or manufacturer placing units, boards, or kits on a market carries all
market compliance obligations at its own cost.

> These files are engineering analysis, **not legal advice**, and make no
> compliance claim for any build. Only the maintainer states project compliance
> status ([`GOVERNANCE.md`](../../GOVERNANCE.md)).

- [`fcc.md`](fcc.md): ESP32-S3-MINI-1 (`FCC ID: 2AC7Z-ESPS3MINI1`) integration
  constraints, host label text, user manual statements, and the Part 15B SDoC
  and KDB 996369 D04 checklist.
- [`eu.md`](eu.md): EU legislation per variant (RED including cybersecurity,
  Cyber Resilience Act, RoHS, REACH, WEEE, GPSR, UN R10), harmonised standards
  with their OJ references, conformity route, declaration and technical file,
  markings and user information, and design hooks vs. manufacturer duties
  ([ADR-0014](../decisions/ADR-0014-rev-a-regulatory-scope.md), superseding
  parts of [ADR-0009](../decisions/ADR-0009-eu-compliance.md)).
- [`commercial-licensee.md`](commercial-licensee.md): Compliance checklist for
  commercial licensees (and the maintainer if ever selling or regularly
  distributing units), covering US FCC, EU RED/RoHS/REACH/WEEE/GPSR/CRA,
  production security and RF test ordering, and vehicular / Variant M duties.
