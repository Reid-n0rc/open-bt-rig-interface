#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Pin-map QA gate for every schematic symbol and footprint (ADR-0013 Decision 4, REQ-TOOL-007).

Compares datasheet-derived pin-map CSV files (`hardware/lib/pinmaps/<part>.csv`)
against every fitted non-exempt schematic part across `<Default>` and every
declared design variant:

1. Exempt vs non-exempt classification: only two-pad non-polarised passives
   (R, C, L, FB) are exempt. Every other fitted part (excluding virtual `#*`
   symbols and 0-pin mechanical parts without a `Pinmap` field) must carry a
   valid `Pinmap` field inside `--pinmaps-dir`.
2. Symbol pin numbers, names and electrical types: checked against project
   `.kicad_sym` libraries (via `sym-lib-table`), embedded schematic
   `(lib_symbols ...)`, and exported `kicadxml` `<libparts>`, including
   multi-unit symbols, stacked pins and `(extends ...)` inheritance.
3. Footprint pad numbers: resolves `.kicad_mod` via `fp-lib-table`,
   `--fp-lib-dir` and stock KiCad footprint directories, checks the pin-map
   `Footprint` header, and verifies exact pad-set equality (including exposed
   and numbered mounting/shield pads; ignoring unnumbered NPTH holes).
4. Expected-net patterns: checks `expected_net` (pipe-separated `fnmatchcase`
   patterns against full and leaf net names; unconnected pins never match).
5. Variant field overrides: verifies overridden parts have valid pin maps and
   footprints and match `<Default>` pad for pad (pads, names, electrical types).
6. Provenance and manifest check: enforces all 6 required CSV headers,
   `Datasheet-Ref` presence in `docs/references/manifest.json`, and
   `Checked-by != Entered-by`.
