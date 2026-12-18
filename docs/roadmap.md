<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Roadmap: revision A

This document is the plan for the first revision (revision A) of the
source-available Bluetooth radio interface. The **live checklist is tracking
issue [#22](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/22)**.
This file explains the order, the dependencies, what "done" means for each
phase, and which checks gate a merge. Keep the two in sync (see
[Keeping this document current](#keeping-this-document-current)).

👤 marks a `human-task` issue: it needs a person, physical hardware or
accounts, and isn't for agents.

## Goal

A **source-available hardware and firmware** interface between an amateur-radio
transceiver and a host that carries **CAT serial, PTT (CAT command, RTS/DTR,
direct PTT line) and full-duplex audio**. It connects over two host links
([ADR-0008](decisions/ADR-0008-host-links-esp32-s3.md), accepted;
[`constraints.md`](requirements/constraints.md) §2):

- **Bluetooth LE**, using this project's versioned protocol
  ([`protocol/`](../protocol/)). Bluetooth Classic (SPP, HFP, RFCOMM) is not
  used; over Bluetooth, hosts use apps or host software that implement the
  protocol.
- **Wired USB-C**, using native USB classes (USB CDC-ACM serial and USB Audio
  Class, plus an optional USB CDC-NCM network interface carrying the protocol
  over TCP for hosts without USB serial such as iOS/iPadOS).
- **Same radio-side support in both modes:** radios with USB serial + USB audio,
  USB serial + analog audio, or RS-232 / 3.3 V logic / CI-V serial + analog
  audio.
- **Variants:** **R** (powered from the radio's accessory DC or USB-C) and **M**
  (automotive 12 V, harsh environment).
- **Enclosure:** 3D printed.
- **Constraints:** [`docs/requirements/constraints.md`](requirements/constraints.md).

## Merge gates

Every PR targets `dev` and links its issue (`Closes #N`). Signed commits (SSH or
GPG) are preferred but not required (see [`AGENTS.md`](../AGENTS.md)). In addition:

| Change in the PR | Must pass before merge |
|---|---|
| Any file | **`REUSE lint`**; **`KiCad version consistency`** (`KICAD_VERSION` against every checked-in KiCad file and every doc quoting `KiCad ≥ 10.0.6`); **`Silkscreen revision check`**; **`CI gate`** (path-filtered on PRs to `dev`, full regression before releases; #91). |
| A schematic (`*.kicad_sch`) | **`KiCad ERC/DRC gate`**: **ERC** on the project's root schematic (`kicad-cli sch erc`). KiCad's default severity: **errors and warnings fail**; excluded items with a documented justification pass. |
| A PCB (`*.kicad_pcb`) | **`KiCad ERC/DRC gate`**: **DRC** with `--schematic-parity --refill-zones` (`kicad-cli pcb drc`). KiCad's default severity: **errors and warnings fail**; excluded items with a documented justification pass. Plus the **`Silkscreen revision check`** (`${VARIANT}` and `${REVISION}` on the front silkscreen, title-block revision matching the `rev<X>` folder and tag). |
| Project, design rules or libs (`*.kicad_pro`, `*.kicad_dru`, lib tables, `hardware/lib/**`) | Both **ERC** and **DRC** under **`KiCad ERC/DRC gate`**. |
| Firmware (`firmware/`, `protocol/`) | **`Firmware host tests`** (including 100% line and branch coverage of `firmware/app/`, #90) and **`Firmware target build (ESP-IDF)`** (added by #14). |

- Checks run in GitHub Actions (`.github/workflows/checks.yml` and
  `.github/workflows/kicad-checks.yml`, using the pinned
  `kicad/kicad:<KICAD_MIN_VERSION>` container) and are enforced as **required
  status checks** on `dev` and `main` (#3, #26, #91).
- **ERC/DRC severity:** KiCad's default — **errors and warnings fail; excluded
  items don't.** To accept a specific warning, exclude that instance in KiCad
  with a comment explaining why, where PR review sees it. Don't weaken the gate
  in CI (see [`AGENTS.md`](../AGENTS.md#ercdrc-merge-gate-required)).

## Phases

### Phase 0: Foundation, governance, and CI

- Completed:
  - #1 Bootstrap: agent docs, REUSE licensing, constraints, repo skeleton (PR #2)
  - #3 CI: REUSE lint, KiCad version consistency, ERC/DRC gates, silkscreen revision check (PR #52)
  - #23 This roadmap document (PR #27)
  - #24 Developer guide (PR #29), #25 `GOVERNANCE.md` (PR #28), #26 Required ERC/DRC merge gate (PR #36)
  - #30 Non-commercial licensing & `COMMERCIAL.md` (PR #38), #31 `THIRD_PARTY.md` (PR #34), #32 `CONTRIBUTING.md` (PR #33)
  - #35 Signed commits policy (PR #37), #40 Changelog tidy (PR #41), #47 `SECURITY.md` (PR #48), #49 PCB fab & passive constraints (PR #50)
  - #91 CI: path-filtered PR checks, full regression before every release (PR #93)
  - #95 Docs: senior electrical engineer persona and specialist delegation in `AGENTS.md` (PR #96)
  - #97 Docs: replace Konnect with `KiCadRoutingTools` and direct/scripted KiCad workflow (PR #98)
  - #99 Docs/Tools: agent-agnostic multi-agent concurrency protocol and `coord` helper (PR #102)
  - #100 Docs: require `Co-Authored-By` trailer on agent commits (PR #101)
  - #103 Docs: let agents merge or approve PRs when the maintainer explicitly asks (PR #104)
- Open tooling:
  - #92 Tools: local development watchdog for agent sessions (optional contributor tool; not part of CI)

**Exit criteria:** the check workflows are green on `dev` and marked as
required status checks (met).

### Phase 1: Requirements and research (completed)

- #4 Requirements spec (app-neutral) (PR #51)
- #5 Research: per-radio power and interface table (PR #56)
- #6 Research: five-OS host compatibility matrix (wired USB-C classes, BLE throughput) (PR #54)
- #42 Research: core device shortlist, host links and radio connectors (`ADR-0008`, PR #46)
- #8 Decision: audio codec and isolation transformers (`ADR-0002`, PR #55)
- #9 Research/design: CAT/PTT/RTS/DTR circuits, RS-232-tolerant serial modes, USB routing (`ADR-0003`, PR #61)
- #10 Research/design: variant M automotive 12 V front end (`ADR-0004`, PR #57)
- #11 Research/design: variant R power (radio DC, USB-C, VBUS to the radio) (`ADR-0005`, PR #60)

**Exit criteria:** requirements merged; each research issue has merged its
findings or ADR; every `(verify)` item in `constraints.md` is confirmed,
corrected or tracked in a follow-up issue (met; hardware-ADR amendments tracked
in Phase 2 gate issues #105–#108).

### Phase 2: Key decisions and pre-schematic adversarial-review gate (#116)

- Completed initial decisions:
  - #7 Decision: confirm the ESP32-S3-MINI-1 module (sourcing, FCC integration) per ADR-0008 (PR #53)
  - #12 Decision: variants, board strategy, folder layout, tag scheme (`ADR-0006`, PR #63)
  - #13 Architecture and app-neutral versioned protocol spec with golden vectors (`ADR-0007`, PR #58)
  - #59 Research/decision: EU market compliance (RED, CRA, RoHS, REACH, WEEE, GPSR) (`ADR-0009`, PR #62)
- Open pre-schematic adversarial-review gate (tracked by #116; must close before Phase 4 schematic capture / schematic freeze):
  - #116 Tracking: Adversarial Plan Review Remediation (Pre-Rev-A Gate)
  - #105 Decision / Hardware (Power): revise `ADR-0004` (Variant M) and `ADR-0005` (Variant R) before schematic capture
  - #106 Decision / Hardware (Safety, Isolation, Audio, Radio USB): revise `ADR-0002` and `ADR-0003` before schematic capture
  - #107 Decision / Hardware (PCB & Tooling): revise `ADR-0006` for 4-layer stackup, Variant R isolation, and `KiCadRoutingTools` QA gate
  - #108 Decision / Regulatory & Program: decouple Rev A hobbyist scope from commercial EU CRA / UN R10 / CISPR 25 Class 5 (`ADR-0009`, FCC, licensing)
  - #110 Docs: sync `docs/roadmap.md`, `docs/compliance/fcc.md`, and tracking issue `#22` with current `dev` architecture
  - #112 CI / KiCad: per-variant netlist isolation check (`--variant R/M`) and DNP solder-paste stripping
  - #113 Licensing / CI: add `THIRD_PARTY_NOTICES` release generator, missing SPDX texts, and `CC-BY-SA-4.0` KiCad library handling
  - 👤 #115 Pre-schematic Rev A bench gate: radio USB VBUS/hub enumeration, ESP32-S3-N8 DRAM/FIFO, MAX14778 HF noise, and Espressif R2112A1104-R1V1 antenna gain

**Exit criteria:**

- `ADR-0008`, `ADR-0006`, `ADR-0007`, `ADR-0009`, and the pre-schematic
  adversarial-review remediation items (#116: #105–#108, #110, #112, #113, and
  👤 #115) are accepted/closed.
- The module's FCC ID and integration-guide constraints (antenna, keep-out) are
  recorded (`docs/compliance/fcc.md`).
- `protocol/` has a versioned spec and golden vectors.

### Phase 3: Firmware (on the module vendor's dev kit before custom hardware)

- Completed:
  - #14 Firmware: portable core, HAL skeleton, host tests, firmware CI (PR #84)
  - #15 Firmware: transparent CAT bridge over BLE and wired USB with PTT/RTS/DTR fail-safes (PR #87)
  - #43 Firmware: USB host in Bluetooth mode (radio USB-serial and sound card) (PR #88)
- Open:
  - #109 Firmware / Security & Safety: fix BLE security, PTT fail-safe concurrency, audio framing, and clock-sync drift defects *(adversarial-review gate, #116)*
  - #111 Firmware / Protocol: 1-PDU BLE audio framing, LC3 baseline, and clock-sync drift compensation *(adversarial-review gate, #116)*
  - #114 Firmware / Tests: add libFuzzer harness for proto/cfg parsers and FreeRTOS concurrency fault tests *(adversarial-review gate, #116)*
  - #89 Firmware: task watchdog on every task (a hung task resets the device, PTT off)
  - #90 Firmware tests: 100% line and branch coverage of `firmware/app` (host coverage gate merged in PR #94), and QEMU ESP32-S3 platform tests
  - #16 Firmware: audio pipeline (analog codec and radio USB sound card to BLE stream and USB Audio device)
  - #44 Firmware: wired USB-C mode (USB CDC-ACM + USB Audio device, mode detection, USB routing, DFU)
  - #64 Firmware: product security to Cyber Resilience Act level (plan for EN 18031-1; scope subject to #108)
  - #17 Firmware (optional): on-device scheduled tone-sequence TX
  - #45 Host software (later): desktop Bluetooth bridge
  - 👤 #18 Bench test the audio paths against a wired interface on all five OSes

**Exit criteria:**

- On the dev kit, CAT and PTT work from all five host OSes, over Bluetooth LE
  and wired USB-C.
- The PTT fail-safes, security fixes, framing, and test harnesses (#109, #111,
  #114, #89, #90) are proven: off at boot, reset, brownout, disconnect,
  keepalive timeout, watchdog reset and maximum TX timer.
- The #18 bench results are recorded.

### Phase 4: Hardware

- #21 KiCad ≥ 10.0.6 project setup: one board, `hardware/boards/interface/revA/`, with design variants `R` and `M` ([ADR-0006](decisions/ADR-0006-variants-and-board-strategy.md)); title block, `${VARIANT}`/`${REVISION}` silkscreen, libs, jobset
- Per-block schematics (into the ADR-0006 project, direct/scripted KiCad editing or KiCad GUI, verified with `kicad-cli sch erc`; each blocked by #21 and the relevant pre-schematic ADR revisions #105–#107):
  - #66 Radio module (ESP32-S3-MINI-1-N8, strapping, UART0 header, antenna keep-out)
  - #67 Audio (TLV320AIC3104, SM-LP-5001E transformers on M / 0 Ω bypass on R, LDOs)
  - #68 SERIAL jack and PTT (MAX14778, TRS3221E, PhotoMOS PTT, supervisor, ring-2 3.3 V output)
  - #69 USB routing (USB2422 hub, TS3USB221A switches, USB-C sink, radio USB with VBUS blocked, optional ADuM4160)
  - #70 Shared 3.3 V core and 2.304 MHz clock (LMR43620MC3RPERQ1, 18.432 MHz ÷ 8)
  - #71 Power input R (fuse, TPS2121 mux, USB-C VBUS)
  - #72 Power input M (automotive chain, LM74800-Q1, filter, TPS3710)
  - #73 Jack isolation (2.304 MHz push-pull isolated supply, ISO7721/ISO1540)
- #74 Parts list / BOM per variant with two-source check (Digi-Key, Mouser, LCSC), lifecycle, RoHS/REACH
- #75 Design review (checklist-based engineering review + `kicad-cli` ERC/DRC and `KiCadRoutingTools` checks): schematic freeze and pre-fab
- #76 PCB layout of the one board, both variants (`KiCadRoutingTools` / KiCad GUI; antenna keep-out, EMC, band notes)
- #77 CI: hardware release workflow (fab outputs exported with `--variant <variant>` from the jobset, attached to `hw-<variant>-rev<X>-v<semver>` releases)

**Exit criteria:**

- ERC and DRC are clean in CI for the board (they check every variant's parts at once).
- The #75 design review is signed off.
- The #74 parts list has at least two sources per key part, all with an active
  lifecycle.
- A release candidate's fab outputs build from the jobset (#77).

### Phase 5: Enclosure

- #19 Parametric 3D-printed enclosure per variant (CAD source, CI-exported STL/3MF)
- 👤 #20 Print and fit-check the enclosures (including RF and heat soak)

**Exit criteria:** the enclosures fit the revision A boards. The antenna
keep-out is respected. The ASA version of variant M passes the heat soak.

### Phase 6: Bring-up, compliance, and documentation

- 👤 #78 Fabricate and assemble revision A per variant (one board design, R and M builds)
- 👤 #79 Bench bring-up per variant (power rails, clock, PTT fail-safe, CAT, audio, radio-VBUS enumeration test)
- 👤 #80 Variant M automotive pulse testing (ISO 7637-2 / ISO 16750-2)
- 👤 #81 FCC Part 15B pre-scan and SDoC documentation
- 👤 #82 EU conformity testing and technical file (ADR-0009; scope subject to #108)
- 👤 #83 On-air testing with several radios and all five host OSes
- #65 Docs: user guide (setup, modes, safety settings, per-OS and per-radio notes)

**Exit criteria:**

- Bring-up reports are in `docs/bringup/` and the compliance evidence is in
  `docs/compliance/`.
- User documentation (#65) is merged.
- The first releases are tagged `hw-R-revA-v1.0`, `hw-M-revA-v1.0` and
  `fw-v1.0.0`.

## Dependencies

Solid arrows mean "blocked by". Dashed arrows mean "uses the result of" (the
work can start earlier and be finalized once that input lands). The graph is
built from each issue's *Dependencies* section.

```mermaid
flowchart LR
  I1["#1 Bootstrap"] --> I3["#3 CI gates"]
  I3 --> I91["#91 Path-filtered CI"]
  I1 --> I4["#4 Requirements"]
  I1 --> I5["#5 Radio power/IF table"]
  I1 --> I6["#6 Host OS matrix"]
  I1 --> I42["#42 Shortlist + ADR-0008"]
  I42 --> I7["#7 Module sourcing + FCC"]
  I1 --> I8["#8 Audio codec ADR-0002"]
  I1 --> I13["#13 Protocol ADR-0007"]
  I5 --> I9["#9 CAT/PTT/USB ADR-0003"]
  I42 --> I9
  I4 --> I10["#10 Power M ADR-0004"]
  I5 --> I11["#11 Power R ADR-0005"]
  I4 --> I13
  I5 --> I12["#12 Variants ADR-0006"]
  I9 --> I12
  I10 --> I12
  I11 --> I12
  I7 -.-> I12
  I7 -.-> I59["#59 EU compliance ADR-0009"]

  I10 --> I105["#105 Power ADR rev"]
  I11 --> I105
  I8 --> I106["#106 Audio/Safety/USB ADR rev"]
  I9 --> I106
  I12 --> I107["#107 4-layer + QA ADR rev"]
  I59 --> I108["#108 Reg/Scope ADR rev"]
  I107 --> I112["#112 CI variant netlist/paste"]
  I108 -.-> I113["#113 Licensing/notices CI"]
  I106 -.-> I115["👤 #115 Pre-sch bench gate"]

  I7 --> I14["#14 FW core + CI"]
  I13 --> I14
  I14 --> I15["#15 FW CAT + PTT"]
  I13 --> I15
  I14 --> I43["#43 FW USB host"]
  I15 --> I109["#109 FW security/safety fixes"]
  I43 --> I109
  I109 --> I111["#111 BLE audio/LC3/drift"]
  I109 --> I114["#114 FW fuzzing/concurrency"]
  I43 --> I89["#89 FW task WDT"]
  I14 --> I90["#90 FW coverage + QEMU"]
  I43 --> I90
  I89 -.-> I90
  I90 -.-> I114
  I111 -.-> I16["#16 FW audio pipeline"]
  I14 --> I16
  I8 --> I16
  I16 --> I44["#44 FW wired USB-C"]
  I108 -.-> I64["#64 FW CRA security"]
  I15 --> I64
  I16 --> I17["#17 FW tone TX"]
  I16 --> I18["👤 #18 Audio bench test"]
  I44 -.-> I18
  I13 --> I45["#45 Host BT bridge"]
  I16 --> I45

  I107 --> I21["#21 KiCad setup"]
  I7 --> I21
  I3 --> I21
  I21 --> I66["#66 Radio sch"]
  I106 --> I66
  I21 --> I67["#67 Audio sch"]
  I106 --> I67
  I21 --> I68["#68 SERIAL/PTT sch"]
  I106 --> I68
  I21 --> I69["#69 USB routing sch"]
  I106 --> I69
  I21 --> I70["#70 3.3V/clock sch"]
  I105 --> I70
  I21 --> I71["#71 Power R sch"]
  I105 --> I71
  I21 --> I72["#72 Power M sch"]
  I105 --> I72
  I21 --> I73["#73 Isolation sch"]
  I106 --> I73

  I66 --> I74["#74 BOM two-source"]
  I67 --> I74
  I68 --> I74
  I69 --> I74
  I70 --> I74
  I71 --> I74
  I72 --> I74
  I73 --> I74
  I74 --> I75["#75 Design review"]
  I112 -.-> I75
  I115 --> I75
  I75 --> I76["#76 PCB layout"]
  I76 --> I77["#77 HW release CI"]
  I112 --> I77
  I113 -.-> I77
  I76 --> I19["#19 Enclosure"]
  I19 --> I20["👤 #20 Fit check"]
  I76 --> I78["👤 #78 Fab + assemble"]
  I78 --> I79["👤 #79 Bench bring-up"]
  I79 --> I80["👤 #80 Auto pulse test"]
  I79 --> I81["👤 #81 FCC SDoC"]
  I108 -.-> I81
  I79 --> I82["👤 #82 EU conformity"]
  I108 -.-> I82
  I79 --> I83["👤 #83 On-air test"]
  I79 -.-> I65["#65 User guide"]
```

Critical path to the first board: **Phase 1–2 ADRs (done) → pre-schematic gate
(#116: #105, #106, #107, 👤 #115) → #21 → schematics (#66–#73) → #74/#75 → #76
→ #78 (👤) → #79 (👤)**.

## Releases and tags

- `dev` is pre-release and the default branch. `main` changes only through a
  `dev` → `main` PR per release.
- Tags are independent per stream:
  - hardware `hw-<variant>-rev<X>-v<semver>` (for example `hw-R-revA-v1.0`);
  - firmware `fw-v<semver>`;
  - protocol `proto-v<semver>`.
- Fabrication outputs (Gerbers, drill, BOM, placement files, PDFs) and
  enclosure STL/3MF files are generated by CI and attached to releases, never
  committed.

## Keeping this document current

- **#22 is the source of truth for status** (its checkboxes). This file has no
  checkboxes on purpose, so it can't drift. It is the source of truth for
  order, dependencies, exit criteria and gates.
- When an issue is added, split or re-scoped, update #22 **and** this file in
  the same PR that touches the plan. If no PR is involved, open a small
  documentation issue for the update.
- Update the Mermaid graph whenever an issue's *Dependencies* section changes.
