#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Agent-neutral process supervisor with hang detection and usage-limit backoff.

Supervises any long-running CLI agent or build/automation process:
- Streams child stdout/stderr live while capturing a bounded tail buffer.
- Detects hangs by combining stdout/stderr activity with lightweight
  working-tree progress snapshots (git HEAD + porcelain status + changed-file
  mtimes, falling back to a directory mtime scan outside git repos).
- Terminates hung process groups cleanly (SIGTERM, then SIGKILL after grace).
- Detects usage/rate-limit messages via configurable regexes, parses explicit
  reset timestamps (pipe-delimited Unix epoch, ISO-8601, relative duration, or
  wall-clock time with optional TZ), or falls back to capped exponential backoff.
- Resumes via a configurable resume command and records structured UTC entries
  to a restart log.

Buffering caveat (e.g. ``claude -p``):
  In plain-text print mode, ``claude -p`` buffers stdout until completion, so
  silent thinking/tool phases longer than ``--idle`` will be killed as hung
  unless ``--output-format stream-json --verbose`` is passed (or ``--idle`` is
  raised above the longest silent phase).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import selectors
import shlex
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import BinaryIO, Callable, Collection, Sequence
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_LIMIT_PATTERNS: tuple[str, ...] = (
    r"\b(?:usage|token|message|session|plan|weekly|daily|hourly|5[- ]?hour)\s+limit\s+(?:reached|exceeded|hit)\b",
    r"\b(?:you(?:'ve| have)\s+)?(?:hit|reached|exceeded)\s+(?:your|the)\s+(?:(?:per[- ]?minute|per[- ]?hour|hourly|daily|weekly|monthly|5[- ]?hour|session|plan|usage|rate|token|message)\s+){0,2}limit\b",
    r"\brate[-_ ]?limit(?:ed|[-_ ]?(?:exceeded|reached|hit|error))\b",
    r'"(?:status_?code|code)"\s*:\s*429\b',
    r"(?m)^\s*(?:api\s+|http\s+|anthropic\s+|openai\s+|gemini\s+)?error\b[^\n]*(?:\b429\b|too\s+many\s+requests)\b",
    r"\bquota\s+exceeded\b",
    r"\bresource_exhausted\b",
    r"\b(?:out\s+of|exhausted)\s+(?:usage|credits|quota|tokens)\b",
    r"\bresets?\s+(?:(?:at\s+)?(?:\d{1,2}(?::\d{2})?\s*(?:am|pm)|\d{1,2}:\d{2})|in\s+\d+(?:\.\d+)?\s*(?:hours?|hrs?|min(?:ute)?s?))\b",
)

# Strictly narrower default patterns for exit-code-0 checks (scanned over
# EXIT_ZERO_SCAN_BYTES / EXIT_ZERO_SCAN_LINES): only unambiguous provider CLI
# usage-limit statements — never HTTP 429 or bare "too many requests" so normal
# tool/log output from a successful run cannot trigger false backoff.
DEFAULT_EXIT_ZERO_LIMIT_PATTERNS: tuple[str, ...] = (
    r"\b(?:usage|token|message|session|plan|weekly|daily|hourly|5[- ]?hour)\s+limit\s+(?:reached|exceeded|hit)\b",
    r"\b(?:you(?:'ve| have)\s+)?(?:hit|reached|exceeded)\s+(?:your|the)\s+(?:(?:per[- ]?minute|per[- ]?hour|hourly|daily|weekly|monthly|5[- ]?hour|session|plan|usage|rate|token|message)\s+){0,2}limit\b",
    r"\brate[-_ ]?limit(?:ed|[-_ ]?(?:exceeded|reached|hit|error))\b",
    r"\bquota\s+exceeded\b",
    r"\bresource_exhausted\b",
    r"\b(?:out\s+of|exhausted)\s+(?:usage|credits|quota|tokens)\b",
    r"\bresets?\s+(?:(?:at\s+)?(?:\d{1,2}(?::\d{2})?\s*(?:am|pm)|\d{1,2}:\d{2})|in\s+\d+(?:\.\d+)?\s*(?:hours?|hrs?|min(?:ute)?s?))\b",
)

DEFAULT_IDLE_MINUTES = 15.0
DEFAULT_MAX_RESTARTS = 3
DEFAULT_MAX_LIMIT_RETRIES = 10
DEFAULT_BACKOFF_INITIAL_SECONDS = 3600.0
DEFAULT_BACKOFF_MAX_SECONDS = 18000.0
DEFAULT_RESET_SAFETY_PAD_SECONDS = 5.0
DEFAULT_KILL_GRACE_SECONDS = 10.0
DEFAULT_POLL_INTERVAL_SECONDS = 1.0
DEFAULT_TAIL_BYTES = 65536
USAGE_LIMIT_TAIL_BYTES = 4096
USAGE_LIMIT_TAIL_LINES = 40
EXIT_ZERO_SCAN_BYTES = 1024
EXIT_ZERO_SCAN_LINES = 10
RESET_WINDOW_MAX_CHARS = 2048
DEFAULT_MAX_RESET_WAIT_SECONDS = 7 * 86400.0
MAX_FALLBACK_SCAN_ENTRIES = 5000
_TERMINATION_SIGNAL_NAMES: tuple[str, ...] = ("SIGTERM", "SIGHUP", "SIGQUIT")
_CLEANUP_BLOCK_SIGNALS: frozenset[int] = frozenset(
    sig
    for name in ("SIGINT", "SIGTERM", "SIGHUP", "SIGQUIT")
    if (sig := getattr(signal, name, None)) is not None
)
_INVALID_TZ = object()

_PIPE_EPOCH_RE = re.compile(r"\|(\d{10,13})(?:\D|$)")
_ISO8601_RE = re.compile(
    r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2}))\b"
)
_RELATIVE_PREFIX_RE = re.compile(
    r"(?:resets?\s+in|try\s+again\s+in|again\s+in|retry\s+(?:in|after)|available\s+in|wait(?:\s+for)?)\s+"
    r"((?:\d+(?:\.\d+)?\s*(?:days?|d|hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b"
    r"(?:[\s,]+(?:and\s+)?)*)+)",
    re.IGNORECASE,
)
_DURATION_TOKEN_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(days?|d|hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b",
    re.IGNORECASE,
)
_WALL_CLOCK_RE = re.compile(
    r"(?:resets?|available|try\s+again|resume[sd]?)\s+(?:at\s+)?"
    r"(?:(?P<h12>\d{1,2})(?::(?P<m12>\d{2}))?\s*(?P<ampm>am|pm)\b"
    r"|(?P<h24>\d{1,2}):(?P<m24>\d{2})\b)"
    r"(?:\s*\((?P<tz_paren>[^)\n]+)\)|\s+(?P<tz_bare>[A-Za-z_]+/[A-Za-z0-9_/+.-]+|[A-Z]{1,5}(?:[+-]\d{1,2}(?::?\d{2})?)?))?",
    re.IGNORECASE,
)
_UTC_OFFSET_RE = re.compile(r"^(?:UTC|GMT)?([+-])(\d{1,2})(?::?(\d{2}))?$", re.IGNORECASE)

