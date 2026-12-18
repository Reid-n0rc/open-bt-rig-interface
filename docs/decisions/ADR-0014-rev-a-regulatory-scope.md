<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# ADR-0014: Revision A regulatory scope: a non-commercial reference design; market obligations sit with whoever places units on a market

- **Status:** accepted (2026-12-18, with the maintainer decisions below)
- **Date:** 2026-12-18
- **Issue:** #108 (parent #116; related #64, #80, #81, #113, #115)
- **Supersedes:** the parts of [ADR-0009](ADR-0009-eu-compliance.md) listed in §7

This record is engineering analysis of public texts, **not legal advice**. Items
marked **(lawyer)** or **(lab)** need that person's confirmation, and items
marked **(unverified)** could not be checked against a primary source in this
work. Nothing here states that the product complies with any rule; only the
maintainer states compliance status ([`GOVERNANCE.md`](../../GOVERNANCE.md)).

## Maintainer decisions (2026-12-18)

- **D1, D2, D4:** accepted as written (§2).
- **D3 and question 2, regional TX power by hardware jumper.** The board carries
  a region jumper (US / EU) that the firmware reads at boot:
  - **EU:** cap **+6 dBm** for now (§4); it may be changed in firmware after
    testing (#115 antenna gain, or a manufacturer's own e.i.r.p. measurement).
  - **US:** the **maximum the module's FCC grant permits**: 10.3 dBm conducted,
    so **+9 dBm**, the highest ESP-IDF step at or below it. Power above the
    grant isn't covered by the modular authorization without a new filing.
  - A manufacturer placing units on the EU market should make the region
    setting not user-changeable (for example a solder jumper fitted at
    assembly), because RED expects that a user can't set the radio out of
    compliance.
- **Question 1:** the maintainer doesn't plan to sell or regularly give away
  units, boards or kits; if that changes, §3.3 applies.
- **Question 4:** the EN 18031-1 work ends at a short plan (#64's second
  acceptance criterion changes accordingly).
- **Question 5:** public releases carry only the development-profile image.

## Context

[ADR-0009](ADR-0009-eu-compliance.md) (proposed, never accepted) made EU
conformity a design requirement for every variant, and REQ-REG-007 to -013 turned
that into project duties: a five-year support period, ten-year update hosting,
24 h / 72 h incident reporting, CE and WEEE marking, an EU economic operator.
The plan review behind [#108](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/108)
found that a volunteer, single-maintainer project can't carry those duties, and
that several FCC and automotive items were inconsistent or unchecked.

Facts that frame the decision:

- The hardware and firmware are **source-available under non-commercial terms**;
  selling boards, kits or units needs a commercial licence
  ([`COMMERCIAL.md`](../../COMMERCIAL.md)). The project itself sells nothing today.
- EU product law attaches to whoever **places a product on the market**, which
  means supply "in the course of a commercial activity"
  ([eu.md §11](../compliance/eu.md#11-who-carries-the-manufacturers-obligations);
  [CRA](../references/index.md#eu-cra-2024-2847) Art. 3(21)–(22);
  [Blue Guide](../references/index.md#eu-blue-guide-2022) §2.2–2.3).
- In the US, a home-built device that is not marketed, not built from a kit and
  built in quantities of five or fewer for personal use needs no equipment
  authorization; the builder is expected to use good engineering practice to
  meet the technical standards, and §15.5 (no harmful interference) still
  applies (47 CFR 15.23, read on eCFR; *proposed reference* `ecfr-47-15-23`).
- The module is the ESP32-S3-MINI-1-N8, FCC ID **2AC7Z-ESPS3MINI1**
  ([ADR-0008](ADR-0008-host-links-esp32-s3.md), [`fcc.md`](../compliance/fcc.md)).

Maintainer direction for this ADR (2026-12-18): adopt the fixes proposed in #108
as the decision; verify each claim; where a proposed fix is wrong or
non-compliant, keep it visible and add a marked **Deviation**.

## 1. Verification of the claims in #108

Verdicts: **holds**, **partly**, **wrong**, or **not assessed**.

| # | Claim in #108 | Verdict | What the sources say |
|---|---|---|---|
| 1a | `SECURITY.md`'s 7-day / 30-day goals contradict CRA Art. 14 (24 h early warning, 72 h notification), a ≥ 5-year support period and 10-year retention (REQ-REG-013) | **Partly** | The CRA numbers are right: Art. 14 (24 h, 72 h, final report 14 days after a fix or one month for incidents), Art. 13(8) (support period at least five years, unless the expected use time is shorter), Art. 13(9) and 13(13) (updates and technical documentation kept 10 years) ([CRA](../references/index.md#eu-cra-2024-2847); [eu.md §5](../compliance/eu.md#5-cyber-resilience-act-eu-20242847)). Art. 14 has applied since 2026-09-11, including to products placed before 2027-12-11 (Commission guidance C/2026/6013, points 209–215; *proposed reference* `eu-cra-guidance-c-2026-6013`). But these are duties of a **manufacturer** for products it has placed on the market, and the clocks start when it "becomes aware" of active exploitation or a severe incident. `SECURITY.md` is a researcher-facing disclosure policy of a project that places nothing on the market, so there is no breach today. The real contradiction is inside the project: REQ-REG-013 and ADR-0009 promise what `SECURITY.md` says it can't guarantee. |
| 1b | An EU authorised representative and WEEE registration in every Member State of sale are needed (€15k–€40k per year) | **Holds** for the duties; cost **(unverified)** | [WEEE](../references/index.md#eu-weee-2012-19) Art. 16–17 and [Regulation (EU) 2019/1020](../references/index.md#eu-msr-2019-1020) Art. 4, for a seller outside the Union ([eu.md §6.3, §7](../compliance/eu.md#63-weee-201219eu)). No primary source for the cost figure. |
| 1c | The total EU burden is $50k–$120k or more | **(unverified)** | An estimate; no primary source. Not needed for the decision: the duties in 1a and 1b alone can't be met by a volunteer project. |
| 1d | PolyForm Noncommercial forfeits the CRA's free and open-source software provisions (Art. 3(48)) | **Holds**, but it is not the deciding test | Art. 3(48) needs a licence granting all rights to use, modify and redistribute, and source that is openly shared; the Commission guidance (points 44–46) reads both conditions as cumulative. The firmware's licence restricts commercial use, so the firmware is not FOSS in the CRA's sense and the steward regime (Art. 24) and recital 18 don't apply. The test that decides scope is the general one: is the firmware **supplied in the course of a commercial activity**? Publishing it for non-commercial use is not; licensing it for payment is (see Deviation D1). |
| 1e | Shipping CDC-NCM (IPv4/IPv6, DHCP, mDNS, TCP) before 2027-12-11 risks RED Delegated Regulation 2022/30 "internet-connected" status, EN 18031-1/-2 and a notified body (Module B+C, $10k–$25k) | **Partly** | The risk exists only for units **placed on the EU market between 2025-08-01 and 2027-12-10**; [2022/30](../references/index.md#eu-red-da-2022-30) is repealed from 2027-12-11 ([2026/339](../references/index.md#eu-da-2026-339)). Whether the USB network makes the device "internet-connected" has two readings ([eu.md §4.2](../compliance/eu.md#42-is-the-device-internet-connected)). A notified body (Module B+C or H) is needed only if [EN 18031-1](../references/index.md#cen-en-18031-1)/-2 are not applied in full or their OJ restrictions are triggered ([RED](../references/index.md#eu-red-2014-53) Art. 17; [2022/2191](../references/index.md#eu-red-hs-2022-2191) rows 164–165). Cost **(unverified)**. A unit that is not placed on the market is not affected at all. |
| 2a | REQ-EMC-006 and eu.md §9 say CISPR 25 Class 3; [ADR-0004](ADR-0004-power-automotive.md) and #80 say Class 5: a contradiction | **Partly** | Inconsistent, not contradictory: REQ-EMC-006 says "Class 3 **or better**", ADR-0004 designs the input **filter** against Class 5 ([TI SLYY136](../references/index.md#ti-slyy136)), and #80 pre-scans against Class 5. What is missing is a stated pass/fail level. CISPR 25 classes are limits that vehicle makers choose for on-board receiver protection; no US or EU rule imposes a class on aftermarket equipment (UN R10 has its own ESA limits and uses CISPR 25 only for definitions and methods). So this is a project target, not a legal one. |
| 2b | UN R10 Revision 6 (06 series) is unread; verify its applicability before variant M is fabricated | **Partly; outdated** | The current text is the **07 series** (in force June 2025; 06-series approvals accepted until 2029-09-01, per test-lab notices; UNECE original **(unverified)**). A bilingual copy of a later-than-05 text was read (*proposed reference* `unece-r10-mlit`; edition not stated on the pages read **(unverified)**). It keeps paragraph 3.2.9 (aftermarket equipment not related to immunity-related functions needs no type approval; the manufacturer declares that the ESA meets the Regulation, in particular paragraphs 6.5, 6.6, 6.7, 6.8 and 6.9), as [eu.md §8](../compliance/eu.md#8-variant-m-in-vehicles-and-the-common-charger) quotes from the [05 series](../references/index.md#unece-r10-oj-2017). It also has a decision chart in paragraph 3.2.1 that eu.md doesn't mention: R10 applies to an ESA that is fastened to the vehicle so that it can't be removed without tools, or that is connected (permanently or temporarily) to the vehicle wiring harness other than through an R10-approved interface; otherwise R10 doesn't apply. See Deviation D4. |
| 3a | `fcc.md` §4 and #81 lack KDB 996369 D04 radiated spurious and band-edge spot checks with BLE active in the enclosure | **Holds** | D04 (v01, 2019-02-01, read in full; *proposed reference* `fcc-kdb-996369-d04`; v02 **(unverified)**): the host maker is "responsible ... to perform a limited set of transmitter module verification testing" (§1.0); testing with the transmitter operating can be "spot checking emissions", and verifying spurious emissions "is necessary even if only one module is installed" (§2.0(e), note 3); investigative measurements should confirm the spurious and **band-edge** limits (§3.1(a)); no filing of the results is required (§3.1). The module's grant makes the integrator responsible for this evaluation ([grant](../references/index.md#esp32s3-mini1-fcc-grant), [KDB 996369](../references/index.md#fcc-kdb-996369)). `fcc.md` §4 checks the grant conditions but has no transmitter spot check. |
| 3b | The 20 cm mobile-only and no-co-location restrictions need documenting | **Holds** as conditions; **already documented** | Grant note and module manual ([fcc.md §1.3 and §3](../compliance/fcc.md#13-rf-configuration-firmware)). The FCC filing list shows a Class II permissive change of 2025-12-24, with SAR testing, for another company's handheld host, which confirms that closer-than-20 cm use needs its own filing (fccid.io listing, read 2026-12-18; [filings](../references/index.md#fcc-2ac7z-esps3mini1-filings)). What is missing is the user-guide text (#65) and a firmware check that Wi-Fi stays off. |
| 3c | `ble_power.h` uses 2.33 dBi (the -1U's external antenna) as a guess for the -1's PCB antenna; `module-selection.md` §3.1 cites 3.96 dBi; ask Espressif for report R2112A1104-R1V1 to settle +6 dBm against +9 dBm | **Holds** on the wrong figure; **wrong** on the choice | 2.33 dBi is the -1U certification antenna ([datasheet](../references/index.md#esp32s3-mini1-ds) §10) and is the least conservative figure available. Three figures are on record for this FCC ID: 2.33 dBi (-1U, datasheet), 3.96 dBi (PCB antenna, FCC manual as read in [`module-selection.md`](../research/module-selection.md) §3.1) and 4.54 dBi (in the same manual for the connector variant per `module-selection.md` §3.2; a search summary of the FCC RF-exposure exhibit attributes it to the PCB antenna **(unverified)**; the FCC exhibit mirrors refused access). **+9 dBm is excluded under every figure**; the open choice is +6 dBm or +3 dBm (§4, Deviation D3). |
| 3d | `fcc.md` §1.5 needs UART0 download mode for Espressif's RF test firmware, while #64 burns eFuses that disable it: a deadlock | **Holds** for locked units | With Secure Boot v2 on, unsigned test firmware won't run, and secure download mode or a disabled download mode blocks loading it ([Secure Boot v2](../references/index.md#esp-idf-secure-boot-v2), [flash encryption](../references/index.md#esp-idf-flash-encryption)). The two-build strategy resolves it (§5). The deadlock is narrower than stated: D04 §3.6.2 accepts a normal paired Bluetooth link for host spot checks, so the FCC spot check needs no vendor test firmware. Only a full radio re-test (for example EN 300 328 in a lab that won't reuse Espressif's reports) needs fixed-channel test modes. |
| 4 | Bench gate for DRAM without PSRAM and the 8-channel USB host limit | **Not assessed** | Engineering, tracked in #115. Its only link here is that the USB network function must be removable at build time (§3.4). |
| 5a | Missing SPDX texts, CC-BY-SA-4.0 handling, `THIRD_PARTY_NOTICES` generator | **Not assessed** | Tracked in #113. |
| 5b | Seven of eight ADRs are proposed; 11 of 142 requirements are confirmed | **Holds** (updated) | Today: eight of nine ADRs are proposed (only ADR-0008 is accepted); 11 of 145 requirement rows are confirmed, 35 `verify`, 96 `draft`, 3 withdrawn. See §6. |

## Options considered

| Option | Pros | Cons | Sources |
|---|---|---|---|
| A. Keep ADR-0009 as written: the project designs for and carries EU duties | One design for the US and EU | The project can't meet Art. 14 deadlines, a support period, WEEE registration or an EU operator; its requirements promise what `SECURITY.md` disclaims | §1 rows 1a, 1b |
| **B. #108's fix: Rev A is a non-commercial reference design with cheap EU-ready hooks; market duties belong to whoever places units on a market** | Matches the licence model and the law's own trigger (placing on the market); keeps the cheap design choices; removes promises nobody can keep | A licensee has real work to do; the project must not imply conformity; the maintainer keeps some duties when licensing firmware for payment (D1) | §1; [`COMMERCIAL.md`](../../COMMERCIAL.md) |
| C. Drop every EU consideration from Rev A | Least work | Throws away hooks that cost almost nothing now and a board respin later (TX cap, RoHS parts, label space, EMC margins) | ADR-0009 option C |

## Decision

**Option B**, as proposed in #108, with the four deviations below.

### 2. Deviations from the fixes proposed in #108

Each keeps the issue's fix visible and says what replaces it and why.

**Deviation D1: duties can't be fully "assigned" to licensees.**
*Issue's fix:* "explicitly assigning CRA 24 h SLAs, WEEE, EU AR, UN R10, and
EN 18031-1 compliance to commercial licensees/manufacturers under `COMMERCIAL.md`."
*Finding:* for the **hardware product** this is how the law already works: the
licensee who sells units under its own name is the manufacturer
([eu.md §11](../compliance/eu.md#11-who-carries-the-manufacturers-obligations)),
and a copyright licence can describe that but not change it. For the
**firmware** it is incomplete. The Commission's CRA guidance says that when a
company licenses source code to another company as a product, the licensor "is
placing that source code on the market and is therefore subject to the CRA",
though not for the licensee's later adaptations (C/2026/6013, point 24 and
example 7; non-binding). So a paid commercial firmware licence to a licensee
serving the EU market would make **the maintainer a CRA manufacturer of that
software**, with Art. 13 and Art. 14 duties for it, whatever the licence says.
*Replacement:* `COMMERCIAL.md` states the allocation (§3.3), and no commercial
firmware licence covering the EU market is granted until the maintainer has
decided, with advice **(lawyer)**, how the firmware is supplied: for example
the licensee builds from the public source and is the manufacturer of its own
firmware build, or the maintainer accepts the software-manufacturer duties for a
priced, time-limited support term. This answers ADR-0009's open decision 4 as
far as public guidance can.

**Deviation D2: the boundary is drawn by activity, not by variant.**
*Issue's fix:* "Decouple Rev A Variant R (non-commercial hobbyist/US-focused
reference build ...) from Variant M and commercial EU market placement."
*Finding:* no rule turns on the variant letter. A hobbyist may build variant M
for their own vehicle, and a licensee may sell variant R in the EU. What
triggers duties is marketing (US) or placing on the market (EU).
*Replacement:* both variants stay in Rev A on one board
([ADR-0006](ADR-0006-variants-and-board-strategy.md)). **Variant R is the
reference build** the project verifies first and uses for the FCC pre-scan.
Variant M's vehicle-specific compliance work (UN R10 declaration, CISPR 25 lab
testing, EN 301 489 vehicular tests) is on the commercial side; its bench
robustness tests (#80) stay Rev A engineering tests, because they protect the
radio, the vehicle and PTT safety, and they are not compliance claims.

**Deviation D3: the TX-power question is +6 dBm or +3 dBm, not +6 dBm or +9 dBm.**
*Issue's fix:* request report R2112A1104-R1V1 "to confirm the exact conducted
power cap (+6 dBm vs +9 dBm)."
*Finding and replacement:* see §4. +9 dBm would need an antenna gain of
0.96 dBi or less, below every published figure. The request to Espressif stays
(#115), and the public FCC exhibits are added as a second, vendor-independent
source.

**Deviation D4: check UN R10's 07 series and its applicability chart; this is not a gate for building variant M.**
*Issue's fix:* "verify UN R10 06-series applicability before Variant M fab."
*Finding:* the 07 series is current, and applicability turns on the
paragraph 3.2.1 chart (§1 row 2b): a unit that is not tool-fastened to the
vehicle and is powered through an R10-approved interface, or not from the
vehicle harness at all, is outside R10; a unit hard-wired to the harness or
screwed down is inside it, as aftermarket equipment under paragraph 3.2.9
(declaration, no type approval, no E-mark). R10 is type-approval law for those
who supply vehicle components. It doesn't gate a private builder's own unit,
and under this ADR a commercial manufacturer decides it for its own product.
*Replacement:* the reading and the declaration move to the commercial side
(§3.3); eu.md §8 is corrected (§6.2). **(lawyer / lab):** national rules on
retrofitted equipment in vehicles were not researched.

### 3. Scope boundary

#### 3.1 What Revision A is

Revision A is a **reference design for self-build under the non-commercial
licences**, verified by the project on variant R first. The project does not
place units on any market, does not CE-mark, and does not state conformity with
any rule beyond what the maintainer records in `docs/compliance/`. If the
maintainer later sells or regularly distributes units, the maintainer is then a
manufacturer and §3.3 applies as it does to any licensee.

#### 3.2 What Revision A commits to (project side)

| Area | Commitment | Where |
|---|---|---|
| Module integration | FCC-certified module, its own PCB antenna only, keep-out and enclosure clearance per `fcc.md` §1.1–1.2, Wi-Fi off, BLE power cap (§4) | Schematic, layout, enclosure, firmware; design review (#75) |
| Documents | `fcc.md` (integration rules, label text, user statements); a user guide carrying the Part 15 statements, the 20 cm separation, "fixed or mobile use only" and a plain notice that a self-built unit is not CE-marked and has not been placed on the EU market (#65); a licensee compliance checklist (§6.2) | `docs/compliance/`, user guide |
| Labels | Enclosure keeps a recess sized for the FCC "Contains FCC ID" label **and** for CE, WEEE, type/serial and address markings. Project artwork carries only "Contains FCC ID: 2AC7Z-ESPS3MINI1". **No CE mark or WEEE symbol in project artwork or silkscreen**: a CE mark may be affixed only by a manufacturer who has completed the conformity assessment ([RED](../references/index.md#eu-red-2014-53) Art. 19–20) | Enclosure (#19), silkscreen |
| Tests (engineering evidence, `human-task`) | FCC Part 15B Class B pre-scan and the D04 spot check (radiated spurious and band edges, BLE streaming, in the enclosure) on variant R when equipment or a lab is available (#81); variant M bench robustness (#80); results published as measurements, not as a compliance statement | #80, #81 |
| Parts | RoHS-compliant parts, with the distributor's RoHS status in the BOM notes; REACH SVHC status where the distributor publishes it | Parts list |
| EMC design targets | FCC Part 15B Class B; EN 55032 Class B and EN 301 489-1/-17 as design targets; variant M: CISPR 25 Class 3 as the pass level, Class 5 as the conducted design target at the supply input (§6.1, REQ-EMC-006) | ADR-0004, ADR-0005 |
| Firmware security | The #64 CRA-level controls as **design targets**: LE Secure Connections bonding in a pairing window, wired-host approval, plain USB ports open by cable consent (maintainer decision 2026-09-25), no default passwords, factory reset, minimal services, signed release images checked on update, an SBOM per firmware release | REQ-HOST-014 to -017, REQ-FW-006, #64 |
| Vulnerability handling | `SECURITY.md` as it is: private reporting, volunteer goals, no guaranteed times, no support period. The project is not a manufacturer and makes no Art. 14 commitment | `SECURITY.md` |
| eFuses | Development profile only: nothing burned (§5) | Firmware build |

#### 3.3 What a commercial manufacturer must do itself

A licensee under [`COMMERCIAL.md`](../../COMMERCIAL.md), or the maintainer when
selling, is the manufacturer of what it sells and carries, at its own cost:

| Market | Duties |
|---|---|
| United States | Part 15B test and Supplier's Declaration of Conformity with a US responsible party; the D04 spot check on its production build and enclosure; host label and user statements; records (47 CFR 2.938); confirming that its build keeps every grant condition (`fcc.md` §4). Kits it sells are marketed devices, not home-built ones **(lawyer)** |
| EU, all units | RED conformity assessment (Art. 3.1(a), 3.1(b), 3.2), technical documentation, EU declaration of conformity, CE marking; its own e.i.r.p. measurement; RoHS documentation (EN IEC 63000) and REACH Art. 33; WEEE marking and registration per Member State; EU economic operator; GPSR distance-selling information; user information in the required languages ([eu.md §10–§12](../compliance/eu.md#10-conformity-route-declaration-and-technical-documentation)) |
| EU, placed before 2027-12-11 | Its own decision on "internet-connected" under 2022/30: build without the USB network function (§3.4), or apply EN 18031-1/-2 |
| EU, placed from 2027-12-11 | CRA: risk assessment, Annex I, conformity assessment, a support period of at least five years, update availability, SBOM, and Art. 14 reporting with its own contact and process; its own signing keys and production eFuse profile (§5) |
| Vehicles | The intended-use statement (is the unit vehicular?), EN 301 489-1 §9.6 tests, and the UN R10 reading and declaration (D4) |

The project gives licensees the design data, the test evidence it has, and a
security contact so they can report upstream (CRA Art. 13(6)). It gives no
compliance warranty.

#### 3.4 Firmware features by profile

| Feature | Development profile (Rev A, public releases) | Production profile (commercial) |
|---|---|---|
| BLE TX power cap | Same constant in both; the protocol can only lower it | Same; confirmed by the manufacturer's measurement |
| USB network function (CDC-NCM, DHCP, mDNS, TCP) | Built in, subject to the #115 memory gate; **removable by one build option**, with a host test that the no-network build exposes no IP stack | Manufacturer's choice (§3.3) |
| Update signature | Release images signed; the running firmware verifies the signature before accepting an update | Secure Boot v2 as well |
| UART0 ROM download, JTAG | Open (owner access by physical connection) | Secure download mode; JTAG disabled (§5) |
| Stored bonds and host tokens | Plain NVS; stated as a limitation in the user guide | Flash encryption |
| RF test mode | Bluetooth Direct Test Mode reachable only in a separately built test image | Same image signed by the manufacturer if a lab needs it on a locked unit |
| EN 18031-1 items beyond the CRA level | Not built. #64's written gap analysis is kept as a short plan and is closed as moot on 2027-12-11 unless a manufacturer commits to EU placement before then | Manufacturer's choice |

### 4. Antenna gain and module-integration obligations

**FCC (what a US build must keep).** Numbers from the
[grant](../references/index.md#esp32s3-mini1-fcc-grant) and `fcc.md`:

| Item | Value |
|---|---|
| Grant basis | Single modular, DTS, Part 15C; **conducted** power listed |
| BLE output in the grant | 0.0107 W = **10.3 dBm conducted**, 2402–2480 MHz |
| Antenna | The module's integral PCB antenna only. Any other antenna, including the -1U with an external antenna, is a different configuration needing a permissive change (grant note; D04 §3.5) |
| Effect of gain on the FCC limit | None at these levels: the grant is on conducted power, and the antenna can't be changed. The gain figure matters for the EU e.i.r.p. only |
| Firmware cap | **+6 dBm** nominal, 4.3 dB under the grant. The power setting Espressif used for the FCC test is in a confidential tune-up exhibit, so the margin also covers the unknown mapping from ESP-IDF level to conducted power ([`esp_bt.h`](../references/index.md#esp-idf-esp-bt-h-s3): 3 dB steps) |
| RF exposure | Mobile or fixed use, antenna ≥ 20 cm from people; no handheld or body-worn use without a new filing |
| Co-location | No other transmitter active; Wi-Fi off in every build |
| Placement | Keep-out per `fcc.md` §1.1; ≥ 15 mm clearance to the enclosure; no metal near the antenna |
| Host verification | D04 spot check: radiated spurious on the worst-case channel, and both band edges, with BLE streaming, in the final enclosure, radio USB host and wired modes exercised; Part 15B emissions with the radio idle or receiving (D04 §3.3–3.4). Required of whoever markets; a Rev A engineering test otherwise (§3.2) |

**EU (the hook kept for a later manufacturer).** Espressif's EU-type examination
lists BLE at **9.96 dBm e.i.r.p.** ([certificate](../references/index.md#espressif-s3-mini1-ce-cert)).
That is Espressif's measured maximum, not a legal limit: the limits are 20 dBm
e.i.r.p. and 10 dBm/MHz power spectral density, with extra medium-access rules
from 10 dBm e.i.r.p. ([EN 300 328](../references/index.md#etsi-en-300-328);
[eu.md §3.1](../compliance/eu.md#31-spectrum-art-32-en-300-328)). Staying at or
below 9.96 dBm keeps a product inside what the module's reports cover.
Conducted ceiling = 9.96 dBm − gain:

| Gain figure | Source | Conducted ceiling | Highest ESP-IDF step | e.i.r.p. at that step | At +9 dBm |
|---|---|---|---|---|---|
| 2.33 dBi | -1U external antenna (datasheet §10); in `ble_power.h` today; **wrong variant** | 7.63 dBm | +6 dBm | 8.33 dBm | 11.33 dBm: over |
| 3.96 dBi | PCB antenna, FCC module manual as read in `module-selection.md` §3.1 | 6.00 dBm | +6 dBm | 9.96 dBm, **zero margin** | 12.96 dBm: over |
| 4.54 dBi | Same filing; variant attribution **(unverified)** | 5.42 dBm | **+3 dBm** | 7.54 dBm | 13.54 dBm: over |

Decision for Rev A:

1. Replace the 2.33 dBi working figure with **3.96 dBi** in `ble_power.h`.
   The cap is set per region by the board's region jumper (maintainer
   decision): **EU +6 dBm** (`ESP_PWR_LVL_P6`), **US +9 dBm** (the highest
   step within the FCC grant's 10.3 dBm conducted).
2. Close the 3.96 or 4.54 question in #115 from **two** sources: Espressif's
   report R2112A1104-R1V1, and the public FCC exhibits for this FCC ID (the 2022
   test report and RF-exposure exhibit, and the "Antenna Gain Info" exhibit of
   the 2025-12-24 permissive change), opened in a browser. If the -1's gain is
   4.54 dBi, the EU cap becomes **+3 dBm**; the US cap is unaffected. (Maintainer
   decision: EU stays at +6 dBm until then, changeable in firmware.)
3. Because the 3.96 dBi case has no margin and the applied power can be up to
   2 dB under the request, the EU figure a manufacturer declares must come from
   its **own e.i.r.p. measurement** (§3.3) **(lab)**.

### 5. eFuse and secure-boot strategy

Principle (consistent with the #64 decision of 2026-09-25 that a physical cable
connection is the owner's consent, and with the non-commercial licences that
let an owner rebuild and reflash): **a self-built unit belongs to its builder
and stays unlockable; only a commercial manufacturer locks units, with its own
keys, on its own line.** eFuse burns can't be undone, and they don't change the
RF hardware.

| Unit class | Who | eFuses burned | Purpose |
|---|---|---|---|
| **D: development / self-build** (every unit the project or a hobbyist builds) | Builder | **None** | Normal use. UART0 ROM download and JTAG stay open; releases are signed and verified on update |
| **T: RF and EMC test units** | Project or manufacturer | **None, ever** | Same hardware as D, set aside and labelled; run Espressif's RF test firmware or the test image over UART0 ([hardware design guidelines](../references/index.md#esp32s3-hw-design)) |
| **P: production-locked** (commercial only) | The manufacturer, at end of line after functional test | Secure Boot v2 enable and its key digest(s), unused digest slots revoked; flash encryption in release mode with a device-generated key; JTAG disabled (pad and USB); direct boot disabled; **secure download mode** (preferred to disabling download, so a signed, encrypted image can still be re-flashed for service); anti-rollback | Units placed on a market under the CRA ([Secure Boot v2](../references/index.md#esp-idf-secure-boot-v2), [flash encryption](../references/index.md#esp-idf-flash-encryption); exact eFuse names from the ESP-IDF security workflow guide, *proposed reference* `esp-idf-security-workflows-s3`) |

Rules:

- **The default build must never burn an eFuse.** `sdkconfig.defaults` keeps
  Secure Boot and flash encryption off; the production options live in a
  separate, opt-in configuration file. CI builds both and fails if the default
  configuration enables either. Public firmware releases contain only the
  development-profile image, because a production bootloader locks any module
  it is flashed to.
- **Signing keys.** The project's release key signs public releases only. A
  manufacturer generates and guards its own Secure Boot key, because it must be
  able to issue updates through its support period (CRA Art. 13(8)). The project
  key is never burned into units the project doesn't control.
- **Order of work for a manufacturer.** All RF and EMC testing that needs vendor
  test firmware is done on T units. P units are declared electrically identical
  to T units. If a lab insists on testing a locked unit, the manufacturer signs
  the test image with its key **(lab:** confirm the lab accepts unlocked samples**)**.
- **`SECURITY.md` scope note.** On D and T units, reflashing through UART0 or
  JTAG with physical access is by design and is not a vulnerability. Bypassing
  the update signature check without that access is.
- The host D04 spot check needs none of this: a paired, streaming link is an
  accepted test condition (§1 row 3d).

### 6. ADR acceptance and requirements promotion

**Acceptance.** An ADR is accepted when the maintainer approves the PR that
sets its status ([`GOVERNANCE.md`](../../GOVERNANCE.md)). Proposed order:

1. **This ADR**, by approval of its PR.
2. **ADR-0009** in the same or the next PR: status changed to "superseded in
   part by ADR-0014" with the list in §7. It was never accepted, so it may still
   be edited.
3. **ADR-0002 to -0007** each after its revision issue merges (#105, #106,
   #107; ADR-0007 after #109 and #111), not before: accepting them now would
   freeze text that those issues change.
4. ADR-0010 after #76 fixes the board outline.

**Promotion rule.** A requirement moves to `confirmed` only when (a) the ADR in
its rationale is accepted, and (b) it holds no value still marked "(verify)".
A requirement the project no longer owns is `withdrawn`, with a pointer to the
licensee checklist. IDs are not reused.

#### 6.1 Proposed requirement edits (not applied here)

| ID | Now | Proposed | Why |
|---|---|---|---|
| REQ-REG-001 | verify, "candidate" | **confirmed**; drop "candidate" | ADR-0008 accepted; FCC ID recorded in `fcc.md` |
| REQ-REG-002 | verify | Reword: the module's integral PCB antenna only; keep-out and enclosure clearance per `fcc.md` §1.1–1.2; no antenna change. Stays `verify` until the layout review (#75) | §4; the antenna can't be chosen, so "approved antenna type and gain" misleads |
| REQ-REG-003 | draft | Reword: designed to Part 15B Class B, with a recorded pre-scan (#81); the SDoC is required of whoever markets units | §3.2, §3.3; 47 CFR 15.23, [15.101](../references/index.md#ecfr-47-15-101) |
| REQ-REG-004 | draft | Keep; add that project artwork carries no CE or WEEE mark | §3.2 |
| REQ-REG-005 | draft | Keep | Grant condition |
| REQ-REG-007 | draft | Reword: the design shall not prevent a manufacturer from meeting RED Art. 3.1(a), 3.1(b) and 3.2; the declaration and CE marking are the manufacturer's | Option B |
| REQ-REG-008 | verify | Keep one cap for all builds; basis "3.96 dBi (verify, #115)", cap +6 dBm, falling to +3 dBm if the gain is 4.54 dBi; add "no setting above +6 dBm" | §4, D3 |
| REQ-REG-009 | draft | Reword: every part RoHS-compliant with the distributor's status in the BOM notes; SVHC status where published. EN IEC 63000 documentation moves to the manufacturer | Cheap hook kept; documentation is a market duty |
| REQ-REG-010 | draft | Reword: the enclosure keeps label space for FCC and EU markings; EU markings are applied only by a manufacturer | §3.2 |
| REQ-REG-011 | draft | **Withdrawn** as a project requirement; moved to the licensee checklist. Rev A user-guide content goes to new REQ-REG-016 | §3.3 |
| REQ-REG-012 | draft | Split: keep "firmware and protocol are designed to the CRA Annex I Part I controls listed in #64" as a design target; remove the dated market clause; EN 18031-1/-2 reduced to "a short gap plan in #64, closed on 2027-12-11" | §3.4; 2022/30 repealed from 2027-12-11 |
| REQ-REG-013 | draft | **Withdrawn**; replaced by REQ-REG-017 (project) and the licensee checklist (support period, 10-year availability, Art. 14) | §1 row 1a |
| REQ-REG-014 | draft | Keep | Unaffected |
| REQ-REG-015 (new) | — | Before units are marketed in the US, the host shall pass a KDB 996369 D04 spot check (radiated spurious and band edges, BLE active, final enclosure); Rev A records one as an engineering test when a lab is available | §1 row 3a |
| REQ-REG-016 (new) | — | The user guide shall state the Part 15 statements, 20 cm separation, fixed or mobile use only, and that a self-built unit is not CE-marked; the firmware shall keep Wi-Fi off, checked by a build test | §1 row 3b |
| REQ-REG-017 (new) | — | Each firmware release shall carry an SBOM and a signed image; vulnerabilities are handled per `SECURITY.md` on a best-effort basis, with advisories published | §3.2 |
| REQ-EMC-006 | verify | Reword: variant M shall meet CISPR 25 **Class 3** (pass level, pre-scan); the supply-input filter is designed to **Class 5** conducted limits and the margin is reported | §1 row 2a; ADR-0004; #80 |
| REQ-EMC-008 | verify | Reword as a design target; lab tests and the vehicular-use declaration are the manufacturer's | §3.3 |
| REQ-EMC-009 | draft | Keep as a design target; cross-reference stays "Class 3" | Consistent with REQ-EMC-006 |
| REQ-FW-006 | draft | Reword: every release image is signed and the firmware verifies the signature before accepting an update, in all profiles; Secure Boot only in the production profile | §5 |
| REQ-FW-008 | draft | Add: UART0 download stays open in the development profile; the production profile uses secure download mode | §5 |
| REQ-FW (next free ID, new) | — | The default build shall not burn any eFuse; production security options shall be in a separate opt-in configuration; CI shall check both | §5 |
| REQ-HOST-013 | verify | Add: the USB network function shall be removable by a build option, with a test | §3.4 |

That is 20 requirement edits (14 rewords or status changes, 2 withdrawals and
4 new requirements); REQ-REG-005, REQ-REG-014 and REQ-EMC-009 are listed only
to show that they stay as they are.

#### 6.2 Proposed document edits (not applied here)

| File | Edit |
|---|---|
| `SECURITY.md` | State that the project is not a manufacturer placing products on a market and makes no CRA Art. 14 or support-period commitment; that a manufacturer runs its own process and may report upstream here; add the §5 scope note |
| `COMMERCIAL.md` | New section "Regulatory responsibilities": the licence transfers no compliance, the licensee is the manufacturer (§3.3); link to the checklist; firmware supply terms for the EU market decided per D1 |
| `docs/compliance/fcc.md` | §1.3: gain basis and cap (§4). §1.5: UART0 is for D and T units; cross-reference §5. §4: add the D04 spot-check line and say who needs the SDoC. New section on self-built units (47 CFR 15.23). Remove the stale supervisor text per #110 |
| `docs/compliance/eu.md` | Banner: scope per this ADR. §4.2: Rev A units are not placed on the market; the no-network build option. §8: the 07 series and the paragraph 3.2.1 chart (D4). §9 footnote: Class 3 pass, Class 5 conducted design target. §11: the Commission guidance on licensed source code (D1). §13: split the checklist into "design hooks" and "manufacturer" |
| `docs/compliance/commercial-licensee.md` (new) | The checklist of §3.3 with references |
| `docs/requirements/constraints.md` | §4: replace "EU conformity is required" with the Rev A scope and hooks. §3.2: Class 3 pass, Class 5 conducted design target |
| `docs/requirements/requirements.md` | §6.1; update "Open questions" (the EU decisions move to the manufacturer) and the traceability rows |
| `firmware/app/include/ble_power.h`, `firmware/platform/esp-idf/README.md` | 3.96 dBi basis; +6 dBm cap unchanged; test updated (a firmware issue, not this PR) |
| Issues #64, #80, #81, #115 | #64: EN 18031-1 plan reduced and dated; eFuse profiles. #80: pass level Class 3, design target Class 5. #81: add the D04 spot check; SDoC only if units are marketed. #115: add the public FCC exhibits as a source; the choice is +6 or +3 dBm |

## 7. What in ADR-0009 is superseded and what stands

| ADR-0009 item | Status under this ADR |
|---|---|
| Title and decision: "EU conformity is a design requirement for every variant"; "every variant is designed so that a manufacturer can place it on the EU market" | **Superseded in part.** The design intent stands as hooks (§3.2); it is no longer a project deliverable or a claim about any unit |
| `constraints.md` §4 "EU conformity is required, not optional" | **Superseded** (§6.2) |
| REQ-REG-006 withdrawn; REQ-REG-007 to -014, REQ-EMC-008, -009 added | **Superseded** by §6.1 |
| One BLE TX-power cap for all markets, ≤ 9.96 dBm e.i.r.p. and ≤ 10.3 dBm conducted | **Stands**; the gain basis is corrected (§4) |
| EMC targets (EN 301 489-1/-17, EN 55032 Class B, EN 55035, vehicular tests) | **Stand as design targets**; testing is the manufacturer's |
| RoHS parts; RoHS and REACH status in the BOM notes | **Stands**, at distributor-data depth |
| Enclosure and labels: CE mark, WEEE bin, addresses on product and packaging | **Superseded**: label space only; no CE or WEEE mark in project artwork |
| Protocol and firmware security recommendations (eu.md §4.4); SBOM | **Stand** as design targets through #64 |
| "A support period of at least five years, and a CRA Art. 14 reporting process in `SECURITY.md` before any unit is placed on the market" | **Superseded**: these belong to whoever places units on the market (§3.3, D1) |
| Security level decision of 2026-09-25: CRA level now; plan for EN 18031-1 with cost before building | **Stands**; the EN 18031-1 plan is reduced and ends on 2027-12-11 (§3.4) |
| Open decision 1 (is variant R vehicular?) | **Moved** to the manufacturer's intended-use statement |
| Open decision 2 (RED only, or RED plus UN R10 for variant M) | **Moved** to the manufacturer; the applicability test is recorded (D4) |
| Open decision 3 (EU economic operator and WEEE representative) | **Closed for Rev A**: none, because nothing is placed on the market; the manufacturer's duty |
| Open decision 4 (the firmware's CRA status under commercial licences) | **Partly answered** (D1); still needs advice before any EU-market firmware licence |
| Open decision 5 (support period length) | **Closed for the project**: none; a manufacturer's is at least five years |
| "Risks to verify" (antenna gain, lab acceptance of Espressif's reports, EN 62479, R10 text, CRA standards) | Antenna gain: narrowed (§4). R10: partly read (§1 row 2b). The rest: the manufacturer's |
| UKCA, Switzerland and ISED out of scope | **Stands** |

## Consequences

- The project's requirements stop promising what a volunteer project can't
  deliver, and `SECURITY.md` and the requirements agree again.
- Rev A keeps the low-cost hooks: TX-power cap, RoHS parts, label space, EMC
  margins, CRA-level security design, and a build without an IP stack.
- A commercial licensee gets a clear list of its own duties, and no compliance
  warranty. Licence talks must cover them.
- Self-built units stay open to their owners: no eFuses, UART0 available.
- Follow-up work: the edits in §6 (docs PRs after acceptance; firmware changes
  under #64 and a `ble_power.h` issue); #81 and #80 text; #115 antenna-gain item.
- **Questions for the maintainer:**
  1. Will you sell, or regularly give away, assembled units, boards or kits
     yourself? If yes, you are a manufacturer and §3.3 applies; that includes
     units lent to testers **(lawyer)**.
  2. +6 dBm with zero nominal EU margin until #115 closes, or +3 dBm now (§4)?
  3. How may firmware be supplied under a commercial licence for the EU market
     (D1) **(lawyer)**?
  4. Is it acceptable to end the EN 18031-1 work at a short plan (this changes
     #64's second acceptance criterion)?
  5. Does a public release carry only the development-profile image (§5)?
- **For a lawyer or a test lab:** whether the public non-commercial firmware
  release could itself be read as supply "in the course of a commercial
  activity" because paid licences are offered beside it (Commission guidance
  points 40–41 and 52 concern FOSS, which this firmware is not); at-cost club
  group builds and kits under FCC and EU rules; national rules on retrofitted
  vehicle equipment; whether a lab accepts unlocked test samples and Espressif's
  radio reports.
- **Unverified in this work:** KDB 996369 D04 v02 (v01 was read); the FCC test
  report, RF-exposure and antenna-gain exhibits (mirrors refused access); the
  UNECE original of the R10 07 series and the edition of the copy read; every
  cost figure in #108; 47 CFR 15.247 and 2.803 were not re-read.

### References to add (ids proposed; not yet in the manifest)

| Proposed id | Document |
|---|---|
| `fcc-kdb-996369-d04` | FCC KDB 996369 D04 Module Integration Guide (v01, 2019-02-01, read; fetch v02) |
| `ecfr-47-15-23` | 47 CFR 15.23, home-built devices |
| `eu-cra-guidance-c-2026-6013` | Commission guidance on the application of the CRA, C/2026/6013, OJ C, 17.11.2026 |
| `unece-r10-mlit` | UN Regulation No. 10, bilingual copy published by Japan's MLIT (replace with the UNECE 07-series text when fetched by hand) |
| `esp-idf-security-workflows-s3` | ESP-IDF v6.0 "Security features enablement workflows" for ESP32-S3 |
