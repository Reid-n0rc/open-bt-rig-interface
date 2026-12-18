<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Issue, PR, and documentation style

Use this guide for GitHub issues, pull requests, and contributor-facing documentation. The task and pull request templates are the starting point; this guide describes their shared style.

## Issues

- Use a short, descriptive title that states the requested outcome. Keep titles readable without an issue number or extra punctuation.
- Use the repository issue form. Keep context concise and identify affected files or subsystem.
- Put an ordered implementation plan in the issue before work starts.
- State acceptance criteria as checkboxes. Include verification commands and unverified facts where they matter.
- Use direct language and concrete file paths. Separate goals, constraints, verification, and out-of-scope items with headings.

## Pull requests

- Use the project’s type prefix in the title, such as `docs:`, `ci:`, `fw:`, or `proto:`; add a short scope in parentheses when useful.
- Target `dev` and include `Closes #N`.
- Start with a concise summary, then describe changes and verification. Preserve the ordered implementation plan required by governance.
- Keep checklist items brief and mark only work actually completed.
- If AI generated or materially assisted the contribution, identify the tool and model. Match the established form, for example: `🤖 Generated with [Claude Code](https://claude.com/claude-code)` or `> AI disclosure: AI-assisted content generated with OpenAI Codex (GPT-6).` Commit attribution follows `AGENTS.md`, using verified GitHub `User` noreply addresses so GitHub resolves co-authors cleanly in the Contributors sidebar:

| Agent | Verified `Co-Authored-By:` trailer |
|---|---|
| Claude | `Co-Authored-By: <Claude Model> <noreply@anthropic.com>` (or `<81847+claude@users.noreply.github.com>`) |
| OpenAI Codex | `Co-Authored-By: <OpenAI Codex Model> <267193182+codex@users.noreply.github.com>` |
| Google Gemini / Antigravity | `Co-Authored-By: <Gemini / Antigravity Model> <200291788+gemini-code-assist@users.noreply.github.com>` |

## Prose and page presentation

- Prefer familiar words, short paragraphs, meaningful headings, and tables only when comparing structured data.
- Keep the project’s existing system sans-serif typography and restrained GitHub-like palette. Avoid decorative display fonts, gradients, oversized typography, and heavy visual effects.
- Make pages readable on mobile and desktop, with visible status, timestamps, and clear empty/error states where the page is live.
- Keep pages self-contained unless the issue explicitly calls for an external dependency.