_TZ_ABBREVS: dict[str, tzinfo] = {
    "Z": timezone.utc,
    "UTC": timezone.utc,
    "GMT": timezone.utc,
    "EST": timezone(timedelta(hours=-5)),
    "EDT": timezone(timedelta(hours=-4)),
    "CST": timezone(timedelta(hours=-6)),
    "CDT": timezone(timedelta(hours=-5)),
    "MST": timezone(timedelta(hours=-7)),
    "MDT": timezone(timedelta(hours=-6)),
    "PST": timezone(timedelta(hours=-8)),
    "PDT": timezone(timedelta(hours=-7)),
    "CET": timezone(timedelta(hours=1)),
    "CEST": timezone(timedelta(hours=2)),
    "BST": timezone(timedelta(hours=1)),
    "IST": timezone(timedelta(hours=5, minutes=30)),
    "JST": timezone(timedelta(hours=9)),
    "AEST": timezone(timedelta(hours=10)),
    "AEDT": timezone(timedelta(hours=11)),
    "NZST": timezone(timedelta(hours=12)),
    "NZDT": timezone(timedelta(hours=13)),
}

_CONFIG_ALLOWED_KEYS = frozenset(
    {
        "$schema",
        "cmd",
        "resume_cmd",
        "limit_regexes",
        "idle",
        "idle_minutes",
        "idle_seconds",
        "max_restarts",
        "max_limit_retries",
        "backoff_initial_seconds",
        "backoff_max_seconds",
        "reset_safety_pad_seconds",
        "kill_grace_seconds",
        "poll_interval_seconds",
        "tail_bytes",
        "tz",
        "workdir",
        "log_file",
    }
)


@dataclass(frozen=True)
class WatchdogConfig:
    """Resolved runtime configuration for the watchdog."""

    cmd: list[str]
    resume_cmd: list[str] | None = None
    limit_regexes: list[str] = None  # type: ignore[assignment]
    idle_seconds: float = DEFAULT_IDLE_MINUTES * 60.0
    max_restarts: int = DEFAULT_MAX_RESTARTS
    max_limit_retries: int = DEFAULT_MAX_LIMIT_RETRIES
    backoff_initial_seconds: float = DEFAULT_BACKOFF_INITIAL_SECONDS
    backoff_max_seconds: float = DEFAULT_BACKOFF_MAX_SECONDS
    reset_safety_pad_seconds: float = DEFAULT_RESET_SAFETY_PAD_SECONDS
    kill_grace_seconds: float = DEFAULT_KILL_GRACE_SECONDS
    poll_interval_seconds: float = DEFAULT_POLL_INTERVAL_SECONDS
    tail_bytes: int = DEFAULT_TAIL_BYTES
    tz: str | None = None
    workdir: Path = Path(".")
    log_file: Path = Path(".agent-watchdog.log")

    def __post_init__(self) -> None:
        if self.limit_regexes is None:
            object.__setattr__(self, "limit_regexes", list(DEFAULT_LIMIT_PATTERNS))
        for pat in self.limit_regexes:
            try:
                re.compile(pat, re.IGNORECASE)
            except re.error as exc:
                raise ValueError(f"invalid limit regex {pat!r}: {exc}") from exc
        if self.tz is not None:
            if not isinstance(self.tz, str) or not self.tz.strip() or self.tz.strip() != self.tz:
                raise ValueError(f"invalid timezone {self.tz!r}")
            try:
                ZoneInfo(self.tz)
            except (ZoneInfoNotFoundError, ValueError, KeyError, OSError) as exc:
                raise ValueError(f"invalid timezone {self.tz!r}: {exc}") from exc
        if not self.cmd:
            raise ValueError("cmd must not be empty")
        if self.idle_seconds <= 0:
            raise ValueError("idle_seconds must be > 0")
        if self.max_restarts < 0:
            raise ValueError("max_restarts must be >= 0")
        if self.max_limit_retries < 0:
            raise ValueError("max_limit_retries must be >= 0")
        if self.backoff_initial_seconds <= 0 or self.backoff_max_seconds <= 0:
            raise ValueError("backoff bounds must be > 0")
        if self.reset_safety_pad_seconds < 0:
            raise ValueError("reset_safety_pad_seconds must be >= 0")
        if self.kill_grace_seconds < 0:
            raise ValueError("kill_grace_seconds must be >= 0")
        if self.poll_interval_seconds <= 0:
            raise ValueError("poll_interval_seconds must be > 0")
        if self.tail_bytes <= 0:
            raise ValueError("tail_bytes must be > 0")

    @property
    def effective_resume_cmd(self) -> list[str]:
        return list(self.resume_cmd) if self.resume_cmd else list(self.cmd)

    @property
    def resolved_tz(self) -> tzinfo | None:
        return ZoneInfo(self.tz) if self.tz is not None else None

    @property
    def resolved_log_file(self) -> Path:
        if self.log_file.is_absolute():
            return self.log_file
        return self.workdir / self.log_file


@dataclass(frozen=True)
class WorkdirSnapshot:
    """Lightweight comparable representation of working-tree state."""

    is_git: bool
    head_sha: str
    status_lines: tuple[str, ...]
    file_count: int
    max_mtime_ns: int
    total_size: int


@dataclass(frozen=True)
class AttemptResult:
    """Outcome of a single supervised child invocation."""

    returncode: int
    timed_out: bool
    killed_with_sigkill: bool
    tail_text: str
    workdir_changed: bool


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_command(value: object, field_name: str) -> list[str]:
    if isinstance(value, str):
        parts = shlex.split(value)
    elif isinstance(value, list) and all(isinstance(item, str) for item in value):
        parts = list(value)
    else:
        raise ValueError(f"{field_name} must be a command string or list of strings")
    if not parts:
        raise ValueError(f"{field_name} must not be empty")
    return parts


def find_last_usage_limit(
    text: str,
    patterns: Sequence[str | re.Pattern[str]] = DEFAULT_LIMIT_PATTERNS,
) -> tuple[str, int, int] | None:
    """Return ``(snippet, start, end)`` of the last usage-limit match in ``text``."""
    if not text:
        return None
    best: tuple[str, int, int] | None = None
    for pat in patterns:
        compiled = pat if isinstance(pat, re.Pattern) else re.compile(pat, re.IGNORECASE)
        for match in compiled.finditer(text):
            if best is None or match.end() > best[2] or (
                match.end() == best[2] and match.start() > best[1]
            ):
                best = (match.group(0).strip(), match.start(), match.end())
    return best


def detect_usage_limit(
    text: str,
    patterns: Sequence[str | re.Pattern[str]] = DEFAULT_LIMIT_PATTERNS,
) -> str | None:
    """Return the matching snippet if text matches any usage-limit regex, else None."""
    found = find_last_usage_limit(text, patterns=patterns)
    return found[0] if found is not None else None


