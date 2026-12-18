#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Generate and check THIRD_PARTY_NOTICES from THIRD_PARTY.md (its rule 7).

THIRD_PARTY.md's "Release notices" table lists, one row per component, what a
release distributes: name, version, scope (firmware and/or hardware), SPDX
license, the copyright lines to reproduce, an optional upstream notice file
(for example an Apache-2.0 NOTICE) and the "Currently included" row it belongs
to. This script writes the THIRD_PARTY_NOTICES file for one scope: every
component with its copyright lines and notice file, then the full text of each
license from LICENSES/<SPDX-ID>.txt, each text once.

  notices.py --check                       # validate the ledger, all scopes
  notices.py --scope firmware -o FILE      # write a release's notices
  notices.py --scope hardware --release hw-R-revA-v1.0

The check fails if a license text is missing, a row lacks a required field, a
license is an OR choice instead of the license actually used, a notice file is
missing, or a "Currently included" row that ships in a release has no notice
row for that scope. Python standard library only.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEDGER_SECTION = "Currently included"
NOTICES_SECTION = "Release notices"
SCOPES = ("firmware", "hardware")
REQUIRED = ("Component", "Version", "Scope", "License", "Copyright", "Ledger entry")
BLANK = {"", "-", "—", "–", "n/a", "none"}
SPDX_ID = re.compile(r"^(LicenseRef-)?[A-Za-z0-9][A-Za-z0-9.+-]*$")
RULE = "=" * 78


class LedgerError(Exception):
    """THIRD_PARTY.md doesn't have the expected structure."""


@dataclass
class Component:
    name: str
    version: str
    scopes: list[str]
    license: str
    copyright: list[str]
    notice_file: str | None
    ledger_entry: str
    raw: dict[str, str]


# --- Markdown -----------------------------------------------------------------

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
        elif (heading and heading not in tables and line.lstrip().startswith("|")
              and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1])):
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


def license_ids(expression: str) -> list[str]:
    """The license IDs of an SPDX expression, in order."""
    tokens = expression.replace("(", " ").replace(")", " ").split()
    return [t for t in tokens if t not in ("AND", "OR", "WITH")]


def valid_expression(expression: str) -> bool:
    """IDs joined by AND/OR/WITH (parentheses ignored): no two IDs or operators in a row."""
    tokens = expression.replace("(", " ").replace(")", " ").split()
    return bool(tokens) and len(tokens) % 2 == 1 and all(
        (t in ("AND", "OR", "WITH")) == (i % 2 == 1) for i, t in enumerate(tokens))


def distributed_scopes(used_in: str) -> set[str]:
    """Which release kinds ship a "Currently included" row, from its "Used in" cell."""
    text = strip_md(used_in).lower()
    scopes = set()
    if "firmware binary" in text:
        scopes.add("firmware")
    if re.search(r"(^|[\s(])hardware/", text) or "hardware release" in text:
        scopes.add("hardware")
    return scopes


# --- Ledger -------------------------------------------------------------------

def _blank(cell: str) -> bool:
    return strip_md(cell).lower() in BLANK


def load_components(markdown: str) -> list[Component]:
    tables = parse_tables(markdown)
    if NOTICES_SECTION not in tables:
        raise LedgerError(f'THIRD_PARTY.md has no "## {NOTICES_SECTION}" table')
    comps = []
    for row in tables[NOTICES_SECTION]:
        notice = strip_md(row.get("Notice file", ""))
        comps.append(Component(
            name=strip_md(row.get("Component", "")),
            version=strip_md(row.get("Version", "")),
            scopes=[s.strip().lower() for s in strip_md(row.get("Scope", "")).split(",")
                    if s.strip()],
            license=strip_md(row.get("License", "")),
            copyright=[strip_md(c) for c in re.split(r"<br\s*/?>", row.get("Copyright", ""))
                       if not _blank(c)],
            notice_file=None if _blank(notice) else notice,
            ledger_entry=strip_md(row.get("Ledger entry", "")),
            raw=row,
        ))
    return comps


def _notice_path(root: Path, rel: str) -> Path | None:
    path = (root / rel).resolve()
    return path if path.is_relative_to(root.resolve()) else None


