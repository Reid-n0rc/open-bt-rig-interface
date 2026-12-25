#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Generate and validate a deterministic CycloneDX 1.5 firmware SBOM (REQ-REG-017).

Reads firmware-scoped third-party components from THIRD_PARTY.md ("Release
notices" and "Currently included" tables), cross-checks pinned ESP Component
Registry packages against firmware/platform/esp-idf/main/idf_component.yml
(and optionally an ESP-IDF build's managed_components directory), verifies
SPDX license IDs against LICENSES/<ID>.txt, and emits a deterministic
CycloneDX 1.5 JSON document.

  make_sbom.py --check                                 # validate inputs & schema
  make_sbom.py --release fw-v1.0.0 -o build/sbom.json  # write CycloneDX 1.5 JSON
  make_sbom.py --managed-components path/to/managed_components --check

Python standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
IDF_COMPONENT_REL = Path("firmware") / "platform" / "esp-idf" / "main" / "idf_component.yml"

LEDGER_SECTION = "Currently included"
NOTICES_SECTION = "Release notices"
SCOPES = ("firmware", "hardware")
REQUIRED = ("Component", "Version", "Scope", "License", "Copyright", "Ledger entry")
BLANK = {"", "-", "—", "–", "n/a", "none"}

SPDX_ID = re.compile(r"^(LicenseRef-)?[A-Za-z0-9][A-Za-z0-9.+-]*$")
REGISTRY_PKG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
PKG_TOKEN_RE = re.compile(r"^[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?$")
EXACT_VER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]*$")
URL_RE = re.compile(r"https?://[^\s,)>\]\"']+")
FULL_SHA_RE = re.compile(r"\b[0-9a-f]{40}\b", re.IGNORECASE)
SHORT_OR_FULL_SHA_RE = re.compile(r"\b([0-9a-f]{7,40})\b", re.IGNORECASE)
VERSION_TAG_RE = re.compile(r"\b([vV]?\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)\b")
CONCRETE_SEMVER_RE = re.compile(r"^[vV]?(\d+\.\d+\.\d+)$")

SCHEMA_URL = "http://cyclonedx.org/schema/bom-1.5.schema.json"
BOM_FORMAT = "CycloneDX"
SPEC_VERSION = "1.5"
TOOL_NAME = "open-bt-rig-interface make_sbom.py"
TOOL_VERSION = "1.0.0"
ROOT_BOM_REF = "open-bt-rig-interface-firmware"
ROOT_COMPONENT_NAME = "open-bt-rig-interface-firmware"
ROOT_AUTHOR = "Reid Crowe, N0RC"
ROOT_LICENSE_ID = "PolyForm-Noncommercial-1.0.0"

VALID_CDX_TYPES = frozenset({
    "application",
    "framework",
    "library",
    "container",
    "platform",
    "device",
    "device-driver",
    "firmware",
    "file",
    "machine-learning-model",
    "data",
    "operating-system",
})


class SbomError(Exception):
    """Input file is missing, unreadable, or malformed."""


@dataclass
class NoticeRow:
    name: str
    version: str
    scopes: list[str]
    license: str
    copyright: list[str]
    notice_file: str | None
    ledger_entry: str
    raw: dict[str, str]


# --- Markdown & SPDX helpers --------------------------------------------------

def _split_row(line: str) -> list[str]:
    body = line.strip()
    body = body[1:] if body.startswith("|") else body
    body = body[:-1] if body.endswith("|") and not body.endswith("\\|") else body
    cells = re.split(r"(?<!\\)\|", body)
    return [c.strip().replace("\\|", "|") for c in cells]


def parse_tables(markdown: str) -> dict[str, list[dict[str, str]]]:
    """{"## heading": rows of the first table under it}, each row {column: cell}."""
    tables: dict[str, list[dict[str, str]]] = {}
    heading = None
    lines = markdown.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("## "):
            heading = line[3:].strip()
        elif (
            heading
            and heading not in tables
            and line.lstrip().startswith("|")
            and i + 1 < len(lines)
            and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1])
        ):
            header = _split_row(line)
            rows = []
            i += 2
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                cells = _split_row(lines[i])
                cells += [""] * (len(header) - len(cells))
                rows.append(dict(zip(header, cells)))
                i += 1
            tables[heading] = rows
            continue
        i += 1
    return tables