def _extract_reset_window(
    text: str,
    patterns: Sequence[str | re.Pattern[str]] = DEFAULT_LIMIT_PATTERNS,
) -> str:
    """Scope reset-time extraction to the window starting at the last limit match's line."""
    found = find_last_usage_limit(text, patterns=patterns)
    if found is None:
        return text[-RESET_WINDOW_MAX_CHARS:] if len(text) > RESET_WINDOW_MAX_CHARS else text
    _, start, _ = found
    line_start = text.rfind("\n", 0, start) + 1
    window = text[line_start:]
    if len(window) > RESET_WINDOW_MAX_CHARS:
        window = window[-RESET_WINDOW_MAX_CHARS:]
    return window


def _trailing_output_window(text: str, *, max_bytes: int, max_lines: int) -> str:
    """Return a bounded trailing slice of non-empty lines from ``text``."""
    raw = text.encode("utf-8", errors="replace")
    if len(raw) > max_bytes:
        tail = raw[-max_bytes:].decode("utf-8", errors="ignore")
    else:
        tail = text
    non_empty = [line for line in tail.splitlines() if line.strip()]
    return "\n".join(non_empty[-max_lines:])


def _trailing_exit_zero_window(text: str) -> str:
    """Return a short trailing slice of output for exit-code-0 usage-limit checks."""
    return _trailing_output_window(
        text,
        max_bytes=EXIT_ZERO_SCAN_BYTES,
        max_lines=EXIT_ZERO_SCAN_LINES,
    )


def _trailing_usage_limit_window(text: str) -> str:
    """Return a bounded trailing slice of output for non-zero usage-limit checks."""
    return _trailing_output_window(
        text,
        max_bytes=USAGE_LIMIT_TAIL_BYTES,
        max_lines=USAGE_LIMIT_TAIL_LINES,
    )


def _parse_timezone(name: str | None, default_tz: tzinfo | None) -> tzinfo | None | object:
    if name is None:
        return default_tz
    cleaned = name.strip()
    if not cleaned:
        return _INVALID_TZ
    upper = cleaned.upper()
    if upper in _TZ_ABBREVS:
        return _TZ_ABBREVS[upper]
    offset_match = _UTC_OFFSET_RE.match(cleaned)
    if offset_match:
        sign = 1 if offset_match.group(1) == "+" else -1
        hours = int(offset_match.group(2))
        minutes = int(offset_match.group(3) or "0")
        if hours <= 23 and minutes < 60:
            return timezone(timedelta(hours=sign * hours, minutes=sign * minutes))
        return _INVALID_TZ
    try:
        return ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, ValueError, KeyError, OSError):
        return _INVALID_TZ


def _parse_iso8601(token: str) -> datetime | None:
    normalized = token.strip()
    if normalized.endswith(("Z", "z")):
        normalized = normalized[:-1] + "+00:00"
    elif re.search(r"[+-]\d{4}$", normalized):
        normalized = normalized[:-2] + ":" + normalized[-2:]
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def parse_reset_wait_seconds(
    text: str,
    *,
    now: datetime | None = None,
    default_tz: tzinfo | None = None,
    safety_pad_seconds: float = DEFAULT_RESET_SAFETY_PAD_SECONDS,
    max_wait_seconds: float = DEFAULT_MAX_RESET_WAIT_SECONDS,
    limit_patterns: Sequence[str | re.Pattern[str]] = DEFAULT_LIMIT_PATTERNS,
) -> float | None:
    """Parse an explicit reset time from output and return sleep seconds, or None.

    Supports four formats in priority order:
    1. Pipe-delimited Unix epoch (e.g. ``...|1766078400``)
    2. ISO-8601 timestamp with timezone (e.g. ``2026-12-18T18:00:00Z``)
    3. Relative duration (e.g. ``resets in 2h 15m``, ``try again in 45m``)
    4. Wall-clock time with optional TZ (e.g. ``resets 4pm (UTC)``), defaulting
       to ``default_tz`` (or the system local timezone when ``default_tz`` is
       omitted), evaluating UTC instants across DST folds and rolling forward
       to the next day when earlier than ``now``.
    """
    if not text:
        return None

    scan_text = _extract_reset_window(text, patterns=limit_patterns)

    if now is None:
        ref = datetime.now().astimezone()
    elif now.tzinfo is None:
        ref = now.replace(tzinfo=default_tz) if default_tz is not None else now.astimezone()
    else:
        ref = now
    ref_utc = ref.astimezone(timezone.utc)
    ref_epoch = ref_utc.timestamp()
    # Keep None to represent OS local timezone so candidate dates/times apply
    # full local DST rules at the candidate instant rather than freezing ref's offset.
    fallback_tz: tzinfo | None = default_tz

    # 1. Pipe-delimited Unix epoch (seconds or milliseconds)
    for match in _PIPE_EPOCH_RE.finditer(scan_text):
        raw = match.group(1)
        epoch = int(raw) / 1000.0 if len(raw) == 13 else float(int(raw))
        delta = epoch - ref_epoch
        if 0 <= delta <= max_wait_seconds:
            return delta + safety_pad_seconds

    # 2. ISO-8601 timestamp
    for match in _ISO8601_RE.finditer(scan_text):
        dt = _parse_iso8601(match.group(1))
        if dt is None:
            continue
        delta = (dt.astimezone(timezone.utc) - ref_utc).total_seconds()
        if 0 <= delta <= max_wait_seconds:
            return delta + safety_pad_seconds

    # 3. Relative duration
    for match in _RELATIVE_PREFIX_RE.finditer(scan_text):
        total = 0.0
        for tok in _DURATION_TOKEN_RE.finditer(match.group(1)):
            val = float(tok.group(1))
            unit = tok.group(2).lower()
            if unit.startswith("d"):
                total += val * 86400.0
            elif unit.startswith("h"):
                total += val * 3600.0
            elif unit.startswith("m"):
                total += val * 60.0
            elif unit.startswith("s"):
                total += val
        if 0 < total <= max_wait_seconds:
            return total + safety_pad_seconds

    # 4. Wall-clock time with optional timezone (PEP 495 DST-safe + midnight roll)
    for match in _WALL_CLOCK_RE.finditer(scan_text):
        if match.group("h12") is not None:
            hour = int(match.group("h12"))
            minute = int(match.group("m12") or "0")
            ampm = match.group("ampm").lower()
            if not (1 <= hour <= 12) or not (0 <= minute <= 59):
                continue
            if ampm == "am":
                hour = 0 if hour == 12 else hour
            else:
                hour = 12 if hour == 12 else hour + 12
        else:
            hour = int(match.group("h24"))
            minute = int(match.group("m24"))
            if not (0 <= hour <= 23) or not (0 <= minute <= 59):
                continue

        tz_token = match.group("tz_paren") if match.group("tz_paren") is not None else match.group("tz_bare")
        parsed_tz = _parse_timezone(tz_token, fallback_tz)
        if parsed_tz is _INVALID_TZ:
            # Explicit parenthesized TZ was invalid -> skip; bare non-TZ word -> default TZ.
            if match.group("tz_paren") is not None:
                continue
            tz: tzinfo | None = fallback_tz
        else:
            tz = parsed_tz  # type: ignore[assignment]

        now_local = ref_utc.astimezone(tz)
        d = now_local.date()
        future_utc: list[datetime] = []
        for cand_date in (d, d + timedelta(days=1)):
            for fold in (0, 1):
                cand = datetime(
                    cand_date.year,
                    cand_date.month,
                    cand_date.day,
                    hour,
                    minute,
                    0,
                    tzinfo=tz,
                    fold=fold,
                )
                cand_utc = cand.astimezone(timezone.utc)
                if cand_utc > ref_utc:
                    future_utc.append(cand_utc)
        if not future_utc:
            continue
        best_utc = min(future_utc)
        delta = (best_utc - ref_utc).total_seconds()
        if 0 <= delta <= max_wait_seconds:
            return delta + safety_pad_seconds

    return None


