#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Render the repository's Markdown agent board from GitHub CLI JSON."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "coord"))
from coord import is_lease_active, parse_claims  # noqa: E402


DEFAULT_DASHBOARD = "https://reid-n0rc.github.io/open-bt-rig-interface/"
STALE_CLAIM = timedelta(hours=8)


def _labels(item: dict[str, Any]) -> set[str]:
    return {label["name"] for label in item.get("labels", [])}


def _timestamp(item: dict[str, Any], field: str) -> str:
    if field == "updatedAt" and any(
        changed.get("path") == "AGENT-BOARD.md" for changed in item.get("files", [])
    ):
        return item.get("createdAt") or item.get(field) or "—"
    return item.get(field) or item.get("updatedAt") or item.get("createdAt") or "—"


def _date(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _cell(value: str) -> str:
    return " ".join(value.replace("|", "\\|").splitlines())


def _linked_issue_numbers(prs: list[dict[str, Any]]) -> set[int]:
    numbers: set[int] = set()
    for pr in prs:
        for issue in pr.get("closingIssuesReferences", []):
            if "number" in issue:
                numbers.add(int(issue["number"]))
    return numbers


def _table(
    title: str,
    rows: list[dict[str, Any]],
    *,
    labels: bool = True,
    owners: dict[int, str] | None = None,
    timestamp_field: str = "updatedAt",
    timestamp_heading: str = "Updated",
) -> str:
    columns = f"| # | Item | Owner | {timestamp_heading} | Labels |" if owners is not None else f"| # | Item | {timestamp_heading} | Labels |"
    divider = "|---:|---|---|---|---|" if owners is not None else "|---:|---|---|---|"
    header = f"## {title}\n\n{columns}\n{divider}\n"
    lines = []
    for item in rows:
        label_text = ", ".join(sorted(_labels(item))) or "—" if labels else "—"
        row = f"| {item['number']} | [{_cell(item['title'])}]({item['url']}) | "
        if owners is not None:
            row += f"{_cell(owners.get(int(item['number']), '—'))} | "
        lines.append(f"{row}{_timestamp(item, timestamp_field)} | {_cell(label_text)} |")
    return header + "\n".join(lines) + "\n"


def render_board(
    issues: list[dict[str, Any]],
    open_prs: list[dict[str, Any]],
    merged_prs: list[dict[str, Any]],
    *,
    claim_comments: dict[int, list[dict[str, Any]]] | None = None,
    now: datetime | None = None,
    dashboard_url: str = DEFAULT_DASHBOARD,
) -> str:
    """Render open queues and recent merged PRs without stale closed-item labels."""
    now = now or datetime.now(timezone.utc)
    open_prs = [pr for pr in open_prs if pr.get("headRefName") != "automation/agent-board"]
    linked_issues = _linked_issue_numbers(open_prs)
    owners: dict[int, str] = {}
    for pr in open_prs:
        author = pr.get("author", {}).get("login", "")
        for linked in pr.get("closingIssuesReferences", []):
            if author:
                owners.setdefault(int(linked["number"]), author)
    claimed_issues = []
    claim_comments = claim_comments or {}
    for issue in issues:
        if "status:claimed" not in _labels(issue):
            continue
        updated = _date(issue.get("updatedAt"))
        number = int(issue["number"])
        history = parse_claims(claim_comments.get(number, []), issue_number=number)
        claim = history.active
        if claim is not None:
            if not is_lease_active(claim, now, has_open_pr=number in linked_issues):
                continue
            owners[number] = claim.agent
        elif updated is not None and now - updated > STALE_CLAIM and number not in linked_issues:
            continue
        claimed_issues.append(issue)
        assignees = [person.get("login", "") for person in issue.get("assignees", [])]
        assignees = [name for name in assignees if name]
        if assignees and number not in owners:
            owners[number] = ", ".join(assignees)
    claimed_prs = [pr for pr in open_prs if "status:claimed" in _labels(pr)]
    for pr in claimed_prs:
        author = pr.get("author", {}).get("login", "")
        if author:
            owners[int(pr["number"])] = author
    active_claims = sorted(claimed_issues + claimed_prs, key=lambda item: item["number"])
    ready = sorted(
        (issue for issue in issues if "agent-ready" in _labels(issue)),
        key=lambda item: (_date(item.get("createdAt")) or datetime.min.replace(tzinfo=timezone.utc), item["number"]),
    )
    review = sorted(
        (pr for pr in open_prs if "status:needs-review" in _labels(pr)),
        key=lambda item: (_date(item.get("updatedAt")) or datetime.min.replace(tzinfo=timezone.utc), item["number"]),
    )
    recent = sorted(
        (pr for pr in merged_prs if pr.get("headRefName") != "automation/agent-board"),
        key=lambda item: _date(item.get("mergedAt")) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )[:20]

    output = ["# Agent Board", "", f"Live dashboard: {dashboard_url}", ""]
    output.append(_table("Active Claims", active_claims, owners=owners))
    output.append(_table("Available Issues (agent-ready)", ready))
    output.append(_table("PRs Awaiting Review", review, timestamp_heading="Updated / Opened"))
    output.append(
        _table(
            "Recently Merged",
            recent,
            labels=False,
            timestamp_field="mergedAt",
            timestamp_heading="Merged",
        )
    )
    return "\n".join(output)


def main() -> int:
    if len(sys.argv) != 6:
        print("usage: render_board.py ISSUES.json OPEN_PRS.json MERGED_PRS.json CLAIMS_DIR OUTPUT.md", file=sys.stderr)
        return 2
    issues, open_prs, merged_prs = [json.loads(Path(path).read_text()) for path in sys.argv[1:4]]
    claim_comments = {}
    for path in Path(sys.argv[4]).glob("*.json"):
        payload = json.loads(path.read_text())
        claim_comments[int(path.stem)] = payload.get("comments", [])
    Path(sys.argv[5]).write_text(
        render_board(issues, open_prs, merged_prs, claim_comments=claim_comments)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
