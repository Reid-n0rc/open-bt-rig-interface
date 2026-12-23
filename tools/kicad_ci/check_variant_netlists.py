#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Check each design variant's netlist: fitting and optional ground isolation.

`kicad-cli sch erc` and `pcb drc` have no --variant option: they check the
base design, with every footprint of every variant fitted (ADR-0006). This
check covers what they can't see. For each KiCad project it exports the
netlist once per declared design variant
(`kicad-cli sch export netlist --variant <V> --format kicadsexpr`) and checks:

- Fitting. A component is not fitted in a variant when it is missing from
  that variant's netlist or marked DNP there (the variant's own DNP setting,
  else the base one).
  - A component with a `VariantOnly` field (--only-field), e.g. "M" or "R, M",
    must be fitted in exactly the variants it lists, so one build's parts
    (such as its power-input chain) are never fitted on the other.
  - The board must agree: each footprint is DNP in the same variants as its
    symbol, since the position files are exported from the board.
  - The schematic and the board must declare the same variants.
- Isolation (optional, for future isolated boards; ADR-0013 withdrew galvanic
  isolation on Revision A so --isolated-variant defaults to none). For each
  variant passed via --isolated-variant, no fitted component may have pins on
  both the device ground (--gnd-net, GND) and the isolated radio-side ground
  (--iso-net, GND_ISO), unless it is an isolation-barrier part: named by
  --allow-bridge (refdes or glob, e.g. the Y capacitor) or carrying a non-empty
  `IsolationBarrier` field (--barrier-field). The two nets must both exist
  (they are not merged or renamed), and no chain of fitted 0 ohm links may
  join them.

Checks one project from select_projects.py (--project-json or $PROJECT_JSON),
or every project under hardware/ when none is given. With no projects, or no
declared variants, there is nothing to check and it passes. The netlists and
each variant's not-fitted list (<slug>-<variant>.dnp.txt, the input for
strip_dnp_paste.py) are written to --out.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from kicad_files import Str, child, child_value, children, parse_sexpr
from select_projects import find_projects, select

ZERO_OHM = re.compile(r"0+(?:\.0+)?\s*(?:R0*|Ω|Ω|ohms?|E)?(?:\s.*)?", re.I)
FALSEY = {"", "0", "no", "n", "false", "none", "-", "~"}
MAX_LISTED = 20


@dataclass
class Part:
    """A schematic component or board footprint and its per-variant fitting."""
    ref: str
    value: str = ""
    fields: dict[str, str] = field(default_factory=dict)
    base_dnp: bool = False
    variant_dnp: dict[str, bool] = field(default_factory=dict)
    variant_fields: dict[str, dict[str, str]] = field(default_factory=dict)

    def fitted(self, variant: str) -> bool:
        return not self.variant_dnp.get(variant, self.base_dnp)

    def value_in(self, variant: str) -> str:
        return self.variant_fields.get(variant, {}).get("Value", self.value)


@dataclass
class Netlist:
    variants: list[str]
    components: dict[str, Part]
    nets: dict[str, list[tuple[str, str]]]  # net name -> [(ref, pin)]


def _text(value) -> str:
    return value if isinstance(value, str) else ""


def _fields(node: list) -> dict[str, str]:
    """(fields (field (name "Value") "2M") ...) -> {"Value": "2M"}."""
    found = {}
    for group in children(node, "fields"):
        for f in children(group, "field"):
            name = child_value(f, "name")
            if isinstance(name, str):
                found[name] = next((a for a in f[1:] if isinstance(a, Str)), "")
    return found


def _dnp_property(node: list) -> bool | None:
    """(property (name "dnp")) or (property (name "dnp") (value "1"|"0")); None if absent."""
    for prop in children(node, "property"):
        if _text(child_value(prop, "name")).lower() == "dnp":
            return _text(child_value(prop, "value")).strip().lower() not in ("0", "no", "false")
    return None


