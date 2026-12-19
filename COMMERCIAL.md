<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Commercial Licensing

open-bt-rig-interface is **source-available**. Anyone can read, build, study
and modify it, but commercial use of the **hardware** and **firmware** needs a
commercial license from the copyright holder, Reid Crowe, N0RC.

| Part | License | Commercial use |
|---|---|---|
| Hardware (`hardware/`: KiCad designs, enclosure CAD) | [CC BY-NC-SA 4.0](LICENSES/CC-BY-NC-SA-4.0.txt) | Commercial license required |
| Firmware (`firmware/`) | [PolyForm Noncommercial 1.0.0](LICENSES/PolyForm-Noncommercial-1.0.0.txt) | Commercial license required |
| Protocol spec + golden vectors (`protocol/`), tools, CI | [MIT](LICENSES/MIT.txt) | Allowed |
| Documentation | [CC BY 4.0](LICENSES/CC-BY-4.0.txt) | Allowed |

See [`LICENSE`](LICENSE) for the per-path overview.

## What that means in practice

**Personal and amateur use is free. Always.** Build one for your own station,
modify it, experiment with it and share your changes non-commercially. The
firmware license explicitly covers "hobby projects, amateur pursuits" and
personal study. The hardware license covers any use that isn't "primarily
intended for or directed towards commercial advantage or monetary
compensation."

**Non-commercial organizations are welcome too.** The firmware license permits
use by charitable organizations, educational institutions, public research,
public safety and government institutions. Schools, EmComm groups and
non-profit clubs can build and use the design.

**The protocol is open to everyone, including commercial apps.** The
host-device protocol in `protocol/` (spec and golden vectors) is MIT, so any
app, open-source or commercial, can implement it and talk to the device
without a license from us. Only the hardware design and the device firmware
are restricted.

## What needs a commercial license

- Selling boards, kits, assembled units or refurbished units built from this
  design, including selling "at a small profit".
- Shipping this firmware, modified or not, in any product you sell or rent out.
- Incorporating the hardware design, or substantial parts of it, into a
  commercial product.
- Offering paid services built on the hardware or firmware, such as paid
  assembly, installation-as-a-service or programming services.

**Clubs or groups organizing at-cost group builds:** ask first. These requests
are considered case by case.

If you're unsure whether your use is commercial, ask before you start.

## The commercial option

A commercial license removes the non-commercial restriction for the hardware
and/or firmware under agreed terms, for example per-unit or per-product
royalties, a flat fee, or a no-cost license for approved community projects.
Attribution and any support terms can be part of the same agreement.

**Contact:** Reid Crowe, N0RC, via the contact details on
[github.com/Reid-n0rc](https://github.com/Reid-n0rc) or
[qrz.com/db/N0RC](https://www.qrz.com/db/N0RC). Include a sentence or two about
what you plan to build or sell, the expected volume, and your organization. You
can also open a GitHub issue titled "Commercial license inquiry" to start the
conversation. Don't put confidential details in a public issue.

## Regulatory responsibilities

A commercial license removes only the non-commercial copyright restriction. It
transfers **no** regulatory compliance status, certification, or compliance
warranty. Nothing in this repository claims that any build complies with any
standard; compliance notes in this repository are engineering analysis, **not
legal advice**, and only the maintainer states project compliance status
([`GOVERNANCE.md`](GOVERNANCE.md)).

- **Licensee as manufacturer:** Any commercial licensee placing products, kits,
  or units on a market is the manufacturer of what it supplies and carries all
  United States (FCC), European Union (RED, RoHS, REACH, WEEE, GPSR, CRA, EU
  economic operator), and automotive/vehicular (EN 301 489 vehicular clauses,
  UN R10) compliance obligations at its own cost. See
  [ADR-0014 §3.3](docs/decisions/ADR-0014-rev-a-regulatory-scope.md#33-what-a-commercial-manufacturer-must-do-itself)
  and the [commercial licensee compliance checklist](docs/compliance/commercial-licensee.md).
- **EU firmware supply terms (CRA):** Under European Commission CRA guidance
  (C/2026/6013), licensing source code for payment as a product can trigger CRA
  manufacturer obligations on the licensor because the firmware's
  non-commercial license is not CRA-qualifying free and open-source software
  ([ADR-0014 Deviation D1](docs/decisions/ADR-0014-rev-a-regulatory-scope.md#2-deviations-from-the-fixes-proposed-in-108)).
  Before any commercial firmware license covering the EU market is granted, the
  parties must decide—with legal advice—how firmware is supplied under the CRA.
- **Production security and signing keys:** Public firmware releases carry only
  the unlocked development profile and burn no eFuses. Commercial manufacturers
  must generate and guard their own Secure Boot v2 signing keys and apply the
  opt-in production eFuse profile (Secure Boot v2, release-mode flash
  encryption, JTAG disabled, direct boot disabled, secure download mode,
  anti-rollback) on their own production line
  ([ADR-0014 §5](docs/decisions/ADR-0014-rev-a-regulatory-scope.md#5-efuse-and-secure-boot-strategy)).
- **Vulnerability handling:** Commercial manufacturers must operate their own
  vulnerability-handling process, support period, and CRA Article 14 reporting,
  and may report upstream vulnerabilities affecting the reference design through
  [`SECURITY.md`](SECURITY.md).

## Third-party components

Third-party components (libraries, SDKs, reference designs) keep their own
licenses. They are **not** covered by the non-commercial terms or by a
commercial license from this project. Their required notices are in
[`THIRD_PARTY.md`](THIRD_PARTY.md). A commercial licensee must still comply
with those licenses.

## Contributions

To keep dual licensing possible, contributions require agreeing to the
contributor terms in [`CONTRIBUTING.md`](CONTRIBUTING.md#contributor-terms).

## Licensing history

Before the change to non-commercial terms (up to and including commit
`b4041a4` on `dev`), `hardware/` was licensed CERN-OHL-P-2.0 and `firmware/`
was MIT. At that point both directories contained only placeholder READMEs.
Copies obtained under those earlier terms remain under them. All later
versions are licensed as described above.

## Limits of these licenses

These licenses are copyright licenses. They cover the design files, firmware
and documentation in this repository. They don't cover general ideas,
techniques or functional behavior, and they don't stop someone from
independently designing a similar device. This page is not legal advice.
