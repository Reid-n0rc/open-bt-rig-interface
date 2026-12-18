#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
set -euo pipefail
mode=solve agent=claude target= custom_cmd=
while (($#)); do case "$1" in --mode) mode=$2; shift 2;; --agent) agent=$2; shift 2;; --target) target=$2; shift 2;; --command) custom_cmd=$2; shift 2;; -h|--help) echo 'run-agent.sh --mode solve|review --agent claude|gemini|opencode|custom [--target N]'; exit 0;; *) echo "Unknown option: $1" >&2; exit 2;; esac; done
repo=$(gh repo view --json nameWithOwner -q .nameWithOwner)
case "$agent" in claude) command -v claude >/dev/null; runner='claude -p';; gemini) command -v gemini >/dev/null; runner='gemini -p';; opencode) command -v opencode >/dev/null; runner='opencode run';; custom) [[ -n $custom_cmd ]] || { echo 'custom requires --command'; exit 2; }; runner=$custom_cmd;; *) echo 'unsupported agent' >&2; exit 2;; esac
if [[ $mode == solve ]]; then
 if [[ -z $target ]]; then target=$(gh issue list --repo "$repo" --state open --label agent-ready --json number --jq '.[0].number // empty'); fi
 [[ -n $target ]] || { echo 'No agent-ready issue'; exit 1; }
 gh issue comment "$target" --repo "$repo" --body '/claim'; sleep 5
 gh issue view "$target" --repo "$repo" --json labels --jq '.labels[].name' | grep -qx agent-claimed || { echo 'Claim failed'; exit 1; }
 git switch -c "agent/issue-$target"
 gh issue view "$target" --repo "$repo" --json body,title > /tmp/agent-task.json
 printf 'Read AGENTS.md and GOVERNANCE.md. Implement the issue. Do not modify workflows/secrets.\nIssue: %s\n' "$(cat /tmp/agent-task.json)" | eval "$runner"
 cmake -S firmware/test -B build/fw-test && cmake --build build/fw-test && ctest --test-dir build/fw-test --output-on-failure
 python3 -m unittest discover -s tools
 python3 -m unittest discover -s tools/kicad_ci -p 'test_*.py'
 git add -A; git commit -m "Implement issue #$target" -m 'Co-Authored-By: AI Agent <agent@noreply.example>'
 git push -u origin "agent/issue-$target"
 gh pr create --repo "$repo" --base dev --head "$(gh api user -q .login):agent/issue-$target" --title "Implement issue #$target" --body "## Implementation Plan\n1. Follow issue acceptance criteria and allowed files.\n2. Run project checks.\n\nCloses #$target"
elif [[ $mode == review ]]; then
 [[ -n $target ]] || target=$(gh pr list --repo "$repo" --state open --label status:needs-review --json number --jq '.[0].number // empty')
 [[ -n $target ]] || { echo 'No PR awaiting review'; exit 1; }
 gh issue comment "$target" --repo "$repo" --body '/claim-review'; sleep 5
 { echo 'Review ESP32-S3 GPIO/strapping and C memory safety, KiCad >=10.0.6 S-expression/ERC/DRC, and stated plan. Return actionable findings.'; cat AGENTS.md; gh pr view "$target" --repo "$repo" --json title,body; gh pr diff "$target" --repo "$repo"; } | eval "$runner" > /tmp/agent-review.md
 gh pr review "$target" --repo "$repo" --comment --body-file /tmp/agent-review.md
 gh pr edit "$target" --repo "$repo" --remove-label status:claimed --add-label status:needs-review
fi