"""

from __future__ import annotations

import argparse
import csv
import fnmatch
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from kicad_files import child, child_value, children, parse_sexpr
from select_projects import find_projects, select

REQUIRED_HEADERS = (
    "Footprint",
    "Datasheet-Ref",
    "Datasheet-Rev",
    "Datasheet-Page",
    "Entered-by",
    "Checked-by",
)
REQUIRED_CSV_COLUMNS = ("pad", "pin_name", "electrical_type", "expected_net")
VALID_ELECTRICAL_TYPES = frozenset({
    "input",
    "output",
    "bidirectional",
    "tri_state",
    "passive",
    "free",
    "unspecified",
    "power_in",
    "power_out",
    "open_collector",
    "open_emitter",
    "no_connect",
})
EXEMPT_REF_PREFIXES = frozenset({"R", "C", "L", "FB"})
NEGATED_POLAR_RE = re.compile(r"\b(?:un|non[-_ ]?|bi[-_ ]?)polari[sz](?:ed|ing|ation)?\b")
POLARISED_RE = re.compile(
    r"(?:(?<![a-z])polari[sz](?:ed|ation)?|electrolytic|tantalum|(?<![a-z0-9])(?:cp_|cp[12](?![a-z0-9]))|_pol(?![a-z]))"
)
POLARISED_PIN_NAMES = (
    frozenset({"+", "-"}),
    frozenset({"a", "k"}),
    frozenset({"anode", "cathode"}),
)
FALSEY_DNP = frozenset({"0", "no", "false"})
STOCK_FP_DIRS = (
    Path("/usr/share/kicad/footprints"),
    Path("/usr/local/share/kicad/footprints"),
    Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"),
)
STOCK_SYM_DIRS = (
    Path("/usr/share/kicad/symbols"),
    Path("/usr/local/share/kicad/symbols"),
    Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"),
)
KICAD_FP_VAR_RE = re.compile(r"^KICAD\d*_FOOTPRINT_DIR$")
KICAD_SYM_VAR_RE = re.compile(r"^KICAD\d*_SYMBOL_DIR$")
SUBSYMBOL_RE = re.compile(r"^(.*)_(\d+)_(\d+)$")
REF_PREFIX_RE = re.compile(r"^([A-Za-z]+)")
VAR_RE = re.compile(r"\$\{([^}]+)\}")
MAX_LISTED = 20


@dataclass
class PinRow:
    pad: str
    pin_name: str
    electrical_type: str
    expected_net: str = ""


@dataclass
class Pinmap:
    path: Path
    headers: dict[str, str] = field(default_factory=dict)
    pins: dict[str, PinRow] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


@dataclass
class SymbolPin:
    num: str
    name: str
    electrical_type: str


@dataclass
class Component:
    ref: str
    value: str = ""
    footprint: str = ""
    lib: str = ""
    part: str = ""
    description: str = ""
    fields: dict[str, str] = field(default_factory=dict)
    dnp: bool = False

    @property
    def pinmap(self) -> str:
        return self.fields.get("Pinmap", "").strip()


@dataclass
class XmlNetlist:
    variants: list[str]
    components: dict[str, Component]
    libparts: dict[tuple[str, str], tuple[str, list[SymbolPin]]]  # (lib, part) -> (description, pins)
    pin_nets: dict[tuple[str, str], list[str]]  # (ref, pin) -> [net_name, ...]
    errors: list[str] = field(default_factory=list)


def _norm_pin_name(name: str) -> str:
    """Normalize KiCad unnamed pins ('') and CSV unnamed sentinel ('~') to '~'."""
    return "~" if name in ("", "~") else name


def _is_safe_fp_component(value: str) -> bool:
    return not (
        "/" in value
        or "\\" in value
        or ".." in value
        or ":" in value
        or Path(value).is_absolute()
    )


def natural_key(text: str) -> list:
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", text)]


def file_part(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)


def _expand_vars(uri: str, project_dir: Path) -> str:
    def repl(m: re.Match) -> str:
        var = m.group(1)
        if var == "KIPRJMOD":
            return str(project_dir)
        if var in os.environ:
            return os.environ[var]
        if KICAD_FP_VAR_RE.match(var):
            for d in STOCK_FP_DIRS:
                if d.is_dir():
                    return str(d)
        elif KICAD_SYM_VAR_RE.match(var):
            for d in STOCK_SYM_DIRS:
                if d.is_dir():
                    return str(d)
        return m.group(0)

    return VAR_RE.sub(repl, uri)


def load_manifest_ids(manifest_path: Path) -> tuple[set[str] | None, str | None]:
    """Load valid reference IDs from docs/references/manifest.json."""
    if not manifest_path.is_file():
        return None, f"reference manifest not found: {manifest_path}"
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"unreadable reference manifest {manifest_path}: {exc}"
    refs = data.get("references") if isinstance(data, dict) else None
    if not isinstance(refs, list):
        return None, f"invalid reference manifest {manifest_path}: expected top-level 'references' list"
    ids = {r["id"] for r in refs if isinstance(r, dict) and isinstance(r.get("id"), str) and r["id"]}
    return ids, None


def parse_pinmap(path: Path, valid_manifest_ids: set[str] | None, manifest_error: str | None = None) -> Pinmap:
    """Parse and validate a pin-map CSV file (headers, provenance, manifest ref, rows)."""
    pm = Pinmap(path=path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        pm.errors.append(f"could not read pin map (expected UTF-8): {exc}")
        return pm

    lines = text.splitlines()
    csv_start = None
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            body = stripped[1:].strip()
            if body.casefold().startswith("spdx-"):
                continue
            if ":" in body:
                key, val = body.split(":", 1)
                key_norm = key.strip().casefold()
                if key_norm:
                    pm.headers[key_norm] = val.strip()
            continue
        csv_start = idx
        break

    # Required headers check
    for hdr in REQUIRED_HEADERS:
        val = pm.headers.get(hdr.casefold(), "").strip()
        if not val:
            pm.errors.append(f"missing or empty required header '# {hdr}: ...'")

    entered = pm.headers.get("entered-by", "").strip()
    checked = pm.headers.get("checked-by", "").strip()
    if entered and checked and checked.casefold() == entered.casefold():
        pm.errors.append(
            f"Checked-by ({checked!r}) must differ from Entered-by ({entered!r}); "
            "a second person or different agent must verify the pin map"
        )

    ds_ref = pm.headers.get("datasheet-ref", "").strip()
    if ds_ref:
        if valid_manifest_ids is None:
            pm.errors.append(manifest_error or f"cannot verify Datasheet-Ref {ds_ref!r}: manifest unavailable")
        elif ds_ref not in valid_manifest_ids:
            pm.errors.append(f"Datasheet-Ref {ds_ref!r} not found in reference manifest")

    if csv_start is None:
        pm.errors.append("missing CSV header row (expected pad,pin_name,electrical_type,expected_net)")
        return pm

    phys_lines: list[int] = []
    csv_lines: list[str] = []
    for phys_no, raw_ln in enumerate(lines[csv_start:], start=csv_start + 1):
        if not raw_ln.strip() or raw_ln.lstrip().startswith("#"):
            continue
        phys_lines.append(phys_no)
        csv_lines.append(raw_ln)
    if not csv_lines:
        pm.errors.append("missing CSV header row")
        return pm

    cur_line = [phys_lines[0]]

    def _csv_line_iter():
        for i, ln in enumerate(csv_lines):
            cur_line[0] = phys_lines[i]
            yield ln

    reader = csv.DictReader(_csv_line_iter())
    fieldnames = [f.strip() for f in (reader.fieldnames or [])]
    missing_cols = [c for c in REQUIRED_CSV_COLUMNS if c not in fieldnames]
    if missing_cols:
        pm.errors.append(f"CSV line {phys_lines[0]}: header missing required column(s): {', '.join(missing_cols)}")
        return pm

    row_count = 0
    for raw_row in reader:
        line_no = cur_line[0]
        # Normalise keys in case header had surrounding whitespace
        if None in raw_row:
            pm.errors.append(f"CSV line {line_no}: unexpected extra column(s) {raw_row[None]!r}")
            continue
        row = {k.strip(): (v or "").strip() for k, v in raw_row.items() if k is not None}
        if not any(row.values()):
            continue
        row_count += 1
        pad = row.get("pad", "")
        pin_name = row.get("pin_name", "")
        etype = row.get("electrical_type", "")
        expected_net = row.get("expected_net", "")

        if not pad:
            pm.errors.append(f"CSV line {line_no}: empty pad number")
            continue
        if not pin_name:
            pm.errors.append(f"CSV line {line_no} (pad {pad!r}): empty pin_name")
        if etype not in VALID_ELECTRICAL_TYPES:
            pm.errors.append(
                f"CSV line {line_no} (pad {pad!r}): invalid electrical_type {etype!r} "
                f"(valid: {', '.join(sorted(VALID_ELECTRICAL_TYPES))})"
            )
        if pad in pm.pins:
            pm.errors.append(f"CSV line {line_no}: duplicate pad {pad!r}")
            continue
        pm.pins[pad] = PinRow(pad=pad, pin_name=pin_name, electrical_type=etype, expected_net=expected_net)

    if row_count == 0:
        pm.errors.append("pin map contains no pin rows")

    return pm


def resolve_pinmap_path(pinmaps_dir: Path, raw_name: str) -> tuple[Path | None, str | None]:
    """Resolve a component's Pinmap field inside `pinmaps_dir`, rejecting path traversal."""
    name = raw_name.strip()
    if not name:
        return None, "empty Pinmap field"
    if (
        "/" in name
        or "\\" in name
        or ".." in PurePosixPath(name).parts
        or ".." in name
        or ":" in name
        or Path(name).is_absolute()
    ):
        return None, f"Pinmap {raw_name!r} contains disallowed path characters or traversal"
    filename = name if name.lower().endswith(".csv") else f"{name}.csv"
    base = pinmaps_dir.resolve()
    candidate = (pinmaps_dir / filename).resolve()
    if not candidate.is_relative_to(base) or candidate == base:
        return None, f"Pinmap {raw_name!r} resolves outside pinmaps directory"
    return candidate, None


def is_exempt_passive(comp: Component, pins: list[SymbolPin]) -> bool:
    """True ONLY for two-pad non-polarised passives (R, C, L, FB)."""
    m = REF_PREFIX_RE.match(comp.ref)
    prefix = m.group(1).upper() if m else ""
    if prefix not in EXEMPT_REF_PREFIXES:
        return False
    if len(pins) != 2 or len({p.num for p in pins}) != 2:
        return False
    if any(p.electrical_type != "passive" for p in pins):
        return False
    pin_names = frozenset(p.name.strip().casefold() for p in pins)
    if pin_names in POLARISED_PIN_NAMES:
        return False
    haystack = " ".join((comp.part, comp.description, comp.footprint)).casefold()
    haystack = NEGATED_POLAR_RE.sub(" ", haystack)
    if POLARISED_RE.search(haystack):
        return False
    return True


