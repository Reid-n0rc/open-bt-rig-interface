<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# ADR-0013: 4-layer JLC04161H-7628 stack-up, isolation fitted on both variants, and the layout and pin-map QA gates

- **Status:** proposed
- **Date:** 2026-12-18
- **Issue:** #107 (parent #116)
- **Supersedes:** parts of [ADR-0006](ADR-0006-variants-and-board-strategy.md), listed in [What this supersedes](#what-this-supersedes-in-adr-0006). The one-board, two-variant strategy stands.

## Context

The plan review (#116) found four problems in the board strategy before
schematic capture (#21, #66–#73) and layout (#76):

1. Revision A is planned on 2 layers ([pcb-fabrication §2](../requirements/pcb-fabrication.md#2-two-layers-or-four), REQ-MFG-002).
2. Variant R ships without jack isolation, against
   [constraints §6](../requirements/constraints.md#6-safety-and-fail-safe) and
   REQ-ISO-001; its 0 Ω bypass footprints straddle variant M's isolation
   barrier; and variant exports keep solder paste on DNP pads.
3. The #97 workflow (`KiCadRoutingTools` for layout, direct or scripted
   schematic editing) has no gate for critical nets or for symbol and
   footprint pin mapping, and ERC/DRC check only the `<Default>` variant.
4. Parallel schematic work (#66–#73) would collide on shared symbol libraries
   and reference designators.

Maintainer direction (2026-12-18): adopt the fixes #107 proposes, verify each
with evidence, and mark any replacement as a deviation.

**Assumptions about the parallel drafts.** ADR-0011 (#105, power) and ADR-0012
(#106, isolation, audio, radio USB) are not final. This ADR assumes: a single
3.3 V buck near 2.3 MHz stays; variant M's pre-protection nets still see up to
about 150 V transients; the jack isolators stay in narrow SOIC-8 (ISO7721DR,
ISO1540DR) with a transformer-coupled isolated supply; and no rail above
5.5 V exists after the input chains. If ADR-0012 changes isolator packages,
only the barrier figure in Decision 2 changes. If it adds a 5 V rail, it is one
more pour on L3.

### Findings checked

| # | Claim in #107 | Verdict | Evidence |
|---|---|---|---|
| 1a | JLCPCB's standard 1.6 mm 4-layer stack-up is `JLC04161H-7628` and supports controlled impedance | **Holds** | [JLCPCB impedance page](../references/index.md#jlcpcb-impedance-stackup), re-read 2026-12-18: L1 0.035 mm, 7628 prepreg 0.2104 mm (Dk 4.4), L2 0.0152 mm, core 1.065 mm (Dk 4.6), L3 0.0152 mm, prepreg 0.2104 mm, L4 0.035 mm; sum 1.586 mm. It is identical to the page's "no requirement" default. Impedance tolerance ±10 % ([capabilities](../references/index.md#jlcpcb-pcb-capabilities)) |
| 1b | A 90 Ω pair on 1.6 mm 2-layer needs about 2.5 mm traces | **Wrong figure, conclusion holds** | 2D field-solver estimate (finite difference, 25 µm mask, Dk 4.5, h 1.53 mm): 90 Ω differential at about **0.75 mm width / 0.15 mm gap**. About 2.9 mm is the 50 Ω single-ended width. But that pair couples to its partner, not to a plane 1.5 mm away, so any slot in the bottom pour becomes its return path, and 0.75 mm traces must neck down to reach 0.5 mm-pitch pads |
| 1c | 2 layers cannot hold an unbroken ground reference with this part set | **Holds as engineering judgement, not proven by layout** | ADR-0006's own estimate puts ≈ 3,530 mm² of parts on a ≈ 66 × 66 mm board with top-side assembly: about 81 % of the top side. Nearly all routing then goes to the bottom layer, which is the only ground reference. That trips pcb-fabrication §2 criterion 2 (ground under the buck, audio and USB). No layout was done to prove failure of USB SI or CISPR 25 |
| 1d | 4 layers cost about $5 more per prototype batch | **Partly (advertised prices, not a live quote)** | JLCPCB advertises 5 boards ≤ 100 × 100 mm from $2 (1–2 layers) and from $7 (4 layers). R and M bare boards are ordered separately (silkscreen differs), so about **+$10 per prototype round**. **(verify at order time)** |
| 2a | constraints §6 / REQ-ISO-001 contradict ADR-0006's variant R fitting | **Holds** | ADR-0002, ADR-0003 and ADR-0006 open question 1 all record it as unresolved |
| 2b | 0402 DNP links across the barrier leave a 0.5 mm copper gap | **Holds; the "5 mm barrier" has no source** | KiCad `R_0402_1005Metric`: pad gap 0.48 mm. No document in this repo sets a barrier width. The chosen narrow SOIC-8 isolators already limit it: KiCad's generic `SOIC-8_3.9x4.9mm` land pattern has a 3.0 mm pad gap (package creepage 4 mm, [ISO7721](../references/index.md#ti-iso7721-ds), [ISO1540](../references/index.md#ti-iso1540-ds)). 1206 gives 1.8 mm, 2512 gives 4.7 mm |
| 2c | KiCad 10.0.6 variant exports keep paste on DNP pads, risking bridging | **Partly** | The paste behaviour is ADR-0006's recorded 10.0.6 check, not repeated here (the local `kicad-cli` is now 11.0.0). Paste on an empty pad reflows to a dome on that pad; it does not narrow a pad-to-pad gap, and bridging across a mask dam is unlikely. The real costs are solder balls from the large exposed pads of unfitted WSON/SON parts and worse rework. Stripping is good practice, not a safety fix |
| 3a | `sch erc` and `pcb drc` take no `--variant` in 10.0.6 | **Holds (per ADR-0006), not re-run** | Local 11.0.0: `pcb drc` has gained `--variant`, `sch erc` has not. CI is pinned to 10.0.6, so the gate still checks only `<Default>` |
| 3b | `KiCadRoutingTools` is an A* autorouter that can pass DRC and fail EMC | **Holds** | Its README (v0.24.18, commit `9aac810`, MIT): "Rust-accelerated A* autorouter", KiCad 9 and 10 |
| 3c | Locking critical routing before the autorouter protects it | **Holds, and is necessary** | Tool docs (`docs/rip-up-reroute.md`, `docs/configuration.md`, same commit): copper with KiCad's `(locked yes)` is "never ripped", with no override. **Unlocked** pre-existing nets of ≤ 30 segments and ≤ 6 vias may be ripped **by default** when they block a route; "scoping `--nets` does not protect you". `KICAD_RIP_PREEXISTING=0` and `KICAD_FINALIZE_RIP=0` switch that off; `--rip-existing-nets` and `--force-reroute` widen it. The tool also honours keep-out rule areas and `.kicad_dru` rules |
| 3d | `kicad-cli sch export netlist --variant` exists for a per-variant check | **Holds** | ADR-0006 check on 10.0.6; still present in 11.0.0 |
| 4 | Per-block symbol libraries and reference ranges avoid collisions | **Holds** | [`AGENTS.md`](../../AGENTS.md#multi-agent-concurrency) makes shared `.kicad_sym` files and the lib tables single-writer (Tier B); one library per block has one owner |

## Options considered

| Option | Pros | Cons | Sources |
|---|---|---|---|
| **Layers: 4, JLC04161H-7628 (chosen)** | Unbroken L2 ground 0.21 mm under every top-side net; 90 Ω pairs at about 0.25 mm; no thin-board handling | ≈ +$5 per 5-board batch; inner planes need pull-back at the antenna and barrier | Finding 1 |
| Layers: 2, 1.6 mm (ADR-0006) | Cheapest | Ground reference lost under ≈ 81 % top-side fill; a respin costs weeks and a full assembly order | Finding 1c |
| Layers: 2, 0.8–1.0 mm | 90 Ω at a practical width | Same ground problem; flexes under the jacks and 7.5 mm transformers | pcb-fabrication §2 |
| Stack-up: JLC04161H-3313 or -1080 (thinner prepreg) | Narrower 90 Ω pairs | Not the default stack-up; no need at these pitches | JLCPCB impedance page |
| Layer order: Sig / GND / GND / Sig | Both outer layers over ground | Power routed as traces on outer layers that are already full | — |
| **Variant R: fit isolation (chosen)** | Meets REQ-ISO-001 as written; no part straddles the barrier; one audio and serial path to validate | R BOM about +$7 to +$8 at 100 pieces **(estimate; isolated-supply parts depend on ADR-0012)**, plus feeder fees for the extended parts | ADR-0002 and the radio-interface-circuits parts table (LCSC prices, 2026-09) |
| Variant R: relax REQ-ISO-001, 1206 or 2512 links | Cheaper R | Wired-mode R joins computer and radio grounds (the ground loop §6 exists to prevent); ten or more 2512 links ≈ 250 mm²; barrier cut to 1.8 mm (1206) | Finding 2b |
| Variant R: third variant `R-ISO` (ADR-0006 open question 1) | Keeps a cheap R | Keeps the straddling links on the shared copper | ADR-0006 |
| **DNP paste: strip per variant in the release export (chosen, #112)** | Works for any assembler; checked by CI | A post-processing step to maintain | Finding 2c |
| DNP paste: leave it | No tooling | Solder on unfitted exposed pads | ADR-0006 |
| **Routing: manual and locked critical nets, autorouter for the rest (chosen)** | Uses the tool where it is safe; lock is enforced by the tool and by CI | Two-phase layout | Finding 3c |
| Routing: autoroute everything, review afterwards | Fastest | Passes DRC, fails EMC; review cannot see intent | Finding 3b |
| Routing: no autorouter | Full control | Slow for ≈ 100 non-critical nets; discards #97 | — |

## Decision

### 1. Revision A is a 4-layer board on JLC04161H-7628

| Layer | Copper | Use |
|---|---|---|
| L1 `F.Cu` | 1 oz (0.035 mm) | All parts; **every critical net**; short non-critical routing |
| — | 7628 prepreg, 0.2104 mm, Dk 4.4 | |
| L2 `In1.Cu` | 0.5 oz (0.0152 mm) | **Ground plane. No tracks.** Cut only by the antenna keep-out and the isolation barrier; the jack domain has its own `GND_ISO` island |
| — | Core, 1.065 mm, Dk 4.6 | |
| L3 `In2.Cu` | 0.5 oz | 3.3 V and analog-rail pours, non-critical routing; remaining area flooded with ground and stitched |
| — | 7628 prepreg, 0.2104 mm | |
| L4 `B.Cu` | 1 oz | Non-critical routing, ground flood. No parts (top-side assembly) |

Total 1.586 mm (ordered as 1.6 mm). Rules:

- **Order with the stack-up named** (`JLC04161H-7628`, impedance control
  selected) so JLCPCB builds exactly this. No other impedance service (TDR
  coupon, ±5 %) is bought.
- **USB high-speed pairs** (USB-C ↔ hub upstream, hub port 1 ↔ switch ↔ USB-A):
  **90 Ω ± 10 % differential**, on L1 over unbroken L2, no layer change.
  Estimated geometry: **0.25 mm width / 0.15 mm gap** (91 Ω) or 0.30 / 0.20 mm
  (90 Ω); 50 Ω single-ended ≈ 0.36 mm. These come from a 2D field solver, are
  sensitive to solder-mask thickness (103 Ω without mask) and are good to
  about ±10 %. **#21 replaces them with JLCPCB calculator values** and records
  them in the board's design notes. Full-speed pairs use the same geometry.
- **A net on L4 never crosses a split between pours on L3.** L3 pour edges
  are stitched to ground with a capacitor or via pair where a routed net
  must pass.
- Vias stay 0.3 / 0.6 mm through-hole. No blind, buried or in-pad vias.
- The module's antenna keep-out clears **all four layers**
  ([fcc.md §1.1](../compliance/fcc.md#11-placement-and-antenna-keep-out)).

### 2. Isolation is fitted on both variants; nothing else crosses the barrier

- **Variants R and M both fit** the audio transformers, ISO7721, ISO1540 and
  the isolated jack supply. The variants now differ only in the power input
  chain and in field overrides.
- **The 0 Ω audio bypass and isolator-replacement links are deleted from the
  design**, footprints included.
- **Barrier rule.** A copper-free moat on all four layers separates the jack
  domain from the device domain. Only parts rated for isolation straddle it
  (transformers, isolators, PhotoMOS, the supply transformer). No 0 Ω link,
  net tie, test jumper or DNP footprint may. Device-side and jack-side copper
  never overlap on different layers: an overlap adds about 18 pF/cm² across
  the prepreg and 3.8 pF/cm² across the core, which couples HF common-mode
  current around the barrier.
- **This is functional isolation** (ground-loop and RF common-mode control,
  REQ-EMC-003). Every circuit on both sides is under 60 V DC, so it is not a
  safety barrier and no safety creepage applies.

> **Deviation D1 (barrier width).** #107 describes a "5 mm barrier". That
> width is not reachable with the chosen parts: the narrow SOIC-8 isolators
> have a 3.0 mm pad gap on KiCad's land pattern and 4 mm package creepage
> (finding 2b). **Replacement:** minimum conductor spacing across the barrier
> **≥ 3.0 mm everywhere, pads included; the moat is drawn 4.0 mm wide**
> except under the isolators. A 5 mm barrier would need wide-body isolators
> (ISO7721 DWV; ISO1540 appears to exist only in narrow SOIC-8, **verify**), which is ADR-0012's call.

- **Variant M's nets above 50 V** (connector to the protection MOSFET, the
  TVS stack, C_in, the VS clamp) get **≥ 0.8 mm clearance and creepage on
  every layer, pads of unfitted parts included**, and no 0402 or 0603 part
  between such a net and any other (0805 minimum, 1206 preferred). Basis:
  IPC-2221B Table 6-1 for 101–150 V, 0.6 mm uncoated external conductors and
  0.8 mm uncoated component terminations **(figures from memory; verify
  against the standard, which is not in the reference library)**. The input
  rail after the protection (≤ 40 V) keeps ≥ 0.5 mm.
- **DNP paste.** Each variant's release paste layer has no aperture on that
  variant's DNP pads. The stripper and its check are #112, run by the release
  workflow (#77). With isolation fitted everywhere, the DNP set is only the
  other variant's power input sheet.

### 3. Critical nets are placed and routed by hand, locked, then checked

**Critical net classes** (names fixed in #21; assigned by net-class pattern in
the project file):

| Class | Nets |
|---|---|
| `CRIT_SW` | Buck input loop, switch node, boot; isolated-supply primary and rectifier |
| `CRIT_CLK` | 18.432 MHz, 2.304 MHz and its branches, hub crystal |
| `CRIT_USB` | Every USB D+/D− segment |
| `CRIT_AUDIO` | Codec analog inputs and outputs to the AUDIO jack, analog rails and references |
| `CRIT_HV` | Variant M nets above 50 V |
| `CRIT_ISO` | Every jack-domain net |
| `CRIT_PTT` | `PTT_REQ`, supervisor reset, PTT gate output and PhotoMOS drive |

**Layout runs in two phases, each its own PR** (the `.kicad_pcb` is
single-writer):

1. **Critical phase, by hand in the KiCad GUI.** Place every part. Route every
   `CRIT_*` net; `CRIT_SW`, `CRIT_CLK`, `CRIT_USB` and `CRIT_AUDIO` stay on L1
   (pours and their vias excepted). Draw the rule areas `KEEPOUT_ANTENNA` and `MOAT_ISO`.
   Lock all of it with KiCad's own lock flag. Generate the lock manifest
   (below).
2. **Autoroute phase.** `KiCadRoutingTools` routes the remaining nets, with:
   - the version pinned (tag and commit SHA in a new top-level
     `KICADROUTINGTOOLS_VERSION`; first pin `v0.24.18`, `9aac810…`), and the
     exact commands in the PR description;
   - `KICAD_RIP_PREEXISTING=0` and `KICAD_FINALIZE_RIP=0` set;
   - `--rip-existing-nets`, `--force-reroute` and `--undo '*'` never used;
   - output written to a new file, then DRC, then copied over the board;
   - its placement and "Auto" (AI) functions not used on this board.

**`tools/kicad_ci/check_critical_locks.py`** (new, standard library, built on
`kicad_files.parse_sexpr`, tests with string fixtures) fails when:

| Check | What it reads |
|---|---|
| A track, arc or via on a `CRIT_*` net is not locked | `.kicad_pcb`, net classes from `.kicad_pro` |
| A footprint with a pad on a `CRIT_*` net, or with the symbol field `LayoutLock` = `yes` (module, connectors, mounting holes), is not locked | `.kicad_pcb` |
| A `CRIT_SW`, `CRIT_CLK`, `CRIT_USB` or `CRIT_AUDIO` net has a track off L1, or a `CRIT_USB` net has a via | `.kicad_pcb` |
| A `CRIT_*` net is unrouted | `kicad-cli pcb drc` JSON, unconnected items |
| `KEEPOUT_ANTENNA` or `MOAT_ISO` is missing, unlocked, or doesn't cover all copper layers | `.kicad_pcb` |
| The stack-up isn't four copper layers with the Decision 1 thicknesses (±5 %) | `.kicad_pcb` `stackup` |
| The locked geometry differs from `critical-routing.lock.json` beside the board (a hash per `CRIT_*` net and per locked footprint pose) | both files |

The manifest is written by `check_critical_locks.py --write`. A PR that
changes it shows the changed nets in the diff, so re-routing a critical net is
always a reviewed act and an autoroute PR cannot do it silently. The clearance
side is plain DRC: `.kicad_dru` rules give `CRIT_ISO` ≥ 3.0 mm and `CRIT_HV`
≥ 0.8 mm (clearance and creepage) to every other class, and the
[ERC/DRC gate](../../AGENTS.md#ercdrc-merge-gate-required) already fails on them
**(verify the `creepage` constraint in 10.0.6 in #21)**.

### 4. Pin-map gate for every symbol and footprint

A script can only compare two independent entries, so the datasheet is entered
a second time, by a second person or agent.

- **Pin map:** one file per part, `hardware/lib/pinmaps/<part>.csv`: pad
  number, pin name, electrical type, optional expected-net pattern (power,
  ground, exposed pad, strap pins), plus a header naming the footprint, the
  datasheet by [`docs/references/`](../references/README.md) id with revision
  and page, `Entered-by` and `Checked-by`. It is typed **from the datasheet**,
  not from the symbol.
- **Exempt:** two-pad non-polarised passives (R, C, L, ferrite). Diodes, LEDs,
  polarised capacitors and every part with three or more pads are not exempt,
  whether the symbol is project-local or from KiCad's stock library.

**`tools/kicad_ci/check_pinmap.py`** (new, same conventions) fails when:

| Check | What it reads |
|---|---|
| A non-exempt schematic part has no pin map (symbol field `Pinmap`) | `kicad-cli sch export netlist --format kicadxml`, for `<Default>`, `R` and `M` |
| Symbol pin numbers, names or electrical types differ from the pin map | `.kicad_sym` or the schematic's embedded symbol |
| Footprint pad numbers aren't exactly the pin map's pads (exposed and mounting pads included) | `.kicad_mod` |
| A pin with an expected-net pattern is on another net | netlist |
| A variant field override changes footprint or part and the alternative's pin map differs pad for pad | netlist per variant |
| The datasheet id isn't in `docs/references/manifest.json`, or `Checked-by` is empty or equals `Entered-by` | pin map, manifest |

**Visual review, per PR that adds or changes a symbol or footprint.** CI
uploads (never commits) `kicad-cli sym export svg`, `fp export svg`, the
schematic PDF and, once a board exists, the STEP per variant. The reviewer
compares land-pattern dimensions, pin 1 and 3D orientation with the datasheet
and ticks it in the PR.

**Per-variant netlists** (DNP exclusion, no `GND` ↔ `GND_ISO` continuity) are
#112. With this ADR, **both R and M are isolated variants** there.

### 5. When each check runs

| Point | Checks |
|---|---|
| #21 project setup | Both scripts and their tests land; net classes, `.kicad_dru` rules, stack-up and layer names set; `KICADROUTINGTOOLS_VERSION` added |
| Every schematic PR (#66–#73) | ERC; `check_pinmap.py` for the PR's parts; #112 variant netlists; visual review artifacts |
| Schematic freeze (#75 pass 1) | `check_pinmap.py` with no missing map on any variant |
| #76 critical phase PR | DRC with parity; `check_critical_locks.py`; manifest created |
| #76 autoroute PRs | DRC with parity; `check_critical_locks.py` with the manifest unchanged |
| Pre-fabrication (#75 pass 2) and release (#77) | All of the above; #112 paste strip per variant |

Both scripts run in `kicad-checks.yml` beside ERC/DRC. Making them required
checks in the branch ruleset is the maintainer's step.

### 6. Parallel schematic work

- **One symbol library per block**, `hardware/lib/symbols/obri_<block>.kicad_sym`,
  all registered in `sym-lib-table` once by #21. Each schematic issue owns its
  library and its sheet file. Footprints are already one file each.
- **Reference designators by sheet:** module 100s, audio 200s, SERIAL and PTT
  300s, USB 400s, regulator and clock 500s, `power_in_R` 600s, `power_in_M`
  700s, isolation 800s, root sheet and connectors 900s.

## What this supersedes in ADR-0006

| ADR-0006 part | Status |
|---|---|
| Option B, one board with design variants `R` and `M`; "Verify first" table | **Stands** |
| Decision 1 (variants, `<Default>` never fabricated), 4 (tags), 6 (silkscreen), 7 (enclosures) | **Stand** |
| Decision 2 (folder layout, sheet split) | Stands, except "isolation parts and their 0 Ω links are marked per symbol": **superseded** (no isolation part is DNP). Per-block libraries added (Decision 6 here) |
| Decision 3 (fitting table) | Rows for the shared core, DC connector, `power_in_R`, `power_in_M` and output links **stand**. The four rows for audio transformers, audio bypass, isolators and jack supply, and their 0 Ω links: **superseded** (fitted on both; links deleted) |
| Decision 5 (power-entry strip, fuse as variant selector, output links) | **Stands**; the ≥ 0.8 mm rule applies to its M-side nets |
| Context: "2-layer boards"; size estimate's 2-layer allowance | **Superseded** (4 layers). The area figures stand as estimates |
| Consequences, CI: "ERC/DRC check the superset" needs no more | **Extended** by #112 and Decisions 3–5 here |
| Consequences, manufacturing: paste on DNP pads left open | **Superseded** (stripped, #112) |
| Open question 1 (variant R isolation), including the `R-ISO` idea | **Closed** by Decision 2 |
| Open questions 2 and 4 (ADuM4160, M on USB-C alone) | Not decided here: ADR-0012 and ADR-0011 |

ADR-0002's and ADR-0003's "DNP with 0 Ω bypass on R" fitting is superseded by
Decision 2 as well; ADR-0012 should restate it.

## Consequences

### Proposed requirement changes (for promotion after acceptance)

| ID | Change |
|---|---|
| REQ-MFG-001 | Add: 4 layers, 0.5 oz inner copper |
| REQ-MFG-002 | Replace with: "Revision A boards shall be 4 layers on JLCPCB stack-up JLC04161H-7628: L1 parts and signals, L2 unbroken ground, L3 power and signals, L4 signals." |
| REQ-MFG-004 | Replace the clearance clause with: "≥ 0.8 mm clearance and creepage on nets that can exceed 50 V, pads of unfitted parts included; ≥ 0.5 mm on the protected input rail." |
| REQ-MFG-011 (new) | "USB high-speed pairs shall be 90 Ω ± 10 % differential, routed on L1 over unbroken ground, with the geometry from JLCPCB's calculator recorded in the design notes." Ver. A, I |
| REQ-MFG-012 (new) | "Each variant's fabrication paste layer shall have no aperture on a pad of a part that variant doesn't fit." Ver. T (#112) |
| REQ-ISO-001 | Replace with: "The AUDIO and SERIAL jacks shall be galvanically isolated from the rest of the device on every revision A variant." |
| REQ-ISO-002 | Withdraw (no un-isolated build exists) |
| REQ-ISO-004 (new) | "The isolation barrier shall be free of copper on every layer, with ≥ 3.0 mm between device-side and jack-side conductors (pads included) and no overlap between layers; only isolation-rated parts shall straddle it." Ver. T (DRC), I |
| REQ-TOOL-005 | Add: "at a pinned `KiCadRoutingTools` version, and only after the critical nets are routed by hand and locked" |
| REQ-TOOL-006 (new) | "Tracks, vias and footprints of critical net classes shall be locked and shall match the checked-in lock manifest; CI shall fail otherwise." Ver. T |
| REQ-TOOL-007 (new) | "Every schematic part other than two-pad non-polarised passives shall have a pin map entered from its datasheet and checked by a second person or agent; CI shall fail when symbol, footprint or netlist disagree with it." Ver. T, I |
| REQ-TOOL-008 (new) | "CI shall check each variant's netlist for DNP exclusion and for no continuity between device ground and jack ground." Ver. T (#112) |

### Proposed edits to `pcb-fabrication.md` and `constraints.md`

| Where | Edit |
|---|---|
| pcb-fabrication intro | Capability figures re-read 2026-12-18 |
| §1 Layers | "**4 layers** (JLC04161H-7628, §2)" |
| §1 Copper | "1 oz outer, 0.5 oz inner" (drop "on 4 layers") |
| §1 Not used | Remove "impedance control on 2 layers"; add "impedance services beyond naming the standard stack-up" |
| §2 | Retitle "Stack-up"; replace the 2-or-4 criteria with the Decision 1 table and rules; keep the module-integration item |
| §3 last paragraph | 0.8 mm / 0.5 mm high-voltage rule from Decision 2; the 0805 minimum part size |
| §3 (new subsection) | Isolation barrier rule from Decision 2 |
| §4 | Add: per-variant paste stripping (#112); R and M bare boards ordered separately |
| §7 | Add net classes, `.kicad_dru` barrier and high-voltage rules, and the two scripts |
| constraints §6 | "Required on every variant"; delete "Optional only for variant R…" |
| constraints §12 | "4 layers (JLC04161H-7628)" |
| constraints §13 | Add the lock rule, the pinned tool version and the pin-map gate; cite this ADR beside ADR-0006 |

`AGENTS.md` (Hardware and Build and test sections) and the decisions README
need matching lines.

### Effects on open issues

| Issue | Effect |
|---|---|
| #21 | 4-layer stack-up and layer names; `CRIT_*` net classes; `.kicad_dru` rules; per-block libraries and reference ranges; both scripts; `KICADROUTINGTOOLS_VERSION`; 90 Ω geometry from JLCPCB's calculator; confirm on 10.0.6 the `creepage` constraint and that the tool's saved files pass `check_kicad_version.py` |
| #66 | Antenna keep-out on four layers; module pin map |
| #67 | Transformers fitted on both variants; bypass path and its single-ended validation removed |
| #68 | `CRIT_PTT` nets named; pin maps |
| #69 | `CRIT_USB` on every pair; hub and switches placed for straight L1 runs |
| #70 | `CRIT_SW` and `CRIT_CLK`; hot loop on L1 over L2 |
| #71, #72 | Sheet-level DNP unchanged; `CRIT_HV` and 0805-minimum rule on M's input (values per ADR-0011) |
| #73 | Fitted on both variants; 0 Ω links removed; barrier rule in the sheet notes (parts per ADR-0012) |
| #75 | Checklist gains the two scripts' reports, the visual pin review and the lock manifest |
| #76 | Retitle to 4 layers; split into the critical phase and the autoroute phase |
| #77 | Calls #112's paste stripper; order notes name `JLC04161H-7628` |
| #112 | Isolated variants are R and M; DNP exclusion covers only the power sheets |

### Risks to verify

- **JLCPCB's stencil source.** Whether JLCPCB's assembly stencil is cut from
  the customer's paste Gerber or regenerated from pad data is not confirmed.
  If regenerated, the stripper doesn't affect JLCPCB builds and the DNP pads
  must be handled in the order notes **(verify with JLCPCB, `human-task`)**.
- **Price** of the 4-layer batch and of naming the stack-up, on the live quote.
- **Trace geometry**, against JLCPCB's calculator.
- **IPC-2221B figures**, against the standard.
- **Variant R cost and power.** The isolated supply's 0.25 W allocation is now
  also in R's USB-C budget (ADR-0005, ADR-0011).
- **Local KiCad.** The maintainer's `kicad-cli` reports 11.0.0 while
  `KICAD_VERSION` pins 10.0.6. Saving a board from 11 would change the file
  format and require the version bump in the same PR.
- **Tool drift.** `KiCadRoutingTools` commits daily; the lock behaviour was
  read from its documentation at the pinned commit, not tested on a board.
  The lock manifest check is what the project relies on.

### Open questions for the maintainer

1. Accept the variant R cost increase (≈ $7 to $8 per board), or choose the
   relaxed-requirement alternative with 2512 links?
2. Accept the 3.0 mm / 4.0 mm barrier (deviation D1), or ask ADR-0012 for
   wide-body isolators?
3. Accept tightening REQ-MFG-004 from 0.5 mm to 0.8 mm on nets above 50 V?
4. Make `check_critical_locks` and `check_pinmap` required checks in the
   ruleset?
5. May the second pin-map check be done by a different agent, or must it be a
   person?
