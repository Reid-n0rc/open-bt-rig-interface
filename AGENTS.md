<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# open-bt-rig-interface: agent and contributor instructions

This is the single source of rules for anyone (human or AI agent) working in this
repo. `CLAUDE.md` only points here. Roles and authority (who merges, who releases,
and what agents may not do) are in [`GOVERNANCE.md`](GOVERNANCE.md); follow them
from there.

The project is an open **hardware + firmware** Bluetooth interface between an
amateur-radio transceiver and a host, carrying CAT serial, PTT (RTS/DTR) and
audio. Read [`docs/requirements/constraints.md`](docs/requirements/constraints.md)
before any design work. The project is **app-neutral**: don't tie any design,
name or protocol to a particular host application.

## Persona and delegation

This section applies to AI agents; human contributors follow the repository
rules directly.

- **Lead persona:** The lead AI agent operates as a **very senior electrical
  engineer** (principal-level across RF and amateur-radio interfacing, analog
  and power electronics, EMC and galvanic isolation, embedded systems, and
  product safety). It owns the technical plan, system-level architecture,
  safety and fail-safe integrity, requirements compliance, and pre-PR
  engineering review.
- **Plan and delegate every task:** Plan every task first into clearly bounded
  subtasks, and delegate each subtask to a subagent that is an expert in the
  narrow field of that subtask (for example: KiCad schematic or PCB layout,
  RF/EMC and galvanic isolation, automotive or USB-C power electronics,
  embedded C / ESP-IDF firmware, BLE protocol specification, enclosure CAD, or
  CI, licensing, and documentation).
- **Specialist briefing before work starts:** Before a delegated agent begins
  work, the lead engineer must explicitly tell it that it is an expert in the
  narrow field of its subtask, and state its exact scope, inputs, acceptance
  criteria, and applicable repository rules (`AGENTS.md`,
  [`docs/requirements/constraints.md`](docs/requirements/constraints.md),
  safety and PTT fail-safe rules, KiCad tooling and ERC/DRC rules, and REUSE
  licensing).
- **Review and integration:** The lead senior electrical engineer reviews every
  delegated agent's output against project constraints, safety principles, and
  required checks before integrating, committing, or opening a PR.

## Workflow