def parse_netlist(text: str) -> Netlist:
    """Parse a KiCad s-expression netlist (`--format kicadsexpr`)."""
    tree = parse_sexpr(text)
    if tree[0] != "export" or child(tree, "components") is None:
        raise ValueError("not a KiCad s-expression netlist: expected (export ... (components ...))")

    variants = [n for group in children(tree, "variants") for v in children(group, "variant")
                if isinstance(n := child_value(v, "name"), str)]

    components: dict[str, Part] = {}
    for comp in children(child(tree, "components"), "comp"):
        ref = child_value(comp, "ref")
        if not isinstance(ref, str):
            continue
        part = Part(ref, _text(child_value(comp, "value")), _fields(comp), bool(_dnp_property(comp)))
        for group in children(comp, "variants"):
            for v in children(group, "variant"):
                name = child_value(v, "name")
                if not isinstance(name, str):
                    continue
                dnp = _dnp_property(v)
                if dnp is not None:
                    part.variant_dnp[name] = dnp
                overrides = _fields(v)
                if overrides:
                    part.variant_fields[name] = overrides
        components[ref] = part

    nets: dict[str, list[tuple[str, str]]] = {}
    for net in children(child(tree, "nets") or ["nets"], "net"):
        name = child_value(net, "name")
        if isinstance(name, str):
            nets.setdefault(name, []).extend(
                (_text(child_value(n, "ref")), _text(child_value(n, "pin"))) for n in children(net, "node"))
    return Netlist(variants, components, nets)


def parse_board(text: str) -> tuple[list[str], dict[str, Part]]:
    """Declared variants and per-footprint fitting from a .kicad_pcb:
    (variants (variant (name "R")) ...) on the board, `dnp` in a footprint's
    (attr ...), and (variant (name "R") (dnp yes)) in a footprint. Footprints
    that exist only on the board (`board_only`) are left out."""
    tree = parse_sexpr(text)
    if tree[0] != "kicad_pcb":
        raise ValueError("expected a (kicad_pcb ...) file")
    variants = [n for group in children(tree, "variants") for v in children(group, "variant")
                if isinstance(n := child_value(v, "name"), str)]
    footprints: dict[str, Part] = {}
    for fp in children(tree, "footprint"):
        ref = next((p[2] for p in children(fp, "property")
                    if len(p) > 2 and p[1] == "Reference" and isinstance(p[2], str)), None)
        attrs = [a for group in children(fp, "attr") for a in group[1:] if isinstance(a, str)]
        if not ref or "board_only" in attrs:
            continue
        part = Part(ref, base_dnp="dnp" in attrs)
        for v in children(fp, "variant"):
            name, dnp = child_value(v, "name"), child_value(v, "dnp")
            if isinstance(name, str) and isinstance(dnp, str):
                part.variant_dnp[name] = dnp == "yes"
        footprints[ref] = part
    return variants, footprints


def ref_key(ref: str) -> list:
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", ref)]


def is_fitted(netlist: Netlist, ref: str, variant: str) -> bool:
    part = netlist.components.get(ref)
    return part is not None and part.fitted(variant)


def not_fitted(netlist: Netlist, variant: str, also: tuple[str, ...] | list[str] = ()) -> list[str]:
    """Refs not fitted in `variant`: marked DNP in its netlist, or (from `also`,
    the refs known from the other netlists) missing from it."""
    refs = {r for r, part in netlist.components.items() if not part.fitted(variant)}
    refs |= {r for r in also if r not in netlist.components}
    return sorted(refs, key=ref_key)


def is_zero_ohm(value: str) -> bool:
    return bool(ZERO_OHM.fullmatch(value.strip()))


def check_only_field(netlists: dict[str, Netlist], field_name: str) -> list[str]:
    """netlists: {variant: that variant's netlist}. A component whose
    `field_name` field lists variants must be fitted in exactly those."""
    errors = []
    declared = list(netlists)
    parts: dict[str, Part] = {}
    for nl in netlists.values():
        for ref, part in nl.components.items():
            parts.setdefault(ref, part)
    for ref in sorted(parts, key=ref_key):
        raw = parts[ref].fields.get(field_name, "").strip()
        if not raw:
            continue
        only = [n for n in re.split(r"[,;\s]+", raw) if n]
        unknown = [n for n in only if n not in declared]
        if unknown:
            errors.append(f"{ref}: {field_name} field {raw!r} names {', '.join(repr(n) for n in unknown)}, "
                          f"not a declared design variant ({', '.join(declared)})")
            continue
        for variant, nl in netlists.items():
            fitted = is_fitted(nl, ref, variant)
            if fitted and variant not in only:
                errors.append(f"variant {variant}: {ref} is fitted, but its {field_name} field ({raw!r}) says it "
                              f"belongs only to {', '.join(only)}; set it DNP in variant {variant}")
            elif not fitted and variant in only:
                errors.append(f"variant {variant}: {ref} is not fitted, but its {field_name} field ({raw!r}) "
                              f"says this variant needs it")
    return errors


