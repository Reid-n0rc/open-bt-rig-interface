<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Changelog

Hardware (`hw-*`), firmware (`fw-*`) and protocol (`proto-*`) are versioned
and tagged independently (see `AGENTS.md`).

## Unreleased

- Hardware (#74): revision A BOM notes (`hardware/boards/interface/revA/BOM-notes.md`):
  - every fitted line of variants R and M, with dated Digi-Key and Mouser stock and price, lifecycle, RoHS, REACH SVHC, temperature range and alternate;
  - single-source and lifecycle risks;
  - cost at 10 and 100 boards: R $87.58 / $71.55 per board, M $100.27 / $81.81;
  - the ADR-0002/0003/0004 sourcing follow-ups.
- Hardware (#66-#72): block schematics for revision A: module, audio,
  SERIAL/PTT, USB, core and clock, and the variant R and M power inputs
  (350 parts), per ADR-0002/0003/0004/0006/0008/0011/0012/0013. Every part
  other than two-pad passives has a pin map, checked against its datasheet
  by a second agent; five project footprints in `obri.pretty`; the
  inter-sheet net contract in `hardware/boards/interface/revA/nets.md`.
- Hardware (#21): KiCad 10 project skeleton for revision A in
  `hardware/boards/interface/revA/`, per ADR-0006 and ADR-0013: root schematic
  with the module, audio, SERIAL/PTT, USB, core/clock and the two power-input
  sheets (no isolation sheet, ADR-0012); design variants `R` and `M`, each
  power-input sheet DNP in the other variant; 4-layer `JLC04161H-7628`
  stack-up; `CRIT_*` net classes with net-name patterns; `interface.kicad_dru`
  (0.8 mm clearance and creepage for `CRIT_HV`, USB pair geometry); one symbol
  library per block (`hardware/lib/symbols/obri_*.kicad_sym`); title blocks,
  the front silkscreen template and a jobset. Design notes in
  `hardware/boards/README.md`.

- CI (#159): the KiCad ERC/DRC job installs KiCad's default global library
  tables, so stock symbols and footprints resolve; DRC is skipped on a board
  with no footprints yet (schematic PRs run ERC only, ADR-0013 §5).
- Protocol 0.2.0 and firmware (#111 part A): every `AUDIO_FRAME` fits one
  ATT PDU (`AUDIO.max_frame_samples` is the PCM16 limit for the active link:
  115 samples at ATT_MTU 247; 8 ms / 96 samples recommended at 12 kHz);
  `AUDIO_START` format checks; new outbound priority queue `txq` (SPEC §3.5:
  control, then CAT, then audio, whole frames only, partial sends resumed);
  clock sync estimates drift from successive `TIME_SET`s and stays fresh only
  while the predicted error is within ±20 ms (REQ-TIM-002), replacing the
  fixed 10-minute window. Golden vectors regenerated.

- Firmware fuzzing (#114, part 1): libFuzzer targets with ASan/UBSan in
  `firmware/test/fuzz/` for the stream decoder, every payload decoder, the
  codec helpers and the stored configuration, seeded from `protocol/vectors/`;
  CI job `Firmware fuzz smoke` (seed replay plus 60 s per target). It found a
  `cfg_deserialize` bug, now fixed: a blob whose record count overran its data
  returned -1 but kept the records already applied, so a corrupt blob could
  leave the max-TX timer off.

- KiCad variant checks (#112): `tools/kicad_ci/check_variant_netlists.py`
  (39 tests) exports a netlist per design variant and checks fitting (symbol
  and footprint DNP agree; the new `VariantOnly` field) and that no fitted part
  bridges `GND` and `GND_ISO` in isolated variants unless it has an
  `IsolationBarrier` field; runs in the ERC/DRC job. `strip_dnp_paste.py`
  (26 tests) removes DNP footprints' paste objects from Gerber X2 paste layers,
  for the hardware release export (#77).

- Third-party notices (#113): `tools/notices/notices.py` builds
  `THIRD_PARTY_NOTICES` from the new "Release notices" table in
  `THIRD_PARTY.md` and `LICENSES/`, checked on every PR (`REUSE lint` job) and
  shipped with `fw-v*` release drafts (inside the firmware zip and as its own
  asset). Added the Apache-2.0, BSD-3-Clause and CC-BY-SA-4.0 texts, the
  vendored NimBLE NOTICE and Picolibc COPYING, and the
  `hardware/lib/third_party/` convention: items adapted from the KiCad
  libraries keep CC-BY-SA-4.0 instead of the non-commercial hardware default.

- Enclosure, ADR-0010 (proposed): plain OpenSCAD 2021.01 source in
  `hardware/enclosure/` for variants R (PETG) and M (ASA, vehicle flanges),
  driven by one board parameter file (`common/board.scad`, placeholder values
  until the KiCad board exists). The cavity keeps the fcc.md 15 mm antenna
  clearance in all directions, with asserts against metal hardware there;
  connector notches with lid tongues, M3 through-bolts into heat-set inserts,
  tie-wrap strain relief, light pipe, vents and a label recess for the FCC ID,
  CE/WEEE marks and variant/revision; support-free print orientation and print
  settings documented. `tools/enclosure/export_enclosures.py` runs a fit check
  and exports STL/3MF per variant; new CI job `Enclosure export` uploads them
  as artifacts (not committed) (#19).
- Multi-agent concurrency protocol and repository hygiene: agent-agnostic
  workflow in `AGENTS.md`, `CONTRIBUTING.md` and `docs/developer-guide.md`
  covering horizontal concurrency vs. vertical delegation, sibling git
  worktrees (`../open-bt-rig-interface-wt/<issue#>-<slug>`), GitHub-native
  claims/leases/tie-breaking with workflow labels (`status:claimed`,
  `status:blocked`, `status:needs-review`), and serialization rules for shared
  docs and KiCad Tier A/B files; optional `tools/coord/coord.py` helper and
  unit tests; `.gitattributes` disabling 3-way auto-merge (`-merge`) on KiCad
  files; `.gitignore` updated for top-level `/build/` and local agent/IDE
  scratch directories (#99).
- `AGENTS.md`: instructed AI agents to include a `Co-Authored-By:` trailer on
  every commit they make while keeping the human contributor as author and
  committer (#100).
- Replaced Konnect with `KiCadRoutingTools` for PCB placement, routing and
  layout verification, and direct/scripted or KiCad GUI editing for schematics
  and libraries gated by `kicad-cli` ERC/DRC across `AGENTS.md`,
  `CONTRIBUTING.md`, `docs/developer-guide.md`, issue/PR templates,
  requirements (`REQ-TOOL-002` withdrawn, `REQ-TOOL-005` added), `docs/roadmap.md`,
  and hardware READMEs (#97).
- `AGENTS.md`: added `Persona and delegation` requiring the lead AI agent to
  act as a very senior electrical engineer, plan every task into bounded
  subtasks, delegate each to a domain-expert subagent with an explicit
  specialist briefing, and review all outputs before integration (#95).
- Firmware core, HAL skeleton, host tests and firmware CI. `firmware/app`
  (portable C): the protocol codec for every SPEC 0.1.0 message, config key
  and TLV, tested against every golden vector; the PTT controller implementing
  SPEC §8 (keepalive, RTS/DTR arming, max TX with lockout and the 0 = off
  setting, every PTT-off reason including `WATCHDOG`, config changes that
  never assert PTT); configuration with SPEC defaults and ranges; sessions and
  dispatch; hooks for the CAT bridge, clock sync, audio, the pairing window
  and the #64 security stores (fail closed). `firmware/test`: CMake + Unity
  host tests with ASan/UBSan. `firmware/platform/esp-idf`: ESP-IDF v6.0.3 on
  the ESP32-S3-DevKitM-1 (pin map in `BOARD.md`) with NimBLE, the SPEC GATT
  service, a bootloader hook that drives the PTT pin low, the internal
  watchdogs locked on, and one BLE TX power cap of +6 dBm for all markets.
  Firmware version from `fw-v*` tags. CI jobs `Firmware host tests` and
  `Firmware target build (ESP-IDF)` (binary uploaded as an artifact). OTA is a
  proposal only (signed images and secure boot required) (#14).
- Variants and board strategy, ADR-0006 (proposed): revision A is one board,
  `hardware/boards/interface/revA/`, with KiCad 10 design variants `R` and `M`
  (they differ in the power input chain and the isolation fitting). Tags
  `hw-R-revA-v1.0` and `hw-M-revA-v1.0`, outputs exported with `--variant`;
  the front silkscreen shows `${VARIANT}` next to `${REVISION}`; enclosures
  `hardware/enclosure/R/` (PETG) and `M/` (ASA). `check_silkscreen.py` now
  requires declared design variants and `${VARIANT}`, and matches `hw-*` tags
  to a declared variant instead of the board folder name. AGENTS.md, README,
  roadmap, developer guide and hardware READMEs updated (#12).
- EU compliance (`docs/compliance/eu.md`, ADR-0009, proposed): EU conformity is
  now required for every variant. Applicability per variant of the RED
  (safety, EMC, EN 300 328; cybersecurity under Delegated Regulation 2022/30,
  repealed from 2027-12-11), the Cyber Resilience Act, RoHS, REACH Art. 33,
  WEEE, GPSR and UN R10, with OJ references for the harmonised standards, the
  Module A route, declaration and technical file contents, markings, and who
  holds manufacturer obligations. BLE TX power capped at the module's EU-tested
  9.96 dBm e.i.r.p.; `constraints.md` §4 changed and REQ-REG-007 to -014 and
  REQ-EMC-008, -009 added (REQ-REG-006 withdrawn); 32 references added. Maintainer
  decision: design security to the CRA level now; the EN 18031-1 gap analysis and
  cost go to #64 (#59).
- Radio interface circuits (`docs/research/radio-interface-circuits.md`,
  ADR-0003 proposed): RS-232-tolerant SERIAL-jack switching (MAX14778,
  TRS3221E, CI-V open drain), fail-safe PTT (AQY212EH PhotoMOS gated by a
  brownout supervisor; firmware lock-ups caught by the ESP32-S3's internal
  watchdogs, no external PTT timer), RTS/DTR
  mapping, isolation from 3.3 V with a 2.304 MHz band-clean push-pull
  supply, clock and harmonic audit (HF, 6 m, 2 m, 70 cm), USB routing, esp-usb
  driver support (CP2105 supported), per-radio cable table and dated LCSC
  sourcing with RoHS. The device no longer supplies VBUS to the radio
  (maintainer decision): constraints §3.1/§3.4/§6/§7 and REQ-RIF-007
  (withdrawn), REQ-RIF-011 and REQ-PTT-011 updated (#9).
- Variant R power (`docs/research/power-radio-usbc.md`, ADR-0005 proposed):
  input-only power from the radio's accessory DC pin or USB-C (sink only, no
  VBUS to the radio); a 0.25 A fuse, Schottky and TVS on the DC input; a
  TPS2121 priority mux feeding the shared ADR-0004 core (one LMR43620MC3RPERQ1
  3.3 V buck synchronized to 2.304 MHz, clear of the HF amateur bands); a power
  budget per mode (wired mode about 292 mA on a 500 mA USB-C port); a table of
  which radios can power variant R; radio-on sense and auto power up/down;
  dated LCSC prices with RoHS status, a power-section BOM cost, and EU EMC
  targets (#11).
- ADR-0002 (proposed): TI TLV320AIC3104 audio codec (alternates TAC5112,
  TLV320AIC3204) and Bourns SM-LP-5001 isolation transformers, with the
  codec clocked from the 2.304 MHz buck-sync oscillator, 3.0 V / 1.8 V LDO
  supplies, level plan, RF hardening and RoHS/REACH status
  (`docs/research/audio-codec.md`) (#8).
- Variant M automotive 12 V power front end (`docs/research/power-automotive.md`)
  and ADR-0004 (proposed): ISO 16750-2:2023 / ISO 7637-2:2011 levels confirmed
  (jump start now 26 V), LM74800-Q1 load-dump cut-off with a 150 V FET and TVS
  stack, CMC + pi filter, two LMR43620-Q1 bucks synchronized at 2.304 MHz to keep
  harmonics out of the HF amateur bands, brownout forcing PTT off, and ≤ 7 µA
  off-state drain. The device supplies no power to the radio (ADR-0003).
  `constraints.md` §3.2/§3.4 and `pcb-fabrication.md` §6.3 updated (#10).
- Per-radio power and interface table (`docs/research/radio-interfaces.md`):
  DC outputs and limits, USB port, chip and audio, CAT levels, PTT and audio
  levels for 13 HF/multiband radios plus generic interfaces, cited from the
  manufacturers' manuals, with cable mappings to the AUDIO and SERIAL jacks and
  a "needs measurement" list. Adds a `manual` kind to the reference library (#5).
- Protocol 0.1.0 draft (`protocol/SPEC.md`), system architecture
  (`docs/architecture.md`) and ADR-0007 (proposed). One COBS-framed,
  CRC-checked message stream over BLE GATT, L2CAP CoC, and, in wired mode, TCP
  over a new USB network interface (CDC-NCM, for iPhone/iPad) and the CDC-ACM
  control port. Covers capability discovery, CAT with credit flow control,
  PTT with keepalive, a user-configurable max TX (default 5 min, can be
  disabled; `AGENTS.md`, `CONTRIBUTING.md`, constraints §6 updated) and RTS/DTR arming, BLE audio framing, clock sync,
  optional tone-sequence TX, a capped BLE TX power, a BLE pairing window,
  watchdog-reset reporting (`WATCHDOG`), configurable defaults
  (serial defaults, USB network subnet, pairing window, power-down delay),
  security to the Cyber Resilience Act level (LE Secure Connections bonding,
  wired-host approval with `AUTH`, trusted-host list and removal, factory
  reset, signed updates, plain USB ports open with a `WIRED_PORT_LOCK`
  setting; #64), and new GATT UUIDs.
  Golden vectors in `protocol/vectors/`, a reference codec in
  `tools/protocol/`, and a `Protocol vectors` CI job. The USB endpoint budget
  changes the wired USB functions per radio type (`constraints.md` §2,
  REQ-HOST-003, -010, -013 to -017, REQ-PTT-002, -007, -011, REQ-PWR-018, REQ-FW-005) (#13).
- Host compatibility research (`docs/research/host-compatibility.md`): wired
  USB-C (CDC-ACM, RTS/DTR, UAC1 vs UAC2, voice processing, port power) and
  Bluetooth LE (2M PHY, DLE, MTU, intervals, L2CAP CoC vs GATT, throughput
  budget) on iOS/iPadOS, macOS, Android, Windows and Linux. Recommends UAC1 for
  #44 and NimBLE with L2CAP CoC plus a GATT fallback (#6).
- Radio module confirmation (`docs/research/module-selection.md`): the
  ESP32-S3-MINI-1 FCC grant (2AC7Z-ESPS3MINI1: single modular, BLE certified at
  10.3 dBm conducted, 20 cm mobile use), ISED ID, lifecycle and dated LCSC
  sourcing; supports ADR-0008. New `docs/compliance/fcc.md`: antenna keep-out
  and board integration rules, host label text, user manual statements and a
  Part 15B SDoC checklist. Revision A uses the -N8 ordering code; ADR-0008
  accepted by the maintainer (#7).
- Requirements specification (`docs/requirements/requirements.md`): numbered,
  testable `REQ-<area>-NNN` requirements for both host links (Bluetooth LE and
  wired USB-C), CAT, PTT fail-safes, audio, radio interfaces, isolation, power,
  regulatory, EMC, firmware, mechanical and manufacturing, with a traceability
  table and a coverage checklist against `constraints.md` (#4).
- CI checks (`.github/workflows/checks.yml`): `REUSE lint`, `KiCad version
  consistency` (every KiCad file and the docs against `KICAD_VERSION`, which
  now also records the symbol-library format) and `Silkscreen revision check`
  (title-block revision, `${REVISION}`/`${ISSUE_DATE}`, required markings,
  `hw-*` tags), with unit tests in `tools/kicad_ci/` (#3).
- PCB fabrication and passive-component rules (`docs/requirements/pcb-fabrication.md`):
  JLCPCB standard process, 2 layers preferred, 0402 resistors, MLCC with a 2×
  voltage rule and DC-bias check (#49).
- Core device shortlist for revision A (`docs/research/core-devices.md`):
  candidate key parts per block, with dated module price and stock (#42).
- ADR-0008 (proposed): Bluetooth LE and wired USB-C host links on the
  ESP32-S3-MINI-1, with one radio side for both: radios with USB serial + USB
  audio, USB serial + analog audio, or RS-232 / 3.3 V logic / CI-V + analog
  audio. In wired mode an on-board hub shows the radio's own USB chips to the
  computer. `constraints.md` and `README.md` updated to match (#42).
- Radio-side connector spec (`docs/requirements/radio-connectors.md`): AUDIO and
  SERIAL 3.5 mm TRRS jacks compatible with existing cables, firmware-selected
  RS-232-tolerant serial modes, a radio USB port and a USB-C port (#42).
- Reference library: `docs/references/` manifest and index, and
  `tools/refs/refs.py` to fetch local copies into a gitignored cache (#42).
- `SECURITY.md`: report security and safety problems privately through
  GitHub private vulnerability reporting (now enabled), linked from
  `GOVERNANCE.md` and the issue chooser (#47).
- Relicensed the hardware (CC-BY-NC-SA-4.0) and firmware
  (PolyForm-Noncommercial-1.0.0) as non-commercial, with commercial licenses
  available ([`COMMERCIAL.md`](COMMERCIAL.md)). Protocol, tools and CI stay MIT,
  and docs stay CC-BY-4.0. Contributor terms were added to
  [`CONTRIBUTING.md`](CONTRIBUTING.md). Earlier copies keep their original
  terms (CERN-OHL-P-2.0 / MIT).
- Repository bootstrap: agent docs, REUSE licensing (CERN-OHL-P-2.0 / MIT /
  CC-BY-4.0), design constraints, directory skeleton, templates.
- CI: required ERC/DRC merge gate (`KiCad ERC/DRC gate`): ERC on schematic
  changes, DRC on PCB changes, in the pinned `kicad/kicad` image (#26).
- `THIRD_PARTY.md`: a single ledger for third-party material and the notices it
  requires (#31).
- Signed commits are now preferred but not required: the branch ruleset no
  longer enforces signatures, and the docs and templates were updated to match (#35).
- Roadmap for revision A (`docs/roadmap.md`): phases, dependency graph, exit
  criteria, and merge gates (ERC for schematic changes, DRC for PCB changes).
- `GOVERNANCE.md`: roles, decision-making, merge and release authority, and why
  contributor terms are needed under dual licensing (#25).
- `CONTRIBUTING.md` expanded into a full contributor guide: ways to contribute,
  hardware/firmware/docs expectations, safety, third-party material, AI-assisted
  contributions and conduct (#32).
- Developer guide (`docs/developer-guide.md`): setup, workflow walkthrough, local
  checks and recipes (#24).
