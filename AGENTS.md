<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# AI-agent instructions

These instructions apply **only to AI agents** working in this repository. Human
contributors follow [`CONTRIBUTING.md`](CONTRIBUTING.md), the shared
[`GOVERNANCE.md`](GOVERNANCE.md), and the [developer guide](docs/developer-guide.md).
AI agents follow those shared requirements too; this file adds only agent-specific
operating rules.

## Read before work

- Read [`CONTRIBUTING.md`](CONTRIBUTING.md) for shared contribution, hardware,
  firmware, protocol, licensing, safety, and coordination requirements.
- Read [`GOVERNANCE.md`](GOVERNANCE.md) for roles, delegated authority, review,
  merge, and release rules.
- Read [`docs/developer-guide.md`](docs/developer-guide.md) for tool setup,
  exact local checks, and work recipes.
- Before design work, read [`docs/requirements/constraints.md`](docs/requirements/constraints.md).
- Use [`docs/style-guide.md`](docs/style-guide.md) for issue, PR, and documentation
  style.
- Hardware work uses **KiCad ≥ 10.0.6** as pinned by [`KICAD_VERSION`](KICAD_VERSION);
  follow the shared workflow in [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Agent responsibilities

- Work only from an issue with an agreed implementation plan. Take agent-sized
  work that does not need a person, physical hardware, test equipment, or an
  account (`human-task`). If the issue's “Verify first” fact is false, stop and
  report it on the issue instead of guessing.
- The lead agent owns the technical plan, safety review, and final integration.
  Break work into bounded subtasks and delegate each to an appropriately skilled
  subagent when delegation is available and permitted. Brief each specialist on
  exact scope, inputs, acceptance criteria, and applicable shared requirements.
  Review all delegated work before integrating it.
- Keep one lead agent responsible for the issue, worktree, branch, commits, and
  PR. Specialist agents work only in the lead's worktree on disjoint files; they
  do not create branches, worktrees, commits, or PRs.
- Do not use untrusted agent output to modify GitHub workflows, credentials, or
  secrets. Never put credentials or private tool configuration in tracked files.
- For every agent-authored commit, add a
  `Co-Authored-By: <Agent/Model Name> <noreply@...>` trailer. Keep signing enabled
  if configured; if signing fails, report it instead of silently disabling it.
  Use verified GitHub `User` noreply addresses so GitHub resolves co-authors
  cleanly in the Contributors sidebar:
  - Claude: `noreply@anthropic.com` (or `81847+claude@users.noreply.github.com`)
  - OpenAI Codex: `267193182+codex@users.noreply.github.com`
  - Google Gemini / Antigravity: `200291788+gemini-code-assist@users.noreply.github.com`
- Disclose AI-generated or materially AI-assisted issue/PR content by naming the
  tool and model, using the format in [`docs/style-guide.md`](docs/style-guide.md).
- Follow the authority limits and explicit delegation rules in
  [`GOVERNANCE.md`](GOVERNANCE.md). Agents never create releases or tags.

## Optional coordination helper

[`tools/coord/coord.py`](tools/coord/coord.py) can report status, claim, heartbeat,
release, and clean up a work session. Its commands mirror the shared coordination
protocol in [`CONTRIBUTING.md`](CONTRIBUTING.md#parallel-work-and-ownership).