def check_board_parity(netlists: dict[str, Netlist], footprints: dict[str, Part]) -> list[str]:
    """Each footprint must be DNP in the same variants as its symbol."""
    errors = []
    for variant, nl in netlists.items():
        for ref in sorted(footprints, key=ref_key):
            if ref not in nl.components:
                continue  # footprint/symbol parity itself is DRC's job (--schematic-parity)
            sch, pcb = nl.components[ref].fitted(variant), footprints[ref].fitted(variant)
            if sch != pcb:
                word = {True: "fitted", False: "DNP"}
                errors.append(f"variant {variant}: {ref} is {word[sch]} in the schematic but {word[pcb]} on the "
                              "board; update the board from the schematic")
    return errors


def _allowed(part: Part, allow: list[str], barrier_field: str) -> bool:
    if any(fnmatch.fnmatchcase(part.ref, pattern) for pattern in allow):
        return True
    return bool(barrier_field) and part.fields.get(barrier_field, "").strip().lower() not in FALSEY


def check_isolation(netlist: Netlist, variant: str, gnd: str, iso: str, allow: list[str],
                    barrier_field: str) -> list[str]:
    missing = [n for n in (gnd, iso) if n not in netlist.nets]
    if missing:
        return [f"variant {variant}: the netlist has no net named {n!r}; the isolated variant needs separate "
                f"{gnd!r} and {iso!r} nets (merged or renamed? see --gnd-net/--iso-net)" for n in missing]

    def pins(net: str) -> dict[str, list[str]]:
        found: dict[str, list[str]] = {}
        for ref, pin in netlist.nets[net]:
            if is_fitted(netlist, ref, variant):
                found.setdefault(ref, []).append(pin)
        return found

    errors = []
    gnd_pins, iso_pins = pins(gnd), pins(iso)
    direct = set(gnd_pins) & set(iso_pins)
    for ref in sorted(direct, key=ref_key):
        part = netlist.components[ref]
        if _allowed(part, allow, barrier_field):
            continue
        errors.append(
            f"variant {variant}: {ref} ({part.value_in(variant)}) is fitted and bridges {gnd} "
            f"(pin {', '.join(gnd_pins[ref])}) and {iso} (pin {', '.join(iso_pins[ref])}); set it DNP in this "
            f"variant, or if it is an isolation-barrier part allow it (--allow-bridge {ref}"
            + (f", or give it a non-empty {barrier_field} field" if barrier_field else "") + ")")

    # Continuity through fitted 0 ohm links: breadth-first from gnd over nets.
    links: dict[str, set[str]] = {}  # ref -> nets it shorts together
    for net, nodes in netlist.nets.items():
        for ref, _pin in nodes:
            part = netlist.components.get(ref)
            if (part and ref not in direct and part.fitted(variant) and is_zero_ohm(part.value_in(variant))
                    and not _allowed(part, allow, barrier_field)):
                links.setdefault(ref, set()).add(net)
    by_net: dict[str, list[str]] = {}
    for ref, joined in links.items():
        if len(joined) > 1:
            for net in joined:
                by_net.setdefault(net, []).append(ref)
    came_from: dict[str, tuple[str, str] | None] = {gnd: None}
    queue = [gnd]
    while queue and iso not in came_from:
        net = queue.pop(0)
        for ref in sorted(by_net.get(net, []), key=ref_key):
            for other in sorted(links[ref]):
                if other not in came_from:
                    came_from[other] = (net, ref)
                    queue.append(other)
    if iso in came_from:
        path, net = [iso], iso
        while came_from[net] is not None:
            prev, ref = came_from[net]
            path[:0] = [prev, f"[{ref}]"]
            net = prev
        errors.append(f"variant {variant}: {gnd} and {iso} are joined through fitted 0 ohm links: "
                      + " - ".join(path) + "; set a link DNP in this variant")
    return errors