def check(root: Path, markdown: str | None = None) -> list[str]:
    """Every problem with THIRD_PARTY.md's release notices; [] if none."""
    if markdown is None:
        markdown = (root / "THIRD_PARTY.md").read_text(encoding="utf-8")
    try:
        comps = load_components(markdown)
    except LedgerError as exc:
        return [str(exc)]
    errors = []
    ledger = {ledger_key(r.get("Name", "")): r
              for r in parse_tables(markdown).get(LEDGER_SECTION, [])}
    covered: dict[str, set[str]] = {}
    for comp in comps:
        label = f'Release notices row "{comp.name or "?"}"'
        for column in REQUIRED:
            if _blank(comp.raw.get(column, "")):
                errors.append(f"{label}: {column} is empty")
        for scope in comp.scopes:
            if scope not in SCOPES:
                errors.append(f'{label}: unknown scope "{scope}" (use {", ".join(SCOPES)})')
        if comp.license:
            if re.search(r"\bOR\b", comp.license):
                errors.append(f"{label}: License {comp.license!r} is an OR choice; record the "
                              "license used (note the choice in the Component cell)")
            if not valid_expression(comp.license):
                errors.append(f"{label}: {comp.license!r} is not an SPDX license expression")
            for spdx in license_ids(comp.license):
                if not SPDX_ID.match(spdx):
                    errors.append(f"{label}: {spdx!r} is not an SPDX license ID")
                elif not (root / "LICENSES" / f"{spdx}.txt").is_file():
                    errors.append(f"{label}: license text LICENSES/{spdx}.txt is missing")
        if comp.notice_file:
            path = _notice_path(root, comp.notice_file)
            if path is None or not path.is_file():
                errors.append(f"{label}: notice file {comp.notice_file} not found in the repository")
        if comp.ledger_entry:
            if comp.ledger_entry not in ledger:
                errors.append(f'{label}: ledger entry "{comp.ledger_entry}" is not a row in '
                              f'"{LEDGER_SECTION}"')
            covered.setdefault(comp.ledger_entry, set()).update(comp.scopes)
    for key, row in ledger.items():
        for scope in sorted(distributed_scopes(row.get("Used in", ""))):
            if scope not in covered.get(key, set()):
                errors.append(f'"{LEDGER_SECTION}" row "{key}" ships in {scope} releases but has '
                              f'no {scope} row in "{NOTICES_SECTION}"')
    return errors


# --- Output -------------------------------------------------------------------

def render(comps: list[Component], scope: str, root: Path, release: str | None = None) -> str:
    """THIRD_PARTY_NOTICES text for one scope. Assumes check() passed."""
    selected = [c for c in comps if scope in c.scopes]
    what = f"{release} " if release else ""
    out = [
        "THIRD_PARTY_NOTICES",
        f"open-bt-rig-interface {scope} release {what}".rstrip(),
        "",
        "Generated from THIRD_PARTY.md by tools/notices/notices.py; don't edit.",
        "",
    ]
    if not selected:
        out += [f"This {scope} release contains no third-party components that need a notice.", ""]
        return "\n".join(out)
    out += [
        f"This {scope} release includes the third-party components below. Each keeps its",
        "own license, reproduced in full at the end of this file. They are not covered",
        "by this project's non-commercial license or its commercial license.",
        "",
    ]
    order: list[str] = []
    for n, comp in enumerate(selected, 1):
        out += [RULE, f"{n}. {comp.name}", f"   Version: {comp.version}",
                f"   License: {comp.license}", ""]
        out += [f"   {line}" for line in comp.copyright]
        out.append("")
        if comp.notice_file:
            notice = (root / comp.notice_file).read_text(encoding="utf-8").rstrip("\n")
            out += [f"   Upstream notice ({Path(comp.notice_file).name}), reproduced verbatim:",
                    "", notice, ""]
        for spdx in license_ids(comp.license):
            if spdx not in order:
                order.append(spdx)
    out += [RULE, "License texts", RULE, ""]
    for spdx in order:
        text = (root / "LICENSES" / f"{spdx}.txt").read_text(encoding="utf-8").rstrip("\n")
        out += [f"----- {spdx} " + "-" * max(0, 71 - len(spdx)), "", text, ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scope", choices=SCOPES, help="write the notices for this release kind")
    ap.add_argument("--check", action="store_true", help="only validate the ledger (all scopes)")
    ap.add_argument("--release", help="release tag for the header, e.g. fw-v1.0.0")
    ap.add_argument("-o", "--output", type=Path, help="write here instead of stdout")
    ap.add_argument("--root", type=Path, default=ROOT, help="repository root")
    args = ap.parse_args(argv)
    if not args.check and not args.scope:
        ap.error("give --scope or --check")

    root = args.root
    markdown = (root / "THIRD_PARTY.md").read_text(encoding="utf-8")
    errors = check(root, markdown)
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        print(f"THIRD_PARTY.md: {len(errors)} problem(s); see its rule 7.", file=sys.stderr)
        return 1
    if args.check:
        print("THIRD_PARTY.md release notices: OK")
        return 0
    text = render(load_components(markdown), args.scope, root, args.release)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