def compute_backoff_seconds(
    consecutive_hits: int,
    *,
    initial_seconds: float = DEFAULT_BACKOFF_INITIAL_SECONDS,
    max_seconds: float = DEFAULT_BACKOFF_MAX_SECONDS,
) -> float:
    """Return capped exponential backoff for the Nth consecutive usage-limit hit (1-based)."""
    if consecutive_hits <= 1:
        return min(initial_seconds, max_seconds)
    shift = min(consecutive_hits - 1, 60)
    return min(initial_seconds * (2**shift), max_seconds)


def _safe_resolve(path: Path) -> Path | None:
    try:
        return path.resolve()
    except (OSError, RuntimeError):
        return None


def _run_git(workdir: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", "--no-optional-locks", "-C", str(workdir), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _parse_porcelain_z(output: str) -> list[tuple[str, str]]:
    """Parse ``git status --porcelain=v1 -z`` into ``(record_key, rel_path)`` pairs.

    Preserves unescaped paths (spaces, quotes, non-ASCII UTF-8) and consumes the
    second NUL-delimited ``old_path`` token for rename (``R``) and copy (``C``)
    entries.
    """
    entries: list[tuple[str, str]] = []
    tokens = output.split("\0")
    idx = 0
    total = len(tokens)
    while idx < total:
        tok = tokens[idx]
        idx += 1
        if len(tok) < 4:
            continue
        xy = tok[:2]
        rel_path = tok[3:]
        if "R" in xy or "C" in xy:
            old_path = tokens[idx] if idx < total else ""
            idx += 1
            record_key = f"{xy} {rel_path}\0{old_path}"
        else:
            record_key = tok
        entries.append((record_key, rel_path))
    return entries


def _stat_path_into(path: Path, ignore_resolved: set[Path]) -> tuple[int, int, int]:
    """Return (file_count, max_mtime_ns, total_size) for a file or directory."""
    resolved = _safe_resolve(path)
    if resolved is not None and resolved in ignore_resolved:
        return (0, 0, 0)
    try:
        st = os.lstat(path)
    except OSError:
        return (0, 0, 0)
    if not path.is_dir() or path.is_symlink():
        return (1, st.st_mtime_ns, st.st_size)

    count = 1
    max_mtime = st.st_mtime_ns
    total_size = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d != ".git"]
        root_p = Path(root)
        for name in files:
            fp = root_p / name
            fp_resolved = _safe_resolve(fp)
            if fp_resolved is not None and fp_resolved in ignore_resolved:
                continue
            try:
                fst = os.lstat(fp)
            except OSError:
                continue
            count += 1
            if fst.st_mtime_ns > max_mtime:
                max_mtime = fst.st_mtime_ns
            total_size += fst.st_size
            if count >= MAX_FALLBACK_SCAN_ENTRIES:
                return (count, max_mtime, total_size)
    return (count, max_mtime, total_size)


def snapshot_workdir(
    workdir: Path,
    *,
    ignore_paths: Collection[Path] = (),
) -> WorkdirSnapshot:
    """Take a lightweight snapshot of working-tree state for hang detection.

    In a git repository, runs git with ``--no-optional-locks`` and combines
    HEAD SHA + NUL-delimited ``git status --porcelain=v1 -uall -z`` +
    mtimes/sizes of changed/untracked files (resolved against ``--show-toplevel``
    so subdirectories work accurately). Outside git or on git timeout/error,
    falls back to a bounded directory mtime/size scan.
    """
    ignore_resolved: set[Path] = set()
    for p in ignore_paths:
        resolved = _safe_resolve(p)
        if resolved is not None:
            ignore_resolved.add(resolved)

    inside = _run_git(workdir, "rev-parse", "--is-inside-work-tree")
    if inside is not None and inside.returncode == 0 and inside.stdout.strip() == "true":
        toplevel_proc = _run_git(workdir, "rev-parse", "--show-toplevel")
        head_proc = _run_git(workdir, "rev-parse", "HEAD") if toplevel_proc is not None else None
        status_proc = (
            _run_git(workdir, "status", "--porcelain=v1", "-uall", "-z")
            if head_proc is not None
            else None
        )

        if toplevel_proc is not None and head_proc is not None and status_proc is not None:
            repo_root = (
                Path(toplevel_proc.stdout.strip())
                if toplevel_proc.returncode == 0 and toplevel_proc.stdout.strip()
                else workdir
            )
            head_sha = head_proc.stdout.strip() if head_proc.returncode == 0 else ""

            filtered_lines: list[str] = []
            file_count = 0
            max_mtime = 0
            total_size = 0
            if status_proc.returncode == 0:
                for record_key, rel in _parse_porcelain_z(status_proc.stdout):
                    full = repo_root / rel
                    full_resolved = _safe_resolve(full)
                    if full_resolved is not None and full_resolved in ignore_resolved:
                        continue
                    filtered_lines.append(record_key)
                    c, m, s = _stat_path_into(full, ignore_resolved)
                    file_count += c
                    if m > max_mtime:
                        max_mtime = m
                    total_size += s

            return WorkdirSnapshot(
                is_git=True,
                head_sha=head_sha,
                status_lines=tuple(filtered_lines),
                file_count=file_count,
                max_mtime_ns=max_mtime,
                total_size=total_size,
            )

    # Non-git (or git timeout/error) fallback: bounded walk of workdir
    count, max_mtime, total_size = _stat_path_into(workdir, ignore_resolved)
    return WorkdirSnapshot(
        is_git=False,
        head_sha="",
        status_lines=(),
        file_count=count,
        max_mtime_ns=max_mtime,
        total_size=total_size,
    )


def _normalize_exit_code(returncode: int) -> int:
    """Convert POSIX negative signal return codes (``-sig``) to ``128 + sig``."""
    if returncode < 0:
        return 128 + (-returncode)
    return returncode