def file_part(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)


def export_netlist(kicad_cli: str, schematic: Path, variant: str | None, out: Path) -> str | None:
    """Export one netlist. Returns an error message, or None on success."""
    cmd = [kicad_cli, "sch", "export", "netlist"]
    if variant is not None:
        cmd += ["--variant", variant]
    cmd += ["--format", "kicadsexpr", "-o", str(out), str(schematic)]
    out.unlink(missing_ok=True)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as exc:
        return f"could not run {kicad_cli}: {exc}"
    out.with_suffix(".log").write_text(f"$ {' '.join(cmd)}\n{proc.stdout}{proc.stderr}")
    if proc.returncode != 0 or not out.is_file():
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or [""]
        return f"netlist export failed (kicad-cli exit {proc.returncode}): {tail[0]}".rstrip(": ")
    return None


def check_project(project: dict, root: Path, kicad_cli: str, out_dir: Path, opts: argparse.Namespace) -> dict:
    """Returns {"name", "errors", "notes", "rows"}; rows are (variant, not-fitted count, isolation, ok)."""
    name = project["name"]
    result = {"name": name, "errors": [], "notes": [], "rows": []}
    errors: list[str] = result["errors"]
    schematic = root / project["schematic"]
    if not schematic.is_file():
        errors.append(f"{project['schematic']}: schematic not found")
        return result
    slug = project.get("slug") or file_part(name)

    def load(variant: str | None) -> Netlist | None:
        label = "default netlist" if variant is None else f"variant {variant}"
        out = out_dir / f"{slug}-{'default' if variant is None else file_part(variant)}.net"
        problem = export_netlist(kicad_cli, schematic, variant, out)
        if problem is None:
            try:
                return parse_netlist(out.read_text(encoding="utf-8"))
            except (ValueError, OSError) as exc:
                problem = f"unreadable netlist {out.name} ({exc})"
        errors.append(f"{label}: {problem}")
        return None

    base = load(None)
    if base is None:
        return result

    footprints: dict[str, Part] | None = None
    board_variants: list[str] = []
    pcb = root / project["pcb"] if project.get("pcb") else None
    if pcb is not None and pcb.is_file():
        try:
            board_variants, footprints = parse_board(pcb.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            errors.append(f"{project['pcb']}: not a readable KiCad PCB ({exc})")

    variants = list(dict.fromkeys(base.variants + board_variants))
    if not variants:
        result["notes"].append("no design variants declared; nothing to check")
        return result
    if footprints is not None and base.variants:
        for v in variants:
            if v not in board_variants:
                errors.append(f"design variant {v!r} is declared in the schematic but not on the board; "
                              "update the board from the schematic")
            elif v not in base.variants:
                errors.append(f"design variant {v!r} is declared on the board but not in the schematic")

    netlists: dict[str, Netlist] = {}
    for v in variants:
        nl = load(v)
        if nl is not None:
            netlists[v] = nl
    all_refs = sorted({r for nl in [base, *netlists.values()] for r in nl.components}, key=ref_key)

    fitting_errors = check_only_field(netlists, opts.only_field) if opts.only_field else []
    if footprints is not None:
        fitting_errors += check_board_parity(netlists, footprints)
    errors += fitting_errors

    for v in variants:
        if v not in netlists:
            result["rows"].append((v, "–", "–", False))
            continue
        dnp = not_fitted(netlists[v], v, all_refs)
        (out_dir / f"{slug}-{file_part(v)}.dnp.txt").write_text("".join(f"{r}\n" for r in dnp), encoding="utf-8")
        ok = not any(e.startswith(f"variant {v}:") for e in fitting_errors)
        isolation = "not isolated"
        if v in opts.isolated_variant:
            iso_errors = check_isolation(netlists[v], v, opts.gnd_net, opts.iso_net, opts.allow_bridge,
                                         opts.barrier_field)
            errors += iso_errors
            isolation = f"{opts.gnd_net} / {opts.iso_net} " + ("bridged" if iso_errors else "separate")
            ok = ok and not iso_errors
        result["rows"].append((v, len(dnp), isolation, ok))
    if not any(v in opts.isolated_variant for v in variants):
        result["notes"].append(f"no isolated variant ({', '.join(opts.isolated_variant) or 'none configured'}) "
                               "is declared; isolation not checked")
    return result


def summary_markdown(results: list[dict]) -> str:
    lines = []
    for r in results:
        lines += [f"### Variant netlists: `{r['name']}`", ""]
        if r["rows"]:
            lines += ["| Variant | Not fitted | Isolation | Result |", "|---|---|---|---|"]
            lines += [f"| {v} | {count} | {iso} | {'✅ pass' if ok else '❌ fail'} |" for v, count, iso, ok in r["rows"]]
            lines.append("")
        lines += [f"- {n}" for n in r["notes"]]
        if r["errors"]:
            lines += [f"❌ {len(r['errors'])} problem(s):", ""]
            lines += [f"- {e}" for e in r["errors"][:MAX_LISTED]]
            if len(r["errors"]) > MAX_LISTED:
                lines.append(f"- …and {len(r['errors']) - MAX_LISTED} more (see the job log)")
        elif r["rows"]:
            checked_iso = any(iso != "not isolated" for _, _, iso, _ in r["rows"])
            lines.append("✅ fitting and isolation checks passed" if checked_iso else "✅ fitting checks passed")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="repository root")
    ap.add_argument("--project-json", default=os.environ.get("PROJECT_JSON"),
                    help="one plan entry from select_projects.py (default: $PROJECT_JSON, else every project)")
    ap.add_argument("--kicad-cli", default=os.environ.get("KICAD_CLI", "kicad-cli"))
    ap.add_argument("--out", default="kicad-reports", help="directory for netlists, logs and DNP lists")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY"),
                    help="append a Markdown summary to this file")
    ap.add_argument("--gnd-net", default="GND", help="device-side ground net (default: GND)")
    ap.add_argument("--iso-net", default="GND_ISO", help="isolated radio-side ground net (default: GND_ISO)")
    ap.add_argument("--isolated-variant", action="append", default=[], metavar="VARIANT",
                    help="variant that must keep the grounds apart; repeatable (default: none)")
    ap.add_argument("--allow-bridge", action="append", default=[], metavar="REF",
                    help="refdes (or glob) of an isolation-barrier part that may connect to both grounds, "
                         "e.g. the Y capacitor; repeatable")
    ap.add_argument("--barrier-field", default="IsolationBarrier",
                    help="symbol field that marks an isolation-barrier part when non-empty "
                         "(default: IsolationBarrier; '' to disable)")
    ap.add_argument("--only-field", default="VariantOnly",
                    help="symbol field listing the only variants a part is fitted in "
                         "(default: VariantOnly; '' to disable)")
    args = ap.parse_args(argv)
    root = Path(args.root)

    if args.project_json:
        projects = [json.loads(args.project_json)]
    else:
        projects = select([], find_projects(root), root, run_all=True)

    annotate = os.environ.get("GITHUB_ACTIONS") == "true"
    results = []
    if projects:
        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        results = [check_project(p, root, args.kicad_cli, out_dir, args) for p in projects]
    failed = 0
    for r in results:
        for note in r["notes"]:
            print(f"{r['name']}: {note}")
        for e in r["errors"]:
            failed += 1
            print(f"::error::{r['name']}: {e}" if annotate else f"error: {r['name']}: {e}")
    if results and args.summary:
        with open(args.summary, "a", encoding="utf-8") as fh:
            fh.write(summary_markdown(results))
    if failed:
        print(f"Variant netlist check failed: {failed} problem(s)")
        return 1
    checked = sum(len(r["rows"]) for r in results)
    print(f"Variant netlist check passed: {len(results)} project(s), {checked} variant netlist(s) checked"
          + ("" if checked else " (nothing to check)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
