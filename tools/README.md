<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# tools

Repository scripts and checks (KiCad version check, silkscreen revision check, release helpers). License: MIT.

## ci

Job selection and the merge gate for `.github/workflows/checks.yml` (see `AGENTS.md`, Build and test). Python standard library only.

- `select_jobs.py`: which areas (firmware, protocol) a run checks. A PR to `dev` checks the areas its changed files touch; PRs to `main`, pushes, release tags, manual runs and changes to the CI itself are the full regression.
- `gate.py`: `CI gate`, from the workflow's `needs` context: every job that ran passed, `Select checks` succeeded, and the full regression skipped nothing (except the tag-only jobs off a tag).
- `test_*.py`: unit tests (`python3 -m unittest discover -s tools/ci -p 'test_*.py'`).

## notices

`THIRD_PARTY_NOTICES` for releases ([`THIRD_PARTY.md`](../THIRD_PARTY.md) rule 7), Python standard library only. CI runs the tests and the check in `.github/workflows/checks.yml` (`REUSE lint`); `Release draft` generates the firmware notices for `fw-v*` tags and ships them inside the firmware zip and as `<tag>-THIRD_PARTY_NOTICES.txt`.

- `notices.py`: reads the "Release notices" table in `THIRD_PARTY.md` and writes, for one scope, each component's name, version, license, copyright lines and upstream notice file, then each license text from `LICENSES/` once. `python3 tools/notices/notices.py --scope firmware --release fw-v1.0.0 -o build/THIRD_PARTY_NOTICES` (`--scope hardware` for hardware bundles, #77); `--check` fails on a missing license text, an empty required field, an `OR` license, a missing notice file, or a shipped "Currently included" row without notice rows.
- `upstream/`: upstream notice files reproduced verbatim (NimBLE `NOTICE`, Picolibc's COPYING), pinned and listed in `THIRD_PARTY.md`; `REUSE.toml` gives them their own licenses.
- `test_notices.py`: unit tests with string fixtures, plus a check of the real ledger (`python3 -m unittest discover -s tools/notices -p 'test_*.py'`).

## kicad_ci

KiCad CI checks (see `AGENTS.md`, Build and test). The ERC/DRC merge gate used by `.github/workflows/kicad-checks.yml`:

- `select_projects.py`: works out which projects need ERC and/or DRC from the changed files (including `critical-routing.lock.json` triggering DRC), and reads the pinned image tag from `KICAD_VERSION`.
- `run_checks.py`: runs `kicad-cli sch erc` / `pcb drc` for one project, writes JSON reports and logs, and summarises the results.
- `check_variant_netlists.py`: ERC and DRC have no `--variant` option, so this exports each declared design variant's netlist (`kicad-cli sch export netlist --variant <V>`) and checks it. Fitting: a part with a `VariantOnly` field (for example `M`) is fitted in exactly the variants it lists, each footprint is DNP in the same variants as its symbol, and the schematic and board declare the same variants. Optional isolation: per [ADR-0013](../docs/decisions/ADR-0013-pcb-stackup-and-tooling.md), neither Revision A variant is isolated so `--isolated-variant` defaults to none (kept for future isolated boards); when passed, no fitted part may connect `GND` and `GND_ISO` (`--gnd-net`, `--iso-net`), directly or through 0 Ω links, except isolation-barrier parts named with `--allow-bridge` or carrying an `IsolationBarrier` field. Passes when there are no projects or no variants. Writes the netlists and each variant's not-fitted list (`<slug>-<variant>.dnp.txt`) to `--out`.
- `check_critical_locks.py`: layout QA gate for critical nets ([ADR-0013](../docs/decisions/ADR-0013-pcb-stackup-and-tooling.md) Decision 3, REQ-TOOL-006). Checks that every track, arc, via, and footprint on `CRIT_*` nets (plus footprints with `LayoutLock=yes`) is locked, that `CRIT_SW`/`CRIT_CLK`/`CRIT_USB`/`CRIT_AUDIO` tracks stay on `F.Cu` (and `CRIT_USB` has no vias), that no `CRIT_*` net is unrouted, that `KEEPOUT_ANTENNA` is locked across all copper layers, that the board matches the 4-layer `JLC04161H-7628` stack-up (±5 %), and that locked geometry matches `critical-routing.lock.json` beside the board. Run with `--write` to generate or update `critical-routing.lock.json`. Autorouting of remaining non-critical nets uses the pinned `KiCadRoutingTools` release recorded in top-level [`KICADROUTINGTOOLS_VERSION`](../KICADROUTINGTOOLS_VERSION).
- `check_pinmap.py`: datasheet pin-map QA gate ([ADR-0013](../docs/decisions/ADR-0013-pcb-stackup-and-tooling.md) Decision 4, REQ-TOOL-007). Validates independent datasheet pin maps under `hardware/lib/pinmaps/<part>.csv` (checking `docs/references/manifest.json` datasheet IDs and that `Checked-by` is non-empty and differs from `Entered-by`), and checks every non-exempt schematic part across `<Default>` and declared variants against its symbol pins, footprint pads, expected-net patterns, and variant overrides. Use `--pinmaps-only` to validate standalone pin-map CSVs before a board exists.

Release post-processing (not yet called by a workflow; the hardware release export, #77, will call it):

- `strip_dnp_paste.py`: KiCad plots the same paste layer for every variant, so this removes the paste of a variant's DNP parts from exported `F_Paste`/`B_Paste` Gerbers and leaves every other byte unchanged. The DNP list comes from the variant's netlist (`--netlist <file> --variant <V>`), `--dnp-file` or `--dnp R1,R2`. It needs the `%TO.C,<refdes>*%` component attributes, so export without `--no-netlist`; a paste Gerber without them, or a file that isn't a paste layer, is refused. Example: `python3 tools/kicad_ci/strip_dnp_paste.py --netlist interface-M.net --variant M --out-dir gerbers-M/ gerbers/*-F_Paste.gtp gerbers/*-B_Paste.gbp`.

Used by `.github/workflows/checks.yml`:

- `check_kicad_version.py`: every `*.kicad_sch/pcb/sym/mod/pro` and every doc quoting the minimum KiCad version must match `KICAD_VERSION`.
- `check_silkscreen.py`: title-block revision against the `rev<X>` folder, `${REVISION}`/`${ISSUE_DATE}` on the front silkscreen, no hard-coded revision, the required markings, and the `hw-*` release tag.
- `kicad_files.py`: shared helpers (`KICAD_VERSION` parsing, file discovery, a small s-expression parser).

Tests:

- `test_*.py`: unit tests (`python3 -m unittest discover -s tools/kicad_ci -p 'test_*.py'`). KiCad fixtures are strings inside the tests, written to temporary directories; don't commit `.kicad_*` fixtures.

## protocol

Reference encoder/decoder for [`protocol/SPEC.md`](../protocol/SPEC.md), Python standard library only. CI runs it in `.github/workflows/checks.yml` (`Protocol vectors`).

- `proto_codec.py`: framing (COBS + CRC-16), every message, the capability TLVs and the config keys. `python3 tools/protocol/proto_codec.py decode <hex>` decodes a byte stream.
- `make_vectors.py`: writes `protocol/vectors/*.json` from its examples; `--check` fails if they're out of date.
- `test_proto_codec.py`: round-trips every vector (`python3 -m unittest discover -s tools/protocol -p 'test_*.py'`).

## cat_loopback

Dev-kit loopback test for the CAT bridge (#15, [`protocol/SPEC.md`](../protocol/SPEC.md) §7). With the SERIAL-jack UART's TX wired to its RX, `cat_loopback.py` connects over Bluetooth LE, opens port 0, sends random bytes within the device's credit and checks that the same bytes come back. Needs `bleak` (MIT) on the host: `pip install bleak==0.22.3`; it is never part of a firmware image.

- `cat_loopback.py`: `python3 tools/cat_loopback/cat_loopback.py --bytes 4096 --baud 115200` (`--help` for options). Exit code 0 means a byte-exact loopback.
- `test_cat_loopback.py`: the protocol logic against a simulated device, no hardware (`python3 -m unittest discover -s tools/cat_loopback -p 'test_*.py'`). CI runs it in `Protocol vectors`.

## coord

Git + GitHub-native coordination helper for concurrent contributors and agents (#99), Python standard library only. Wraps `git` and `gh` to manage structured issue claims, lease heartbeats, exclusive-area conflict checks (including KiCad Tier B single-writer files), sibling worktrees, and stale worktree/branch cleanup.

- `coord.py`: `python3 tools/coord/coord.py <status|claim|heartbeat|release|cleanup>` (`--help` for options). `status [--json]` lists active/stale claims, open PRs, and worktrees; `claim` checks conflicts, posts a Claim Comment, applies `status:claimed`, verifies earliest-comment winner, and optionally creates a sibling worktree (`--worktree`); `heartbeat` extends the lease; `release` posts `Release:` and removes `status:claimed`; `cleanup` dry-runs stale worktree/branch removal (`--apply` to delete).
- `test_coord.py`: unit tests covering claim parsing, race tie-breaking, lease liveness, area overlap/KiCad Tier B conflicts, worktree/cleanup logic, and mocked CLI flows with zero network calls (`python3 -m unittest discover -v -s tools/coord -p 'test_*.py'`).
## enclosure

Headless export of the 3D-printed enclosures ([ADR-0010](../docs/decisions/ADR-0010-enclosure-cad.md)). CI runs it in `.github/workflows/checks.yml` (`Enclosure export`) with OpenSCAD 2021.01 and uploads the files as the `enclosure-exports` artifact.

- `export_enclosures.py`: finds every `hardware/enclosure/<V>/enclosure_<V>.scad`, runs the fit check (enclosure ∩ board model must be empty), and exports each part in `export_parts` as STL and 3MF into `build/enclosure/` (gitignored). Any OpenSCAD warning or failed assert fails it. `--list` shows the variants without OpenSCAD.
- `test_export_enclosures.py`: checks the script finds both variants and builds the right commands (`python3 -m unittest discover -s tools/enclosure -p 'test_*.py'`); no OpenSCAD needed.

## dev

Optional local development helpers (#92), Python standard library only. **Never used by CI/CD** — CI runs plain GitHub Actions with zero AI-agent or external service dependency.

- `agent_watchdog.py`: agent-neutral process watchdog that wraps any local agent command (`--cmd` or positional command after `--`). Restarts stalled runs on hang (`--idle`, default 15 min, checking stdout/stderr and working-tree progress), sleeps and resumes on usage limits (configurable regex with reset-time parsing or 1 h→5 h exponential backoff), restarts crashes up to `--max-restarts` (default 3), logs restarts to `.agent-watchdog.log` (gitignored), and accepts an optional JSON `--config`. Example with Claude Code:

  ```sh
  python3 tools/dev/agent_watchdog.py --resume-cmd 'claude -p "Continue from the current branch." --continue' -- claude -p "<task>"
  ```

- `test_*.py`: unit tests (`python3 -m unittest discover -s tools/dev -p 'test_*.py'`), run in `.github/workflows/checks.yml` with plain Python and no AI or network calls.