def is_unconnected_net(net_name: str | None) -> bool:
    if not net_name:
        return True
    leaf = net_name.rsplit("/", 1)[-1]
    return net_name.startswith("unconnected-(") or leaf.startswith("unconnected-(")


def net_matches_pattern(net_name: str | None, expected_net: str) -> bool:
    """Match a net name against pipe-separated fnmatchcase patterns.
    Unconnected nets never match a non-empty pattern."""
    if is_unconnected_net(net_name):
        return False
    assert net_name is not None
    full = net_name
    leaf = net_name.rsplit("/", 1)[-1]
    candidates = (full, leaf) if leaf != full else (full,)
    patterns = [p.strip() for p in expected_net.split("|") if p.strip()]
    return any(fnmatch.fnmatchcase(cand, pat) for pat in patterns for cand in candidates)


def design_variants(tree: list) -> list[str]:
    names: list[str] = []
    for group in children(tree, "variants"):
        for variant in children(group, "variant"):
            name = child_value(variant, "name")
            if isinstance(name, str) and name not in names:
                names.append(name)
    return names


def _parse_symbol_table(symbol_nodes: list[list]) -> dict[str, list[SymbolPin]]:
    """Extract pins per symbol from a list of top-level `(symbol ...)` nodes,
    supporting multi-unit sub-symbols and `(extends ...)` inheritance."""
    raw: dict[str, tuple[str | None, list[SymbolPin]]] = {}

    def extract_pins(node: list) -> list[SymbolPin]:
        found: list[SymbolPin] = []
        for pin in children(node, "pin"):
            etype = pin[1] if len(pin) > 1 and isinstance(pin[1], str) else ""
            name = child_value(pin, "name")
            num = child_value(pin, "number")
            found.append(SymbolPin(
                num=str(num) if isinstance(num, str) else "",
                name=str(name) if isinstance(name, str) else "",
                electrical_type=etype,
            ))
        return found

    for sym in symbol_nodes:
        if len(sym) < 2 or not isinstance(sym[1], str):
            continue
        sym_name = sym[1]
        extends = child_value(sym, "extends")
        extends_str = str(extends) if isinstance(extends, str) else None

        primary: list[SymbolPin] = extract_pins(sym)
        alt: list[SymbolPin] = []
        for sub in children(sym, "symbol"):
            sub_name = sub[1] if len(sub) > 1 and isinstance(sub[1], str) else ""
            sub_pins = extract_pins(sub)
            m = SUBSYMBOL_RE.match(sub_name)
            if m and int(m.group(3)) not in (0, 1):
                alt.extend(sub_pins)
            else:
                primary.extend(sub_pins)
        own_pins = primary if primary or not alt else alt
        raw[sym_name] = (extends_str, own_pins)

    resolved: dict[str, list[SymbolPin]] = {}

    def resolve(name: str, seen: set[str]) -> list[SymbolPin]:
        if name in resolved:
            return resolved[name]
        if name in seen or name not in raw:
            return []
        seen = seen | {name}
        extends_name, own = raw[name]
        inherited: list[SymbolPin] = []
        if extends_name:
            target = extends_name
            if target not in raw and ":" in name and ":" not in target:
                target = f"{name.split(':', 1)[0]}:{target}"
            inherited = resolve(target, seen)
        combined = inherited + own
        resolved[name] = combined
        return combined

    for sym_name in raw:
        resolve(sym_name, set())
    return resolved


