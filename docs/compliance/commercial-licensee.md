<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Commercial licensee compliance checklist

This checklist summarizes the regulatory duties that sit with whoever places
units, boards, or kits built from `open-bt-rig-interface` on a market: a
commercial licensee under [`COMMERCIAL.md`](../../COMMERCIAL.md), or the
maintainer if the maintainer ever sells or regularly distributes hardware
([ADR-0014 §3.1, §3.3](../decisions/ADR-0014-rev-a-regulatory-scope.md#3-scope-boundary)).

> **Disclaimer:** This document is engineering analysis of public regulatory
> texts, **not legal advice**, and provides **no compliance warranty**. Nothing
> in this repository states that the design or any build complies with any
> standard or regulation; only the maintainer states project compliance status
> ([`GOVERNANCE.md`](../../GOVERNANCE.md)). Items marked *(confirm with
> counsel)* or *(confirm with lab)* require independent confirmation before
> placing units on a market.

Regulatory obligations attach to **commercial activity** (marketing in the
United States, placing on the market in the European Union), not to the board
variant (`R` vs `M`) ([ADR-0014 Deviation D2](../decisions/ADR-0014-rev-a-regulatory-scope.md#2-deviations-from-the-fixes-proposed-in-108)).

## 1. What the project provides vs. what the manufacturer owns

| Area | Provided by the project (Rev A reference design) | Not provided (owned by the manufacturer) |
|---|---|---|
| Design data | Source-available schematics, PCB layout, enclosure CAD, firmware source, and low-cost regulatory hooks (RoHS parts, enclosure label recess, region-jumper BLE power cap hook, build-removable USB network stack, CRA-level security design targets) | Conformity assessments, compliance declarations, or any compliance warranty |
| Test evidence | Engineering pre-scans and bench robustness measurements when available (published as measurements, not compliance claims) | Accredited lab compliance test reports, FCC SDoC, EU e.i.r.p. measurements, RED/EMC/safety/automotive reports |
| Markings & artwork | Enclosure recess sized for FCC and EU labels; project artwork carries only `Contains FCC ID: 2AC7Z-ESPS3MINI1` | CE mark and WEEE symbol artwork (affixed only after completing conformity assessment), manufacturer/importer/EU-operator address labels, packaging artwork |
| Security & updates | Private upstream vulnerability reporting in [`SECURITY.md`](../../SECURITY.md) (supporting CRA Art. 13(6)); unlocked development-profile public releases | CRA Art. 14 reporting process and contact, ≥ 5-year support period, 10-year update hosting, production Secure Boot signing keys, production-locked firmware images |

## 2. United States (FCC)

Reference: [`fcc.md`](fcc.md) and [ADR-0014 §3.3, §4](../decisions/ADR-0014-rev-a-regulatory-scope.md#4-antenna-gain-and-module-integration-obligations).

- [ ] **US responsible party and Part 15B SDoC:** Name a responsible party
  located in the United States, complete **FCC Part 15 Subpart B** Class B
  emissions testing (radiated limits per
  [47 CFR 15.109](../references/index.md#ecfr-47-15-109); AC conducted limits
  per [47 CFR 15.107](../references/index.md#ecfr-47-15-107) if marketed with
  or designed to be powered through an AC supply — *(confirm test setup with
  lab)*), and issue the Supplier's Declaration of Conformity
  ([47 CFR 15.101](../references/index.md#ecfr-47-15-101);
  [`fcc.md` §4](fcc.md#4-sdoc-checklist)).
- [ ] **KDB 996369 D04 host spot check:** Perform host transmitter verification
  on the production build in its final enclosure—radiated spurious emissions on
  the worst-case channel and both band edges with BLE actively streaming,
  exercising wired USB-C and radio USB host modes
  ([KDB 996369](../references/index.md#fcc-kdb-996369) D04 §2.0(e), §3.1,
  §3.3–3.4). A normal paired BLE link is an accepted test condition (D04 §3.6.2).
- [ ] **Confirm module grant conditions (`FCC ID: 2AC7Z-ESPS3MINI1`):** Verify
  that the production build preserves every condition of the
  [ESP32-S3-MINI-1 grant](../references/index.md#esp32s3-mini1-fcc-grant) and
  [`fcc.md` §1](fcc.md#1-integration-constraints):
  - integral PCB antenna only (any external antenna or `-1U` module requires a
    permissive change or new filing);
  - PCB antenna keep-out and ≥ 15 mm non-metallic enclosure clearance;
  - Wi-Fi disabled in every build (no co-located transmitter active);
  - BLE conducted TX power capped at **≤ +9 dBm** (the highest ESP-IDF 3 dB
    step at or below the 10.3 dBm conducted grant limit; see
    [ADR-0014 Maintainer decisions & §4](../decisions/ADR-0014-rev-a-regulatory-scope.md#4-antenna-gain-and-module-integration-obligations));
  - mobile or fixed use only with ≥ 20 cm separation from people (body-worn or
    handheld use requires a separate SAR filing).
- [ ] **Host label and user manual statements:** Apply the exterior host label
  (`Contains FCC ID: 2AC7Z-ESPS3MINI1`, Part 15 statement per
  [47 CFR 15.19](../references/index.md#ecfr-47-15-19), and unique product
  identification per [47 CFR 2.1074](../references/index.md#ecfr-47-2-1074);
  verify against [KDB 784748](../references/index.md#fcc-kdb-784748)) and
  include all required user statements
  ([47 CFR 15.19](../references/index.md#ecfr-47-15-19),
  [15.21](../references/index.md#ecfr-47-15-21),
  [15.105(b)](../references/index.md#ecfr-47-15-105),
  [2.1077](../references/index.md#ecfr-47-2-1077), 20 cm separation,
  mobile/fixed use only; [`fcc.md` §2–§3](fcc.md#2-host-label)).
- [ ] **47 CFR 2.938 records:** Retain compliance records required by
  [47 CFR 2.938](../references/index.md#ecfr-47-2-938), including design
  drawings and changes, production test procedures, test reports and setup
  photos, compliance information, and the signed Covered List statement
  (2.938(b)(2)).
- [ ] **Kits:** Marketed kits are not home-built devices exempt under
  47 CFR 15.23; treat marketed kits as subject to FCC equipment authorization
  *(confirm with counsel)*.

## 3. European Union — all units

Reference: [`eu.md`](eu.md) and [ADR-0014 §3.3, §4](../decisions/ADR-0014-rev-a-regulatory-scope.md#33-what-a-commercial-manufacturer-must-do-itself).

- [ ] **RED conformity assessment, technical file, EU DoC, and CE marking:**
  Complete conformity assessment under the
  [Radio Equipment Directive 2014/53/EU (RED)](../references/index.md#eu-red-2014-53)
  for Art. 3.1(a) (safety and RF exposure), Art. 3.1(b) (EMC:
  [EN 301 489-17](../references/index.md#etsi-en-301-489-17) with
  [EN 301 489-1](../references/index.md#etsi-en-301-489-1), EN 55035, EN 55032),
  and Art. 3.2 (spectrum: [EN 300 328](../references/index.md#etsi-en-300-328));
  compile technical documentation (RED Annex V, kept 10 years), sign a single
  **EU Declaration of Conformity** covering all applicable Union acts (RED,
  RoHS, and CRA from 2027-12-11), and affix the **CE marking** on the product
  and packaging only after conformity assessment is complete
  ([RED Art. 19–20](../references/index.md#eu-red-2014-53);
  [Reg. (EC) 765/2008](../references/index.md#eu-nlf-765-2008);
  [`eu.md` §3, §10, §12](eu.md#10-conformity-route-declaration-and-technical-documentation)).
  *(Confirm with lab whether Espressif's module certificate
  [0370-RED-4972](../references/index.md#espressif-s3-mini1-ce-cert) and radio
  reports may be reused as supporting evidence or whether full radio re-tests
  are required.)*
- [ ] **Manufacturer e.i.r.p. measurement and non-user-changeable EU region
  setting:** Measure the production build's actual e.i.r.p. *(confirm with lab)*
  to support the declared RF output power (RED Art. 10(8)(b)), and make the
  board's EU region selection **not user-changeable** (for example, a solder
  jumper fitted at assembly) so a user cannot configure the radio out of
  compliance ([ADR-0014 Maintainer decisions & §4](../decisions/ADR-0014-rev-a-regulatory-scope.md#4-antenna-gain-and-module-integration-obligations)).
  Note per Deviation D3: Rev A uses **+6 dBm** as the working EU cap (zero
  nominal margin at 3.96 dBi against Espressif's 9.96 dBm e.i.r.p. certificate
  figure), dropping to **+3 dBm** if `#115` or lab testing confirms 4.54 dBi
  antenna gain; +9 dBm exceeds 9.96 dBm e.i.r.p. under every published
  antenna-gain figure.
- [ ] **RoHS and REACH Art. 33:** Prepare
  [RoHS (2011/65/EU)](../references/index.md#eu-rohs-2011-65) technical
  documentation to **EN IEC 63000:2018**
  ([2020/659](../references/index.md#eu-rohs-hs-2020-659)), collect and
  maintain [REACH (1907/2006)](../references/index.md#eu-reach-1907-2006)
  Art. 33 SVHC information per constituent article
  ([CJEU C-106/14](../references/index.md#cjeu-c-106-14)), and submit ECHA SCIP
  notifications ([Waste Framework Directive](../references/index.md#eu-wfd-2008-98)
  Art. 9(1)(i)) if any constituent article exceeds 0.1 % w/w SVHC
  ([`eu.md` §6.1–§6.2](eu.md#61-rohs-201165eu)).
- [ ] **WEEE marking and Member-State registration:** Affix the
  [WEEE (2012/19/EU)](../references/index.md#eu-weee-2012-19) crossed-out
  wheeled bin symbol with date bar (EN 50419:2022), complete producer
  registration in **every Member State** where units are sold (through an
  authorized representative in each Member State if established outside the EU,
  Art. 16–17), and provide user and treatment-facility information
  ([`eu.md` §6.3](eu.md#63-weee-201219eu)).
- [ ] **EU economic operator:** Ensure an economic operator established in the
  Union (manufacturer, importer, authorized representative with written
  mandate, or fulfillment service provider) carries the
  [Regulation (EU) 2019/1020](../references/index.md#eu-msr-2019-1020) Art. 4
  tasks, with its name and postal address shown as required
  ([`eu.md` §7](eu.md#7-general-product-safety-and-the-eu-economic-operator)).
- [ ] **GPSR distance-selling and safety duties:** Provide
  [Regulation (EU) 2023/988 (GPSR)](../references/index.md#eu-gpsr-2023-988)
  Art. 19 information in online offers, maintain accident-notification
  readiness (Art. 20), and follow recall and remedy rules
  ([`eu.md` §7](eu.md#7-general-product-safety-and-the-eu-economic-operator)).
- [ ] **User information in required Member-State languages:** Supply
  instructions, safety information, frequency band and measured max e.i.r.p.,
  full or simplified EU DoC, WEEE information, and any REACH Art. 33 notices in
  every language required by the destination Member States
  ([`eu.md` §12](eu.md#12-marking-and-user-information)).

## 4. European Union — units placed before 2027-12-11 (RED 2022/30)

Reference: [`eu.md` §4](eu.md#4-red-cybersecurity-art-33def-and-en-18031) and
[ADR-0014 §3.3, §3.4](../decisions/ADR-0014-rev-a-regulatory-scope.md#34-firmware-features-by-profile).

- [ ] **Assess "internet-connected" status:** Make and document the
  manufacturer's own determination under
  [Delegated Regulation (EU) 2022/30](../references/index.md#eu-red-da-2022-30)
  (repealed from 2027-12-11 by
  [Delegated Regulation (EU) 2026/339](../references/index.md#eu-da-2026-339)):
  - **Option 1 (remove USB IP stack):** Build and ship without the USB network
    function (CDC-NCM, IPv4/IPv6, DHCP, mDNS, TCP) using the build-time removal
    option ([ADR-0014 §3.4](../decisions/ADR-0014-rev-a-regulatory-scope.md#34-firmware-features-by-profile))
    and document the rationale that BLE alone is not internet-connected.
  - **Option 2 (apply EN 18031-1/-2):** Apply
    [EN 18031-1:2024](../references/index.md#cen-en-18031-1) and
    EN 18031-2:2024 in full without triggering their Official Journal
    restrictions ([2022/2191](../references/index.md#eu-red-hs-2022-2191)
    rows 164–165), or complete conformity assessment through a notified body
    (Module B+C or H).
- [ ] **CRA Art. 14 reporting already in force:** Note that
  [CRA](../references/index.md#eu-cra-2024-2847) Art. 14 reporting has applied
  since 2026-09-11, including for in-scope products placed on the market before
  2027-12-11 (CRA Art. 69(3); Commission guidance C/2026/6013).

## 5. European Union — units placed from 2027-12-11 (Cyber Resilience Act)

Reference: [`eu.md` §5](eu.md#5-cyber-resilience-act-eu-20242847) and
[ADR-0014 §3.3, Deviation D1](../decisions/ADR-0014-rev-a-regulatory-scope.md#2-deviations-from-the-fixes-proposed-in-108).

- [ ] **Risk assessment, Annex I, and conformity assessment:** Complete a
  documented cybersecurity risk assessment, satisfy
  [CRA (EU) 2024/2847](../references/index.md#eu-cra-2024-2847) Annex I Part I
  and Part II essential requirements, complete conformity assessment (default
  category Module A under Art. 32(1)(a); verify against published CRA
  harmonised standards before 2027-12-11), and include Annex II user
  information.
- [ ] **Support period and 10-year retention:** Commit to a **support period of
  at least five years** with the end date (month and year) disclosed at
  purchase (Art. 13(8), 13(19)), and keep security updates and technical
  documentation available for **10 years** or the support period, whichever is
  longer (Art. 13(9), 13(13)).
- [ ] **SBOM and third-party due diligence:** Generate and maintain a
  machine-readable **SBOM** covering at least top-level dependencies (Annex I
  Part II(1)) and document due diligence on third-party components such as
  ESP-IDF, NimBLE, TinyUSB, and lwIP (Art. 13(5)).
- [ ] **Art. 14 vulnerability and incident reporting:** Operate the
  manufacturer's own vulnerability-handling contact and Art. 14 reporting
  process (24 h early warning, 72 h notification, and 14-day/1-month final
  report to the coordinating CSIRT and ENISA via the single reporting
  platform). Report upstream vulnerabilities affecting this reference design
  through [`SECURITY.md`](../../SECURITY.md) (supporting Art. 13(6)).
- [ ] **Firmware supply terms (Deviation D1):** Because the firmware's
  non-commercial license is not CRA-qualifying FOSS (Art. 3(48)), licensing
  firmware source code for payment as a product can trigger CRA manufacturer
  duties on the licensor (Commission guidance C/2026/6013, point 24 and example
  7). Agree on the CRA firmware supply structure before executing an EU-market
  commercial firmware license *(confirm with counsel)*.

## 6. Production security, signing keys, and RF test ordering

Reference: [ADR-0014 §5](../decisions/ADR-0014-rev-a-regulatory-scope.md#5-efuse-and-secure-boot-strategy).

- [ ] **Generate and guard manufacturer signing keys:** Generate and safeguard
  your own [Secure Boot v2](../references/index.md#esp-idf-secure-boot-v2)
  signing keys so you can sign and deliver security updates throughout your
  support period (CRA Art. 13(8)). Never burn the project's public release key
  into commercial production hardware.
- [ ] **Perform RF/EMC vendor-firmware tests on unlocked `T` units first:** Set
  aside and label dedicated **RF/EMC test (`T`) units** with **no eFuses
  burned** for any lab testing that requires Espressif's unsigned RF test
  firmware over UART0 (for example, full EN 300 328 fixed-channel radio tests;
  [hardware design guidelines](../references/index.md#esp32s3-hw-design)).
  Declare production-locked (`P`) units electrically identical to `T` units, or
  sign the test image with the manufacturer's own key if the lab insists on
  testing a locked unit *(confirm with lab that unlocked `T` samples are
  accepted)*. (The FCC KDB 996369 D04 host spot check accepts a normal paired
  BLE link and does not require vendor RF test firmware.)
- [ ] **Apply the opt-in production eFuse profile on the production line:**
  Public releases carry only the unlocked development profile. On commercial
  `P` units, after functional test at end of line, enable the opt-in production
  configuration:
  - [Secure Boot v2](../references/index.md#esp-idf-secure-boot-v2) enabled
    with manufacturer key digest(s) and unused digest slots revoked;
  - [Flash encryption](../references/index.md#esp-idf-flash-encryption) in
    **release mode** with a device-generated key;
  - JTAG disabled (pad and USB);
  - direct boot disabled;
  - **secure download mode** enabled (preferred over fully disabling download
    mode, preserving signed and encrypted service recovery);
  - anti-rollback enabled.

## 7. Vehicular and Variant M use

Reference: [`eu.md` §3.3, §8](eu.md#8-variant-m-in-vehicles-and-the-common-charger)
and [ADR-0014 §1 row 2b, Deviation D2 & D4](../decisions/ADR-0014-rev-a-regulatory-scope.md#2-deviations-from-the-fixes-proposed-in-108).

- [ ] **Intended-use statement:** Explicitly state in product documentation
  whether each marketed variant (Variant M, or Variant R if permitted in
  vehicles) is intended for vehicular use.
- [ ] **EN 301 489 vehicular EMC tests:** For any vehicular product placed on
  the EU market, perform the vehicular tests of
  [EN 301 489-17](../references/index.md#etsi-en-301-489-17) and
  [EN 301 489-1](../references/index.md#etsi-en-301-489-1) §9.6 (DC power-port
  conducted emissions, RF common-mode immunity, and ISO 7637-2 vehicular
  transients and surges).
- [ ] **UN Regulation No. 10 (07 series) applicability and aftermarket
  declaration:** Evaluate the unit against the **UN R10 paragraph 3.2.1
  applicability decision chart** (whether the ESA is fastened to the vehicle so
  it cannot be removed without tools, or is connected permanently or
  temporarily to the vehicle wiring harness other than through an R10-approved
  interface). Where UN R10 applies to aftermarket equipment with no
  immunity-related functions, verify requirements against the current UNECE
  07-series text (project reference currently holds the
  [05-series OJ copy](../references/index.md#unece-r10-oj-2017)), perform ESA
  emission testing as required, and issue the **paragraph 3.2.9 manufacturer
  declaration** (no type approval and no E-mark).
- [ ] **National retrofit and customer EMC rules:** Check national rules on
  retrofitted vehicle equipment and any OEM/fleet CISPR 25 class expectations
  in target markets *(confirm with counsel and lab)*.