def _reap_process(proc: subprocess.Popen[bytes]) -> None:
    try:
        proc.wait(timeout=5.0)
    except subprocess.TimeoutExpired:
        pass


def _child_exited_no_reap(proc: subprocess.Popen[bytes]) -> bool:
    """Return True if ``proc`` has exited, without reaping it when ``os.waitid`` exists.

    Using ``WEXITED | WNOWAIT | WNOHANG`` leaves an exited session leader as a
    zombie so its PID and PGID stay pinned in the kernel while
    ``terminate_process_group()`` signals any surviving grandchildren and then
    reaps ``proc``. Falls back to ``proc.poll() is not None`` on platforms where
    CPython does not expose ``os.waitid`` (such as macOS).
    """
    if proc.returncode is not None:
        return True
    waitid = getattr(os, "waitid", None)
    p_pid = getattr(os, "P_PID", None)
    wexited = getattr(os, "WEXITED", None)
    wnowait = getattr(os, "WNOWAIT", None)
    wnohang = getattr(os, "WNOHANG", None)
    if None not in (waitid, p_pid, wexited, wnowait, wnohang):
        try:
            info = waitid(p_pid, proc.pid, wexited | wnowait | wnohang)
            return info is not None
        except OSError:
            return proc.poll() is not None
    return proc.poll() is not None