def parse_lib_table(path: Path, expected_head: str, project_dir: Path) -> tuple[dict[str, Path], str | None]:
    """Parse sym-lib-table or fp-lib-table into {lib_name: resolved_path}."""
    if not path.is_file():
        return {}, None
    try:
        tree = parse_sexpr(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return {}, f"{path.name}: unreadable library table ({exc})"
    if tree[0] != expected_head:
        return {}, f"{path.name}: expected ({expected_head} ...)"
    libs: dict[str, Path] = {}
    for lib in children(tree, "lib"):
        name = child_value(lib, "name")
        uri = child_value(lib, "uri")
        if isinstance(name, str) and isinstance(uri, str):
            expanded = _expand_vars(uri, project_dir)
            p = Path(expanded)
            if not p.is_absolute():
                p = project_dir / p
            libs[name] = p
    return libs, None


def load_sym_lib(path: Path) -> tuple[dict[str, list[SymbolPin]] | None, str | None]:
    try:
        tree = parse_sexpr(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return None, f"{path}: unreadable symbol library ({exc})"
    if tree[0] != "kicad_symbol_lib":
        return None, f"{path}: expected (kicad_symbol_lib ...)"
    return _parse_symbol_table(children(tree, "symbol")), None


def load_embedded_symbols(root_schematic: Path) -> tuple[dict[str, list[tuple[str, list[SymbolPin]]]], list[str], list[str]]:
    """Walk root schematic and any hierarchical sub-sheets.
    Returns (embedded_symbols: {lib:part -> [(sheet_name, pins)]}, variants, errors)."""
    embedded: dict[str, list[tuple[str, list[SymbolPin]]]] = {}
    variants: list[str] = []
    errors: list[str] = []
    visited: set[Path] = set()
    queue: list[Path] = [root_schematic]

    while queue:
        sch = queue.pop(0)
        resolved = sch.resolve()
        if resolved in visited:
            continue
        visited.add(resolved)
        if not sch.is_file():
            if sch == root_schematic:
                errors.append(f"{sch.name}: schematic not found")
            continue
        try:
            tree = parse_sexpr(sch.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            errors.append(f"{sch.name}: unreadable schematic ({exc})")
            continue
        if tree[0] != "kicad_sch":
            errors.append(f"{sch.name}: expected (kicad_sch ...)")
            continue
        if sch == root_schematic:
            variants = design_variants(tree)
        for ls in children(tree, "lib_symbols"):
            syms = _parse_symbol_table(children(ls, "symbol"))
            for key, pins in syms.items():
                sig = [(p.num, p.name, p.electrical_type) for p in pins]
                existing = embedded.setdefault(key, [])
                if not any([(p.num, p.name, p.electrical_type) for p in ep] == sig for _, ep in existing):
                    existing.append((sch.name, pins))
        for sheet in children(tree, "sheet"):
            for prop in children(sheet, "property"):
                if len(prop) > 2 and prop[1] == "Sheetfile" and isinstance(prop[2], str):
                    sub_path = sch.parent / prop[2]
                    if sub_path.is_file():
                        queue.append(sub_path)

    return embedded, variants, errors


def parse_footprint_pads(path: Path) -> tuple[set[str] | None, str | None]:
    """Return unique non-empty pad numbers from a .kicad_mod file."""
    try:
        tree = parse_sexpr(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return None, f"{path}: unreadable footprint ({exc})"
    if tree[0] not in ("footprint", "module"):
        return None, f"{path}: expected (footprint ...) or (module ...)"
    pads: set[str] = set()
    for pad in children(tree, "pad"):
        if len(pad) > 1 and isinstance(pad[1], str):
            num = pad[1].strip()
            if num:
                pads.add(num)
    return pads, None


def _xml_dnp_property(elem: ET.Element) -> bool | None:
    """Detect `<property name="dnp"/>` or `<property name="dnp" value="..."/>`."""
    for prop in elem.findall("property"):
        if (prop.attrib.get("name") or "").strip().casefold() == "dnp":
            val = prop.attrib.get("value")
            if val is None:
                return True
            return val.strip().casefold() not in FALSEY_DNP
    return None


def _xml_fields(elem: ET.Element) -> dict[str, str]:
    found: dict[str, str] = {}
    for group in elem.findall("fields"):
        for f in group.findall("field"):
            name = f.attrib.get("name")
            if name:
                found[name] = (f.text or "").strip()
    return found


def parse_kicadxml(text: str, variant: str | None = None) -> XmlNetlist:
    """Parse a KiCad XML netlist (`--format kicadxml`) for `variant` (None = <Default>)."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"invalid XML netlist: {exc}") from exc
    if root.tag != "export":
        raise ValueError(f"not a KiCad XML netlist: expected <export>, got <{root.tag}>")

    variants: list[str] = []
    for vgroup in root.findall("variants"):
        for v in vgroup.findall("variant"):
            vname = v.attrib.get("name")
            if vname and vname not in variants:
                variants.append(vname)

    libparts: dict[tuple[str, str], tuple[str, list[SymbolPin]]] = {}
    lp_group = root.find("libparts")
    if lp_group is not None:
        for lp in lp_group.findall("libpart"):
            lib = lp.attrib.get("lib", "")
            part = lp.attrib.get("part", "")
            desc = (lp.findtext("description") or "").strip()
            pins: list[SymbolPin] = []
            pins_elem = lp.find("pins")
            if pins_elem is not None:
                for p in pins_elem.findall("pin"):
                    pins.append(SymbolPin(
                        num=p.attrib.get("num", ""),
                        name=p.attrib.get("name", ""),
                        electrical_type=p.attrib.get("type", ""),
                    ))
            libparts[(lib, part)] = (desc, pins)

    components: dict[str, Component] = {}
    parse_errors: list[str] = []
    comps_elem = root.find("components")
    if comps_elem is not None:
        for comp in comps_elem.findall("comp"):
            ref = comp.attrib.get("ref", "")
            if not ref:
                continue
            if ref in components:
                parse_errors.append(f"duplicate component ref {ref!r} in netlist")
                continue
            fields = _xml_fields(comp)
            value = (comp.findtext("value") or "").strip() or fields.get("Value", "")
            footprint = (comp.findtext("footprint") or "").strip() or fields.get("Footprint", "")
            ls = comp.find("libsource")
            lib = ls.attrib.get("lib", "") if ls is not None else ""
            part = ls.attrib.get("part", "") if ls is not None else ""
            ls_desc = ls.attrib.get("description", "").strip() if ls is not None else ""
            lp_desc = libparts.get((lib, part), ("", []))[0]
            description = (
                (comp.findtext("description") or "").strip()
                or fields.get("Description", "")
                or ls_desc
                or lp_desc
            )
            dnp = bool(_xml_dnp_property(comp))

            if variant is not None:
                for vgroup in comp.findall("variants"):
                    for v in vgroup.findall("variant"):
                        if v.attrib.get("name") != variant:
                            continue
                        vdnp = _xml_dnp_property(v)
                        if vdnp is not None:
                            dnp = vdnp
                        vfields = _xml_fields(v)
                        if vfields:
                            fields.update(vfields)
                            if "Footprint" in vfields:
                                footprint = vfields["Footprint"]
                            if "Value" in vfields:
                                value = vfields["Value"]
                            if "Description" in vfields:
                                description = vfields["Description"]
                        vval = v.findtext("value")
                        if vval is not None and vval.strip():
                            value = vval.strip()
                        vfp = v.findtext("footprint")
                        if vfp is not None and vfp.strip():
                            footprint = vfp.strip()
                        vls = v.find("libsource")
                        if vls is not None:
                            lib = vls.attrib.get("lib", lib)
                            part = vls.attrib.get("part", part)

            components[ref] = Component(
                ref=ref,
                value=value,
                footprint=footprint,
                lib=lib,
                part=part,
                description=description,
                fields=fields,
                dnp=dnp,
            )

    pin_nets: dict[tuple[str, str], list[str]] = {}
    nets_elem = root.find("nets")
    if nets_elem is not None:
        for net in nets_elem.findall("net"):
            net_name = net.attrib.get("name", "")
            for node in net.findall("node"):
                nref = node.attrib.get("ref", "")
                npin = node.attrib.get("pin", "")
                if nref and npin:
                    pin_nets.setdefault((nref, npin), []).append(net_name)

    return XmlNetlist(variants=variants, components=components, libparts=libparts, pin_nets=pin_nets, errors=parse_errors)


def export_kicadxml(kicad_cli: str, schematic: Path, variant: str | None, out: Path) -> str | None:
    """Export one kicadxml netlist. Returns error message or None on success."""
    cmd = [kicad_cli, "sch", "export", "netlist"]
    if variant is not None:
        cmd += ["--variant", variant]
    cmd += ["--format", "kicadxml", "-o", str(out), str(schematic)]
    out.unlink(missing_ok=True)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as exc:
        return f"could not run {kicad_cli}: {exc}"
    out.with_suffix(".log").write_text(f"$ {' '.join(cmd)}\n{proc.stdout}{proc.stderr}", encoding="utf-8")
    if proc.returncode != 0 or not out.is_file():
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or [""]
        return f"netlist export failed (kicad-cli exit {proc.returncode}): {tail[0]}".rstrip(": ")
    return None


def resolve_footprint_mod(
    footprint: str,
    fp_table: dict[str, Path],
    fp_lib_dirs: list[Path],
) -> Path | None:
    """Locate `<fp_name>.kicad_mod` via fp-lib-table, --fp-lib-dir, or stock KiCad dirs.
    Rejects path traversal and symlinks resolving outside their library root."""
    if ":" in footprint:
        fp_lib, fp_name = footprint.split(":", 1)
    else:
        fp_lib, fp_name = "", footprint
    fp_lib = fp_lib.strip()
    fp_name = fp_name.strip()
    if not fp_name or not _is_safe_fp_component(fp_name):
        return None
    if fp_lib and not _is_safe_fp_component(fp_lib):
        return None
    filename = f"{fp_name}.kicad_mod"

    candidates: list[tuple[Path, Path]] = []
    if fp_lib and fp_lib in fp_table:
        base = fp_table[fp_lib]
        candidates.append((base, base / filename))
    for d in fp_lib_dirs:
        if fp_lib:
            candidates.append((d, d / f"{fp_lib}.pretty" / filename))
            candidates.append((d, d / fp_lib / filename))
        candidates.append((d, d / filename))
    if fp_lib:
        for stock in STOCK_FP_DIRS:
            if stock.is_dir():
                candidates.append((stock, stock / f"{fp_lib}.pretty" / filename))

    for base_dir, cand in candidates:
        if cand.is_file():
            try:
                if cand.resolve().is_relative_to(base_dir.resolve()):
                    return cand
            except OSError:
                continue
    return None


def _check_symbol_pins(
    vlabel: str,
    ref: str,
    source_label: str,
    sym_pins: list[SymbolPin],
    pinmap: Pinmap,
) -> list[str]:
    errors: list[str] = []
    sym_pads = {p.num for p in sym_pins}
    pm_pads = set(pinmap.pins)

    missing = sorted(pm_pads - sym_pads, key=natural_key)
    extra = sorted(sym_pads - pm_pads, key=natural_key)
    if missing:
        errors.append(f"{vlabel}: {ref}: {source_label} missing pad(s) from pin map: {', '.join(missing)}")
    if extra:
        errors.append(f"{vlabel}: {ref}: {source_label} has extra pad(s) not in pin map: {', '.join(extra)}")

    for sp in sym_pins:
        row = pinmap.pins.get(sp.num)
        if row is None:
            continue
        if _norm_pin_name(sp.name) != _norm_pin_name(row.pin_name):
            errors.append(
                f"{vlabel}: {ref}: {source_label} pad {sp.num!r} name is {sp.name!r}, "
                f"pin map expects {row.pin_name!r}"
            )
        if sp.electrical_type != row.electrical_type:
            errors.append(
                f"{vlabel}: {ref}: {source_label} pad {sp.num!r} electrical type is {sp.electrical_type!r}, "
                f"pin map expects {row.electrical_type!r}"
            )
    return errors


def _compare_pinmaps_pad_for_pad(vlabel: str, ref: str, def_pm: Pinmap, var_pm: Pinmap) -> list[str]:
    errors: list[str] = []
    def_pads = set(def_pm.pins)
    var_pads = set(var_pm.pins)
    missing = sorted(def_pads - var_pads, key=natural_key)
    extra = sorted(var_pads - def_pads, key=natural_key)
    if missing:
        errors.append(
            f"{vlabel}: {ref}: variant pin map ({var_pm.path.name}) missing pad(s) vs <Default> "
            f"({def_pm.path.name}): {', '.join(missing)}"
        )
    if extra:
        errors.append(
            f"{vlabel}: {ref}: variant pin map ({var_pm.path.name}) has extra pad(s) vs <Default> "
            f"({def_pm.path.name}): {', '.join(extra)}"
        )
    for pad in sorted(def_pads & var_pads, key=natural_key):
        drow, vrow = def_pm.pins[pad], var_pm.pins[pad]
        if _norm_pin_name(vrow.pin_name) != _norm_pin_name(drow.pin_name):
            errors.append(
                f"{vlabel}: {ref}: variant override pad {pad!r} pin_name is {vrow.pin_name!r} "
                f"({var_pm.path.name}), <Default> expects {drow.pin_name!r} ({def_pm.path.name})"
            )
        if vrow.electrical_type != drow.electrical_type:
            errors.append(
                f"{vlabel}: {ref}: variant override pad {pad!r} electrical_type is {vrow.electrical_type!r} "
                f"({var_pm.path.name}), <Default> expects {drow.electrical_type!r} ({def_pm.path.name})"
            )
    return errors


def check_project(
    project: dict,
    root: Path,
    kicad_cli: str,
    out_dir: Path,
    pinmaps_dir: Path,
    valid_manifest_ids: set[str] | None,
    manifest_error: str | None = None,
    fp_lib_dirs: list[Path] | None = None,
    pinmap_cache: dict[Path, Pinmap] | None = None,
    already_reported_pinmaps: set[Path] | None = None,
) -> dict:
    """Run all 6 pin-map checks on one KiCad project across <Default> and all declared variants."""
    name = project["name"]
    result: dict = {"name": name, "errors": [], "notes": [], "rows": []}
    errors: list[str] = result["errors"]
    schematic = root / project["schematic"]
    if not schematic.is_file():
        errors.append(f"{project['schematic']}: schematic not found")
        return result

    proj_dir = schematic.parent
    slug = project.get("slug") or file_part(name)
    fp_dirs = list(fp_lib_dirs or [])
    pm_cache: dict[Path, Pinmap] = pinmap_cache if pinmap_cache is not None else {}
    reported_pms: set[Path] = already_reported_pinmaps if already_reported_pinmaps is not None else set()

    # Load project sym-lib-table, fp-lib-table, and embedded schematic symbols
    sym_table, sym_tbl_err = parse_lib_table(proj_dir / "sym-lib-table", "sym_lib_table", proj_dir)
    if sym_tbl_err:
        errors.append(sym_tbl_err)
    fp_table, fp_tbl_err = parse_lib_table(proj_dir / "fp-lib-table", "fp_lib_table", proj_dir)
    if fp_tbl_err:
        errors.append(fp_tbl_err)

    embedded_syms, sch_variants, emb_errs = load_embedded_symbols(schematic)
    errors.extend(emb_errs)

    pcb_variants: list[str] = []
    pcb = root / project["pcb"] if project.get("pcb") else None
    if not sch_variants and pcb is not None and pcb.is_file():
        try:
            pcb_tree = parse_sexpr(pcb.read_text(encoding="utf-8"))
            if pcb_tree[0] == "kicad_pcb":
                pcb_variants = design_variants(pcb_tree)
        except (OSError, UnicodeDecodeError, ValueError):
            pass

    sym_lib_cache: dict[str, dict[str, list[SymbolPin]] | None] = {}
    fp_pad_cache: dict[Path, tuple[set[str] | None, str | None]] = {}

    def get_sym_lib_pins(lib: str, part: str) -> list[SymbolPin] | None:
        if lib not in sym_table:
            return None
        if lib not in sym_lib_cache:
            lib_path = sym_table[lib]
            if not lib_path.is_file():
                if not VAR_RE.search(str(lib_path)):
                    errors.append(f"sym-lib-table library {lib!r}: symbol library file not found: {lib_path}")
                sym_lib_cache[lib] = None
            else:
                syms, err = load_sym_lib(lib_path)
                if err:
                    errors.append(err)
                sym_lib_cache[lib] = syms
        syms = sym_lib_cache[lib]
        return syms.get(part) if syms is not None else None

    def get_pinmap(path: Path) -> Pinmap:
        res = path.resolve()
        if res not in pm_cache:
            pm_cache[res] = parse_pinmap(res, valid_manifest_ids, manifest_error)
        return pm_cache[res]

    def get_fp_pads(mod_path: Path) -> tuple[set[str] | None, str | None]:
        res = mod_path.resolve()
        if res not in fp_pad_cache:
            fp_pad_cache[res] = parse_footprint_pads(res)
        return fp_pad_cache[res]

    def load_netlist(variant: str | None) -> XmlNetlist | None:
        vlabel = "<Default>" if variant is None else f"variant {variant}"
        out = out_dir / f"{slug}-pinmap-{'default' if variant is None else file_part(variant)}.xml"
        problem = export_kicadxml(kicad_cli, schematic, variant, out)
        if problem is None:
            try:
                return parse_kicadxml(out.read_text(encoding="utf-8"), variant=variant)
            except (ValueError, OSError, UnicodeDecodeError) as exc:
                problem = f"unreadable XML netlist {out.name} ({exc})"
        errors.append(f"{vlabel}: {problem}")
        return None

    default_nl = load_netlist(None)
    if default_nl is None:
        return result

    declared_variants = list(dict.fromkeys(sch_variants + pcb_variants + default_nl.variants))
    variant_netlists: dict[str | None, XmlNetlist] = {None: default_nl}
    for v in declared_variants:
        nl = load_netlist(v)
        if nl is not None:
            variant_netlists[v] = nl
        else:
            result["rows"].append((v, 0, 0, False))

    # Track resolved pinmaps per (variant, ref) for Check 5
    resolved_pinmaps: dict[tuple[str | None, str], Pinmap] = {}

    def resolve_pins_for_comp(comp: Component, nl: XmlNetlist) -> list[SymbolPin]:
        if (comp.lib, comp.part) in nl.libparts:
            return nl.libparts[(comp.lib, comp.part)][1]
        emb_list = embedded_syms.get(f"{comp.lib}:{comp.part}")
        if emb_list:
            return emb_list[0][1]
        sl = get_sym_lib_pins(comp.lib, comp.part)
        return sl if sl is not None else []

    for variant in [None, *declared_variants]:
        if variant not in variant_netlists:
            continue
        nl = variant_netlists[variant]
        vname = "<Default>" if variant is None else variant
        vlabel = "<Default>" if variant is None else f"variant {variant}"
        var_errors_before = len(errors)
        for nl_err in nl.errors:
            errors.append(f"{vlabel}: {nl_err}")
        checked_parts = 0
        exempt_parts = 0

        for ref in sorted(nl.components, key=natural_key):
            comp = nl.components[ref]
            # Skip virtual symbols and DNP parts in this variant
            if ref.startswith("#") or comp.dnp:
                continue

            primary_pins = resolve_pins_for_comp(comp, nl)
            has_pinmap = bool(comp.pinmap)

            # Skip 0-pin mechanical parts unless they specify a Pinmap
            if not primary_pins and not has_pinmap and (comp.lib, comp.part) in nl.libparts:
                continue

            exempt = is_exempt_passive(comp, primary_pins)
            if exempt and not has_pinmap:
                exempt_parts += 1
                continue

            checked_parts += 1

            # Check 1: Pinmap field present & valid path
            if not has_pinmap:
                errors.append(
                    f"{vlabel}: {ref} ({comp.lib}:{comp.part}, footprint {comp.footprint or '<none>'}): "
                    "non-exempt part is missing required 'Pinmap' field"
                )
                continue

            pm_path, path_err = resolve_pinmap_path(pinmaps_dir, comp.pinmap)
            if path_err is not None or pm_path is None:
                errors.append(f"{vlabel}: {ref}: {path_err}")
                continue
            if not pm_path.is_file():
                errors.append(f"{vlabel}: {ref}: pin map {pm_path.name!r} not found in {pinmaps_dir}")
                continue

            pm = get_pinmap(pm_path)
            resolved_pinmaps[(variant, ref)] = pm
            if pm.errors and pm_path.resolve() not in reported_pms:
                reported_pms.add(pm_path.resolve())
                for pe in pm.errors:
                    errors.append(f"{pm_path.name}: {pe}")

            if not pm.pins:
                continue

            # Check 2: Symbol pin numbers, names, and electrical types across all available sources
            sources_checked = 0
            sym_lib_pins = get_sym_lib_pins(comp.lib, comp.part)
            if sym_lib_pins is not None:
                sources_checked += 1
                errors.extend(_check_symbol_pins(vlabel, ref, f"symbol library {comp.lib}.kicad_sym", sym_lib_pins, pm))

            emb_entries = embedded_syms.get(f"{comp.lib}:{comp.part}", [])
            for sheet_name, emb_pins in emb_entries:
                sources_checked += 1
                errors.extend(_check_symbol_pins(vlabel, ref, f"embedded symbol ({sheet_name})", emb_pins, pm))

            if (comp.lib, comp.part) in nl.libparts:
                sources_checked += 1
                errors.extend(_check_symbol_pins(vlabel, ref, "netlist <libparts>", nl.libparts[(comp.lib, comp.part)][1], pm))

            if sources_checked == 0:
                errors.append(
                    f"{vlabel}: {ref}: symbol '{comp.lib}:{comp.part}' not found in .kicad_sym, "
                    "embedded lib_symbols, or netlist <libparts>"
                )

            # Check 3: Footprint header match and .kicad_mod pad set equality
            if not comp.footprint:
                errors.append(f"{vlabel}: {ref}: component has no Footprint assigned")
            else:
                pm_fp = pm.headers.get("footprint", "").strip()
                if pm_fp:
                    if ":" in pm_fp:
                        fp_matches = comp.footprint == pm_fp
                    else:
                        fp_matches = comp.footprint.split(":", 1)[-1] == pm_fp
                    if not fp_matches:
                        errors.append(
                            f"{vlabel}: {ref}: component Footprint {comp.footprint!r} does not match "
                            f"pin map header Footprint {pm_fp!r} ({pm.path.name})"
                        )

                mod_path = resolve_footprint_mod(comp.footprint, fp_table, fp_dirs)
                if mod_path is None:
                    errors.append(
                        f"{vlabel}: {ref}: footprint .kicad_mod for {comp.footprint!r} not found "
                        "(check fp-lib-table or --fp-lib-dir)"
                    )
                else:
                    fp_pads, fp_err = get_fp_pads(mod_path)
                    if fp_err is not None or fp_pads is None:
                        errors.append(f"{vlabel}: {ref}: {fp_err}")
                    else:
                        pm_pads = set(pm.pins)
                        missing_fp = sorted(pm_pads - fp_pads, key=natural_key)
                        extra_fp = sorted(fp_pads - pm_pads, key=natural_key)
                        if missing_fp:
                            errors.append(
                                f"{vlabel}: {ref}: footprint {comp.footprint!r} ({mod_path.name}) "
                                f"missing pad(s) from pin map: {', '.join(missing_fp)}"
                            )
                        if extra_fp:
                            errors.append(
                                f"{vlabel}: {ref}: footprint {comp.footprint!r} ({mod_path.name}) "
                                f"has extra pad(s) not in pin map: {', '.join(extra_fp)}"
                            )

            # Check 4: Expected-net pattern check
            for pad in sorted(pm.pins, key=natural_key):
                row = pm.pins[pad]
                if not row.expected_net:
                    continue
                connected_nets = nl.pin_nets.get((ref, pad), [])
                if not connected_nets:
                    errors.append(
                        f"{vlabel}: {ref} pad {pad!r} ({row.pin_name}): pin is unconnected, "
                        f"expected net matching {row.expected_net!r}"
                    )
                    continue
                for actual_net in connected_nets:
                    if is_unconnected_net(actual_net):
                        errors.append(
                            f"{vlabel}: {ref} pad {pad!r} ({row.pin_name}): pin is unconnected ({actual_net!r}), "
                            f"expected net matching {row.expected_net!r}"
                        )
                    elif not net_matches_pattern(actual_net, row.expected_net):
                        errors.append(
                            f"{vlabel}: {ref} pad {pad!r} ({row.pin_name}): connected to net {actual_net!r}, "
                            f"expected net matching {row.expected_net!r}"
                        )

        # Check 5: Variant field override check against <Default>
        if variant is not None:
            for ref in sorted(nl.components, key=natural_key):
                var_comp = nl.components[ref]
                if ref.startswith("#") or var_comp.dnp:
                    continue
                def_comp = default_nl.components.get(ref)
                if def_comp is None:
                    continue
                overridden = (
                    var_comp.footprint != def_comp.footprint
                    or var_comp.pinmap != def_comp.pinmap
                    or var_comp.value != def_comp.value
                    or (var_comp.lib, var_comp.part) != (def_comp.lib, def_comp.part)
                )
                if not overridden:
                    continue

                # Load <Default> pinmap even if def_comp was DNP in <Default>
                def_pm = resolved_pinmaps.get((None, ref))
                if def_pm is None and def_comp.pinmap:
                    dp_path, dp_err = resolve_pinmap_path(pinmaps_dir, def_comp.pinmap)
                    if dp_err is None and dp_path is not None and dp_path.is_file():
                        def_pm = get_pinmap(dp_path)
                var_pm = resolved_pinmaps.get((variant, ref))

                if def_pm is None and var_pm is None:
                    continue
                if def_pm is not None and var_pm is None:
                    errors.append(
                        f"{vlabel}: {ref}: variant overrides component but has no valid pin map "
                        f"matching <Default> ({def_pm.path.name})"
                    )
                    continue
                if def_pm is None and var_pm is not None:
                    if not is_exempt_passive(def_comp, resolve_pins_for_comp(def_comp, default_nl)):
                        errors.append(
                            f"{vlabel}: {ref}: variant overrides component with pin map ({var_pm.path.name}), "
                            "but <Default> has no valid pin map to compare against"
                        )
                    continue
                assert def_pm is not None and var_pm is not None
                if def_pm.pins and var_pm.pins:
                    errors.extend(_compare_pinmaps_pad_for_pad(vlabel, ref, def_pm, var_pm))

        ok = len(errors) == var_errors_before
        result["rows"].append((vname, checked_parts, exempt_parts, ok))

    return result


def summary_markdown(standalone_count: int, standalone_errors: list[str], results: list[dict]) -> str:
    lines: list[str] = ["### Pin-map QA gate", ""]
    if standalone_count or standalone_errors:
        status = "❌ fail" if standalone_errors else "✅ pass"
        lines.append(f"- Pin-map CSV files validated: {standalone_count} ({status})")
        if standalone_errors:
            lines.append("")
            for e in standalone_errors[:MAX_LISTED]:
                lines.append(f"  - {e}")
            if len(standalone_errors) > MAX_LISTED:
                lines.append(f"  - …and {len(standalone_errors) - MAX_LISTED} more (see the job log)")
        lines.append("")

    for r in results:
        lines += [f"#### `{r['name']}`", ""]
        if r["rows"]:
            lines += ["| Variant | Checked parts | Exempt passives | Result |", "|---|---|---|---|"]
            lines += [
                f"| {v} | {checked} | {exempt} | {'✅ pass' if ok else '❌ fail'} |"
                for v, checked, exempt, ok in r["rows"]
            ]
            lines.append("")
        lines += [f"- {n}" for n in r["notes"]]
        if r["errors"]:
            lines += [f"❌ {len(r['errors'])} problem(s):", ""]
            lines += [f"- {e}" for e in r["errors"][:MAX_LISTED]]
            if len(r["errors"]) > MAX_LISTED:
                lines.append(f"- …and {len(r['errors']) - MAX_LISTED} more (see the job log)")
        elif r["rows"]:
            lines.append("✅ all pin-map checks passed")
        lines.append("")
    return "\n".join(lines)


def _resolve_dir(raw: str, root: Path, allow_cwd_fallback: bool = False) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p
    under_root = root / p
    if allow_cwd_fallback and not under_root.exists() and p.exists():
        return p
    return under_root


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="repository root")
    ap.add_argument(
        "--project-json",
        default=os.environ.get("PROJECT_JSON"),
        help="one plan entry from select_projects.py (default: $PROJECT_JSON, else every project)",
    )
    ap.add_argument("--kicad-cli", default=os.environ.get("KICAD_CLI", "kicad-cli"))
    ap.add_argument("--out", default="kicad-reports", help="directory for exported kicadxml netlists and logs")
    ap.add_argument(
        "--summary",
        default=os.environ.get("GITHUB_STEP_SUMMARY"),
        help="append a Markdown summary to this file",
    )
    ap.add_argument("--pinmaps-dir", default="hardware/lib/pinmaps", help="directory containing pin-map CSV files")
    ap.add_argument(
        "--manifest",
        default="docs/references/manifest.json",
        help="path to reference manifest JSON",
    )
    ap.add_argument(
        "--fp-lib-dir",
        action="append",
        default=[],
        metavar="DIR",
        help="extra footprint library directory (repeatable)",
    )
    ap.add_argument(
        "--pinmaps-only",
        action="store_true",
        help="validate all pin-map CSV files without running kicad-cli or requiring a board",
    )
    args = ap.parse_args(argv)
    root = Path(args.root)
    pinmaps_dir = _resolve_dir(args.pinmaps_dir, root)
    manifest_path = _resolve_dir(args.manifest, root)
    fp_lib_dirs = [_resolve_dir(d, root, allow_cwd_fallback=True) for d in args.fp_lib_dir]

    # Discover standalone pinmap CSVs
    csv_files = sorted(pinmaps_dir.glob("*.csv")) if pinmaps_dir.is_dir() else []

    # Discover projects to check (unless --pinmaps-only)
    projects: list[dict] = []
    if not args.pinmaps_only:
        if args.project_json:
            proj = json.loads(args.project_json)
            if proj.get("erc"):
                projects = [proj]
        else:
            projects = [p for p in select([], find_projects(root), root, run_all=True) if p.get("erc")]

    if not projects and not csv_files:
        print("Pin-map check passed: 0 project(s), 0 pinmap(s) checked (nothing to check)")
        return 0

    valid_manifest_ids, manifest_error = load_manifest_ids(manifest_path)

    pinmap_cache: dict[Path, Pinmap] = {}
    already_reported: set[Path] = set()
    standalone_errors: list[str] = []
    base_pinmaps = pinmaps_dir.resolve() if pinmaps_dir.is_dir() else pinmaps_dir
    for csv_path in csv_files:
        try:
            rel = csv_path.relative_to(root).as_posix()
        except ValueError:
            rel = str(csv_path)
        resolved = csv_path.resolve()
        if not resolved.is_relative_to(base_pinmaps):
            standalone_errors.append(f"{rel}: symlink resolves outside pinmaps directory ({pinmaps_dir})")
            continue
        pm = parse_pinmap(resolved, valid_manifest_ids, manifest_error)
        pinmap_cache[resolved] = pm
        already_reported.add(resolved)
        for err in pm.errors:
            standalone_errors.append(f"{rel}: {err}")

    results: list[dict] = []
    if projects:
        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        for proj in projects:
            results.append(
                check_project(
                    proj,
                    root,
                    args.kicad_cli,
                    out_dir,
                    pinmaps_dir,
                    valid_manifest_ids,
                    manifest_error=manifest_error,
                    fp_lib_dirs=fp_lib_dirs,
                    pinmap_cache=pinmap_cache,
                    already_reported_pinmaps=already_reported,
                )
            )

    annotate = os.environ.get("GITHUB_ACTIONS") == "true"
    failed = 0
    for e in standalone_errors:
        failed += 1
        print(f"::error::{e}" if annotate else f"error: {e}")
    for r in results:
        for note in r["notes"]:
            print(f"{r['name']}: {note}")
        for e in r["errors"]:
            failed += 1
            print(f"::error::{r['name']}: {e}" if annotate else f"error: {r['name']}: {e}")

    if args.summary and (results or csv_files or standalone_errors):
        with open(args.summary, "a", encoding="utf-8") as fh:
            fh.write(summary_markdown(len(csv_files), standalone_errors, results))

    if failed:
        print(f"Pin-map check failed: {failed} problem(s)")
        return 1

    print(f"Pin-map check passed: {len(projects)} project(s), {len(csv_files)} pinmap(s) checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