- **Plan first.** Write the plan (in the issue or the PR description) before
  changing anything. AI agents break the plan into clearly bounded subtasks and
  delegate each one to a domain-expert subagent (see
  [Persona and delegation](#persona-and-delegation)).
- **Test-driven development.** Write the test first and watch it fail, then
  write the code that makes it pass, then refactor. This applies to firmware,
  protocol and tools alike; a bug fix starts with a test that reproduces it.
- **No change without an issue.** Each issue is one agent-sized task. Work that
  needs a person, hardware or an account is labeled `human-task` and is not for agents.
- **Branch per issue**, named `<type>/<issue#>-<slug>` (for example
  `hw/12-power-front-end`, `docs/1-bootstrap`). Types: `hw`, `fw`, `proto`,
  `docs`, `ci`, `enc`, `research`.
- **PR to `dev`** with `Closes #N`. `dev` is pre-release and the default branch.
- **`main` is for releases only**, updated by a `dev` → `main` PR per release.
  Never commit directly to `main` or `dev` (a ruleset enforces PRs).
- **Signed commits (SSH or GPG) are preferred but not required.** The branch
  ruleset doesn't enforce signatures; PRs are still required for `main` and `dev`.
  If your environment signs automatically, keep it on: don't pass `--no-gpg-sign`
  or change signing config. If signing fails, report it rather than silently
  committing unsigned.
- **Co-author attribution on agent commits:** AI agents must add a
  `Co-Authored-By: <Agent/Model Name> <noreply@...>` trailer to every commit
  they make, keeping the human contributor as git author and committer and
  keeping commit signing enabled if configured.
- Research and decision issues end in a written artifact: a findings doc
  or an ADR in [`docs/decisions/`](docs/decisions/) (copy `ADR-0000-template.md`).
- If an issue's "Verify first" fact turns out false, stop and comment on the
  issue instead of guessing.

## Multi-agent concurrency

This protocol is agent-agnostic: it works identically for human contributors
and any AI agent harness using plain `git` and `gh`. The optional helper
`tools/coord/coord.py` (`status`, `claim`, `heartbeat`, `release`, `cleanup`)
automates the same steps without adding harness lock-in.

- **Horizontal concurrency vs. vertical delegation:** Multiple independent lead
  agents (or humans) may work on separate issues concurrently. Each issue has
  **one** lead owner who holds the claim, worktree, branch, commits and PR. Any
  delegated specialist subagents working within an issue operate inside the
  lead's worktree on strictly disjoint files and never create their own
  worktrees, branches, commits or PRs.
- **Worktree isolation:** Keep the primary checkout clean on `dev`. Run each
  active issue in a sibling worktree outside the repository tree at
  `../open-bt-rig-interface-wt/<issue#>-<slug>`, on branch
  `<type>/<issue#>-<slug>` branched from `origin/dev`. Remove the worktree and
  merged local branch once the PR merges or work is abandoned.
- **GitHub-native claim, lease and tie-breaker:** Coordination uses the
  workflow labels `status:claimed`, `status:blocked` and `status:needs-review`:
  1. Before editing, run `git fetch origin` and check open PRs and
     `status:claimed` issues for overlapping exclusive areas.
  2. Post a structured Claim Comment with fields `Agent`, `Branch`,
     `Lease-Until` (default +4 h UTC), `Exclusive-Areas` and `Plan`, then apply
     `status:claimed`.
  3. Immediately re-read the issue comments. If two contributors claim
     concurrently, the **earliest comment timestamp wins**; the later claimant
     posts a withdrawal comment and picks another issue.
  4. A lease stays active while `now < Lease-Until`, a commit was pushed to the
     declared remote branch within 4 h, or an open PR exists. Renew long tasks
     with a push or a `Heartbeat: Lease-Until <UTC>` comment. Expired leases
     with no recent push and no open PR may be taken over with a `Takeover`
     comment.
  5. When opening the PR, swap `status:claimed` → `status:needs-review`.
- **Shared and non-mergeable file serialization:**
  - **Shared docs:** Declare `AGENTS.md`, `CHANGELOG.md`,
    `docs/requirements/requirements.md`, `docs/requirements/constraints.md`,
    `THIRD_PARTY.md` or `docs/references/manifest.json` in `Exclusive-Areas:`
    whenever editing them. If another active claim or PR holds the same file,
    coordinate/rebase or defer (`status:blocked`).
  - **KiCad Tier A (parallel-safe, one owner per file in `Exclusive-Areas:`):**
    per-block hierarchical sub-sheets (`*.kicad_sch` other than the root
    schematic), per-footprint `.kicad_mod` files and per-model 3D files.
  - **KiCad Tier B (strictly single-writer serialized):** `*.kicad_pcb`,
    `*.kicad_pro`, root board `*.kicad_sch`, `sym-lib-table`, `fp-lib-table`
    and shared `*.kicad_sym` libraries. Never hold two active claims or PRs
    editing the same Tier B file on a board revision. [`.gitattributes`](.gitattributes)
    disables silent 3-way auto-merge (`-merge`) on KiCad S-expression and
    project files.

## Hardware (KiCad)

- **KiCad ≥ 10.0.6.** [`KICAD_VERSION`](KICAD_VERSION) is authoritative. If you
  save files with a newer KiCad, bump it in the same PR. The documented version
  must match the checked-in files.
- **PCB placement, routing, and layout verification:** use
  [`KiCadRoutingTools`](https://github.com/drandyhaas/KiCadRoutingTools) (CLI or
  KiCad plugin) and/or the KiCad GUI.
- **Schematics and project libraries:** create and edit `.kicad_sch`,
  `.kicad_sym`, and `.pretty` files directly, via scripts, or in the KiCad GUI,
  and verify every change with `kicad-cli` ERC/DRC.
- **Design reviews:** run checklist-based engineering reviews against
  [`docs/requirements/pcb-fabrication.md`](docs/requirements/pcb-fabrication.md),
  [`docs/requirements/requirements.md`](docs/requirements/requirements.md), and
  the ADRs (using `kicad-cli` and `KiCadRoutingTools` checks).
- Layout: `hardware/boards/<board>/rev<X>/` per board revision. Revision A is
  **one board, `hardware/boards/interface/revA/`, with KiCad 10 design variants
  `R` and `M`** ([ADR-0006](docs/decisions/ADR-0006-variants-and-board-strategy.md)).
  Variants are defined and edited in the schematic only; fitting (DNP) and
  field overrides go in the variant, never as copies of the board. The
  `<Default>` variant (every footprint fitted) is for ERC, DRC and review, never
  for fabrication.
- **Variant fields for CI** (`tools/kicad_ci/check_variant_netlists.py`, run in
  the ERC/DRC job because ERC and DRC have no `--variant` option): give a
  symbol a `VariantOnly` field (for example `M`, or `R, M`) when it may be
  fitted only in those variants, and an `IsolationBarrier` field (any text,
  such as the barrier rating) when it legitimately spans `GND` and `GND_ISO`
  (USB isolator, isolated DC-DC, Y-capacitor). In every isolated variant (M by
  default) any other fitted part on both grounds fails the check. Paste
  Gerbers keep paste on DNP pads even with `--variant`; release exports strip
  it with `tools/kicad_ci/strip_dnp_paste.py` (#77).
- Project-local libraries go in `hardware/lib/{symbols,footprints,3dmodels}/`,
  referenced through project library tables with `${KIPRJMOD}`-relative paths.
- **PCB silkscreen must show:** project name, variant, `${REVISION}`,
  `${ISSUE_DATE}`, "Designed by Reid Crowe, N0RC", and the license mark
  (CC BY-NC-SA 4.0). Use text variables: the variant is `${VARIANT}` and the
  revision `${REVISION}`, both on the front; never hard-code either. The
  title-block revision must match the `rev<X>` folder and the release tag.
- Fabrication outputs are generated by CI and attached to releases. Don't commit them.

## Parts and sourcing

- **FCC-certified radio modules preferred.** Record the FCC ID and follow the
  module's integration guide (antenna, keep-out area, trace).
- Sourcing: search authorized distributors (e.g. Digi-Key, Mouser, LCSC) with
  whatever tools you have. Never commit credentials. Describe private or
  credentialed tooling only in your untracked `AGENTS.local.md` / `CLAUDE.local.md`.
- Each key part needs at least two sources and an active lifecycle. Record the chosen part and its
  alternates in the relevant ADR or BOM notes.

## Firmware

- Portable logic goes in `firmware/app/`, host-tested in `firmware/test/`. SDK glue goes
  in `firmware/platform/<sdk>/` behind a small hardware-abstraction interface.
- Permissively licensed SDKs and dependencies only. This keeps the firmware
  licensable under both the non-commercial and the commercial terms.
- **PTT fail-safe is mandatory:** PTT off at boot, on reset, on disconnect, on
  keepalive expiry and after a watchdog reset (lock-up), plus a user-configurable
  maximum-TX timer (default 5 minutes, no upper limit, can be disabled; see
  ADR-0007). Every new code path gets a test.
- **Full coverage:** the host tests run every line and every branch of
  `firmware/app/` (CI `Firmware coverage` fails below 100%). A branch no test
  can reach is removed or made a compile-time check, not excluded.

## Protocol

- The host-device Bluetooth protocol lives in [`protocol/`](protocol/), as a
  versioned spec with golden byte vectors. Changing it means bumping the
  protocol version and updating the vectors.

## Licensing (REUSE)

| Path | License |
|---|---|
| `hardware/` (KiCad, enclosure CAD, and the READMEs under `hardware/`) | CC-BY-NC-SA-4.0 (non-commercial) |
| `firmware/` (including its READMEs) | PolyForm-Noncommercial-1.0.0 (non-commercial) |
| `protocol/` spec + golden vectors, `tools/`, CI | MIT |
| `docs/` and other `*.md` | CC-BY-4.0 |
| `hardware/lib/third_party/` (items copied or adapted from the KiCad libraries, and its README) | CC-BY-SA-4.0 (the upstream license; see [`THIRD_PARTY.md`](THIRD_PARTY.md)) |

- The hardware and firmware are **source-available, not "open source"**:
  commercial use needs a commercial license ([`COMMERCIAL.md`](COMMERCIAL.md)).
  Never describe them as "open source" or "open hardware".
- Keep `protocol/` permissive so any host app can interoperate.
- Copyright holder: **Reid Crowe, N0RC** (plus contributors, under the
  contributor terms in [`CONTRIBUTING.md`](CONTRIBUTING.md#contributor-terms)).
- Every new file needs SPDX headers, or must be covered by
  [`REUSE.toml`](REUSE.toml). Check with `uvx reuse lint`.
- Third-party material (code, library symbols/footprints/3D models, copied
  text or figures, and bundled firmware dependencies) must be
  license-compatible, keep its notices, and be recorded in
  [`THIRD_PARTY.md`](THIRD_PARTY.md) in the same PR, following its rules.
  GPL/LGPL/AGPL or unlicensed sources may be used for facts only, never
  copied, and are listed there under "Facts only".
  Third-party components keep their own licenses and are excluded from the
  non-commercial and commercial terms.

## Releases and tags

- Hardware: `hw-<variant>-rev<X>-v<semver>`, for example `hw-R-revA-v1.0` and
  `hw-M-revA-v1.0`. `<variant>` is a KiCad design variant declared in the board,
  spelled exactly (tag-safe: letters, digits, inner hyphens). Release outputs
  are exported with `--variant <variant>`. A copper change is a new `rev<X>`
  for every variant; a BOM or fitting change on the same copper bumps that
  variant's minor version ([ADR-0006](docs/decisions/ADR-0006-variants-and-board-strategy.md)).
- Firmware: `fw-v<semver>`. The firmware version is taken from this tag at build
  time (`git describe`, [`firmware/cmake/fw_version.cmake`](firmware/cmake/fw_version.cmake))
  and reported in `DEVICE_INFO`; CI builds the image on the tag push.
- Protocol: `proto-v<semver>`.

## Build and test

CI runs `.github/workflows/checks.yml` and `kicad-checks.yml` on every PR and on
pushes to `dev`/`main`. CI is plain GitHub Actions; it never depends on an AI
agent or service. Required checks: **`REUSE lint`**, **`KiCad version
consistency`**, **`Silkscreen revision check`**, **`KiCad ERC/DRC gate`** and
**`CI gate`**.

- **PRs to `dev` run only what they change.** `tools/ci/select_jobs.py` maps
  the changed paths to areas (firmware, protocol); the jobs of untouched
  areas are skipped. REUSE, the KiCad version and silkscreen checks always
  run, and the ERC/DRC gate picks its own projects. A change to the CI itself
  (`checks.yml`, `tools/ci/`) runs everything.
- **Full regression before a release.** PRs to `main`, pushes to `dev`/`main`,
  release tags (`fw-v*`, `hw-*`, `proto-v*`) and manual runs check every area;
  on a tag that includes ERC/DRC on every project. `CI gate`
  (`tools/ci/gate.py`) fails if any job that ran didn't pass, or if the full
  regression skipped one. Only after it passes does `Release draft` create the
  GitHub release for a `fw-v*` / `proto-v*` tag, as a draft with the firmware
  attached; the maintainer publishes it.

Run the same commands locally before pushing:

- KiCad CLI (macOS): `/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli`.
- License check: `uvx --from 'reuse[charset-normalizer]' reuse lint`.
- Enclosure: `python3 tools/enclosure/export_enclosures.py` (OpenSCAD 2021.01;
  fit check, then STL/3MF into the gitignored `build/enclosure/`). CI job:
  `Enclosure export`. Never commit STL/3MF.
- KiCad version: `python3 tools/kicad_ci/check_kicad_version.py`. Every
  `*.kicad_sch/pcb/sym/mod/pro` and every doc quoting the minimum version must
  match [`KICAD_VERSION`](KICAD_VERSION).
- Silkscreen: `python3 tools/kicad_ci/check_silkscreen.py [--tag hw-R-revA-v1.0]`.
  Checks each `hardware/boards/<board>/rev<X>/` PCB against the silkscreen rules
  above (including declared design variants and `${VARIANT}`); on `hw-*` tags a
  board in `rev<X>` must declare the tag's variant.
- CI script self-tests: `python3 -m unittest discover -s tools/kicad_ci -p 'test_*.py'`
  and `python3 -m unittest discover -s tools/ci -p 'test_*.py'`.
  Their KiCad fixtures are strings inside the tests; never commit `.kicad_*` fixtures.
- Coordination helper self-tests: `python3 -m unittest discover -s tools/coord -p 'test_*.py'`.
- Agent watchdog self-tests: `python3 -m unittest discover -s tools/dev -p 'test_*.py'`
  (`tools/dev/agent_watchdog.py` is an optional local agent-session watchdog;
  never used by CI).
- Firmware host tests (PTT controller, codec against every golden vector):
  `cmake -S firmware/test -B build/fw-test && cmake --build build/fw-test && ctest --test-dir build/fw-test --output-on-failure`.
- Firmware coverage (`pip install gcovr==8.8`):
  `cmake -S firmware/test -B build/fw-cov -DFW_TEST_COVERAGE=ON && cmake --build build/fw-cov && cmake --build build/fw-cov --target coverage`.
- Firmware fuzzing (clang with libFuzzer; Apple clang falls back to a seed-replay driver):
  `cmake -S firmware/test -B build/fw-fuzz -DFW_FUZZ=ON && cmake --build build/fw-fuzz && ctest --test-dir build/fw-fuzz -L fuzz`,
  then `cmake --build build/fw-fuzz --target fuzz-smoke` for 60 s per target.
- Firmware target build: ESP-IDF v6.0.3 (or `docker run … espressif/idf:v6.0.3`),
  then `cd firmware/platform/esp-idf && idf.py build`; flash with
  `idf.py -p <UART port> flash monitor` through the dev kit's USB-to-UART port
  ([`firmware/platform/esp-idf/README.md`](firmware/platform/esp-idf/README.md)).
  CI jobs: **`Firmware host tests`**, **`Firmware coverage`** and **`Firmware target build (ESP-IDF)`**.
- Third-party notices: `python3 tools/notices/notices.py --check` and
  `python3 -m unittest discover -s tools/notices -p 'test_*.py'`; every license
  `THIRD_PARTY.md` names needs its text in `LICENSES/`.
- Reference library: `python3 tools/refs/refs.py check` (manifest valid, index current);
  `python3 tools/refs/refs.py fetch` downloads local copies into the gitignored
  `docs/references/cache/`. Cite third-party documents through
  [`docs/references/`](docs/references/README.md), never by committing copies.

### ERC/DRC merge gate (required)

**ERC must pass when a schematic changes, and DRC must pass when a PCB
changes**, before anything merges into `dev` or `main`.
`.github/workflows/kicad-checks.yml` enforces this in the pinned
`kicad/kicad:<KICAD_MIN_VERSION>` image. The required check is **`KiCad ERC/DRC gate`**.

- **Triggers:** `*.kicad_sch` → ERC on the project's root schematic.
  `*.kicad_pcb` → DRC with `--schematic-parity --refill-zones`.
  `*.kicad_pro`, `*.kicad_dru` and the lib tables → both. `hardware/lib/**`,
  `KICAD_VERSION` and the CI scripts → every project. Pushes to `dev`/`main`
  → every project.
- **Severity:** KiCad's default. **Errors and warnings fail; excluded items
  don't.** To accept a specific warning, exclude that instance in KiCad with a
  comment explaining why, where the PR review sees it. To change what blocks,
  change the rule's severity in the project settings. Don't weaken the gate in CI.
- **Run it locally before pushing** (the same scripts CI uses):

  ```sh
  python3 -m unittest discover -s tools/kicad_ci -p 'test_*.py'
  python3 tools/kicad_ci/select_projects.py select --all      # prints the plan
  KICAD_CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli \
    python3 tools/kicad_ci/run_checks.py --project-json '<one matrix entry>' --out /tmp/kicad-reports
  ```

  Or run ERC/DRC from the KiCad GUI.

## Multi-Agent Orchestration

Use the repository coordination labels `status:claimed` and `status:needs-review` and follow the structured claim comment and lease rules above. `/claim` and `/claim-review` request a claim; `/unclaim` releases it. Run `scripts/run-agent.sh --mode solve|review --agent claude|gemini|opencode|custom [--target N]` only after reading the issue/PR plan. Never edit workflows or credentials through an untrusted agent run. The runner must open PRs to `dev` with an Implementation Plan and `Closes #N`. Follow [GOVERNANCE.md](GOVERNANCE.md) for agent authority, merge delegation, approvals, and releases. Dashboard: [live board](https://reid-n0rc.github.io/open-bt-rig-interface/) and [Markdown board](AGENT-BOARD.md).