def strip_md(text: str) -> str:
    """Plain text from a table cell: links become their text, no code or emphasis marks."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = text.replace("`", "")
    text = re.sub(r"(\*\*|__)(.*?)\1", r"\2", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def ledger_key(name: str) -> str:
    """The key a notice row uses for a "Currently included" row: its name up to a colon."""
    return strip_md(name).split(":", 1)[0].strip()


def _blank(cell: str) -> bool:
    return strip_md(cell).lower() in BLANK


def license_ids(expression: str) -> list[str]:
    """The license IDs of an SPDX expression, in order."""
    tokens = expression.replace("(", " ").replace(")", " ").split()
    return [t for t in tokens if t not in ("AND", "OR", "WITH")]


def valid_expression(expression: str) -> bool:
    """IDs joined by AND/OR/WITH with balanced parentheses."""
    depth = 0
    for ch in expression:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return False
    if depth != 0:
        return False
    tokens = expression.replace("(", " ").replace(")", " ").split()
    return bool(tokens) and len(tokens) % 2 == 1 and all(
        (t in ("AND", "OR", "WITH")) == (i % 2 == 1) for i, t in enumerate(tokens)
    )


def distributed_scopes(used_in: str) -> set[str]:
    """Which release kinds ship a "Currently included" row, from its "Used in" cell."""
    text = strip_md(used_in).lower()
    scopes: set[str] = set()
    if "firmware binary" in text:
        scopes.add("firmware")
    if re.search(r"(^|[\s(])hardware/", text) or "hardware release" in text:
        scopes.add("hardware")
    return scopes


def extract_urls(text: str) -> list[str]:
    """Extract unique http(s) URLs from a raw markdown cell in appearance order."""
    seen: set[str] = set()
    urls: list[str] = []
    for match in URL_RE.findall(text):
        cleaned = match.rstrip(".,;:")
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            urls.append(cleaned)
    return urls


def _ref_type_for_url(url: str) -> str:
    lower = url.lower()
    if (
        lower.endswith(".git")
        or "://github.com/" in lower
        or "://gitlab.com/" in lower
        or "://bitbucket.org/" in lower
    ):
        return "vcs"
    return "website"


def _add_external_ref(refs: list[dict[str, str]], ref_type: str, url: str) -> None:
    if not url:
        return
    if any(r["url"] == url for r in refs):
        return
    refs.append({"type": ref_type, "url": url})
    refs.sort(key=lambda r: (r["type"], r["url"]))


def _format_licenses(expression: str) -> list[dict[str, Any]]:
    if (
        expression.startswith("LicenseRef-")
        or re.search(r"\b(AND|WITH)\b", expression)
        or "(" in expression
    ):
        return [{"expression": expression}]
    return [{"license": {"id": expression}}]


def _validate_spdx_expression(expression: str, root: Path, label: str) -> list[str]:
    errors: list[str] = []
    if not expression or not expression.strip():
        return [f"{label}: license expression is empty"]
    if re.search(r"\bOR\b", expression):
        errors.append(
            f"{label}: license {expression!r} contains an unresolved OR choice; "
            "record only the chosen license"
        )
    if not valid_expression(expression):
        errors.append(f"{label}: {expression!r} is not a valid SPDX license expression")
        return errors
    for spdx in license_ids(expression):
        if not SPDX_ID.match(spdx):
            errors.append(f"{label}: {spdx!r} is not a valid SPDX license ID")
        elif not (root / "LICENSES" / f"{spdx}.txt").is_file():
            errors.append(f"{label}: license text LICENSES/{spdx}.txt is missing")
    return errors


# --- Minimal stdlib YAML parsing for idf_component.yml ------------------------

def _strip_yaml_comment(line: str) -> str:
    in_single = False
    in_double = False
    for idx, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or line[idx - 1].isspace():
                return line[:idx]
    return line


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def parse_idf_dependencies(yaml_text: str) -> dict[str, str]:
    """Parse top-level `dependencies:` mapping from an ESP-IDF idf_component.yml."""
    deps: dict[str, str] = {}
    found_deps = False
    deps_indent: int | None = None
    current_pkg: str | None = None
    current_pkg_indent: int | None = None

    for lineno, raw_line in enumerate(yaml_text.splitlines(), 1):
        line = _strip_yaml_comment(raw_line).rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.lstrip(" ")

        if indent == 0:
            if found_deps:
                # Reached next top-level key; stop reading dependencies block.
                current_pkg = None
                current_pkg_indent = None
                if not stripped.startswith("dependencies:"):
                    deps_indent = -1
                    continue
            if stripped.startswith("dependencies:"):
                rest = stripped[len("dependencies:"):].strip()
                if rest and rest != "{}":
                    raise SbomError(
                        f"idf_component.yml line {lineno}: unexpected inline value for dependencies"
                    )
                found_deps = True
                deps_indent = None
                continue
            continue

        if not found_deps or deps_indent == -1:
            continue

        if current_pkg is not None and current_pkg_indent is not None and indent > current_pkg_indent:
            if ":" not in stripped:
                raise SbomError(
                    f"idf_component.yml line {lineno}: expected key: value under {current_pkg!r}"
                )
            subkey, subval = stripped.split(":", 1)
            if subkey.strip() == "version":
                deps[current_pkg] = _unquote(subval)
            continue

        current_pkg = None
        current_pkg_indent = None

        if deps_indent is None:
            deps_indent = indent
        elif indent != deps_indent:
            raise SbomError(
                f"idf_component.yml line {lineno}: inconsistent indentation in dependencies"
            )

        if ":" not in stripped:
            raise SbomError(
                f"idf_component.yml line {lineno}: malformed dependency entry {stripped!r}"
            )
        key, val = stripped.split(":", 1)
        pkg = _unquote(key)
        if not pkg:
            raise SbomError(f"idf_component.yml line {lineno}: empty dependency name")
        val_clean = _unquote(val)
        if val_clean:
            deps[pkg] = val_clean
        else:
            current_pkg = pkg
            current_pkg_indent = indent
            deps[pkg] = ""

    if not found_deps:
        raise SbomError("idf_component.yml has no 'dependencies:' section")
    return deps


def parse_managed_manifest(yaml_text: str) -> dict[str, str]:
    """Parse top-level scalar metadata (version, url, repository, name) from a managed manifest."""
    data: dict[str, str] = {}
    parsed_any_key = False
    for raw_line in yaml_text.splitlines():
        line = _strip_yaml_comment(raw_line).rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent != 0:
            continue
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        k = key.strip()
        if not k:
            continue
        parsed_any_key = True
        if k in ("version", "url", "repository", "name"):
            v = _unquote(val)
            if v:
                data[k] = v
    if not parsed_any_key:
        raise SbomError("managed component idf_component.yml has no valid YAML keys")
    return data


def _parse_exact_pin(spec: str) -> str | None:
    s = spec.strip()
    if s.startswith("=="):
        ver = s[2:].strip()
        return ver if EXACT_VER_RE.match(ver) else None
    if EXACT_VER_RE.match(s):
        return s
    return None


# --- Timestamp, version, normalization & bom-ref helpers ----------------------

def _normalize_timestamp(ts: str) -> tuple[str | None, str | None]:
    """Validate an ISO-8601 timestamp with explicit timezone and normalize to UTC Z."""
    if "T" not in ts:
        return None, f"invalid ISO-8601 timestamp {ts!r}: missing 'T' separator"
    candidate = ts[:-1] + "+00:00" if ts.endswith("Z") else ts
    try:
        dt = datetime.fromisoformat(candidate)
    except ValueError:
        return None, f"invalid ISO-8601 timestamp {ts!r}"
    if dt.tzinfo is None or dt.utcoffset() is None:
        return (
            None,
            f"timestamp {ts!r} must include a timezone offset (e.g. Z, +00:00, -06:00)",
        )
    dt_utc = dt.astimezone(timezone.utc)
    return dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ"), None


def _validate_timestamp(ts: str) -> str | None:
    """Return error string if ts is not a valid ISO-8601 UTC timestamp, else None."""
    normalized = ts[:-1] + "+00:00" if ts.endswith("Z") else ts
    if "T" not in normalized:
        return f"invalid ISO-8601 UTC timestamp {ts!r}: missing 'T' separator"
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return f"invalid ISO-8601 UTC timestamp {ts!r}"
    if dt.tzinfo is None or dt.utcoffset() != timedelta(0):
        return f"timestamp {ts!r} must be in UTC (e.g. 2026-12-22T12:00:00Z)"
    return None


def _normalize_release_version(release: str) -> str:
    """Normalize firmware release tags (e.g. fw-v1.2.3, v1.2.3, dev) to semver."""
    s = release.strip()
    if not s or s.lower() == "dev":
        return "0.0.0-dev"
    s = re.sub(r"^[A-Za-z]+-(?=[vV]?\d+\.\d+\.\d+)", "", s)
    s = re.sub(r"^[vV](?=\d+\.\d+\.\d+)", "", s)
    return s


def _extract_full_shas(markdown: str) -> set[str]:
    """Collect all 40-character hexadecimal git SHAs appearing in THIRD_PARTY.md."""
    return {m.lower() for m in FULL_SHA_RE.findall(markdown)}


def _extract_version_tag(text: str) -> str | None:
    """Extract the primary version tag (preferring text before any parenthetical note)."""
    head = text.split("(", 1)[0]
    match = VERSION_TAG_RE.search(head) or VERSION_TAG_RE.search(text)
    return match.group(1) if match else None


def _extract_sha(text: str, full_shas: set[str]) -> str | None:
    """Extract a git SHA from a version cell and expand to 40-char SHA if uniquely present."""
    for segment in (text.split("(", 1)[0], text):
        candidates = SHORT_OR_FULL_SHA_RE.findall(segment)
        if not candidates:
            continue
        chosen = next((c for c in candidates if any(ch.isdigit() for ch in c)), candidates[0])
        sha = chosen.lower()
        if len(sha) == 40:
            return sha
        matches = [full for full in full_shas if full.startswith(sha)]
        if len(matches) == 1:
            return matches[0]
        return sha
    return None


def _concrete_semver(tag: str | None) -> str | None:
    """Return concrete X.Y.Z semver stripped of leading v/V, or None."""
    if not tag:
        return None
    match = CONCRETE_SEMVER_RE.match(tag)
    return match.group(1) if match else None


def _normalize_component(
    row: NoticeRow, full_shas: set[str]
) -> tuple[str, str, str | None, str | None]:
    """Normalize a non-registry THIRD_PARTY.md row into (name, version, purl, cpe)."""
    base_name = row.name.split("(", 1)[0].strip() or row.name
    lower_base = base_name.lower()
    lower_name = row.name.lower()

    if lower_base == "esp-idf" or lower_base.startswith("esp-idf "):
        tag = _extract_version_tag(row.version)
        sha = None if tag else _extract_sha(row.version, full_shas)
        version = tag or sha or row.version
        purl = (
            f"pkg:github/espressif/esp-idf@{quote(version, safe='.-_')}"
            if (tag or sha)
            else None
        )
        semver = _concrete_semver(tag)
        cpe = f"cpe:2.3:a:espressif:esp-idf:{semver}:*:*:*:*:*:*:*" if semver else None
        return "esp-idf", version, purl, cpe

    if "nimble" in lower_name:
        sha = _extract_sha(row.version, full_shas)
        tag = None if sha else _extract_version_tag(row.version)
        version = sha or tag or row.version
        purl = (
            f"pkg:github/espressif/esp-nimble@{quote(version, safe='.-_')}"
            if (sha or tag)
            else None
        )
        return "esp-nimble", version, purl, None

    if "mbed tls" in lower_name or "mbedtls" in lower_name:
        sha = _extract_sha(row.version, full_shas)
        tag = None if sha else _extract_version_tag(row.version)
        version = sha or tag or row.version
        purl = (
            f"pkg:github/espressif/mbedtls@{quote(version, safe='.-_')}"
            if (sha or tag)
            else None
        )
        return "mbedtls", version, purl, None

    if "freertos" in lower_name:
        tag = _extract_version_tag(row.version)
        if tag:
            version = tag.lstrip("vV")
            purl = f"pkg:github/freertos/freertos-kernel@{quote(tag, safe='.-_')}"
        else:
            version = row.version
            purl = None
        semver = _concrete_semver(tag)
        cpe = f"cpe:2.3:o:amazon:freertos:{semver}:*:*:*:*:*:*:*" if semver else None
        return "freertos-kernel", version, purl, cpe

    if "xtensa" in lower_name:
        tag = _extract_version_tag(row.version)
        version = tag or row.version
        purl = (
            f"pkg:github/espressif/esp-idf@{quote(version, safe='.-_')}#components/xtensa"
            if tag
            else None
        )
        return "xtensa-headers", version, purl, None

    if "tlsf" in lower_name:
        sha = _extract_sha(row.version, full_shas)
        tag = None if sha else _extract_version_tag(row.version)
        version = sha or tag or row.version
        purl = (
            f"pkg:github/espressif/tlsf@{quote(version, safe='.-_')}"
            if (sha or tag)
            else None
        )
        return "tlsf", version, purl, None

    if "picolibc" in lower_name:
        tag = _extract_version_tag(row.version)
        version = tag.lstrip("vV") if tag else row.version
        purl = (
            f"pkg:github/picolibc/picolibc@{quote(version, safe='.-_')}"
            if tag
            else None
        )
        semver = _concrete_semver(tag)
        cpe = f"cpe:2.3:a:picolibc_project:picolibc:{semver}:*:*:*:*:*:*:*" if semver else None
        return "picolibc", version, purl, cpe

    return base_name, row.version, None, None


def _slug(text: str, allow_dots: bool = False) -> str:
    pattern = r"[^a-z0-9.+-]+" if allow_dots else r"[^a-z0-9]+"
    return re.sub(pattern, "-", text.lower()).strip("-")


def _make_library_bom_ref(name: str, version: str, used_refs: set[str]) -> str:
    base_name = name.split("(", 1)[0].strip() or name
    name_slug = _slug(base_name) or "component"
    ver_slug = _slug(version, allow_dots=True) or "unknown"
    candidate = f"{name_slug}@{ver_slug}"
    if candidate not in used_refs:
        used_refs.add(candidate)
        return candidate
    suffix = 2
    while f"{candidate}-{suffix}" in used_refs:
        suffix += 1
    unique = f"{candidate}-{suffix}"
    used_refs.add(unique)
    return unique


# --- Core loading, expansion, and validation ----------------------------------

def _read_utf8(path: Path, display: str) -> str:
    if not path.is_file():
        raise SbomError(f"{display} not found: {path}")
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SbomError(f"cannot read {display} as UTF-8: {exc}") from exc


def load_notice_rows(markdown: str) -> tuple[list[NoticeRow], dict[str, dict[str, str]]]:
    tables = parse_tables(markdown)
    if NOTICES_SECTION not in tables:
        raise SbomError(f'THIRD_PARTY.md has no "## {NOTICES_SECTION}" table')
    if LEDGER_SECTION not in tables:
        raise SbomError(f'THIRD_PARTY.md has no "## {LEDGER_SECTION}" table')
    ledger = {
        ledger_key(row.get("Name", "")): row
        for row in tables[LEDGER_SECTION]
    }
    rows: list[NoticeRow] = []
    for row in tables[NOTICES_SECTION]:
        notice = strip_md(row.get("Notice file", ""))
        rows.append(
            NoticeRow(
                name=strip_md(row.get("Component", "")),
                version=strip_md(row.get("Version", "")),
                scopes=[
                    s.strip().lower()
                    for s in strip_md(row.get("Scope", "")).split(",")
                    if s.strip()
                ],
                license=strip_md(row.get("License", "")),
                copyright=[
                    strip_md(c)
                    for c in re.split(r"<br\s*/?>", row.get("Copyright", ""))
                    if not _blank(c)
                ],
                notice_file=None if _blank(notice) else notice,
                ledger_entry=strip_md(row.get("Ledger entry", "")),
                raw=row,
            )
        )
    return rows, ledger


def _expand_registry_packages(row: NoticeRow) -> tuple[list[tuple[str, str]] | None, str | None]:
    """Expand a multi-package or single-package ESP Component Registry row.

    Returns ([(pkg_name, version), ...], None) when the row represents registry
    package(s), (None, None) for normal SDK/bundled rows, or (None, error) on
    malformed multi-package rows.
    """
    if ":" in row.name:
        _, rest = row.name.split(":", 1)
        items = [part.strip() for part in rest.split(",") if part.strip()]
        if items and all(PKG_TOKEN_RE.match(it) for it in items) and any("/" in it for it in items):
            resolved: list[str] = []
            current_ns: str | None = None
            for item in items:
                if "/" in item:
                    current_ns = item.split("/", 1)[0]
                    resolved.append(item)
                elif current_ns is not None:
                    resolved.append(f"{current_ns}/{item}")
                else:
                    return (
                        None,
                        f'Release notices row "{row.name}": package {item!r} has no namespace',
                    )
            versions = [v.strip() for v in row.version.split(",") if v.strip()]
            if len(versions) != len(resolved):
                return (
                    None,
                    f'Release notices row "{row.name}": {len(resolved)} package(s) listed '
                    f"but {len(versions)} version(s) provided",
                )
            return list(zip(resolved, versions)), None
    if REGISTRY_PKG_RE.match(row.name):
        return [(row.name, row.version)], None
    return None, None


def validate_bom(bom: dict[str, Any], root: Path) -> list[str]:
    """Internal CycloneDX 1.5 schema and policy checks."""
    errors: list[str] = []
    if not isinstance(bom, dict):
        return ["SBOM root must be a JSON object"]

    if bom.get("bomFormat") != BOM_FORMAT:
        errors.append(f"bomFormat must be {BOM_FORMAT!r}, got {bom.get('bomFormat')!r}")
    if bom.get("specVersion") != SPEC_VERSION:
        errors.append(f"specVersion must be {SPEC_VERSION!r}, got {bom.get('specVersion')!r}")
    if bom.get("version") != 1 or type(bom.get("version")) is not int:
        errors.append(f"version must be integer 1, got {bom.get('version')!r}")

    metadata = bom.get("metadata")
    if not isinstance(metadata, dict):
        errors.append("metadata must be an object")
        root_ref: str | None = None
    else:
        if "timestamp" in metadata:
            ts = metadata["timestamp"]
            if not isinstance(ts, str):
                errors.append("metadata.timestamp must be a string")
            else:
                ts_err = _validate_timestamp(ts)
                if ts_err:
                    errors.append(f"metadata.timestamp: {ts_err}")
        meta_comp = metadata.get("component")
        if not isinstance(meta_comp, dict):
            errors.append("metadata.component must be an object")
            root_ref = None
        else:
            root_ref = meta_comp.get("bom-ref")
            for field in ("type", "bom-ref", "name", "version"):
                val = meta_comp.get(field)
                if not isinstance(val, str) or not val.strip():
                    errors.append(f"metadata.component.{field} must be a non-empty string")
            if meta_comp.get("type") not in VALID_CDX_TYPES:
                errors.append(f"metadata.component.type {meta_comp.get('type')!r} is invalid")

    components = bom.get("components")
    seen_refs: set[str] = set()
    if root_ref:
        seen_refs.add(root_ref)
    comp_refs: list[str] = []

    if not isinstance(components, list) or not components:
        errors.append("components must be a non-empty array")
    else:
        for idx, comp in enumerate(components):
            label = f"components[{idx}]"
            if not isinstance(comp, dict):
                errors.append(f"{label} must be an object")
                continue
            cname = comp.get("name")
            if isinstance(cname, str) and cname.strip():
                label = f"component {cname!r}"
            else:
                errors.append(f"{label}: name must be a non-empty string")
            cver = comp.get("version")
            if not isinstance(cver, str) or not cver.strip():
                errors.append(f"{label}: version must be a non-empty string")
            ctype = comp.get("type")
            if ctype not in VALID_CDX_TYPES:
                errors.append(f"{label}: invalid CycloneDX component type {ctype!r}")
            bom_ref = comp.get("bom-ref")
            if not isinstance(bom_ref, str) or not bom_ref.strip():
                errors.append(f"{label}: bom-ref must be a non-empty string")
            elif bom_ref in seen_refs:
                errors.append(f"{label}: duplicate bom-ref {bom_ref!r}")
            else:
                seen_refs.add(bom_ref)
                comp_refs.append(bom_ref)

            purl = comp.get("purl")
            if purl is not None and (not isinstance(purl, str) or not purl.startswith("pkg:")):
                errors.append(f"{label}: invalid purl {purl!r}")

            cpe = comp.get("cpe")
            if cpe is not None and (
                not isinstance(cpe, str)
                or not cpe.startswith("cpe:2.3:")
                or len(cpe) <= len("cpe:2.3:")
            ):
                errors.append(f"{label}: invalid cpe {cpe!r}")

            licenses = comp.get("licenses")
            if not isinstance(licenses, list) or not licenses:
                errors.append(f"{label}: licenses must be a non-empty array")
            else:
                has_expression = False
                for entry in licenses:
                    if not isinstance(entry, dict):
                        errors.append(f"{label}: license entry must be an object")
                        continue
                    keys = set(entry.keys())
                    if "expression" in keys and "license" in keys:
                        errors.append(
                            f"{label}: license entry must not contain both 'expression' and 'license'"
                        )
                        continue
                    if keys == {"expression"} and isinstance(entry["expression"], str):
                        has_expression = True
                        errors.extend(
                            _validate_spdx_expression(entry["expression"], root, label)
                        )
                    elif (
                        keys == {"license"}
                        and isinstance(entry["license"], dict)
                        and set(entry["license"].keys()) == {"id"}
                        and isinstance(entry["license"].get("id"), str)
                    ):
                        lic_id = entry["license"]["id"]
                        if lic_id.startswith("LicenseRef-"):
                            errors.append(
                                f"{label}: LicenseRef-* identifier {lic_id!r} must use "
                                "'expression', not 'license.id'"
                            )
                        errors.extend(_validate_spdx_expression(lic_id, root, label))
                    else:
                        errors.append(f"{label}: malformed CycloneDX license entry {entry!r}")
                if has_expression and len(licenses) != 1:
                    errors.append(
                        f"{label}: licenses array with an 'expression' entry must contain "
                        "exactly one item"
                    )

            ext_refs = comp.get("externalReferences")
            if ext_refs is not None:
                if not isinstance(ext_refs, list):
                    errors.append(f"{label}: externalReferences must be an array")
                else:
                    for ref in ext_refs:
                        if (
                            not isinstance(ref, dict)
                            or not isinstance(ref.get("type"), str)
                            or not ref["type"].strip()
                            or not isinstance(ref.get("url"), str)
                            or not ref["url"].strip()
                        ):
                            errors.append(f"{label}: invalid externalReference {ref!r}")

    dependencies = bom.get("dependencies")
    if not isinstance(dependencies, list) or not dependencies:
        errors.append("dependencies must be a non-empty array")
    else:
        root_dep = next(
            (d for d in dependencies if isinstance(d, dict) and d.get("ref") == root_ref),
            None,
        )
        if root_dep is None:
            errors.append(f"dependencies missing root ref {root_ref!r}")
        else:
            depends_on = root_dep.get("dependsOn")
            if not isinstance(depends_on, list):
                errors.append("dependencies root dependsOn must be an array")
            else:
                expected = sorted(comp_refs)
                if depends_on != expected:
                    errors.append(
                        "dependencies root dependsOn does not match sorted component bom-refs"
                    )
    return errors


def build_sbom(
    root: Path,
    release: str = "dev",
    managed_components: Path | None = None,
    timestamp: str | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Build the CycloneDX 1.5 firmware SBOM and return (bom, errors)."""
    errors: list[str] = []

    normalized_timestamp: str | None = None
    if timestamp is not None:
        normalized_timestamp, ts_err = _normalize_timestamp(timestamp)
        if ts_err:
            errors.append(ts_err)

    try:
        markdown = _read_utf8(root / "THIRD_PARTY.md", "THIRD_PARTY.md")
        notice_rows, ledger = load_notice_rows(markdown)
    except SbomError as exc:
        return {}, errors + [str(exc)]
    full_shas = _extract_full_shas(markdown)

    try:
        idf_yml = _read_utf8(root / IDF_COMPONENT_REL, str(IDF_COMPONENT_REL))
        idf_deps = parse_idf_dependencies(idf_yml)
    except SbomError as exc:
        return {}, errors + [str(exc)]

    # Check every Currently included row that ships in firmware has a firmware notice row.
    covered_firmware: set[str] = set()
    firmware_rows: list[NoticeRow] = []

    for row in notice_rows:
        label = f'Release notices row "{row.name or "?"}"'
        for scope in row.scopes:
            if scope not in SCOPES:
                errors.append(f'{label}: unknown scope "{scope}" (use {", ".join(SCOPES)})')
        if "firmware" not in row.scopes:
            continue
        firmware_rows.append(row)
        for column in REQUIRED:
            if _blank(row.raw.get(column, "")):
                errors.append(f"{label}: {column} is empty")
        if row.license:
            errors.extend(_validate_spdx_expression(row.license, root, label))
        if row.ledger_entry:
            if row.ledger_entry not in ledger:
                errors.append(
                    f'{label}: ledger entry "{row.ledger_entry}" is not a row in "{LEDGER_SECTION}"'
                )
            else:
                covered_firmware.add(row.ledger_entry)

    if not firmware_rows:
        errors.append(f'THIRD_PARTY.md "{NOTICES_SECTION}" has no firmware-scoped rows')

    for key, lrow in ledger.items():
        if "firmware" in distributed_scopes(lrow.get("Used in", "")):
            if key not in covered_firmware:
                errors.append(
                    f'"{LEDGER_SECTION}" row "{key}" ships in firmware releases but has '
                    f'no firmware row in "{NOTICES_SECTION}"'
                )

    # Expand firmware rows into CycloneDX components.
    components: list[dict[str, Any]] = []
    used_refs: set[str] = {ROOT_BOM_REF}
    registry_by_name: dict[str, dict[str, Any]] = {}

    for row in firmware_rows:
        ledger_row = ledger.get(row.ledger_entry, {})
        source_urls = extract_urls(ledger_row.get("Source", ""))
        base_ext_refs: list[dict[str, str]] = []
        for url in source_urls:
            _add_external_ref(base_ext_refs, _ref_type_for_url(url), url)

        expanded, exp_err = _expand_registry_packages(row)
        if exp_err:
            errors.append(exp_err)
            continue

        if expanded is not None:
            for pkg_name, pkg_ver in expanded:
                purl = f"pkg:generic/{pkg_name}@{quote(pkg_ver, safe='.-_')}"
                comp: dict[str, Any] = {
                    "type": "library",
                    "bom-ref": purl,
                    "name": pkg_name,
                    "version": pkg_ver,
                    "purl": purl,
                    "licenses": _format_licenses(row.license),
                }
                if row.copyright:
                    comp["copyright"] = "\n".join(row.copyright)
                if base_ext_refs:
                    comp["externalReferences"] = [dict(r) for r in base_ext_refs]
                if purl in used_refs:
                    errors.append(f"duplicate firmware component {pkg_name!r}@{pkg_ver!r}")
                else:
                    used_refs.add(purl)
                components.append(comp)
                registry_by_name[pkg_name] = comp
        else:
            comp_name, comp_version, purl, cpe = _normalize_component(row, full_shas)
            if purl and purl not in used_refs:
                bom_ref = purl
                used_refs.add(bom_ref)
            else:
                bom_ref = _make_library_bom_ref(comp_name, comp_version, used_refs)
            comp = {
                "type": "library",
                "bom-ref": bom_ref,
                "name": comp_name,
                "version": comp_version,
            }
            if cpe:
                comp["cpe"] = cpe
            if purl:
                comp["purl"] = purl
            comp["licenses"] = _format_licenses(row.license)
            if row.copyright:
                comp["copyright"] = "\n".join(row.copyright)
            if base_ext_refs:
                comp["externalReferences"] = [dict(r) for r in base_ext_refs]
            components.append(comp)

    # Cross-check firmware/platform/esp-idf/main/idf_component.yml against THIRD_PARTY.md.
    for dep_name, dep_spec in sorted(idf_deps.items()):
        if dep_name == "idf":
            has_esp_idf = any(
                row.ledger_entry == "ESP-IDF" or row.name.startswith("ESP-IDF")
                for row in firmware_rows
            )
            if not has_esp_idf:
                errors.append(
                    "idf_component.yml declares 'idf' but THIRD_PARTY.md has no firmware ESP-IDF row"
                )
            continue

        exact_ver = _parse_exact_pin(dep_spec)
        if exact_ver is None:
            errors.append(
                f"idf_component.yml dependency {dep_name!r} has non-exact version pin {dep_spec!r}; "
                "pin exact versions with '==X.Y.Z'"
            )
            continue

        matched = registry_by_name.get(dep_name)
        if matched is None:
            errors.append(
                f"idf_component.yml dependency {dep_name!r} ({exact_ver}) is missing from "
                'THIRD_PARTY.md firmware "Release notices"'
            )
        elif matched["version"] != exact_ver:
            errors.append(
                f"version mismatch for {dep_name!r}: idf_component.yml pins {exact_ver!r}, "
                f"THIRD_PARTY.md has {matched['version']!r}"
            )

    # Optional cross-check & enrichment from an ESP-IDF build's managed_components dir.
    if managed_components is not None:
        if not managed_components.is_dir():
            errors.append(f"managed-components directory not found: {managed_components}")
        else:
            by_name = {c["name"]: c for c in components}
            seen_managed: set[str] = set()
            for subdir in sorted(managed_components.iterdir(), key=lambda p: p.name):
                if not subdir.is_dir():
                    continue
                manifest_path = subdir / "idf_component.yml"
                if not manifest_path.is_file():
                    continue
                try:
                    manifest_text = _read_utf8(manifest_path, str(manifest_path))
                    manifest = parse_managed_manifest(manifest_text)
                except SbomError as exc:
                    errors.append(str(exc))
                    continue

                if "__" in subdir.name:
                    pkg_name = subdir.name.replace("__", "/", 1)
                else:
                    pkg_name = manifest.get("name") or subdir.name
                seen_managed.add(pkg_name)

                comp = by_name.get(pkg_name)
                if comp is None:
                    errors.append(
                        f"managed component {pkg_name!r} (in {subdir.name}) is not accounted "
                        "for in the firmware SBOM"
                    )
                    continue

                installed_ver = manifest.get("version")
                if not installed_ver:
                    errors.append(
                        f"managed component {pkg_name!r} ({manifest_path}) is missing "
                        "required 'version' field"
                    )
                elif installed_ver != comp["version"]:
                    errors.append(
                        f"managed component {pkg_name!r} version {installed_ver!r} does not "
                        f"match SBOM version {comp['version']!r}"
                    )

                ext_refs = comp.setdefault("externalReferences", [])
                if "url" in manifest:
                    _add_external_ref(
                        ext_refs, _ref_type_for_url(manifest["url"]), manifest["url"]
                    )
                if "repository" in manifest:
                    _add_external_ref(ext_refs, "vcs", manifest["repository"])
                if not ext_refs:
                    del comp["externalReferences"]

            for dep_name in sorted(idf_deps):
                if dep_name == "idf":
                    continue
                if dep_name not in seen_managed:
                    errors.append(
                        f"idf_component.yml dependency {dep_name!r} was not found in "
                        f"managed-components directory {managed_components}"
                    )

    # Canonical deterministic ordering.
    components.sort(key=lambda c: (c["name"].casefold(), c["version"], c["bom-ref"]))

    metadata: dict[str, Any] = {}
    if normalized_timestamp is not None:
        metadata["timestamp"] = normalized_timestamp
    metadata["tools"] = {
        "components": [
            {
                "type": "application",
                "name": TOOL_NAME,
                "version": TOOL_VERSION,
            }
        ]
    }
    metadata["component"] = {
        "type": "firmware",
        "bom-ref": ROOT_BOM_REF,
        "name": ROOT_COMPONENT_NAME,
        "version": _normalize_release_version(release),
        "author": ROOT_AUTHOR,
        "licenses": [{"license": {"id": ROOT_LICENSE_ID}}],
    }

    bom: dict[str, Any] = {
        "$schema": SCHEMA_URL,
        "bomFormat": BOM_FORMAT,
        "specVersion": SPEC_VERSION,
        "version": 1,
        "metadata": metadata,
        "components": components,
        "dependencies": [
            {
                "ref": ROOT_BOM_REF,
                "dependsOn": sorted(c["bom-ref"] for c in components),
            }
        ],
    }

    if not errors:
        errors.extend(validate_bom(bom, root))

    return bom, errors


