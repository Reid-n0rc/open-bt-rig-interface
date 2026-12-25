<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# ADR-0013: 4-layer JLC04161H-7628 stack-up, no isolation barrier, and the layout and pin-map QA gates

- **Status:** accepted (2026-12-23: the maintainer accepted the revision, including every item under "New in this revision", as written)
- **Date:** 2026-12-18
- **Issue:** #107 (parent #116)
- **Supersedes:** parts of [ADR-0006](ADR-0006-variants-and-board-strategy.md), listed in [What this supersedes](#what-this-supersedes-in-adr-0006). The one-board, two-variant strategy stands.

## Maintainer decisions (2026-12-18)

Recorded on PR #122, and on PR #125 for isolation. The text below is revised
to match.

- **No galvanic isolation on either variant.** The audio transformers, the
  serial isolators, the isolated supplies and the ADuM4160 are removed
  (ADR-0012). REQ-ISO-001 is withdrawn for both variants. There is no
  isolation barrier or moat. PTT still switches through the PhotoMOS. The
  draft's "isolation fitted on both variants" decision, its variant R options
  and deviation D1 are moot.
- **Accepted:** the 4-layer JLC04161H-7628 stack-up and layer use; 0.8 mm
  clearance and creepage for variant M nets above 50 V; the critical-net lock
  gate; the pin-map gate; per-block libraries.
- **Pin-map second check:** a different agent may do it, never the one that
  entered the map.
- **Both new scripts become required checks** once they exist.

### New in this revision (accepted 2026-12-23)

Choices made while applying those decisions, which the maintainer did not
pick:

1. **PTT PhotoMOS spacing:** with one ground, its output side gets no rule
   beyond the default clearances (Decision 2).
2. **`CRIT_AUDIO`** now requires each single-ended audio path to be routed
   together with its ground return (Decision 3).
3. **Required checks** are added to the branch ruleset in the PR that lands
   the scripts, #21 (Decision 5).
4. **Reference designators:** the 800s, planned for the isolation sheet, are
   left unused rather than reassigned (Decision 6).
5. **REQ-ISO-002** is withdrawn along with REQ-ISO-001, and **REQ-TOOL-008**
   is reduced to DNP exclusion only.
6. **`constraints.md` §6 and §8** edits are listed here, with the wording left
   to ADR-0012.
7. **#73** is called obsolete (close or repurpose), and **#69** loses the
   ADuM4160 footprint.
8. **#112:** the `--isolated-variant` option is kept for a future isolated
   board; only its default changes to none.
9. **ADR-0006 Decision 6:** its note that the variant name tells a user which
   isolation they have is marked void.
10. **Area estimate:** ≈ 600 mm² is taken off ADR-0006's figure for the
    removed blocks; ADR-0012's added parts are not counted.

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

**Dependencies on the parallel ADRs.** ADR-0011 (#105, power, PR #124) and
ADR-0012 (#106, PR #125) are decided and merged into `dev`. This ADR relies on those accepted decisions:
single 3.3 V buck near 2.3 MHz stays; variant M's pre-protection nets still
see up to about 150 V transients; and the only rail added after the input
chains is ADR-0012's switched 5 V for the radio's VBUS (150 mA), which is one
more pour or wide track on L3.

### Findings checked

| # | Claim in #107 | Verdict | Evidence |
|---|---|---|---|
| 1a | JLCPCB's standard 1.6 mm 4-layer stack-up is `JLC04161H-7628` and supports controlled impedance | **Holds** | [JLCPCB impedance page](../references/index.md#jlcpcb-impedance-stackup), re-read 2026-12-18: L1 0.035 mm, 7628 prepreg 0.2104 mm (Dk 4.4), L2 0.0152 mm, core 1.065 mm (Dk 4.6), L3 0.0152 mm, prepreg 0.2104 mm, L4 0.035 mm; sum 1.586 mm. It is identical to the page's "no requirement" default. Impedance tolerance ±10 % ([capabilities](../references/index.md#jlcpcb-pcb-capabilities)) |
| 1b | A 90 Ω pair on 1.6 mm 2-layer needs about 2.5 mm traces | **Wrong figure, conclusion holds** | 2D field-solver estimate (finite difference, 25 µm mask, Dk 4.5, h 1.53 mm): 90 Ω differential at about **0.75 mm width / 0.15 mm gap**. About 2.9 mm is the 50 Ω single-ended width. But that pair couples to its partner, not to a plane 1.5 mm away, so any slot in the bottom pour becomes its return path, and 0.75 mm traces must neck down to reach 0.5 mm-pitch pads |
| 1c | 2 layers cannot hold an unbroken ground reference with this part set | **Holds as engineering judgement, not proven by layout** | ADR-0006's own estimate puts ≈ 3,530 mm² of parts on a ≈ 66 × 66 mm board with top-side assembly: about 81 % of the top side. Nearly all routing then goes to the bottom layer, which is the only ground reference. That trips pcb-fabrication §2 criterion 2 (ground under the buck, audio and USB). No layout was done to prove failure of USB SI or CISPR 25 |
| 1d | 4 layers cost about $5 more per prototype batch | **Partly (advertised prices, not a live quote)** | JLCPCB advertises 5 boards ≤ 100 × 100 mm from $2 (1–2 layers) and from $7 (4 layers). R and M bare boards are ordered separately (silkscreen differs), so about **+$10 per prototype round**. **(verify at order time)** |
| 2a | constraints §6 / REQ-ISO-001 contradict ADR-0006's variant R fitting | **Holds; resolved by withdrawing REQ-ISO-001** | ADR-0002, ADR-0003 and ADR-0006 open question 1 all record it as unresolved |
| 2b | 0402 DNP links across the barrier leave a 0.5 mm copper gap | **Holds; moot (no barrier). The "5 mm barrier" has no source** | KiCad `R_0402_1005Metric`: pad gap 0.48 mm. No document in this repo sets a barrier width. The chosen narrow SOIC-8 isolators already limit it: KiCad's generic `SOIC-8_3.9x4.9mm` land pattern has a 3.0 mm pad gap (package creepage 4 mm, [ISO7721](../references/index.md#ti-iso7721-ds), [ISO1540](../references/index.md#ti-iso1540-ds)). 1206 gives 1.8 mm, 2512 gives 4.7 mm |
| 2c | KiCad 10.0.6 variant exports keep paste on DNP pads, risking bridging | **Partly** | The paste behaviour is ADR-0006's recorded 10.0.6 check, not repeated here (the local `kicad-cli` is now 11.0.0). Paste on an empty pad reflows to a dome on that pad; it does not narrow a pad-to-pad gap, and bridging across a mask dam is unlikely. The real costs are solder balls from the large exposed pads of unfitted WSON/SON parts and worse rework. Stripping is good practice, not a safety fix |
| 3a | `sch erc` and `pcb drc` take no `--variant` in 10.0.6 | **Holds (per ADR-0006), not re-run** | Local 11.0.0: `pcb drc` has gained `--variant`, `sch erc` has not. CI is pinned to 10.0.6, so the gate still checks only `<Default>` |
| 3b | `KiCadRoutingTools` is an A* autorouter that can pass DRC and fail EMC | **Holds** | Its README (v0.24.18, commit `9aac810`, MIT): "Rust-accelerated A* autorouter", KiCad 9 and 10 |
| 3c | Locking critical routing before the autorouter protects it | **Holds, and is necessary** | Tool docs (`docs/rip-up-reroute.md`, `docs/configuration.md`, same commit): copper with KiCad's `(locked yes)` is "never ripped", with no override. **Unlocked** pre-existing nets of ≤ 30 segments and ≤ 6 vias may be ripped **by default** when they block a route; "scoping `--nets` does not protect you". `KICAD_RIP_PREEXISTING=0` and `KICAD_FINALIZE_RIP=0` switch that off; `--rip-existing-nets` and `--force-reroute` widen it. The tool also honours keep-out rule areas and `.kicad_dru` rules |
| 3d | `kicad-cli sch export netlist --variant` exists for a per-variant check | **Holds** | ADR-0006 check on 10.0.6; still present in 11.0.0 |
| 4 | Per-block symbol libraries and reference ranges avoid collisions | **Holds** | [`AGENTS.md`](../../AGENTS.md#multi-agent-concurrency) makes shared `.kicad_sym` files and the lib tables single-writer (Tier B); one library per block has one owner |

### The 4-layer case re-checked without isolation

Removing isolation doesn't weaken finding 1; it strengthens the ground
argument.

| Reason for 4 layers | Without isolation |
|---|---|
| Unbroken ground reference | **More important.** The board ground is now the only bond between the radio's ground (both jack sleeves, USB-A shell) and the host's (USB-C). Cable common-mode HF current and the single-ended audio return cross it, so its impedance sets the noise added to the audio. A slotted bottom pour is the worst case for that |
| Top-side fill | Dropping the transformers and jack-isolation blocks (≈ 600 mm² in ADR-0006's estimate) leaves ≈ 2,930 mm²: about 67 % of a 66 × 66 mm board, and back near 80 % if the board shrinks to match. Routing still lands mostly on the other outer layer |
| USB high-speed pairs | Unchanged: hub and switches stay |
| Buck and 18.432 / 2.304 MHz clocks | Unchanged, except that the isolated-supply switcher and its clock branch are gone |
| Antenna keep-out | Unchanged; it is now the only cut in L2 |

So the stack-up decision stands. What goes away is the plane pull-back at the
barrier, the `GND_ISO` island and every barrier rule.

## Options considered

| Option | Pros | Cons | Sources |
|---|---|---|---|
| **Layers: 4, JLC04161H-7628 (chosen)** | Unbroken L2 ground 0.21 mm under every top-side net; 90 Ω pairs at about 0.25 mm; no thin-board handling | ≈ +$5 per 5-board batch; inner planes need pull-back at the antenna | Finding 1 |
| Layers: 2, 1.6 mm (ADR-0006) | Cheapest | Ground reference lost under ≈ 81 % top-side fill; a respin costs weeks and a full assembly order | Finding 1c |
| Layers: 2, 0.8–1.0 mm | 90 Ω at a practical width | Same ground problem; flexes under the jacks | pcb-fabrication §2 |
| Stack-up: JLC04161H-3313 or -1080 (thinner prepreg) | Narrower 90 Ω pairs | Not the default stack-up; no need at these pitches | JLCPCB impedance page |
| Layer order: Sig / GND / GND / Sig | Both outer layers over ground | Power routed as traces on outer layers that are already full | — |
| **Isolation: none on either variant (maintainer decision, ADR-0012)** | No barrier, no straddling parts, no isolated supply or its HF lines; smaller board | Wired-USB ground loops are left to an external isolator | PR #125 |
| Isolation: fit on both variants (this ADR's draft) | Met REQ-ISO-001 as written | **Moot.** R BOM about +$7 to +$8 | Draft |
| Isolation: relax REQ-ISO-001 on R with 1206 or 2512 links (#107's alternative) | Cheaper R | **Moot** | #107 |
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
| L2 `In1.Cu` | 0.5 oz (0.0152 mm) | **Ground plane. No tracks.** One net, `GND`, for the whole board, cut only by the antenna keep-out |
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

### 2. No isolation barrier; high-voltage spacing; DNP paste

- **There is no isolation barrier, moat or `GND_ISO` net** (maintainer
  decision). The board has one ground. The audio transformers, serial
  isolators, isolated supplies and every 0 Ω bypass or link footprint that
  stood in for them are not on the board, on either variant. The variants
  differ only in the power input chain and in field overrides.
- **PTT still closes through the PhotoMOS** (ADR-0012). Its output side now
  returns to board ground, so it needs no spacing beyond the default rules.

> **Deviation D1 (barrier width): moot (no isolation).** Kept for the record.
> #107 describes a "5 mm barrier". That width was not reachable with the
> narrow SOIC-8 isolators then chosen (3.0 mm pad gap on KiCad's land
> pattern, 4 mm package creepage, finding 2b), and the draft replaced it with
> ≥ 3.0 mm conductor spacing and a 4.0 mm moat. With no isolators and no
> barrier, neither figure applies.

- **Variant M's nets above 50 V** (connector to the protection MOSFET, the
  TVS stack, C_in, the VS clamp) get **≥ 0.8 mm clearance and creepage on
  every layer, pads of unfitted parts included** (accepted), and no 0402 or 0603 part
  between such a net and any other (0805 minimum, 1206 preferred). Basis:
  IPC-2221B Table 6-1 for 101–150 V, 0.6 mm uncoated external conductors and
  0.8 mm uncoated component terminations **(figures from memory; verify
  against the standard, which is not in the reference library)**. The input
  rail after the protection (≤ 40 V) keeps ≥ 0.5 mm.
- **DNP paste.** Each variant's release paste layer has no aperture on that
  variant's DNP pads. The stripper and its check are #112, run by the release
  workflow (#77). With no isolation parts, the DNP set is only the other
  variant's power input sheet.

### 3. Critical nets are placed and routed by hand, locked, then checked

**Critical net classes** (names fixed in #21; assigned by net-class pattern in
the project file):

| Class | Nets |
|---|---|
| `CRIT_SW` | Buck input loop, switch node, boot |
| `CRIT_CLK` | 18.432 MHz, 2.304 MHz and its branches, hub crystal |
| `CRIT_USB` | Every USB D+/D− segment |
| `CRIT_AUDIO` | Codec analog inputs and outputs to the AUDIO jack, analog rails and references (single-ended against board ground, so the path and its return are routed together) |
| `CRIT_HV` | Variant M nets above 50 V |
| `CRIT_PTT` | `PTT_REQ`, supervisor reset, PTT gate output and PhotoMOS drive |

**Layout runs in two phases, each its own PR** (the `.kicad_pcb` is
single-writer):

1. **Critical phase, by hand in the KiCad GUI.** Place every part. Route every
   `CRIT_*` net; `CRIT_SW`, `CRIT_CLK`, `CRIT_USB` and `CRIT_AUDIO` stay on L1
   (pours and their vias excepted). Draw the rule area `KEEPOUT_ANTENNA`.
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
| `KEEPOUT_ANTENNA` is missing, unlocked, or doesn't cover all copper layers | `.kicad_pcb` |
| The stack-up isn't four copper layers with the Decision 1 thicknesses (±5 %) | `.kicad_pcb` `stackup` |
| The locked geometry differs from `critical-routing.lock.json` beside the board (a hash per `CRIT_*` net and per locked footprint pose) | both files |

The manifest is written by `check_critical_locks.py --write`. A PR that
changes it shows the changed nets in the diff, so re-routing a critical net is
always a reviewed act and an autoroute PR cannot do it silently. The clearance
side is plain DRC: a `.kicad_dru` rule gives `CRIT_HV` ≥ 0.8 mm (clearance
and creepage) to every other class, and the
[ERC/DRC gate](../../AGENTS.md#ercdrc-merge-gate-required) already fails on it
**(verify the `creepage` constraint in 10.0.6 in #21)**.

### 4. Pin-map gate for every symbol and footprint

A script can only compare two independent entries, so the datasheet is entered
a second time and checked by someone else: a person or a different agent,
never the one that entered the map (maintainer decision).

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

**Per-variant netlists** (DNP exclusion) are #112. **No variant is isolated**,
so its ground-continuity check has nothing to test (see
[Effects on open issues](#effects-on-open-issues)).

### 5. When each check runs

| Point | Checks |
|---|---|
| #21 project setup | Both scripts and their tests land; net classes, `.kicad_dru` rules, stack-up and layer names set; `KICADROUTINGTOOLS_VERSION` added |
| Every schematic PR (#66–#73) | ERC; `check_pinmap.py` for the PR's parts; #112 variant netlists; visual review artifacts |
| Schematic freeze (#75 pass 1) | `check_pinmap.py` with no missing map on any variant |
| #76 critical phase PR | DRC with parity; `check_critical_locks.py`; manifest created |
| #76 autoroute PRs | DRC with parity; `check_critical_locks.py` with the manifest unchanged |
| Pre-fabrication (#75 pass 2) and release (#77) | All of the above; #112 paste strip per variant |

Both scripts run in `kicad-checks.yml` beside ERC/DRC. **They become required
checks as soon as they exist** (maintainer decision); adding them to the
branch ruleset is the maintainer's step, in the PR that lands them (#21).

### 6. Parallel schematic work

- **One symbol library per block**, `hardware/lib/symbols/obri_<block>.kicad_sym`,
  all registered in `sym-lib-table` once by #21. Each schematic issue owns its
  library and its sheet file. Footprints are already one file each.
- **Reference designators by sheet:** module 100s, audio 200s, SERIAL and PTT
  300s, USB 400s, regulator and clock 500s, `power_in_R` 600s, `power_in_M`
  700s, root sheet and connectors 900s. The 800s, planned for the isolation
  sheet, stay unused.

## What this supersedes in ADR-0006

| ADR-0006 part | Status |
|---|---|
| Option B, one board with design variants `R` and `M`; "Verify first" table | **Stands** |
| Decision 1 (variants, `<Default>` never fabricated), 4 (tags), 6 (silkscreen), 7 (enclosures) | **Stand**. Decision 6's note that the variant name tells a user which isolation they have is void: neither has any |
| Decision 2 (folder layout, sheet split) | Stands, except the isolation sheet and "isolation parts and their 0 Ω links are marked per symbol": **superseded** (no isolation parts exist). Per-block libraries added (Decision 6 here) |
| Decision 3 (fitting table) | Rows for the shared core, DC connector, `power_in_R`, `power_in_M` and output links **stand**. The four rows for audio transformers, audio bypass, isolators and jack supply, and their 0 Ω links: **superseded** (removed from the design on both variants, ADR-0012) |
| Decision 5 (power-entry strip, fuse as variant selector, output links) | **Stands**; the ≥ 0.8 mm rule applies to its M-side nets |
| Context: "2-layer boards"; size estimate's 2-layer allowance | **Superseded** (4 layers). The area figures stand as estimates, less ≈ 600 mm² for the removed transformer and jack-isolation blocks |
| Consequences, CI: "ERC/DRC check the superset" needs no more | **Extended** by #112 and Decisions 3–5 here |
| Consequences, manufacturing: paste on DNP pads left open | **Superseded** (stripped, #112) |
| Open question 1 (variant R isolation), including the `R-ISO` idea | **Closed**: no isolation on either variant, REQ-ISO-001 withdrawn |
| Open question 2 (ADuM4160) | **Closed** by ADR-0012: removed |
| Open question 4 (M on USB-C alone) | Not decided here: ADR-0011 |

ADR-0002's and ADR-0003's isolation fitting ("fitted on M, DNP with 0 Ω bypass
on R") is superseded by ADR-0012, not by this ADR.

## Consequences

### Proposed requirement changes (for promotion after acceptance)

| ID | Change |
|---|---|
| REQ-MFG-001 | Add: 4 layers, 0.5 oz inner copper |
| REQ-MFG-002 | Replace with: "Revision A boards shall be 4 layers on JLCPCB stack-up JLC04161H-7628: L1 parts and signals, L2 unbroken ground, L3 power and signals, L4 signals." |
| REQ-MFG-004 | Replace the clearance clause with: "≥ 0.8 mm clearance and creepage on nets that can exceed 50 V, pads of unfitted parts included; ≥ 0.5 mm on the protected input rail." |
| REQ-MFG-011 (new) | "USB high-speed pairs shall be 90 Ω ± 10 % differential, routed on L1 over unbroken ground, with the geometry from JLCPCB's calculator recorded in the design notes." Ver. A, I |
| REQ-MFG-012 (new) | "Each variant's fabrication paste layer shall have no aperture on a pad of a part that variant doesn't fit." Ver. T (#112) |
| REQ-ISO-001 | **Withdraw** for both variants (maintainer decision 2026-12-18, ADR-0012): no galvanic isolation of the AUDIO and SERIAL jacks |
| REQ-ISO-002 | **Withdraw** (it only qualified REQ-ISO-001) |
| REQ-ISO-003 | Withdrawal belongs to ADR-0012 (ADuM4160 removed); listed so the ISO group is promoted together |
| REQ-TOOL-005 | Add: "at a pinned `KiCadRoutingTools` version, and only after the critical nets are routed by hand and locked" |
| REQ-TOOL-006 (new) | "Tracks, vias and footprints of critical net classes shall be locked and shall match the checked-in lock manifest; CI shall fail otherwise." Ver. T |
| REQ-TOOL-007 (new) | "Every schematic part other than two-pad non-polarised passives shall have a pin map entered from its datasheet and checked by a second person or a different agent; CI shall fail when symbol, footprint or netlist disagree with it." Ver. T, I |
| REQ-TOOL-008 (new) | "CI shall check each variant's netlist for DNP exclusion." Ver. T (#112) |

### Proposed edits to `pcb-fabrication.md` and `constraints.md`

| Where | Edit |
|---|---|
| pcb-fabrication intro | Capability figures re-read 2026-12-18 |
| §1 Layers | "**4 layers** (JLC04161H-7628, §2)" |
| §1 Copper | "1 oz outer, 0.5 oz inner" (drop "on 4 layers") |
| §1 Not used | Remove "impedance control on 2 layers"; add "impedance services beyond naming the standard stack-up" |
| §2 | Retitle "Stack-up"; replace the 2-or-4 criteria with the Decision 1 table and rules; keep the module-integration item |
| §3 last paragraph | 0.8 mm / 0.5 mm high-voltage rule from Decision 2; the 0805 minimum part size |
| §4 | Add: per-variant paste stripping (#112); R and M bare boards ordered separately |
| §7 | Add net classes, the `.kicad_dru` high-voltage rule, and the two scripts (required checks) |
| constraints §6 | Replace the two galvanic-isolation bullets with: no galvanic isolation on either variant; PTT closes through a PhotoMOS; wired-USB ground loops are left to an external isolator. Wording owned by ADR-0012 |
| constraints §8 | Drop "isolated per §6" from the analog audio path (ADR-0012) |
| constraints §12 | "4 layers (JLC04161H-7628)" |
| constraints §13 | Add the lock rule, the pinned tool version and the pin-map gate; cite this ADR beside ADR-0006 |

`AGENTS.md` (Hardware and Build and test sections) and the decisions README
need matching lines.

### Effects on open issues

| Issue | Effect |
|---|---|
| #21 | 4-layer stack-up and layer names; `CRIT_*` net classes; `.kicad_dru` rules; per-block libraries and reference ranges; both scripts; `KICADROUTINGTOOLS_VERSION`; 90 Ω geometry from JLCPCB's calculator; both scripts added to the required checks; no isolation sheet, `GND_ISO` net or barrier rule; confirm on 10.0.6 the `creepage` constraint and that the tool's saved files pass `check_kicad_version.py` |
| #66 | Antenna keep-out on four layers; module pin map |
| #67 | No transformers or bypass links on either variant; one single-ended audio path, redesigned per ADR-0012; `CRIT_AUDIO` |
| #68 | `CRIT_PTT` nets named; pin maps |
| #69 | `CRIT_USB` on every pair; hub and switches placed for straight L1 runs; no ADuM4160 footprint |
| #70 | `CRIT_SW` and `CRIT_CLK`; hot loop on L1 over L2 |
| #71, #72 | Sheet-level DNP unchanged; `CRIT_HV` and 0805-minimum rule on M's input (values per ADR-0011) |
| #73 | Obsolete: no jack isolation block. Close or repurpose per ADR-0012 |
| #75 | Checklist gains the two scripts' reports, the visual pin review and the lock manifest |
| #76 | Retitle to 4 layers; split into the critical phase and the autoroute phase |
| #77 | Calls #112's paste stripper; order notes name `JLC04161H-7628` |
| #112 | **No variant is isolated.** `check_variant_netlists.py`'s default `--isolated-variant M` must become none: that check requires a `GND_ISO` net, which no longer exists, so the default would fail on the real board. Keep the option for a future isolated board. DNP exclusion covers only the two power sheets |

### Risks to verify

- **JLCPCB's stencil source.** Whether JLCPCB's assembly stencil is cut from
  the customer's paste Gerber or regenerated from pad data is not confirmed.
  If regenerated, the stripper doesn't affect JLCPCB builds and the DNP pads
  must be handled in the order notes **(verify with JLCPCB, `human-task`)**.
- **Price** of the 4-layer batch and of naming the stack-up, on the live quote.
- **Trace geometry**, against JLCPCB's calculator.
- **IPC-2221B figures**, against the standard.
- **Audio on a shared ground.** With no transformers, audio quality next to
  a transmitter depends on the L2 plane and on ADR-0012's redesigned
  coupling. ADR-0012 may add nets to `CRIT_AUDIO`.
- **Local KiCad.** The maintainer's `kicad-cli` reports 11.0.0 while
  `KICAD_VERSION` pins 10.0.6. Saving a board from 11 would change the file
  format and require the version bump in the same PR.
- **Tool drift.** `KiCadRoutingTools` commits daily; the lock behaviour was
  read from its documentation at the pinned commit, not tested on a board.
  The lock manifest check is what the project relies on.

### Open questions for the maintainer

None. The draft's five questions were answered on PR #122 (see
[Maintainer decisions](#maintainer-decisions-2026-12-18)). The items under
"Risks to verify" remain open as checks, not decisions.