def terminate_process_group(
    proc: subprocess.Popen[bytes],
    *,
    grace_seconds: float,
    poll_interval: float = 0.02,
    monotonic_fn: Callable[[], float] = time.monotonic,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> bool:
    """Send SIGTERM to child's process group, escalating to SIGKILL after grace.

    Always signals the full process group even if the session leader has
    already exited (catching surviving grandchildren), reaps ``proc``, and
    guarantees ``SIGKILL`` escalation even if a second signal interrupts the
    grace wait.

    Returns True if SIGKILL was required, False if the group exited cleanly
    before grace elapsed (or was already gone).
    """
    pgid = proc.pid
    interrupted: BaseException | None = None
    needs_sigkill = False
    group_gone = False

    try:
        if proc.returncode is None:
            try:
                pgid = os.getpgid(proc.pid)
            except ProcessLookupError:
                # Leader already exited; since child started a new session,
                # pgid == proc.pid still addresses any surviving descendants.
                pgid = proc.pid

        try:
            os.killpg(pgid, signal.SIGTERM)
        except ProcessLookupError:
            group_gone = True
        except PermissionError:
            # macOS raises EPERM on killpg when only a zombie leader remains.
            # Reap leader if exited and retry once in case live members exist.
            proc.poll()
            try:
                os.killpg(pgid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                group_gone = True

        if not group_gone:
            deadline = monotonic_fn() + grace_seconds
            while True:
                proc.poll()
                try:
                    os.killpg(pgid, 0)
                except ProcessLookupError:
                    break
                except PermissionError:
                    proc.poll()
                    try:
                        os.killpg(pgid, 0)
                    except (ProcessLookupError, PermissionError):
                        break

                now = monotonic_fn()
                if now >= deadline:
                    needs_sigkill = True
                    break
                sleep_fn(min(poll_interval, max(0.0, deadline - now)))
    except BaseException as exc:
        if interrupted is None:
            interrupted = exc
        needs_sigkill = True
    finally:
        old_sigmask: set[int] | None = None
        has_sigmask = hasattr(signal, "pthread_sigmask") and bool(_CLEANUP_BLOCK_SIGNALS)
        sigkill_sent = False
        try:
            # Atomically block termination signals and guarantee SIGKILL delivery
            # even if a second/third signal arrives at any bytecode boundary.
            while True:
                try:
                    if has_sigmask and old_sigmask is None:
                        old_sigmask = signal.pthread_sigmask(
                            signal.SIG_BLOCK, _CLEANUP_BLOCK_SIGNALS
                        )
                    if needs_sigkill and not sigkill_sent:
                        try:
                            os.killpg(pgid, signal.SIGKILL)
                        except (ProcessLookupError, PermissionError):
                            pass
                        sigkill_sent = True
                    break
                except BaseException as exc:
                    if interrupted is None:
                        interrupted = exc
                    needs_sigkill = True

            try:
                _reap_process(proc)
            except BaseException as exc:
                if interrupted is None:
                    interrupted = exc
                if not sigkill_sent:
                    try:
                        os.killpg(pgid, signal.SIGKILL)
                    except (ProcessLookupError, PermissionError):
                        pass
                    sigkill_sent = True
                try:
                    proc.poll()
                except BaseException:
                    pass

            if needs_sigkill and interrupted is None:
                # Wait briefly for kernel teardown of SIGKILLed descendants.
                for _ in range(50):
                    proc.poll()
                    try:
                        os.killpg(pgid, 0)
                    except (ProcessLookupError, PermissionError):
                        break
                    sleep_fn(0.01)
        finally:
            if old_sigmask is not None:
                signal.pthread_sigmask(signal.SIG_SETMASK, old_sigmask)

    if interrupted is not None:
        raise interrupted
    return needs_sigkill


def append_log_entry(
    log_path: Path,
    *,
    now: datetime,
    event: str,
    reason: str,
    attempt: str,
    detail: str = "",
    **extra: object,
) -> str:
    """Append a single structured UTC log line to ``log_path`` and return it."""
    ts = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    parts = [f"{ts}", f"event={event}", f"reason={reason}", f"attempt={attempt}"]
    for key, val in extra.items():
        if val is not None:
            parts.append(f"{key}={val}")
    parts.append(f"detail={json.dumps(detail)}")
    line = " ".join(parts)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
        fh.flush()
    return line


def _write_stream(stream: BinaryIO, data: bytes) -> None:
    stream.write(data)
    flush = getattr(stream, "flush", None)
    if callable(flush):
        flush()


def _drain_pipes(
    selector: selectors.BaseSelector,
    tail: bytearray,
    tail_bytes: int,
    max_duration: float = 0.2,
) -> None:
    """Drain remaining buffered stdout/stderr using real wall-monotonic time.

    Always performs at least one non-blocking ``select(timeout=0)`` pass before
    checking the deadline so OS preemption or synthetic test clocks cannot drop
    already-buffered output.
    """
    deadline = time.monotonic() + max_duration
    first_pass = True
    while selector.get_map():
        if first_pass:
            first_pass = False
            timeout = 0.0
        else:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            timeout = min(0.05, remaining)
        events = selector.select(timeout=timeout)
        if not events:
            if timeout == 0.0:
                remaining = deadline - time.monotonic()
                if remaining > 0:
                    events = selector.select(timeout=min(0.05, remaining))
            if not events:
                break
        for key, _ in events:
            pipe, target = key.data
            try:
                chunk = os.read(key.fd, 4096)
            except BlockingIOError:
                continue
            except OSError:
                chunk = b""
            if not chunk:
                selector.unregister(key.fileobj)
                pipe.close()
                continue
            _write_stream(target, chunk)
            tail.extend(chunk)
            if len(tail) > tail_bytes * 2:
                del tail[: len(tail) - tail_bytes]


def run_single_attempt(
    cmd: Sequence[str],
    cfg: WatchdogConfig,
    *,
    stdout: BinaryIO | None = None,
    stderr: BinaryIO | None = None,
    monotonic_fn: Callable[[], float] = time.monotonic,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> AttemptResult:
    """Launch ``cmd`` in a new session, stream output, and enforce idle timeout."""
    out_stream = stdout if stdout is not None else sys.stdout.buffer
    err_stream = stderr if stderr is not None else sys.stderr.buffer
    ignore = (cfg.resolved_log_file,)

    last_snap = snapshot_workdir(cfg.workdir, ignore_paths=ignore)
    workdir_changed = False

    proc = subprocess.Popen(
        list(cmd),
        cwd=str(cfg.workdir),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    assert proc.stdout is not None and proc.stderr is not None

    selector = selectors.DefaultSelector()
    tail = bytearray()
    timed_out = False
    killed_with_sigkill = False
    group_cleaned = False
    first_exc: BaseException | None = None

    try:
        for pipe, target in ((proc.stdout, out_stream), (proc.stderr, err_stream)):
            os.set_blocking(pipe.fileno(), False)
            selector.register(pipe, selectors.EVENT_READ, (pipe, target))

        now_mono = monotonic_fn()
        last_activity = now_mono
        last_workdir_poll = now_mono
        effective_poll = min(cfg.poll_interval_seconds, max(0.02, cfg.idle_seconds / 4.0))

        while True:
            now_mono = monotonic_fn()
            proc_done = _child_exited_no_reap(proc)
            if proc_done:
                _drain_pipes(selector, tail, cfg.tail_bytes)
                try:
                    terminate_process_group(
                        proc,
                        grace_seconds=cfg.kill_grace_seconds,
                        monotonic_fn=monotonic_fn,
                        sleep_fn=sleep_fn,
                    )
                finally:
                    group_cleaned = True
                break

            idle_remaining = cfg.idle_seconds - (now_mono - last_activity)
            poll_remaining = effective_poll - (now_mono - last_workdir_poll)
            select_timeout = max(0.01, min(idle_remaining, max(0.01, poll_remaining)))

            events = selector.select(timeout=select_timeout)
            got_output = False
            for key, _ in events:
                pipe, target = key.data
                try:
                    chunk = os.read(key.fd, 4096)
                except BlockingIOError:
                    continue
                except OSError:
                    chunk = b""
                if not chunk:
                    selector.unregister(key.fileobj)
                    pipe.close()
                    continue
                got_output = True
                _write_stream(target, chunk)
                tail.extend(chunk)
                if len(tail) > cfg.tail_bytes * 2:
                    del tail[: len(tail) - cfg.tail_bytes]

            now_mono = monotonic_fn()
            if got_output:
                last_activity = now_mono

            if now_mono - last_workdir_poll >= effective_poll:
                last_workdir_poll = now_mono
                new_snap = snapshot_workdir(cfg.workdir, ignore_paths=ignore)
                if new_snap != last_snap:
                    last_snap = new_snap
                    workdir_changed = True
                    last_activity = now_mono

            if not _child_exited_no_reap(proc) and (now_mono - last_activity) >= cfg.idle_seconds:
                # Re-check working tree once right before declaring a hang.
                new_snap = snapshot_workdir(cfg.workdir, ignore_paths=ignore)
                if new_snap != last_snap:
                    last_snap = new_snap
                    workdir_changed = True
                    last_activity = monotonic_fn()
                    continue

                timed_out = True
                try:
                    killed_with_sigkill = terminate_process_group(
                        proc,
                        grace_seconds=cfg.kill_grace_seconds,
                        monotonic_fn=monotonic_fn,
                        sleep_fn=sleep_fn,
                    )
                finally:
                    group_cleaned = True
                _drain_pipes(selector, tail, cfg.tail_bytes)
                break

        # Final snapshot check so short-lived commands that edited files are tracked.
        final_snap = snapshot_workdir(cfg.workdir, ignore_paths=ignore)
        if final_snap != last_snap:
            workdir_changed = True

    except BaseException as exc:
        first_exc = exc
        raise
    finally:
        try:
            if not group_cleaned:
                try:
                    terminate_process_group(
                        proc,
                        grace_seconds=cfg.kill_grace_seconds,
                        monotonic_fn=monotonic_fn,
                        sleep_fn=sleep_fn,
                    )
                except BaseException:
                    # Preserve the first signal's exception/exit code if a
                    # second signal interrupted the grace wait during cleanup.
                    if first_exc is None:
                        raise
        finally:
            for key in list(selector.get_map().values()):
                pipe, _ = key.data
                try:
                    selector.unregister(key.fileobj)
                except KeyError:
                    pass
                try:
                    pipe.close()
                except OSError:
                    pass
            selector.close()
            for pipe in (proc.stdout, proc.stderr):
                try:
                    if not pipe.closed:
                        pipe.close()
                except OSError:
                    pass

    returncode = proc.returncode if proc.returncode is not None else -signal.SIGKILL
    tail_slice = bytes(tail[-cfg.tail_bytes :])
    return AttemptResult(
        returncode=returncode,
        timed_out=timed_out,
        killed_with_sigkill=killed_with_sigkill,
        tail_text=tail_slice.decode("utf-8", errors="replace"),
        workdir_changed=workdir_changed,
    )


def run_watchdog(
    cfg: WatchdogConfig,
    *,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], datetime] = _now_utc,
    monotonic_fn: Callable[[], float] = time.monotonic,
    stdout: BinaryIO | None = None,
    stderr: BinaryIO | None = None,
) -> int:
    """Supervise the configured command until clean exit or retry exhaustion."""
    log_path = cfg.resolved_log_file
    compiled_patterns = [re.compile(p, re.IGNORECASE) for p in cfg.limit_regexes]
    using_default_patterns = cfg.limit_regexes == list(DEFAULT_LIMIT_PATTERNS)
    exit_zero_patterns = (
        [re.compile(p, re.IGNORECASE) for p in DEFAULT_EXIT_ZERO_LIMIT_PATTERNS]
        if using_default_patterns
        else compiled_patterns
    )

    current_cmd = list(cfg.cmd)
    restarts_used = 0
    limit_retries_used = 0
    consecutive_limit_hits = 0

    while True:
        result = run_single_attempt(
            current_cmd,
            cfg,
            stdout=stdout,
            stderr=stderr,
            monotonic_fn=monotonic_fn,
        )
        now = clock_fn()

        # 1. Hang detected
        if result.timed_out:
            consecutive_limit_hits = 0
            sig_label = "sigkill" if result.killed_with_sigkill else "sigterm"
            if restarts_used >= cfg.max_restarts:
                append_log_entry(
                    log_path,
                    now=now,
                    event="abort",
                    reason="hang",
                    attempt=f"{restarts_used}/{cfg.max_restarts}",
                    detail=f"idle timeout {cfg.idle_seconds}s; signal={sig_label}; max restarts reached",
                )
                return _normalize_exit_code(result.returncode) if result.returncode != 0 else 124

            restarts_used += 1
            append_log_entry(
                log_path,
                now=now,
                event="restart",
                reason="hang",
                attempt=f"{restarts_used}/{cfg.max_restarts}",
                detail=f"idle timeout {cfg.idle_seconds}s; signal={sig_label}",
            )
            current_cmd = cfg.effective_resume_cmd
            continue

        # 2. Usage-limit detected (independent of exit code; scan only a
        #    bounded trailing output window so earlier docs/test/diff output
        #    cannot misclassify crashes or clean exits as usage limits).
        if result.returncode == 0:
            scan_text = _trailing_exit_zero_window(result.tail_text)
            active_patterns = exit_zero_patterns
        else:
            scan_text = _trailing_usage_limit_window(result.tail_text)
            active_patterns = compiled_patterns

        limit_match = detect_usage_limit(scan_text, patterns=active_patterns)
        if limit_match is not None:
            if result.workdir_changed:
                consecutive_limit_hits = 0
            consecutive_limit_hits += 1

            parsed_wait = parse_reset_wait_seconds(
                scan_text,
                now=now,
                default_tz=cfg.resolved_tz,
                safety_pad_seconds=cfg.reset_safety_pad_seconds,
                limit_patterns=active_patterns,
            )
            if parsed_wait is not None:
                sleep_seconds = parsed_wait
                source = "parsed-reset"
            else:
                sleep_seconds = compute_backoff_seconds(
                    consecutive_limit_hits,
                    initial_seconds=cfg.backoff_initial_seconds,
                    max_seconds=cfg.backoff_max_seconds,
                )
                source = f"backoff-hit-{consecutive_limit_hits}"

            if limit_retries_used >= cfg.max_limit_retries:
                append_log_entry(
                    log_path,
                    now=now,
                    event="abort",
                    reason="usage-limit",
                    attempt=f"{limit_retries_used}/{cfg.max_limit_retries}",
                    sleep_seconds=int(round(sleep_seconds)),
                    detail=f"max limit retries reached; match={limit_match}",
                )
                return _normalize_exit_code(result.returncode) if result.returncode != 0 else 75

            limit_retries_used += 1
            append_log_entry(
                log_path,
                now=now,
                event="restart",
                reason="usage-limit",
                attempt=f"{limit_retries_used}/{cfg.max_limit_retries}",
                sleep_seconds=int(round(sleep_seconds)),
                detail=f"source={source}; match={limit_match}",
            )
            sleep_fn(sleep_seconds)
            current_cmd = cfg.effective_resume_cmd
            continue

        # 3. Clean exit
        if result.returncode == 0:
            return 0

        # 4. Non-zero crash exit (map negative signal return codes to 128 + signal)
        exit_code = _normalize_exit_code(result.returncode)
        consecutive_limit_hits = 0
        if restarts_used >= cfg.max_restarts:
            append_log_entry(
                log_path,
                now=now,
                event="abort",
                reason="crash",
                attempt=f"{restarts_used}/{cfg.max_restarts}",
                exit_code=exit_code,
                detail=f"child exited with code {exit_code}; max restarts reached",
            )
            return exit_code

        restarts_used += 1
        append_log_entry(
            log_path,
            now=now,
            event="restart",
            reason="crash",
            attempt=f"{restarts_used}/{cfg.max_restarts}",
            exit_code=exit_code,
            detail=f"child exited with code {exit_code}",
        )
        current_cmd = cfg.effective_resume_cmd


def load_config_file(path: Path) -> dict[str, object]:
    """Load and validate a JSON watchdog configuration file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"config file {path} must contain a JSON object")
    unknown = set(data.keys()) - _CONFIG_ALLOWED_KEYS
    if unknown:
        raise ValueError(f"unknown config keys in {path}: {', '.join(sorted(unknown))}")
    return data


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent_watchdog.py",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            "Supervise a CLI command with hang detection, process-group cleanup, "
            "usage-limit reset scheduling, and restart logging."
        ),
        epilog=(
            "Buffering note for `claude -p`:\n"
            "  In plain-text mode, `claude -p` buffers stdout until completion, so silent\n"
            "  phases longer than --idle will be killed as hung unless you pass\n"
            "  `--output-format stream-json --verbose` (or raise --idle above the longest\n"
            "  expected silent phase)."
        ),
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional JSON config file (CLI flags override config values).",
    )
    parser.add_argument(
        "--cmd",
        default=None,
        help="Initial command string (alternative to positional args after `--`).",
    )
    parser.add_argument(
        "--resume-cmd",
        default=None,
        help="Command string used on restart (defaults to initial command).",
    )
    parser.add_argument(
        "--limit-regex",
        "--limit-pattern",
        action="append",
        dest="limit_regexes",
        default=None,
        help="Repeatable regex matching usage/rate-limit output (overrides defaults).",
    )
    parser.add_argument(
        "--tz",
        default=None,
        help=(
            "Default IANA timezone (e.g. America/Chicago, UTC) for reset times "
            "without an explicit timezone (default: system local timezone)."
        ),
    )
    parser.add_argument(
        "--idle",
        type=float,
        default=None,
        help=f"Idle timeout in minutes before declaring a hang (default: {DEFAULT_IDLE_MINUTES:g}).",
    )
    parser.add_argument(
        "--idle-seconds",
        type=float,
        default=None,
        help="Idle timeout in seconds (overrides --idle; useful for fast testing).",
    )
    parser.add_argument(
        "--max-restarts",
        type=int,
        default=None,
        help=f"Maximum crash/hang restarts (default: {DEFAULT_MAX_RESTARTS}).",
    )
    parser.add_argument(
        "--max-limit-retries",
        type=int,
        default=None,
        help=f"Maximum usage-limit sleep+resume cycles (default: {DEFAULT_MAX_LIMIT_RETRIES}).",
    )
    parser.add_argument(
        "--backoff-initial-seconds",
        type=float,
        default=None,
        help=f"Initial exponential backoff in seconds when reset time cannot be parsed (default: {int(DEFAULT_BACKOFF_INITIAL_SECONDS)}).",
    )
    parser.add_argument(
        "--backoff-max-seconds",
        type=float,
        default=None,
        help=f"Maximum exponential backoff cap in seconds (default: {int(DEFAULT_BACKOFF_MAX_SECONDS)}).",
    )
    parser.add_argument(
        "--reset-safety-pad-seconds",
        type=float,
        default=None,
        help=f"Extra seconds added after an explicit parsed reset timestamp (default: {int(DEFAULT_RESET_SAFETY_PAD_SECONDS)}).",
    )
    parser.add_argument(
        "--kill-grace-seconds",
        type=float,
        default=None,
        help=(
            "Seconds after SIGTERM before SIGKILL when cleaning up a child process group "
            f"(default: {int(DEFAULT_KILL_GRACE_SECONDS)})."
        ),
    )
    parser.add_argument(
        "--poll-interval-seconds",
        type=float,
        default=None,
        help=f"Working-tree poll interval in seconds (default: {DEFAULT_POLL_INTERVAL_SECONDS:g}).",
    )
    parser.add_argument(
        "--workdir",
        type=Path,
        default=None,
        help="Working directory to run the command in and monitor for progress (default: `.`).",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=None,
        help="Restart log path; relative paths resolve under --workdir (default: `.agent-watchdog.log`).",
    )
    parser.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        help="Initial command after `--` (alternative to --cmd).",
    )
    return parser


def resolve_config(argv: Sequence[str]) -> WatchdogConfig:
    """Parse CLI arguments and optional JSON config into a WatchdogConfig."""
    parser = build_arg_parser()
    args = parser.parse_args(list(argv))

    file_cfg: dict[str, object] = {}
    if args.config is not None:
        file_cfg = load_config_file(args.config)

    positional = list(args.command)
    if positional and positional[0] == "--":
        positional = positional[1:]

    if args.cmd is not None and positional:
        parser.error("specify either --cmd or a positional command after `--`, not both")

    if args.cmd is not None:
        cmd = _normalize_command(args.cmd, "--cmd")
    elif positional:
        cmd = positional
    elif "cmd" in file_cfg:
        cmd = _normalize_command(file_cfg["cmd"], "cmd")
    else:
        parser.error("a command is required via --cmd, positional args after `--`, or --config")

    if args.resume_cmd is not None:
        resume_cmd: list[str] | None = _normalize_command(args.resume_cmd, "--resume-cmd")
    elif file_cfg.get("resume_cmd") is not None:
        resume_cmd = _normalize_command(file_cfg["resume_cmd"], "resume_cmd")
    else:
        resume_cmd = None

    if args.limit_regexes is not None:
        limit_regexes = list(args.limit_regexes)
    elif "limit_regexes" in file_cfg:
        raw_regexes = file_cfg["limit_regexes"]
        if not isinstance(raw_regexes, list) or not all(isinstance(r, str) for r in raw_regexes):
            raise ValueError("limit_regexes in config must be a list of strings")
        limit_regexes = list(raw_regexes)
    else:
        limit_regexes = list(DEFAULT_LIMIT_PATTERNS)

    # Idle precedence: CLI --idle-seconds > CLI --idle > config idle_seconds > config idle_minutes/idle > default
    if args.idle_seconds is not None:
        idle_seconds = float(args.idle_seconds)
    elif args.idle is not None:
        idle_seconds = float(args.idle) * 60.0
    elif "idle_seconds" in file_cfg:
        idle_seconds = float(file_cfg["idle_seconds"])  # type: ignore[arg-type]
    elif "idle_minutes" in file_cfg:
        idle_seconds = float(file_cfg["idle_minutes"]) * 60.0  # type: ignore[arg-type]
    elif "idle" in file_cfg:
        idle_seconds = float(file_cfg["idle"]) * 60.0  # type: ignore[arg-type]
    else:
        idle_seconds = DEFAULT_IDLE_MINUTES * 60.0

    def _pick_int(cli_val: int | None, key: str, default: int) -> int:
        if cli_val is not None:
            return cli_val
        if key in file_cfg:
            return int(file_cfg[key])  # type: ignore[arg-type]
        return default

    def _pick_float(cli_val: float | None, key: str, default: float) -> float:
        if cli_val is not None:
            return cli_val
        if key in file_cfg:
            return float(file_cfg[key])  # type: ignore[arg-type]
        return default

    if args.tz is not None:
        tz_name: str | None = args.tz
    elif file_cfg.get("tz") is not None:
        raw_tz = file_cfg["tz"]
        if not isinstance(raw_tz, str):
            raise ValueError("tz in config must be a string")
        tz_name = raw_tz
    else:
        tz_name = None

    workdir = (
        args.workdir
        if args.workdir is not None
        else Path(str(file_cfg["workdir"]))
        if "workdir" in file_cfg
        else Path(".")
    )
    raw_log_file = (
        args.log_file
        if args.log_file is not None
        else Path(str(file_cfg["log_file"]))
        if "log_file" in file_cfg
        else Path(".agent-watchdog.log")
    )

    return WatchdogConfig(
        cmd=cmd,
        resume_cmd=resume_cmd,
        limit_regexes=limit_regexes,
        idle_seconds=idle_seconds,
        max_restarts=_pick_int(args.max_restarts, "max_restarts", DEFAULT_MAX_RESTARTS),
        max_limit_retries=_pick_int(
            args.max_limit_retries, "max_limit_retries", DEFAULT_MAX_LIMIT_RETRIES
        ),
        backoff_initial_seconds=_pick_float(
            args.backoff_initial_seconds,
            "backoff_initial_seconds",
            DEFAULT_BACKOFF_INITIAL_SECONDS,
        ),
        backoff_max_seconds=_pick_float(
            args.backoff_max_seconds,
            "backoff_max_seconds",
            DEFAULT_BACKOFF_MAX_SECONDS,
        ),
        reset_safety_pad_seconds=_pick_float(
            args.reset_safety_pad_seconds,
            "reset_safety_pad_seconds",
            DEFAULT_RESET_SAFETY_PAD_SECONDS,
        ),
        kill_grace_seconds=_pick_float(
            args.kill_grace_seconds,
            "kill_grace_seconds",
            DEFAULT_KILL_GRACE_SECONDS,
        ),
        poll_interval_seconds=_pick_float(
            args.poll_interval_seconds,
            "poll_interval_seconds",
            DEFAULT_POLL_INTERVAL_SECONDS,
        ),
        tail_bytes=_pick_int(None, "tail_bytes", DEFAULT_TAIL_BYTES),
        tz=tz_name,
        workdir=workdir,
        log_file=raw_log_file,
    )


def main(argv: Sequence[str] | None = None) -> int:
    try:
        cfg = resolve_config(sys.argv[1:] if argv is None else argv)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"agent_watchdog: {exc}", file=sys.stderr)
        return 2

    def _handle_termination_signal(signum: int, _frame: object) -> None:
        raise SystemExit(128 + signum)

    prev_handlers: dict[int, object] = {}
    sighup = getattr(signal, "SIGHUP", None)
    try:
        for sig_name in _TERMINATION_SIGNAL_NAMES:
            sig = getattr(signal, sig_name, None)
            if sig is None:
                continue
            current = signal.getsignal(sig)
            if sig == sighup and current == signal.SIG_IGN:
                # Preserve nohup / parent-ignored SIGHUP semantics.
                continue
            prev_handlers[sig] = current
            signal.signal(sig, _handle_termination_signal)
        return run_watchdog(cfg)
    except KeyboardInterrupt:
        return 128 + int(signal.SIGINT)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1
    finally:
        for sig, prev in prev_handlers.items():
            signal.signal(sig, prev)  # type: ignore[arg-type]


if __name__ == "__main__":
    raise SystemExit(main())