def render_sbom(bom: dict[str, Any]) -> str:
    """Serialize BOM to deterministic UTF-8 JSON with 2-space indent and trailing newline."""
    return json.dumps(bom, indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--root", type=Path, default=ROOT, help="repository root")
    ap.add_argument(
        "--release",
        default="dev",
        help="firmware release tag for metadata.component.version (default: dev)",
    )
    ap.add_argument(
        "-o", "--output",
        type=Path,
        help="write CycloneDX 1.5 JSON to FILE instead of stdout",
    )
    ap.add_argument(
        "--check",
        action="store_true",
        help="validate THIRD_PARTY.md, idf_component.yml, licenses, and CycloneDX schema",
    )
    ap.add_argument(
        "--managed-components",
        type=Path,
        help="ESP-IDF managed_components directory containing */idf_component.yml to verify",
    )
    ap.add_argument(
        "--timestamp",
        help="optional ISO-8601 timestamp with timezone offset for metadata.timestamp, normalized to UTC Z (omitted by default for determinism)",
    )
    args = ap.parse_args(argv)

    bom, errors = build_sbom(
        root=args.root,
        release=args.release,
        managed_components=args.managed_components,
        timestamp=args.timestamp,
    )
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        print(f"firmware SBOM: {len(errors)} problem(s) found.", file=sys.stderr)
        return 1

    rendered = render_sbom(bom)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        print(f"wrote {args.output}", file=sys.stderr)
    elif args.check:
        print("Firmware SBOM check: OK")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    sys.exit(main())
