#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Git + GitHub-native coordination helper for concurrent contributors and agents.

Implements structured issue claims, lease heartbeats, conflict checks (including
KiCad Tier B single-writer awareness), sibling worktree placement, and safe
cleanup of merged/closed worktrees and orphaned branches (issue #99).

    python3 tools/coord/coord.py status [--json]
    python3 tools/coord/coord.py claim <issue> --agent <id> --branch <branch> [--area <path> ...]
    python3 tools/coord/coord.py heartbeat <issue> [--ttl-hours 4]
    python3 tools/coord/coord.py release <issue> [--reason <text>]
    python3 tools/coord/coord.py cleanup [--apply]
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import fnmatch
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Callable, Iterable, Sequence

DEFAULT_TTL_HOURS = 4.0
CLAIM_LABEL = "status:claimed"
PROTECTED_BRANCHES = frozenset({"dev", "main", "master"})

# KiCad Tier B single-writer files: concurrent edits to these files (or to
# board-project files in the same KiCad board directory) cannot be safely merged.
KICAD_BOARD_TIER_B_SUFFIXES = (".kicad_pcb", ".kicad_pro")
KICAD_BOARD_TIER_B_NAMES = frozenset({"sym-lib-table", "fp-lib-table"})
KICAD_SHARED_SYM_SUFFIX = ".kicad_sym"

_CLAIM_HEADING_RE = re.compile(r"^[ \t]*#{1,6}[ \t]+Claim\b", re.IGNORECASE | re.MULTILINE)
_FIELD_RE = re.compile(
    r"^[ \t]*[-*][ \t]+\*\*(?P<key>[A-Za-z][A-Za-z0-9 -]*):\*\*[ \t]*(?P<value>[^\r\n]*?)[ \t]*$",
    re.MULTILINE,
)
_HEARTBEAT_RE = re.compile(
    r"^[ \t]*Heartbeat[ \t]*:[ \t]*(?:\*\*)?Lease-Until(?:\*\*)?[ \t]*:?[ \t]*`?(?P<ts>[^\s`]+)`?",
    re.IGNORECASE | re.MULTILINE,
)
_RELEASE_RE = re.compile(
    r"^[ \t]*Release[ \t]*:[ \t]*(?P<reason>[^\r\n]*?)[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
_WITHDRAWAL_RE = re.compile(
    r"^[ \t]*Withdrawal[ \t]*:[ \t]*(?P<reason>[^\r\n]*?)[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
_TAKEOVER_RE = re.compile(
    r"^[ \t]*Takeover[ \t]*:[ \t]*(?P<reason>[^\r\n]*?)[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
_LINE_AGENT_RE = re.compile(
    r"^[ \t]*Agent[ \t]*:[ \t]*`?(?P<agent>[^`\r\n]+?)`?[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
_INLINE_AGENT_RE = re.compile(
    r"(?:\bAgent\s*:\s*`?(?P<agent1>[A-Za-z0-9._:/-]+)`?|\bAgent\s+`?(?P<agent2>[A-Za-z0-9._:/-]+)`?\s+withdrawing\b)",
    re.IGNORECASE,
)
_ISSUE_PREFIX_RE = re.compile(r"^(?P<num>\d+)(?:-|$)")


@dataclass
class Claim:
    """A parsed structured claim comment on a GitHub issue."""

    agent: str
    branch: str
    lease_until: datetime
    exclusive_areas: list[str]
    plan: str = ""
    status: str = "active"  # active, released, withdrawn, lost-race, taken-over
    comment_id: str = ""
    author: str = ""
    created_at: datetime | None = None
    last_heartbeat_at: datetime | None = None
    takeover_reason: str = ""
    ended_reason: str = ""
    issue_number: int | None = None


@dataclass
class ClaimHistory:
    """Result of parsing all coordination comments on an issue."""

    active: Claim | None
    inactive: list[Claim] = field(default_factory=list)

    @property
    def all_claims(self) -> list[Claim]:
        claims = list(self.inactive)
        if self.active is not None:
            claims.append(self.active)
        return claims


@dataclass(frozen=True)
class Conflict:
    """An area-overlap conflict against an active claim or open pull request."""

    kind: str  # "claim" or "pr"
    source: str
    number: int | None
    overlapping_areas: tuple[tuple[str, str, str], ...]
    kicad_tier_b: bool = False
    message: str = ""


@dataclass(frozen=True)
class Worktree:
    """A git worktree entry parsed from `git worktree list --porcelain`."""

    path: Path
    head: str = ""
    branch: str | None = None
    bare: bool = False
    detached: bool = False
    locked: bool = False
    prunable: bool = False
    is_primary: bool = False


@dataclass(frozen=True)
class CleanupCandidate:
    """A stale worktree or local branch eligible for cleanup."""

    kind: str  # "worktree" or "branch"
    target: str
    reason: str
    branch: str | None = None


@dataclass(frozen=True)
class CleanupPlan:
    """Worktrees and local branches identified for cleanup."""

    worktrees: list[CleanupCandidate] = field(default_factory=list)
    branches: list[CleanupCandidate] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not self.worktrees and not self.branches


@dataclass(frozen=True)
class CmdResult:
    """Result of invoking an external `git` or `gh` subprocess."""

    returncode: int
    stdout: str
    stderr: str = ""


Runner = Callable[[list[str]], CmdResult]


def default_runner(cmd: list[str]) -> CmdResult:
    """Execute a subprocess command and capture UTF-8 output."""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        return CmdResult(proc.returncode, proc.stdout, proc.stderr)
    except FileNotFoundError as exc:
        return CmdResult(127, "", str(exc))


# ---------------------------------------------------------------------------
# Time and path helpers
# ---------------------------------------------------------------------------


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp (second precision)."""
    return datetime.now(timezone.utc).replace(microsecond=0)


def format_iso_utc(value: datetime | str) -> str:
    """Format a datetime or ISO-8601 string as `YYYY-MM-DDTHH:MM:SSZ`."""
    dt_obj = parse_iso_utc(value) if isinstance(value, str) else value
    if dt_obj.tzinfo is None:
        dt_obj = dt_obj.replace(tzinfo=timezone.utc)
    else:
        dt_obj = dt_obj.astimezone(timezone.utc)
    return dt_obj.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_utc(value: str | datetime) -> datetime:
    """Parse an ISO-8601 timestamp (including trailing `Z`) into UTC datetime."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    raw = value.strip().strip("`").strip()
    if not raw:
        raise ValueError("empty timestamp")
    if raw.endswith(("Z", "z")):
        raw = raw[:-1] + "+00:00"
    dt_obj = datetime.fromisoformat(raw)
    if dt_obj.tzinfo is None:
        return dt_obj.replace(tzinfo=timezone.utc)
    return dt_obj.astimezone(timezone.utc)


def _strip_ticks(text: str) -> str:
    return text.strip().strip("`").strip()


def _clean_area_display(area: str) -> str:
    text = _strip_ticks(area).replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    text = re.sub(r"/+", "/", text)
    if text.lower() == "none":
        return ""
    return text


def normalize_area(area: str) -> str:
    """Normalize a repository path for overlap comparison."""
    text = _clean_area_display(area)
    text = text.lstrip("/")
    if text not in ("", "."):
        text = text.rstrip("/")
    return text


def normalize_areas(areas: Iterable[str] | None) -> list[str]:
    """Normalize a collection of exclusive-area paths, omitting `none`/blanks."""
    if areas is None:
        return []
    result: list[str] = []
    for item in areas:
        norm = normalize_area(item)
        if norm and norm not in result:
            result.append(norm)
    return result


def is_kicad_board_tier_b(path: str) -> bool:
    """Return True if *path* is a KiCad board-project Tier B single-writer file."""
    norm = normalize_area(path)
    if not norm:
        return False
    name = norm.rsplit("/", 1)[-1].lower()
    if name in KICAD_BOARD_TIER_B_NAMES:
        return True
    return any(name.endswith(sfx) for sfx in KICAD_BOARD_TIER_B_SUFFIXES)


def is_kicad_tier_b(path: str) -> bool:
    """Return True if *path* is any KiCad Tier B single-writer file."""
    norm = normalize_area(path)
    if not norm:
        return False
    name = norm.rsplit("/", 1)[-1].lower()
    return is_kicad_board_tier_b(norm) or name.endswith(KICAD_SHARED_SYM_SUFFIX)


def _parent_dir(path: str) -> str:
    if "/" not in path:
        return ""
    return path.rsplit("/", 1)[0]


def _has_glob(path: str) -> bool:
    return any(ch in path for ch in "*?[")


# ---------------------------------------------------------------------------
# Structured claim comments: formatting and parsing
# ---------------------------------------------------------------------------


def format_claim_comment(
    agent: str,
    branch: str,
    lease_until: datetime | str,
    exclusive_areas: Sequence[str] | None = None,
    plan: str = "",
    takeover_reason: str = "",
) -> str:
    """Render a structured GitHub Claim Comment."""
    agent_clean = _strip_ticks(agent)
    branch_clean = _strip_ticks(branch)
    if not agent_clean:
        raise ValueError("agent must not be empty")
    if not branch_clean:
        raise ValueError("branch must not be empty")

    lease_str = format_iso_utc(lease_until)
    cleaned_areas: list[str] = []
    for raw in exclusive_areas or ():
        for part in str(raw).split(","):
            item = _clean_area_display(part)
            if item and item not in cleaned_areas:
                cleaned_areas.append(item)

    if cleaned_areas:
        areas_str = ", ".join(f"`{a}`" for a in cleaned_areas)
    else:
        areas_str = "`none`"

    plan_clean = plan.strip()
    plan_line = f"- **Plan:** {plan_clean}" if plan_clean else "- **Plan:**"

    lines = [
        "### Claim",
        f"- **Agent:** {agent_clean}",
        f"- **Branch:** `{branch_clean}`",
        f"- **Lease-Until:** `{lease_str}`",
        f"- **Exclusive-Areas:** {areas_str}",
        plan_line,
    ]
    if takeover_reason.strip():
        lines.append(f"- **Takeover:** {takeover_reason.strip()}")
    return "\n".join(lines)


def _parse_areas_field(raw: str) -> list[str]:
    text = raw.strip()
    if not text or _strip_ticks(text).lower() == "none":
        return []
    areas: list[str] = []
    for part in text.split(","):
        cleaned = _clean_area_display(part)
        if cleaned and cleaned not in areas:
            areas.append(cleaned)
    return areas


def _comment_author(comment: dict[str, Any]) -> str:
    author = comment.get("author")
    if isinstance(author, dict):
        return str(author.get("login") or "").strip()
    if isinstance(author, str):
        return author.strip()
    return ""


def _comment_created_at(comment: dict[str, Any]) -> datetime | None:
    raw = comment.get("createdAt") or comment.get("created_at")
    if not raw:
        return None
    try:
        return parse_iso_utc(raw)
    except ValueError:
        return None


def _extract_inline_agent(text: str) -> str:
    line_match = _LINE_AGENT_RE.search(text)
    if line_match:
        return line_match.group("agent").strip()
    match = _INLINE_AGENT_RE.search(text)
    if not match:
        return ""
    return (match.group("agent1") or match.group("agent2") or "").strip()


def parse_claim_comment(
    body: str,
    *,
    comment_id: str = "",
    author: str = "",
    created_at: datetime | None = None,
    issue_number: int | None = None,
) -> Claim | None:
    """Parse a single structured Claim Comment body into a Claim, or None."""
    if not body or not _CLAIM_HEADING_RE.search(body):
        return None
    fields: dict[str, str] = {}
    for match in _FIELD_RE.finditer(body):
        key = match.group("key").strip().lower()
        fields[key] = match.group("value").strip()

    agent = _strip_ticks(fields.get("agent", ""))
    branch = _strip_ticks(fields.get("branch", ""))
    lease_raw = fields.get("lease-until", "")
    if not agent or not branch or not lease_raw:
        return None
    try:
        lease_until = parse_iso_utc(lease_raw)
    except ValueError:
        return None

    areas = _parse_areas_field(fields.get("exclusive-areas", ""))
    plan = fields.get("plan", "").strip()
    takeover_reason = fields.get("takeover", "").strip()
    if not takeover_reason:
        takeover_match = _TAKEOVER_RE.search(body)
        if takeover_match:
            takeover_reason = takeover_match.group("reason").strip()

    return Claim(
        agent=agent,
        branch=branch,
        lease_until=lease_until,
        exclusive_areas=areas,
        plan=plan,
        status="active",
        comment_id=comment_id,
        author=author,
        created_at=created_at,
        takeover_reason=takeover_reason,
        issue_number=issue_number,
    )


def parse_claims(
    comments: Sequence[dict[str, Any]],
    *,
    issue_number: int | None = None,
) -> ClaimHistory:
    """Parse issue comments into the active claim and any inactive claims.

    Tie-breaking rule: when two claims are posted concurrently without a
    takeover, the earliest comment wins and later concurrent claims are
    recorded as `lost-race`.
    """
    indexed: list[tuple[int, datetime | None, dict[str, Any]]] = []
    for idx, comment in enumerate(comments):
        indexed.append((idx, _comment_created_at(comment), comment))

    # Preserve input order when timestamps are missing or identical.
    indexed.sort(
        key=lambda item: (
            item[1] is None,
            item[1] if item[1] is not None else datetime.min.replace(tzinfo=timezone.utc),
            item[0],
        )
    )

    active: Claim | None = None
    inactive: list[Claim] = []

    for _, created_at, comment in indexed:
        body = str(comment.get("body") or "")
        if not body.strip():
            continue
        author = _comment_author(comment)
        comment_id = str(comment.get("id") or "")

        # 1. Structured claim comment
        parsed = parse_claim_comment(
            body,
            comment_id=comment_id,
            author=author,
            created_at=created_at,
            issue_number=issue_number,
        )
        if parsed is not None:
            if active is None:
                active = parsed
            elif parsed.takeover_reason:
                active.status = "taken-over"
                active.ended_reason = parsed.takeover_reason
                inactive.append(active)
                active = parsed
            else:
                parsed.status = "lost-race"
                parsed.ended_reason = f"earlier claim active ({active.agent})"
                inactive.append(parsed)
            continue

        # 2. Standalone Takeover notice
        takeover_match = _TAKEOVER_RE.search(body)
        if takeover_match and active is not None:
            active.status = "taken-over"
            active.ended_reason = takeover_match.group("reason").strip() or "takeover"
            inactive.append(active)
            active = None
            continue

        # 3. Heartbeat extending active lease
        hb_match = _HEARTBEAT_RE.search(body)
        if hb_match and active is not None:
            named_agent = _extract_inline_agent(body)
            if named_agent and named_agent != active.agent:
                continue
            if not named_agent and author and active.author and author != active.author:
                continue
            try:
                new_lease = parse_iso_utc(hb_match.group("ts"))
            except ValueError:
                continue
            if new_lease > active.lease_until:
                active.lease_until = new_lease
            if created_at is not None:
                active.last_heartbeat_at = created_at
            continue

        # 4. Release or Withdrawal
        rel_match = _RELEASE_RE.search(body)
        wd_match = _WITHDRAWAL_RE.search(body)
        if rel_match or wd_match:
            end_status = "released" if rel_match else "withdrawn"
            reason = (
                (rel_match.group("reason") if rel_match else wd_match.group("reason")).strip()
            )
            named_agent = _extract_inline_agent(body)

            # Check if this explicitly targets an inactive (race-loser) claim.
            if named_agent:
                if active is not None and active.agent == named_agent:
                    active.status = end_status
                    active.ended_reason = reason
                    inactive.append(active)
                    active = None
                else:
                    for claim in reversed(inactive):
                        if claim.agent == named_agent and claim.status == "lost-race":
                            claim.status = end_status
                            claim.ended_reason = reason
                            break
                continue

            # No explicit agent name: match by author when present.
            if active is not None:
                if not author or not active.author or author == active.author:
                    active.status = end_status
                    active.ended_reason = reason
                    inactive.append(active)
                    active = None
                else:
                    for claim in reversed(inactive):
                        if claim.author == author and claim.status == "lost-race":
                            claim.status = end_status
                            claim.ended_reason = reason
                            break

    return ClaimHistory(active=active, inactive=inactive)


# ---------------------------------------------------------------------------
# Lease liveness
# ---------------------------------------------------------------------------


def is_lease_active(
    claim: Claim | None,
    now: datetime | str,
    last_branch_push_utc: datetime | str | None = None,
    has_open_pr: bool = False,
    ttl_hours: float = DEFAULT_TTL_HOURS,
) -> bool:
    """Return True if *claim* is alive via active TTL, recent push, or open PR."""
    if claim is None or claim.status != "active":
        return False
    now_dt = parse_iso_utc(now)
    if now_dt <= claim.lease_until:
        return True
    if has_open_pr:
        return True
    if last_branch_push_utc is not None:
        push_dt = parse_iso_utc(last_branch_push_utc)
        if now_dt <= push_dt + timedelta(hours=ttl_hours):
            return True
    return False


# ---------------------------------------------------------------------------
# Exclusive-area overlap and conflict detection
# ---------------------------------------------------------------------------


def _pair_overlap_reason(a: str, b: str) -> str | None:
    """Return an overlap reason string if normalized paths *a* and *b* conflict."""
    if not a or not b:
        return None
    if a == b:
        return "kicad-tier-b" if is_kicad_tier_b(a) else "exact"
    if a in (".", "*") or b in (".", "*"):
        return "directory-prefix"
    if b.startswith(a + "/") or a.startswith(b + "/"):
        return "directory-prefix"
    if _has_glob(a) and (
        fnmatch.fnmatch(b, a) or ("/" not in a and fnmatch.fnmatch(b.rsplit("/", 1)[-1], a))
    ):
        return "kicad-tier-b" if is_kicad_tier_b(b) else "glob"
    if _has_glob(b) and (
        fnmatch.fnmatch(a, b) or ("/" not in b and fnmatch.fnmatch(a.rsplit("/", 1)[-1], b))
    ):
        return "kicad-tier-b" if is_kicad_tier_b(a) else "glob"
    # KiCad Tier B single-writer awareness: coupled board-project files in the
    # same directory (*.kicad_pcb, *.kicad_pro, sym-lib-table, fp-lib-table).
    if (
        is_kicad_board_tier_b(a)
        and is_kicad_board_tier_b(b)
        and _parent_dir(a) == _parent_dir(b)
    ):
        return "kicad-tier-b"
    return None


def find_area_overlaps(
    areas_a: Iterable[str],
    areas_b: Iterable[str],
) -> list[tuple[str, str, str]]:
    """Return `(area_a, area_b, reason)` tuples for all overlapping path pairs."""
    norm_a = normalize_areas(areas_a)
    norm_b = normalize_areas(areas_b)
    overlaps: list[tuple[str, str, str]] = []
    for path_a in norm_a:
        for path_b in norm_b:
            reason = _pair_overlap_reason(path_a, path_b)
            if reason is not None:
                overlaps.append((path_a, path_b, reason))
    return overlaps


def areas_overlap(areas_a: Iterable[str], areas_b: Iterable[str]) -> bool:
    """Return True if any exclusive areas in *areas_a* and *areas_b* conflict."""
    return bool(find_area_overlaps(areas_a, areas_b))


def _extract_pr_files(pr: dict[str, Any]) -> list[str]:
    raw_files = pr.get("files") or []
    paths: list[str] = []
    for item in raw_files:
        if isinstance(item, str):
            paths.append(item)
        elif isinstance(item, dict) and item.get("path"):
            paths.append(str(item["path"]))
    return paths


def find_conflicts(
    desired_areas: Sequence[str],
    active_claims: Sequence[Claim | dict[str, Any]],
    open_prs: Sequence[dict[str, Any]],
    *,
    ignore_issue: int | None = None,
    ignore_branch: str | None = None,
) -> list[Conflict]:
    """Check *desired_areas* against active issue claims and open PR file lists."""
    norm_desired = normalize_areas(desired_areas)
    if not norm_desired:
        return []

    conflicts: list[Conflict] = []

    for item in active_claims:
        if isinstance(item, Claim):
            issue_num = item.issue_number
            agent = item.agent
            branch = item.branch
            claim_areas = item.exclusive_areas
        else:
            issue_num = item.get("issue_number") or item.get("number")
            agent = str(item.get("agent") or "unknown")
            branch = str(item.get("branch") or "")
            claim_areas = list(item.get("exclusive_areas") or [])

        if ignore_issue is not None and issue_num == ignore_issue:
            continue
        if ignore_branch and branch == ignore_branch:
            continue

        overlaps = find_area_overlaps(norm_desired, claim_areas)
        if overlaps:
            tier_b = any(
                r == "kicad-tier-b" or is_kicad_tier_b(a) or is_kicad_tier_b(b)
                for a, b, r in overlaps
            )
            issue_label = f"issue #{issue_num}" if issue_num is not None else "claim"
            source = f"{issue_label} (agent {agent}, branch {branch})"
            pairs_text = ", ".join(f"{a} <-> {b} [{r}]" for a, b, r in overlaps)
            suffix = " [KiCad Tier B single-writer]" if tier_b else ""
            conflicts.append(
                Conflict(
                    kind="claim",
                    source=source,
                    number=issue_num,
                    overlapping_areas=tuple(overlaps),
                    kicad_tier_b=tier_b,
                    message=f"Conflict with {source}: {pairs_text}{suffix}",
                )
            )

    for pr in open_prs:
        pr_num = pr.get("number")
        pr_branch = str(pr.get("headRefName") or pr.get("head_ref") or pr.get("branch") or "")
        if ignore_branch and pr_branch == ignore_branch:
            continue
        pr_files = _extract_pr_files(pr)
        overlaps = find_area_overlaps(norm_desired, pr_files)
        if overlaps:
            tier_b = any(
                r == "kicad-tier-b" or is_kicad_tier_b(a) or is_kicad_tier_b(b)
                for a, b, r in overlaps
            )
            source = f"PR #{pr_num} ({pr_branch})" if pr_num is not None else f"PR ({pr_branch})"
            pairs_text = ", ".join(f"{a} <-> {b} [{r}]" for a, b, r in overlaps)
            suffix = " [KiCad Tier B single-writer]" if tier_b else ""
            conflicts.append(
                Conflict(
                    kind="pr",
                    source=source,
                    number=pr_num,
                    overlapping_areas=tuple(overlaps),
                    kicad_tier_b=tier_b,
                    message=f"Conflict with {source}: {pairs_text}{suffix}",
                )
            )

    return conflicts


# ---------------------------------------------------------------------------
# Worktree paths, porcelain parsing, and cleanup candidate detection
# ---------------------------------------------------------------------------


def default_worktree_path(
    repo_root: Path | str,
    issue_number: int,
    branch_name: str,
) -> Path:
    """Return `<repo_root.parent>/<repo_root.name>-wt/<issue#>-<slug>`."""
    root = Path(repo_root)
    tail = branch_name.strip().rstrip("/").rsplit("/", 1)[-1]
    prefix = f"{issue_number}-"
    if tail.startswith(prefix):
        slug = tail[len(prefix) :]
    elif tail == str(issue_number):
        slug = ""
    else:
        slug = tail
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", slug).strip("-")
    dirname = f"{issue_number}-{slug}" if slug else str(issue_number)
    return root.parent / f"{root.name}-wt" / dirname


def parse_worktree_porcelain(output: str) -> list[Worktree]:
    """Parse `git worktree list --porcelain` output into Worktree objects."""
    worktrees: list[Worktree] = []
    blocks = re.split(r"\r?\n\r?\n+", output.strip())
    for block in blocks:
        if not block.strip():
            continue
        path: Path | None = None
        head = ""
        branch: str | None = None
        bare = False
        detached = False
        locked = False
        prunable = False
        for line in block.splitlines():
            if line.startswith("worktree "):
                path = Path(line[len("worktree ") :].strip())
            elif line.startswith("HEAD "):
                head = line[len("HEAD ") :].strip()
            elif line.startswith("branch "):
                ref = line[len("branch ") :].strip()
                if ref.startswith("refs/heads/"):
                    ref = ref[len("refs/heads/") :]
                branch = ref
            elif line == "bare":
                bare = True
            elif line == "detached":
                detached = True
            elif line == "locked" or line.startswith("locked "):
                locked = True
            elif line == "prunable" or line.startswith("prunable "):
                prunable = True
        if path is not None:
            worktrees.append(
                Worktree(
                    path=path,
                    head=head,
                    branch=branch,
                    bare=bare,
                    detached=detached,
                    locked=locked,
                    prunable=prunable,
                    is_primary=(len(worktrees) == 0),
                )
            )
    return worktrees


def extract_issue_number(name: str) -> int | None:
    """Extract a leading issue number from a branch name or worktree folder."""
    if not name:
        return None
    tail = name.strip().rstrip("/").rsplit("/", 1)[-1]
    match = _ISSUE_PREFIX_RE.match(tail)
    if not match:
        return None
    return int(match.group("num"))


def find_cleanup_candidates(
    worktrees: Sequence[Worktree],
    branches: Sequence[str],
    merged_branches: Iterable[str],
    closed_issues: Iterable[int],
) -> CleanupPlan:
    """Identify stale worktrees and branches without touching active work or primary checkout."""
    merged_set = {b.strip() for b in merged_branches if b.strip()}
    closed_set = {int(i) for i in closed_issues}

    stale_worktrees: list[CleanupCandidate] = []
    active_checked_out_branches: set[str] = set()

    for wt in worktrees:
        if wt.is_primary:
            if wt.branch:
                active_checked_out_branches.add(wt.branch)
            continue

        if wt.locked:
            if wt.branch:
                active_checked_out_branches.add(wt.branch)
            continue

        if wt.prunable:
            stale_worktrees.append(
                CleanupCandidate(
                    kind="worktree",
                    target=str(wt.path),
                    reason="prunable worktree (directory missing)",
                    branch=wt.branch,
                )
            )
            continue

        if wt.branch in PROTECTED_BRANCHES:
            if wt.branch:
                active_checked_out_branches.add(wt.branch)
            continue

        reason = ""
        if wt.branch and wt.branch in merged_set:
            reason = f"branch '{wt.branch}' is merged"
        else:
            issue_num = (
                extract_issue_number(wt.branch)
                if wt.branch
                else extract_issue_number(wt.path.name)
            )
            if issue_num is None:
                issue_num = extract_issue_number(wt.path.name)
            if issue_num is not None and issue_num in closed_set:
                reason = f"issue #{issue_num} is closed"

        if reason:
            stale_worktrees.append(
                CleanupCandidate(
                    kind="worktree",
                    target=str(wt.path),
                    reason=reason,
                    branch=wt.branch,
                )
            )
        elif wt.branch:
            active_checked_out_branches.add(wt.branch)

    stale_branches: list[CleanupCandidate] = []
    seen_branches: set[str] = set()
    for raw_branch in branches:
        branch = raw_branch.strip()
        if not branch or branch in seen_branches:
            continue
        seen_branches.add(branch)

        if branch in PROTECTED_BRANCHES or branch in active_checked_out_branches:
            continue

        if branch in merged_set:
            stale_branches.append(
                CleanupCandidate(
                    kind="branch",
                    target=branch,
                    reason="branch is merged",
                    branch=branch,
                )
            )
            continue

        issue_num = extract_issue_number(branch)
        if issue_num is not None and issue_num in closed_set:
            stale_branches.append(
                CleanupCandidate(
                    kind="branch",
                    target=branch,
                    reason=f"issue #{issue_num} is closed",
                    branch=branch,
                )
            )
            continue

        if branch.startswith("worktree-agent-"):
            stale_branches.append(
                CleanupCandidate(
                    kind="branch",
                    target=branch,
                    reason="orphaned worktree-agent branch",
                    branch=branch,
                )
            )

    return CleanupPlan(worktrees=stale_worktrees, branches=stale_branches)


# ---------------------------------------------------------------------------
# Git / GitHub query helpers
# ---------------------------------------------------------------------------


def _run_json(runner: Runner, cmd: list[str]) -> tuple[Any | None, str]:
    res = runner(cmd)
    if res.returncode != 0:
        return None, res.stderr.strip() or f"command failed ({res.returncode}): {' '.join(cmd)}"
    try:
        return json.loads(res.stdout or "null"), ""
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON from {' '.join(cmd)}: {exc}"


def _fetch_claimed_issues(runner: Runner) -> tuple[list[dict[str, Any]] | None, str]:
    data, err = _run_json(
        runner,
        [
            "gh",
            "issue",
            "list",
            "--label",
            CLAIM_LABEL,
            "--state",
            "open",
            "--json",
            "number,title,url,comments,labels",
            "--limit",
            "100",
        ],
    )
    if err:
        return None, err
    return list(data or []), ""


def _fetch_open_prs(runner: Runner) -> tuple[list[dict[str, Any]] | None, str]:
    data, err = _run_json(
        runner,
        [
            "gh",
            "pr",
            "list",
            "--state",
            "open",
            "--json",
            "number,title,headRefName,url,files,isDraft",
            "--limit",
            "100",
        ],
    )
    if err:
        return None, err
    return list(data or []), ""


def _fetch_issue(runner: Runner, issue_number: int) -> tuple[dict[str, Any] | None, str]:
    data, err = _run_json(
        runner,
        [
            "gh",
            "issue",
            "view",
            str(issue_number),
            "--json",
            "number,title,state,labels,comments",
        ],
    )
    if err:
        return None, err
    return dict(data or {}), ""


def _fetch_worktrees(runner: Runner) -> tuple[list[Worktree], str]:
    res = runner(["git", "worktree", "list", "--porcelain"])
    if res.returncode != 0:
        return [], res.stderr.strip() or "git worktree list failed"
    return parse_worktree_porcelain(res.stdout), ""


def _last_remote_push_utc(runner: Runner, branch: str) -> datetime | None:
    if not branch:
        return None
    res = runner(["git", "log", "-1", "--format=%cI", f"origin/{branch}"])
    if res.returncode != 0 or not res.stdout.strip():
        return None
    try:
        return parse_iso_utc(res.stdout.strip())
    except ValueError:
        return None


def _primary_repo_root(runner: Runner) -> Path | None:
    worktrees, _ = _fetch_worktrees(runner)
    if worktrees:
        return worktrees[0].path
    res = runner(["git", "rev-parse", "--show-toplevel"])
    if res.returncode == 0 and res.stdout.strip():
        return Path(res.stdout.strip())
    return None


def _pr_branches(open_prs: Sequence[dict[str, Any]]) -> set[str]:
    return {
        str(pr.get("headRefName") or pr.get("head_ref") or pr.get("branch") or "")
        for pr in open_prs
        if pr.get("headRefName") or pr.get("head_ref") or pr.get("branch")
    }


def _split_area_args(raw_areas: Sequence[str] | None) -> list[str]:
    areas: list[str] = []
    for entry in raw_areas or ():
        for part in str(entry).split(","):
            cleaned = _clean_area_display(part)
            if cleaned and cleaned not in areas:
                areas.append(cleaned)
    return areas


# ---------------------------------------------------------------------------
# CLI subcommands
# ---------------------------------------------------------------------------


def cmd_status(
    args: argparse.Namespace,
    *,
    runner: Runner = default_runner,
    now: datetime | None = None,
) -> int:
    current = now or utc_now()
    issues, err = _fetch_claimed_issues(runner)
    if err or issues is None:
        print(f"error: failed to list claimed issues: {err}", file=sys.stderr)
        return 1

    open_prs, err = _fetch_open_prs(runner)
    if err or open_prs is None:
        print(f"error: failed to list open PRs: {err}", file=sys.stderr)
        return 1

    worktrees, wt_err = _fetch_worktrees(runner)
    if wt_err:
        print(f"warning: {wt_err}", file=sys.stderr)

    open_pr_branch_set = _pr_branches(open_prs)
    claim_entries: list[dict[str, Any]] = []

    for issue in issues:
        num = issue.get("number")
        history = parse_claims(issue.get("comments") or [], issue_number=num)
        claim = history.active
        if claim is None:
            claim_entries.append(
                {
                    "issue": num,
                    "title": issue.get("title", ""),
                    "agent": None,
                    "branch": None,
                    "lease_until": None,
                    "state": "unparsed",
                    "has_open_pr": False,
                    "exclusive_areas": [],
                    "plan": "",
                }
            )
            continue

        has_pr = claim.branch in open_pr_branch_set
        last_push = _last_remote_push_utc(runner, claim.branch)
        alive = is_lease_active(
            claim,
            current,
            last_branch_push_utc=last_push,
            has_open_pr=has_pr,
        )
        claim_entries.append(
            {
                "issue": num,
                "title": issue.get("title", ""),
                "agent": claim.agent,
                "branch": claim.branch,
                "lease_until": format_iso_utc(claim.lease_until),
                "state": "active" if alive else "stale",
                "has_open_pr": has_pr,
                "exclusive_areas": claim.exclusive_areas,
                "plan": claim.plan,
            }
        )

    pr_entries = [
        {
            "number": pr.get("number"),
            "title": pr.get("title", ""),
            "branch": pr.get("headRefName", ""),
            "draft": bool(pr.get("isDraft", False)),
            "files": _extract_pr_files(pr),
        }
        for pr in open_prs
    ]

    wt_entries = [
        {
            "path": str(wt.path),
            "branch": wt.branch,
            "is_primary": wt.is_primary,
            "detached": wt.detached,
            "locked": wt.locked,
            "prunable": wt.prunable,
        }
        for wt in worktrees
    ]

    if args.json:
        payload = {
            "timestamp": format_iso_utc(current),
            "claims": claim_entries,
            "open_prs": pr_entries,
            "worktrees": wt_entries,
        }
        print(json.dumps(payload, indent=2))
        return 0

    print(f"Coordination status ({format_iso_utc(current)})")
    print("\nClaimed issues:")
    if not claim_entries:
        print("  (none)")
    else:
        for entry in claim_entries:
            state_tag = str(entry["state"]).upper()
            areas = ", ".join(entry["exclusive_areas"]) if entry["exclusive_areas"] else "none"
            pr_note = " [PR open]" if entry["has_open_pr"] else ""
            if entry["agent"] is None:
                print(f"  #{entry['issue']} [{state_tag}] {entry['title']} (no valid Claim comment)")
            else:
                print(
                    f"  #{entry['issue']} [{state_tag}]{pr_note} agent={entry['agent']} "
                    f"branch={entry['branch']} lease={entry['lease_until']} areas={areas}"
                )

    print("\nOpen PRs:")
    if not pr_entries:
        print("  (none)")
    else:
        for pr in pr_entries:
            draft_tag = " [draft]" if pr["draft"] else ""
            print(
                f"  PR #{pr['number']}{draft_tag} ({pr['branch']}): {pr['title']} "
                f"[{len(pr['files'])} file(s)]"
            )

    print("\nWorktrees:")
    if not wt_entries:
        print("  (none)")
    else:
        for wt in wt_entries:
            flags = []
            if wt["is_primary"]:
                flags.append("primary")
            if wt["detached"]:
                flags.append("detached")
            if wt["locked"]:
                flags.append("locked")
            if wt["prunable"]:
                flags.append("prunable")
            flag_str = f" [{', '.join(flags)}]" if flags else ""
            branch_str = wt["branch"] or "(detached)"
            print(f"  {wt['path']}  {branch_str}{flag_str}")

    return 0


def cmd_claim(
    args: argparse.Namespace,
    *,
    runner: Runner = default_runner,
    now: datetime | None = None,
) -> int:
    current = now or utc_now()
    if args.ttl_hours <= 0:
        print("error: --ttl-hours must be positive", file=sys.stderr)
        return 2

    desired_areas = _split_area_args(args.area)

    # 1. Inspect target issue
    target_issue, err = _fetch_issue(runner, args.issue)
    if err or target_issue is None:
        print(f"error: failed to view issue #{args.issue}: {err}", file=sys.stderr)
        return 1

    # 2. Fetch other claimed issues and open PRs
    claimed_issues, err = _fetch_claimed_issues(runner)
    if err or claimed_issues is None:
        print(f"error: failed to list claimed issues: {err}", file=sys.stderr)
        return 1

    open_prs, err = _fetch_open_prs(runner)
    if err or open_prs is None:
        print(f"error: failed to list open PRs: {err}", file=sys.stderr)
        return 1

    open_pr_branch_set = _pr_branches(open_prs)

    # Check existing claim on the target issue itself
    existing_history = parse_claims(target_issue.get("comments") or [], issue_number=args.issue)
    takeover_reason = ""
    if existing_history.active is not None:
        existing = existing_history.active
        existing_alive = is_lease_active(
            existing,
            current,
            last_branch_push_utc=_last_remote_push_utc(runner, existing.branch),
            has_open_pr=(existing.branch in open_pr_branch_set),
            ttl_hours=args.ttl_hours,
        )
        if not args.force_takeover:
            state = "active" if existing_alive else "stale"
            hint = " Pass --force-takeover to take over a stale claim." if not existing_alive else ""
            print(
                f"error: issue #{args.issue} already has a {state} claim by "
                f"{existing.agent} ({existing.branch}, lease until "
                f"{format_iso_utc(existing.lease_until)}).{hint}",
                file=sys.stderr,
            )
            return 1
        state = "active" if existing_alive else "stale"
        takeover_reason = (
            f"Taking over {state} claim from {existing.agent} ({existing.branch})"
        )

    # 3. Check exclusive-area conflicts against other active claims and open PRs
    other_active_claims: list[Claim] = []
    for issue in claimed_issues:
        num = issue.get("number")
        if num == args.issue:
            continue
        hist = parse_claims(issue.get("comments") or [], issue_number=num)
        if hist.active is None:
            continue
        alive = is_lease_active(
            hist.active,
            current,
            last_branch_push_utc=_last_remote_push_utc(runner, hist.active.branch),
            has_open_pr=(hist.active.branch in open_pr_branch_set),
        )
        if alive:
            other_active_claims.append(hist.active)

    conflicts = find_conflicts(
        desired_areas,
        other_active_claims,
        open_prs,
        ignore_issue=args.issue,
        ignore_branch=args.branch,
    )
    if conflicts:
        print(f"error: cannot claim issue #{args.issue} due to area conflict(s):", file=sys.stderr)
        for conflict in conflicts:
            print(f"  - {conflict.message}", file=sys.stderr)
        return 1

    lease_until = current + timedelta(hours=args.ttl_hours)
    comment_body = format_claim_comment(
        agent=args.agent,
        branch=args.branch,
        lease_until=lease_until,
        exclusive_areas=desired_areas,
        plan=args.plan or "",
        takeover_reason=takeover_reason,
    )

    wt_path: Path | None = None
    if args.worktree:
        primary_root = _primary_repo_root(runner)
        if primary_root is None:
            print("error: could not determine git repository root for --worktree", file=sys.stderr)
            return 1
        wt_path = default_worktree_path(primary_root, args.issue, args.branch)

    if args.dry_run:
        print(f"[dry-run] Would post claim comment on issue #{args.issue}:")
        print(comment_body)
        print(f"[dry-run] Would add label '{CLAIM_LABEL}' to issue #{args.issue}")
        if wt_path is not None:
            print(f"[dry-run] Would create worktree at {wt_path} on branch '{args.branch}' from origin/dev")
        return 0

    # 4. Post Claim Comment and apply label
    res = runner(["gh", "issue", "comment", str(args.issue), "--body", comment_body])
    if res.returncode != 0:
        print(f"error: failed to post claim comment: {res.stderr.strip()}", file=sys.stderr)
        return 1

    res = runner(["gh", "issue", "edit", str(args.issue), "--add-label", CLAIM_LABEL])
    if res.returncode != 0:
        print(f"error: failed to add label '{CLAIM_LABEL}': {res.stderr.strip()}", file=sys.stderr)
        return 1

    # 5. Re-read comments to verify earliest-comment winner
    recheck_issue, err = _fetch_issue(runner, args.issue)
    if err or recheck_issue is None:
        print(f"error: failed to verify claim on issue #{args.issue}: {err}", file=sys.stderr)
        return 1

    final_history = parse_claims(recheck_issue.get("comments") or [], issue_number=args.issue)
    winner = final_history.active
    if winner is None or winner.agent != args.agent or winner.branch != args.branch:
        winner_desc = (
            f"{winner.agent} ({winner.branch})" if winner is not None else "unknown claim"
        )
        withdrawal_body = (
            f"Withdrawal: lost earliest-comment race to {winner_desc}.\n"
            f"Agent: {args.agent}"
        )
        runner(["gh", "issue", "comment", str(args.issue), "--body", withdrawal_body])
        print(
            f"error: lost concurrent claim race on issue #{args.issue} to {winner_desc}; "
            "posted Withdrawal.",
            file=sys.stderr,
        )
        return 1

    # 6. Optionally create sibling worktree off origin/dev
    if wt_path is not None:
        fetch_res = runner(["git", "fetch", "origin", "dev"])
        if fetch_res.returncode != 0:
            print(
                f"error: claim succeeded, but `git fetch origin dev` failed: {fetch_res.stderr.strip()}",
                file=sys.stderr,
            )
            return 1
        wt_path.parent.mkdir(parents=True, exist_ok=True)
        ref_check = runner(["git", "show-ref", "--verify", "--quiet", f"refs/heads/{args.branch}"])
        if ref_check.returncode == 0:
            wt_cmd = ["git", "worktree", "add", str(wt_path), args.branch]
        else:
            wt_cmd = ["git", "worktree", "add", "-b", args.branch, str(wt_path), "origin/dev"]
        wt_res = runner(wt_cmd)
        if wt_res.returncode != 0:
            print(
                f"error: claim succeeded, but `{' '.join(wt_cmd)}` failed: {wt_res.stderr.strip()}",
                file=sys.stderr,
            )
            return 1
        print(f"Created worktree: {wt_path}")

    print(
        f"Claimed issue #{args.issue} for agent={args.agent} branch={args.branch} "
        f"(lease until {format_iso_utc(lease_until)})."
    )
    return 0


def cmd_heartbeat(
    args: argparse.Namespace,
    *,
    runner: Runner = default_runner,
    now: datetime | None = None,
) -> int:
    current = now or utc_now()
    if args.ttl_hours <= 0:
        print("error: --ttl-hours must be positive", file=sys.stderr)
        return 2

    lease_until = current + timedelta(hours=args.ttl_hours)
    body = f"Heartbeat: Lease-Until {format_iso_utc(lease_until)}"
    if args.agent:
        body += f"\nAgent: {args.agent.strip()}"

    if args.dry_run:
        print(f"[dry-run] Would post on issue #{args.issue}:")
        print(body)
        return 0

    res = runner(["gh", "issue", "comment", str(args.issue), "--body", body])
    if res.returncode != 0:
        print(f"error: failed to post heartbeat: {res.stderr.strip()}", file=sys.stderr)
        return 1
    print(f"Extended lease on issue #{args.issue} until {format_iso_utc(lease_until)}.")
    return 0


def cmd_release(
    args: argparse.Namespace,
    *,
    runner: Runner = default_runner,
) -> int:
    reason = (args.reason or "").strip() or "releasing claim"
    body = f"Release: {reason}"
    if args.agent:
        body += f"\nAgent: {args.agent.strip()}"

    if args.dry_run:
        print(f"[dry-run] Would post on issue #{args.issue}:")
        print(body)
        print(f"[dry-run] Would remove label '{CLAIM_LABEL}' from issue #{args.issue}")
        return 0

    res = runner(["gh", "issue", "comment", str(args.issue), "--body", body])
    if res.returncode != 0:
        print(f"error: failed to post release comment: {res.stderr.strip()}", file=sys.stderr)
        return 1

    res = runner(["gh", "issue", "edit", str(args.issue), "--remove-label", CLAIM_LABEL])
    if res.returncode != 0:
        print(
            f"error: release comment posted, but failed to remove label '{CLAIM_LABEL}': "
            f"{res.stderr.strip()}",
            file=sys.stderr,
        )
        return 1

    print(f"Released claim on issue #{args.issue}.")
    return 0


def cmd_cleanup(
    args: argparse.Namespace,
    *,
    runner: Runner = default_runner,
) -> int:
    worktrees, wt_err = _fetch_worktrees(runner)
    if wt_err:
        print(f"error: {wt_err}", file=sys.stderr)
        return 1

    branch_res = runner(["git", "for-each-ref", "--format=%(refname:short)", "refs/heads/"])
    if branch_res.returncode != 0:
        print(
            f"error: failed to list local branches: {branch_res.stderr.strip()}",
            file=sys.stderr,
        )
        return 1
    branches = [line.strip() for line in branch_res.stdout.splitlines() if line.strip()]

    merged_res = runner(["git", "branch", "--merged", args.base])
    if merged_res.returncode != 0 and args.base == "origin/dev":
        merged_res = runner(["git", "branch", "--merged", "dev"])
    merged_branches: list[str] = []
    if merged_res.returncode == 0:
        for line in merged_res.stdout.splitlines():
            cleaned = line.lstrip("*+ ").strip()
            if cleaned:
                merged_branches.append(cleaned)

    closed_issues: set[int] = set()
    candidate_issue_nums = {
        num
        for num in (
            [extract_issue_number(b) for b in branches]
            + [extract_issue_number(wt.path.name) for wt in worktrees if not wt.is_primary]
        )
        if num is not None
    }
    if candidate_issue_nums:
        closed_data, gh_err = _run_json(
            runner,
            ["gh", "issue", "list", "--state", "closed", "--json", "number", "--limit", "500"],
        )
        if gh_err:
            print(f"warning: could not query closed issues via gh: {gh_err}", file=sys.stderr)
        else:
            for item in closed_data or []:
                if isinstance(item, dict) and item.get("number") is not None:
                    closed_issues.add(int(item["number"]))

    plan = find_cleanup_candidates(worktrees, branches, merged_branches, closed_issues)
    if plan.is_empty:
        print("No stale worktrees or branches found.")
        return 0

    print("Cleanup candidates:")
    if plan.worktrees:
        print("  Worktrees:")
        for cand in plan.worktrees:
            print(f"    - {cand.target} ({cand.reason})")
    if plan.branches:
        print("  Branches:")
        for cand in plan.branches:
            print(f"    - {cand.target} ({cand.reason})")

    if not args.apply:
        print("\nDry-run only. Re-run with --apply to delete the items above.")
        return 0

    exit_code = 0
    pruned = False
    for cand in plan.worktrees:
        if "prunable" in cand.reason:
            if not pruned:
                res = runner(["git", "worktree", "prune"])
                pruned = True
                if res.returncode != 0:
                    print(f"error: git worktree prune failed: {res.stderr.strip()}", file=sys.stderr)
                    exit_code = 1
                else:
                    print("Pruned stale worktree metadata.")
            continue
        res = runner(["git", "worktree", "remove", cand.target])
        if res.returncode != 0:
            print(
                f"error: failed to remove worktree {cand.target}: {res.stderr.strip()}",
                file=sys.stderr,
            )
            exit_code = 1
        else:
            print(f"Removed worktree: {cand.target}")

    merged_set = set(merged_branches)
    for cand in plan.branches:
        flag = "-d" if cand.target in merged_set else "-D"
        res = runner(["git", "branch", flag, cand.target])
        if res.returncode != 0:
            print(
                f"error: failed to delete branch {cand.target}: {res.stderr.strip()}",
                file=sys.stderr,
            )
            exit_code = 1
        else:
            print(f"Deleted branch: {cand.target}")

    return exit_code


# ---------------------------------------------------------------------------
# Argument parser and entrypoint
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="coord.py",
        description="Git + GitHub-native coordination helper for open-bt-rig-interface.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Show active claims, open PRs, and worktrees.")
    p_status.add_argument("--json", action="store_true", help="Output machine-readable JSON.")

    p_claim = sub.add_parser("claim", help="Claim an issue after checking conflicts.")
    p_claim.add_argument("issue", type=int, help="GitHub issue number.")
    p_claim.add_argument("--agent", required=True, help="Contributor or agent identifier.")
    p_claim.add_argument("--branch", required=True, help="Issue branch name (<type>/<#>-<slug>).")
    p_claim.add_argument(
        "--area",
        action="append",
        default=[],
        help="Exclusive repo path or directory (repeatable).",
    )
    p_claim.add_argument("--plan", default="", help="Brief work plan.")
    p_claim.add_argument(
        "--ttl-hours",
        type=float,
        default=DEFAULT_TTL_HOURS,
        help=f"Lease duration in hours (default: {int(DEFAULT_TTL_HOURS)}).",
    )
    p_claim.add_argument(
        "--worktree",
        action="store_true",
        help="Create a sibling worktree off origin/dev after winning the claim.",
    )
    p_claim.add_argument(
        "--force-takeover",
        action="store_true",
        help="Take over an existing stale claim on the issue.",
    )
    p_claim.add_argument(
        "--dry-run",
        action="store_true",
        help="Check conflicts and print actions without mutating GitHub or git.",
    )

    p_hb = sub.add_parser("heartbeat", help="Extend the active lease on an issue.")
    p_hb.add_argument("issue", type=int, help="GitHub issue number.")
    p_hb.add_argument(
        "--ttl-hours",
        type=float,
        default=DEFAULT_TTL_HOURS,
        help=f"New lease duration in hours from now (default: {int(DEFAULT_TTL_HOURS)}).",
    )
    p_hb.add_argument("--agent", default="", help="Optional agent identifier.")
    p_hb.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the heartbeat comment without posting it.",
    )

    p_rel = sub.add_parser("release", help="Release an issue claim and remove status:claimed.")
    p_rel.add_argument("issue", type=int, help="GitHub issue number.")
    p_rel.add_argument("--reason", default="", help="Reason for releasing the claim.")
    p_rel.add_argument("--agent", default="", help="Optional agent identifier.")
    p_rel.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned actions without mutating GitHub.",
    )

    p_clean = sub.add_parser(
        "cleanup",
        help="List (or with --apply, delete) stale worktrees and orphaned branches.",
    )
    p_clean.add_argument(
        "--apply",
        action="store_true",
        help="Actually remove stale worktrees and delete stale branches (default is dry-run).",
    )
    p_clean.add_argument(
        "--base",
        default="origin/dev",
        help="Base ref for merged-branch detection (default: origin/dev).",
    )

    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    runner: Runner = default_runner,
    now: datetime | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args, runner=runner, now=now)
    if args.command == "claim":
        return cmd_claim(args, runner=runner, now=now)
    if args.command == "heartbeat":
        return cmd_heartbeat(args, runner=runner, now=now)
    if args.command == "release":
        return cmd_release(args, runner=runner)
    if args.command == "cleanup":
        return cmd_cleanup(args, runner=runner)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
