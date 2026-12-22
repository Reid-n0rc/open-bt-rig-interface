#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Check critical-net locking, stack-up, antenna keep-out, and lock manifest.

Implements ADR-0013 Decision 3 (REQ-TOOL-006). For each KiCad board (.kicad_pcb
+ sibling .kicad_pro) it verifies:

1. 4-layer JLC04161H-7628 stack-up (±5% tolerance on copper and dielectric).
2. KEEPOUT_ANTENNA rule area exists, disallows tracks/vias/copperpour, is
   locked, and covers all four copper layers.
3. Net-class resolution from .kicad_pro (assignments and patterns) for CRIT_*.
4. Every segment, arc, and via on a CRIT_* net is locked.
5. Every footprint with a pad on a CRIT_* net or with LayoutLock=yes is locked.
6. Layer and via rules: CRIT_SW, CRIT_CLK, CRIT_AUDIO tracks/arcs stay on F.Cu
   (with CLK_MCLK allowed on F.Cu and In2.Cu per ADR-0016 D11); CRIT_USB
   tracks/arcs stay on outer layers F.Cu/B.Cu and CRIT_USB vias must be paired
   across differential partners (ADR-0017).
7. Unrouted CRIT_* nets from DRC JSON fail when a manifest exists,
   --require-manifest is set, --write is set, or any routed copper exists.
8. Lock manifest critical-routing.lock.json beside the board: written with
   --write (only when all checks pass) and verified otherwise.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path

from kicad_files import Str, child, child_value, children, parse_sexpr
from select_projects import find_projects, select

MANIFEST_NAME = "critical-routing.lock.json"
SCHEMA_VERSION = 1
STACKUP_TOLERANCE = 0.05
TOLERANCE_EPS = 1e-9

COPPER_LAYERS = ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")
EXPECTED_COPPER = (
    ("F.Cu", 0.035),
    ("In1.Cu", 0.0152),
    ("In2.Cu", 0.0152),
    ("B.Cu", 0.035),
)
EXPECTED_DIELECTRICS = (
    ("F.Cu", "In1.Cu", 0.2104),
    ("In1.Cu", "In2.Cu", 1.065),
    ("In2.Cu", "B.Cu", 0.2104),
)
DIELECTRIC_TYPES = frozenset({"core", "prepreg", "dielectric"})

KEEPOUT_NAME = "KEEPOUT_ANTENNA"
REQUIRED_KEEPOUT_RULES = ("tracks", "vias", "copperpour")

CRIT_PREFIX = "CRIT_"
L1_ONLY_CLASSES = frozenset({"CRIT_SW", "CRIT_CLK", "CRIT_AUDIO"})
OUTER_ONLY_CLASSES = frozenset({"CRIT_USB"})
OUTER_LAYERS = frozenset({"F.Cu", "B.Cu"})
LAYER_EXCEPTIONS: dict[str, dict[str, frozenset[str]]] = {
    "CRIT_CLK": {
        "CLK_MCLK": frozenset({"F.Cu", "In2.Cu"}),
    },
}
_USB_PAIR_SUFFIXES = (
    ("_DP", "_DN"),
    ("_DN", "_DP"),
    ("_P", "_N"),
    ("_N", "_P"),
    ("+", "-"),
    ("-", "+"),
)
TRUTHY_LOCK_VALUES = frozenset({"yes", "true", "1"})
MAX_LISTED = 20


def file_part(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)


def _num(value) -> float:
    try:
        val = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid numeric coordinate: {value!r}") from exc
    if not math.isfinite(val):
        raise ValueError(f"non-finite numeric coordinate: {value!r}")
    r = round(val, 4)
    return 0.0 if r == 0.0 else r


def _norm_angle(value) -> float:
    val = _num(value) % 360.0
    r = round(val, 4)
    return 0.0 if r in (0.0, 360.0) else r


def _try_float(value) -> float | None:
    if value is None:
        return None
    try:
        val = float(value)
    except (TypeError, ValueError):
        return None
    return val if math.isfinite(val) else None


def _within_tolerance(actual: float, expected: float, tol: float = STACKUP_TOLERANCE) -> bool:
    return abs(actual - expected) <= expected * tol + TOLERANCE_EPS


def _xy(node: list, name: str) -> list[float]:
    c = child(node, name)
    if c is None or len(c) < 3:
        return [0.0, 0.0]
    return [_num(c[1]), _num(c[2])]


def _at_pose(node: list) -> list[float]:
    c = child(node, "at")
    if c is None or len(c) < 3:
        return [0.0, 0.0, 0.0]
    angle = _norm_angle(c[3]) if len(c) > 3 and _try_float(c[3]) is not None else 0.0
    return [_num(c[1]), _num(c[2]), angle]


def _sha256_canonical(obj) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def is_locked(node: list) -> bool:
    """Return True if a KiCad element is directly locked: (locked yes) or bare `locked`."""
    lock_child = child(node, "locked")
    if lock_child is not None:
        return len(lock_child) > 1 and str(lock_child[1]).casefold() == "yes"
    return any(isinstance(a, str) and not isinstance(a, Str) and a == "locked" for a in node[1:])


def _expand_copper_layers(patterns: list[str]) -> set[str]:
    covered: set[str] = set()
    for pat in patterns:
        if pat == "F&B.Cu":
            covered.update(("F.Cu", "B.Cu"))
            continue
        for cu in COPPER_LAYERS:
            if fnmatch.fnmatchcase(cu, pat):
                covered.add(cu)
    return covered


def _zone_layer_patterns(zone: list) -> list[str]:
    layers_node = child(zone, "layers")
    if layers_node is not None:
        return [str(a) for a in layers_node[1:] if isinstance(a, str)]
    single = child_value(zone, "layer")
    if isinstance(single, str):
        return [single]
    return []


def _dielectric_layer_thickness(layer: list) -> float | None:
    """Extract total thickness of a dielectric (layer ...), supporting KiCad's
    bare-atom `addsublayer` separator as well as nested `(addsublayer ...)`."""
    segments: list[list] = [[]]
    for elem in layer[2:]:
        if isinstance(elem, str) and not isinstance(elem, Str) and elem == "addsublayer":
            segments.append([])
        else:
            segments[-1].append(elem)

    total = 0.0
    for seg in segments:
        seg_thick: float | None = None
        nested_subs: list[list] = []
        for elem in seg:
            if not isinstance(elem, list) or not elem:
                continue
            if elem[0] == "thickness" and len(elem) > 1 and seg_thick is None:
                seg_thick = _try_float(elem[1])
            elif elem[0] == "addsublayer":
                nested_subs.append(elem)
        if seg_thick is None or seg_thick <= 0:
            return None
        total += seg_thick
        for sub in nested_subs:
            sub_t = _try_float(child_value(sub, "thickness"))
            if sub_t is None or sub_t <= 0:
                return None
            total += sub_t
    return total


def check_stackup(tree: list) -> list[str]:
    """Check 1: 4-layer JLC04161H-7628 stack-up within ±5% tolerance."""
    setup = child(tree, "setup")
    stackup = child(setup, "stackup") if setup is not None else None
    if stackup is None:
        return ["missing (setup (stackup ...)) definition; expected 4-layer JLC04161H-7628 stack-up"]

    copper: list[tuple[str, float | None]] = []
    # Dielectric gaps indexed by the preceding copper layer index (0..2).
    dielectrics: dict[int, list[float | None]] = {}

    for layer in children(stackup, "layer"):
        name = str(layer[1]) if len(layer) > 1 and isinstance(layer[1], str) else ""
        ltype = str(child_value(layer, "type") or "").casefold()
        if ltype == "copper":
            copper.append((name, _try_float(child_value(layer, "thickness"))))
        elif ltype in DIELECTRIC_TYPES:
            if not copper:
                continue
            gap_idx = len(copper) - 1
            dielectrics.setdefault(gap_idx, []).append(_dielectric_layer_thickness(layer))

    expected_names = [name for name, _ in EXPECTED_COPPER]
    actual_names = [name for name, _ in copper]
    if len(copper) != len(EXPECTED_COPPER) or actual_names != expected_names:
        return [
            f"stack-up must have exactly 4 copper layers in order {expected_names}; "
            f"found {actual_names}"
        ]

    errors: list[str] = []
    for (exp_name, exp_t), (_, act_t) in zip(EXPECTED_COPPER, copper):
        if act_t is None or act_t <= 0:
            errors.append(
                f"stack-up copper layer {exp_name}: missing thickness (expected {exp_t} mm ±5%)"
            )
        elif not _within_tolerance(act_t, exp_t):
            errors.append(
                f"stack-up copper layer {exp_name}: thickness {act_t:.4f} mm outside "
                f"expected {exp_t} mm ±5%"
            )

    for idx, (top_cu, bot_cu, exp_t) in enumerate(EXPECTED_DIELECTRICS):
        entries = dielectrics.get(idx, [])
        if not entries or any(v is None for v in entries):
            errors.append(
                f"stack-up dielectric between {top_cu} and {bot_cu}: missing thickness "
                f"(expected {exp_t} mm ±5%)"
            )
            continue
        act_t = sum(v for v in entries if v is not None)
        if not _within_tolerance(act_t, exp_t):
            errors.append(
                f"stack-up dielectric between {top_cu} and {bot_cu}: thickness {act_t:.4f} mm "
                f"outside expected {exp_t} mm ±5%"
            )

    return errors


def find_keepout_antenna_zones(tree: list) -> list[list]:
    return [z for z in children(tree, "zone") if child_value(z, "name") == KEEPOUT_NAME]


def check_keepout_antenna(tree: list) -> list[str]:
    """Check 2: KEEPOUT_ANTENNA rule area exists, is locked, disallows copper, covers all 4 layers."""
    zones = find_keepout_antenna_zones(tree)
    if not zones:
        return [f"{KEEPOUT_NAME} rule area is missing"]

    errors: list[str] = []
    for idx, zone in enumerate(zones):
        label = KEEPOUT_NAME if len(zones) == 1 else f"{KEEPOUT_NAME}[{idx}]"
        ko = child(zone, "keepout")
        if ko is None:
            errors.append(f"{label}: missing (keepout ...) block")
        else:
            bad_rules = [
                rule
                for rule in REQUIRED_KEEPOUT_RULES
                if str(child_value(ko, rule) or "").casefold() != "not_allowed"
            ]
            if bad_rules:
                errors.append(
                    f"{label}: keepout must set {', '.join(bad_rules)} to not_allowed"
                )
        if not is_locked(zone):
            errors.append(f"{label}: rule area must be locked")
        covered = _expand_copper_layers(_zone_layer_patterns(zone))
        missing = [cu for cu in COPPER_LAYERS if cu not in covered]
        if missing:
            errors.append(
                f"{label}: does not cover all four copper layers (missing: {', '.join(missing)})"
            )
        max_verts = 0
        for poly in children(zone, "polygon"):
            pts_node = child(poly, "pts")
            if pts_node is None:
                continue
            verts = sum(
                1
                for elem in pts_node[1:]
                if isinstance(elem, list) and elem and elem[0] == "xy" and len(elem) >= 3
            )
            max_verts = max(max_verts, verts)
        if max_verts < 3:
            errors.append(
                f"{label}: polygon must have at least 3 (xy ...) vertices (found {max_verts})"
            )
    return errors


def _collect_inline_net_nodes(tree: list):
    """Yield `(net ...)` child nodes from copper items, zones, and footprint pads/zones."""
    for node in tree[1:]:
        if not isinstance(node, list) or not node:
            continue
        tag = node[0]
        if tag in ("segment", "arc", "via", "zone"):
            net_node = child(node, "net")
            if net_node is not None:
                yield net_node
        elif tag == "footprint":
            for sub in node[1:]:
                if isinstance(sub, list) and sub and sub[0] in ("pad", "zone"):
                    net_node = child(sub, "net")
                    if net_node is not None:
                        yield net_node


def parse_pcb_nets(tree: list) -> dict[int, str]:
    """Read nets from a .kicad_pcb (both KiCad <=9 top-level `(net <id> "<name>")`
    tables and KiCad 10 format 20251028+ inline `(net "<name>")` nodes).

    KiCad 10 inline nets receive negative synthetic IDs (-1, -2, ...) so they
    can never collide with legacy positive `(net <id>)` references.
    """
    nets: dict[int, str] = {}
    for node in children(tree, "net"):
        if len(node) < 3:
            continue
        try:
            net_id = int(node[1])
        except (TypeError, ValueError):
            continue
        if isinstance(node[2], str):
            nets[net_id] = str(node[2])

    known_names = set(nets.values())
    next_id = min(min(nets.keys(), default=0), 0) - 1
    for node in _collect_inline_net_nodes(tree):
        if len(node) == 2 and isinstance(node[1], Str):
            name = str(node[1])
            if name and name not in known_names:
                nets[next_id] = name
                known_names.add(name)
                next_id -= 1
    return nets


def _wildcard_to_regex(pattern: str) -> str:
    """Translate KiCad EDA_PATTERN_MATCH_WILDCARD_ANCHORED (* and ? only; all else literal)."""
    parts = []
    for ch in pattern:
        if ch == "*":
            parts.append(".*")
        elif ch == "?":
            parts.append(".")
        else:
            parts.append(re.escape(ch))
    return r"\A" + "".join(parts) + r"\Z"


def _pattern_matches(net_name: str, pattern: str) -> bool:
    if not pattern:
        return False
    if len(pattern) >= 2 and pattern.startswith("/") and pattern.endswith("/"):
        try:
            return re.fullmatch(pattern[1:-1], net_name) is not None
        except re.error:
            return False
    if len(pattern) >= 2 and pattern.startswith("^") and pattern.endswith("$"):
        try:
            return re.fullmatch(pattern, net_name) is not None
        except re.error:
            return False
    return re.match(_wildcard_to_regex(pattern), net_name) is not None


def _pro_defines_crit_classes(pro_data: dict) -> bool:
    """Return True if .kicad_pro configures any CRIT_* class, assignment, or pattern."""
    net_settings = pro_data.get("net_settings") if isinstance(pro_data, dict) else None
    if not isinstance(net_settings, dict):
        return False
    classes = net_settings.get("classes")
    if isinstance(classes, list):
        for entry in classes:
            if isinstance(entry, dict):
                name = entry.get("name")
                if isinstance(name, str) and name.startswith(CRIT_PREFIX):
                    return True
    assignments = net_settings.get("netclass_assignments")
    if isinstance(assignments, dict):
        for assigned in assignments.values():
            if isinstance(assigned, str) and assigned.startswith(CRIT_PREFIX):
                return True
            if isinstance(assigned, list) and any(
                isinstance(c, str) and c.startswith(CRIT_PREFIX) for c in assigned
            ):
                return True
    patterns = net_settings.get("netclass_patterns")
    if isinstance(patterns, list):
        for entry in patterns:
            if not isinstance(entry, dict):
                continue
            nc = entry.get("netclass")
            if isinstance(nc, str) and nc.startswith(CRIT_PREFIX):
                return True
            if isinstance(nc, list) and any(
                isinstance(c, str) and c.startswith(CRIT_PREFIX) for c in nc
            ):
                return True
    return False


def resolve_crit_net_classes(pcb_nets: dict[int, str], pro_data: dict) -> dict[str, set[str]]:
    """Check 3: Resolve all CRIT_* net classes per PCB net from .kicad_pro net_settings."""
    net_settings = pro_data.get("net_settings") if isinstance(pro_data, dict) else None
    if not isinstance(net_settings, dict):
        return {}

    assignments = net_settings.get("netclass_assignments")
    if not isinstance(assignments, dict):
        assignments = {}
    patterns = net_settings.get("netclass_patterns")
    if not isinstance(patterns, list):
        patterns = []

    crit_by_net: dict[str, set[str]] = {}
    for net_id, net_name in pcb_nets.items():
        if net_id == 0 or not net_name:
            continue
        classes: set[str] = set()
        assigned = assignments.get(net_name)
        if isinstance(assigned, str):
            classes.add(assigned)
        elif isinstance(assigned, list):
            classes.update(str(c) for c in assigned if isinstance(c, str))

        for entry in patterns:
            if not isinstance(entry, dict):
                continue
            pat = entry.get("pattern")
            nc = entry.get("netclass")
            if not isinstance(pat, str) or not _pattern_matches(net_name, pat):
                continue
            if isinstance(nc, str):
                classes.add(nc)
            elif isinstance(nc, list):
                classes.update(str(c) for c in nc if isinstance(c, str))

        crit = {c for c in classes if c.startswith(CRIT_PREFIX)}
        if crit:
            crit_by_net[net_name] = crit
    return crit_by_net


def _format_copper_coords(node: list) -> str:
    kind = node[0]
    if kind == "segment":
        s, e = _xy(node, "start"), _xy(node, "end")
        return f"({s[0]}, {s[1]})->({e[0]}, {e[1]})"
    if kind == "arc":
        s, m, e = _xy(node, "start"), _xy(node, "mid"), _xy(node, "end")
        return f"({s[0]}, {s[1]})->({m[0]}, {m[1]})->({e[0]}, {e[1]})"
    p = _xy(node, "at")
    return f"({p[0]}, {p[1]})"


def _resolve_node_net(node: list, pcb_nets: dict[int, str]) -> str | None:
    net_node = child(node, "net")
    if net_node is None or len(net_node) < 2:
        return None
    # KiCad 10 (format 20251028+): `(net "NAME")` carries the net name directly
    # as a quoted Str. Check this BEFORE int() so purely numeric net names like
    # `(net "0")` or `(net "1")` are never misread as legacy numeric IDs.
    if len(net_node) == 2 and isinstance(net_node[1], Str):
        return str(net_node[1]) or None
    try:
        net_id = int(net_node[1])
    except (TypeError, ValueError):
        net_id = None
    if net_id is not None and net_id >= 0 and net_id in pcb_nets:
        return pcb_nets[net_id] or None
    if len(net_node) > 2 and isinstance(net_node[2], str):
        return str(net_node[2]) or None
    return None


def _usb_partner_net(net_name: str) -> str | None:
    """Return the differential partner net name for a CRIT_USB net, or None."""
    prefix, sep, leaf = net_name.rpartition("/")
    for suffix, partner_suffix in _USB_PAIR_SUFFIXES:
        if leaf.endswith(suffix) and len(leaf) > len(suffix):
            return f"{prefix}{sep}{leaf[:-len(suffix)]}{partner_suffix}"
    return None


def _allowed_track_layers(net_name: str, classes: set[str]) -> tuple[frozenset[str] | None, list[str]]:
    """Return (allowed_layers or None if unconstrained, constraining class list)."""
    constraining = sorted(classes & (L1_ONLY_CLASSES | OUTER_ONLY_CLASSES))
    if not constraining:
        return None, []
    leaf = net_name.rsplit("/", 1)[-1]
    allowed: frozenset[str] | None = None
    for cls in constraining:
        cls_exceptions = LAYER_EXCEPTIONS.get(cls, {})
        exc = cls_exceptions.get(net_name) or cls_exceptions.get(leaf)
        if exc is not None:
            cls_allowed = exc
        elif cls in L1_ONLY_CLASSES:
            cls_allowed = frozenset({"F.Cu"})
        else:
            cls_allowed = OUTER_LAYERS
        allowed = cls_allowed if allowed is None else (allowed & cls_allowed)
    return allowed, constraining


def count_copper_items(
    tree: list,
    pcb_nets: dict[int, str],
    crit_nets: dict[str, set[str]],
) -> tuple[int, int]:
    """Return (crit_copper_count, non_crit_copper_count) across top-level segments/arcs/vias."""
    crit_count = 0
    non_crit_count = 0
    for node in tree[1:]:
        if not isinstance(node, list) or not node or node[0] not in ("segment", "arc", "via"):
            continue
        net_name = _resolve_node_net(node, pcb_nets)
        if net_name and net_name in crit_nets:
            crit_count += 1
        else:
            non_crit_count += 1
    return crit_count, non_crit_count


def check_copper_items(
    tree: list,
    pcb_nets: dict[int, str],
    crit_nets: dict[str, set[str]],
) -> tuple[list[str], list[str]]:
    """Checks 4 & 6: Lock check and layer/via rules on CRIT_* segments, arcs, and vias."""
    lock_errors: list[str] = []
    layer_via_errors: list[str] = []
    usb_via_counts: dict[str, int] = {}

    for node in tree[1:]:
        if not isinstance(node, list) or not node or node[0] not in ("segment", "arc", "via"):
            continue
        net_name = _resolve_node_net(node, pcb_nets)
        if not net_name or net_name not in crit_nets:
            continue
        classes = crit_nets[net_name]
        kind = node[0]
        coords = _format_copper_coords(node)

        if not is_locked(node):
            lock_errors.append(
                f"unlocked {kind} on critical net '{net_name}' ({', '.join(sorted(classes))}) at {coords}"
            )

        if kind in ("segment", "arc"):
            allowed, constraining = _allowed_track_layers(net_name, classes)
            layer = str(child_value(node, "layer") or "")
            if allowed is not None and layer not in allowed:
                ordered = [cu for cu in COPPER_LAYERS if cu in allowed]
                allowed_desc = (
                    " or ".join(ordered)
                    if ordered
                    else "no allowed layer (conflicting net-class rules)"
                )
                layer_via_errors.append(
                    f"{kind} on net '{net_name}' ({', '.join(constraining)}) is on layer '{layer}' "
                    f"at {coords}; must be on {allowed_desc}"
                )
        elif kind == "via":
            if "CRIT_USB" in classes:
                usb_via_counts[net_name] = usb_via_counts.get(net_name, 0) + 1

    # ADR-0017 paired-via check for CRIT_USB nets
    reported_pairs: set[tuple[str, str]] = set()
    for net_name in sorted(usb_via_counts):
        count = usb_via_counts[net_name]
        partner = _usb_partner_net(net_name)
        if partner is None:
            layer_via_errors.append(
                f"CRIT_USB net '{net_name}' has {count} via(s) but no recognizable differential partner net"
            )
            continue
        pair_key = (min(net_name, partner), max(net_name, partner))
        if pair_key in reported_pairs:
            continue
        partner_is_crit_usb = partner in crit_nets and "CRIT_USB" in crit_nets[partner]
        partner_count = usb_via_counts.get(partner, 0) if partner_is_crit_usb else 0
        if not partner_is_crit_usb or partner_count != count:
            reported_pairs.add(pair_key)
            if not partner_is_crit_usb:
                layer_via_errors.append(
                    f"CRIT_USB net '{net_name}' has {count} via(s), but partner '{partner}' "
                    f"is not a CRIT_USB net on the board (0 via(s)); CRIT_USB vias must be paired"
                )
            else:
                layer_via_errors.append(
                    f"CRIT_USB net '{net_name}' has {count} via(s), but partner '{partner}' "
                    f"has {partner_count} via(s); CRIT_USB vias must be paired"
                )

    return lock_errors, layer_via_errors


def _footprint_ref(fp: list) -> str:
    for prop in children(fp, "property"):
        if len(prop) > 2 and prop[1] == "Reference" and isinstance(prop[2], str):
            return str(prop[2])
    for txt in children(fp, "fp_text"):
        if len(txt) > 2 and txt[1] == "reference" and isinstance(txt[2], str):
            return str(txt[2])
    pose = _at_pose(fp)
    lib = str(fp[1]) if len(fp) > 1 and isinstance(fp[1], str) else "unknown"
    return f"<unnamed:{lib}@({pose[0]},{pose[1]})>"


def _footprint_has_layout_lock(fp: list) -> bool:
    for prop in children(fp, "property"):
        if len(prop) > 2 and prop[1] == "LayoutLock" and isinstance(prop[2], str):
            if str(prop[2]).strip().casefold() in TRUTHY_LOCK_VALUES:
                return True
    for txt in children(fp, "fp_text"):
        if len(txt) > 2 and txt[1] == "LayoutLock" and isinstance(txt[2], str):
            if str(txt[2]).strip().casefold() in TRUTHY_LOCK_VALUES:
                return True
    return False


def check_footprints(
    tree: list,
    pcb_nets: dict[int, str],
    crit_nets: dict[str, set[str]],
) -> tuple[list[str], dict[str, list]]:
    """Check 5: Footprints with CRIT_* pads or LayoutLock=yes must be locked."""
    errors: list[str] = []
    required: dict[str, list] = {}

    for fp in children(tree, "footprint"):
        ref = _footprint_ref(fp)
        layout_lock = _footprint_has_layout_lock(fp)
        crit_pad_nets: set[str] = set()
        for pad in children(fp, "pad"):
            net_name = _resolve_node_net(pad, pcb_nets)
            if net_name and net_name in crit_nets:
                crit_pad_nets.add(net_name)

        if not crit_pad_nets and not layout_lock:
            continue

        if ref in required:
            errors.append(
                f"duplicate footprint reference '{ref}' among required-locked footprints"
            )
        else:
            required[ref] = fp
        if not is_locked(fp):
            reasons: list[str] = []
            if crit_pad_nets:
                net_desc = ", ".join(
                    f"{n} ({'/'.join(sorted(crit_nets[n]))})" for n in sorted(crit_pad_nets)
                )
                reasons.append(f"CRIT_* pad net(s): {net_desc}")
            if layout_lock:
                reasons.append("LayoutLock=yes")
            errors.append(
                f"footprint '{ref}' must be locked ({'; '.join(reasons)})"
            )

    return errors, required


def find_unrouted_crit_nets(drc_data: dict, crit_nets: dict[str, set[str]]) -> set[str]:
    """Check 7 helper: return CRIT_* net names present in DRC unconnected_items."""
    if not isinstance(drc_data, dict) or not crit_nets:
        return set()
    unconnected = drc_data.get("unconnected_items")
    if not isinstance(unconnected, list):
        return set()

    found: set[str] = set()

    def inspect_entry(entry: dict) -> None:
        for key in ("net", "net_name"):
            val = entry.get(key)
            if isinstance(val, str) and val in crit_nets:
                found.add(val)
        desc = entry.get("description")
        if isinstance(desc, str) and "[" in desc:
            for net in crit_nets:
                if f"[{net}]" in desc:
                    found.add(net)

    for item in unconnected:
        if not isinstance(item, dict):
            continue
        inspect_entry(item)
        sub_items = item.get("items")
        if isinstance(sub_items, list):
            for sub in sub_items:
                if isinstance(sub, dict):
                    inspect_entry(sub)
    return found


def _canonical_copper_item(node: list) -> dict:
    kind = node[0]
    if kind == "segment":
        s, e = _xy(node, "start"), _xy(node, "end")
        if e < s:
            s, e = e, s
        return {
            "type": "segment",
            "start": s,
            "end": e,
            "width": _num(child_value(node, "width") or 0),
            "layer": str(child_value(node, "layer") or ""),
            "locked": is_locked(node),
        }
    if kind == "arc":
        return {
            "type": "arc",
            "start": _xy(node, "start"),
            "mid": _xy(node, "mid"),
            "end": _xy(node, "end"),
            "width": _num(child_value(node, "width") or 0),
            "layer": str(child_value(node, "layer") or ""),
            "locked": is_locked(node),
        }
    layers_node = child(node, "layers")
    via_layers = sorted(str(a) for a in (layers_node[1:] if layers_node is not None else []))
    return {
        "type": "via",
        "at": _xy(node, "at"),
        "size": _num(child_value(node, "size") or 0),
        "drill": _num(child_value(node, "drill") or 0),
        "layers": via_layers,
        "locked": is_locked(node),
    }


def _canonical_keepout_zone(zone: list) -> dict:
    covered = sorted(_expand_copper_layers(_zone_layer_patterns(zone)))
    ko = child(zone, "keepout")
    rules: dict[str, str] = {}
    if ko is not None:
        for item in ko[1:]:
            if isinstance(item, list) and len(item) >= 2 and isinstance(item[0], str):
                rules[str(item[0])] = str(item[1])

    polygons: list[list] = []
    for poly in children(zone, "polygon"):
        pts_node = child(poly, "pts")
        if pts_node is None:
            continue
        pts: list = []
        for elem in pts_node[1:]:
            if not isinstance(elem, list) or not elem:
                continue
            if elem[0] == "xy" and len(elem) >= 3:
                pts.append([_num(elem[1]), _num(elem[2])])
            elif elem[0] == "arc":
                pts.append({
                    "arc": [
                        _xy(elem, "start"),
                        _xy(elem, "mid"),
                        _xy(elem, "end"),
                    ]
                })
        polygons.append(pts)

    return {
        "layers": covered,
        "keepout": rules,
        "locked": is_locked(zone),
        "polygons": polygons,
    }


def _canonical_footprint(fp: list) -> dict:
    lib = str(fp[1]) if len(fp) > 1 and isinstance(fp[1], str) else ""
    return {
        "lib": lib,
        "at": _at_pose(fp),
        "layer": str(child_value(fp, "layer") or ""),
        "locked": is_locked(fp),
    }


def compute_manifest(
    pcb_filename: str,
    tree: list,
    pcb_nets: dict[int, str],
    crit_nets: dict[str, set[str]],
    required_footprints: dict[str, list],
    keepout_zones: list[list],
) -> tuple[dict, int]:
    """Compute canonical manifest dict and count of CRIT_* copper items."""
    copper_by_net: dict[str, list[dict]] = {net: [] for net in crit_nets}
    crit_copper_count = 0

    for node in tree[1:]:
        if not isinstance(node, list) or not node or node[0] not in ("segment", "arc", "via"):
            continue
        net_name = _resolve_node_net(node, pcb_nets)
        if net_name and net_name in copper_by_net:
            copper_by_net[net_name].append(_canonical_copper_item(node))
            crit_copper_count += 1

    crit_net_hashes: dict[str, str] = {}
    for net_name in sorted(copper_by_net):
        items = sorted(
            copper_by_net[net_name],
            key=lambda d: json.dumps(d, sort_keys=True, separators=(",", ":")),
        )
        crit_net_hashes[net_name] = _sha256_canonical(items)

    fp_hashes = {
        ref: _sha256_canonical(_canonical_footprint(required_footprints[ref]))
        for ref in sorted(required_footprints)
    }

    ko_entries = sorted(
        (_canonical_keepout_zone(z) for z in keepout_zones),
        key=lambda d: json.dumps(d, sort_keys=True, separators=(",", ":")),
    )
    keepout_hash = _sha256_canonical(ko_entries)

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "pcb": pcb_filename,
        "keepout_antenna": keepout_hash,
        "crit_nets": crit_net_hashes,
        "locked_footprints": fp_hashes,
    }
    return manifest, crit_copper_count


def compare_manifests(stored: dict, computed: dict, check_keepout: bool = True) -> list[str]:
    """Compare stored manifest against computed manifest with exact per-item diffs."""
    errors: list[str] = []
    if not isinstance(stored, dict):
        return [f"{MANIFEST_NAME}: expected a JSON object"]

    if stored.get("schema_version") != SCHEMA_VERSION:
        errors.append(
            f"{MANIFEST_NAME}: unsupported schema_version {stored.get('schema_version')!r} "
            f"(expected {SCHEMA_VERSION})"
        )
    if stored.get("pcb") != computed["pcb"]:
        errors.append(
            f"{MANIFEST_NAME}: pcb mismatch (stored {stored.get('pcb')!r}, "
            f"computed {computed['pcb']!r})"
        )
    if check_keepout and stored.get("keepout_antenna") != computed["keepout_antenna"]:
        errors.append(
            f"{MANIFEST_NAME}: keepout_antenna modified "
            f"(stored {stored.get('keepout_antenna')!r}, computed {computed['keepout_antenna']!r})"
        )

    for section in ("crit_nets", "locked_footprints"):
        stored_map = stored.get(section)
        comp_map = computed[section]
        if not isinstance(stored_map, dict):
            errors.append(f"{MANIFEST_NAME}: section '{section}' is missing or not an object")
            continue
        stored_keys = set(stored_map.keys())
        comp_keys = set(comp_map.keys())
        for key in sorted(comp_keys - stored_keys):
            errors.append(f"{MANIFEST_NAME}: {section} added '{key}'")
        for key in sorted(stored_keys - comp_keys):
            errors.append(f"{MANIFEST_NAME}: {section} removed '{key}'")
        for key in sorted(stored_keys & comp_keys):
            if stored_map[key] != comp_map[key]:
                errors.append(f"{MANIFEST_NAME}: {section} modified '{key}'")

    return errors


def _load_drc_json(
    explicit_path: str | None,
    out_dir: Path,
    slug: str,
) -> tuple[dict | None, str | None, Path | None]:
    """Return (drc_data, error_message, used_path)."""
    if explicit_path:
        p = Path(explicit_path)
        if not p.is_file():
            return None, f"DRC JSON not found: {p}", p
        try:
            return json.loads(p.read_text(encoding="utf-8")), None, p
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            return None, f"unreadable DRC JSON {p}: {exc}", p

    auto = out_dir / f"{slug}-drc.json"
    if not auto.is_file():
        return None, None, None
    try:
        return json.loads(auto.read_text(encoding="utf-8")), None, auto
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"unreadable DRC JSON {auto}: {exc}", auto


def check_project(
    project: dict,
    root: Path,
    out_dir: Path,
    drc_json: str | None = None,
    write_manifest: bool = False,
    require_manifest: bool = False,
) -> dict:
    """Run all ADR-0013 Decision 3 checks on one KiCad project."""
    name = project.get("name") or project.get("pcb") or "<project>"
    slug = project.get("slug") or file_part(name)
    result = {
        "name": name,
        "skipped": False,
        "errors": [],
        "notes": [],
        "checks": [],  # list of (label, status_str, ok)
    }

    if "drc" in project and not project.get("drc"):
        result["skipped"] = True
        result["notes"].append("DRC not selected; skipping critical lock check")
        return result

    pcb_rel = project.get("pcb")
    if not pcb_rel:
        result["errors"].append("project entry has no 'pcb' path")
        return result
    pcb_path = root / pcb_rel
    if not pcb_path.is_file():
        result["errors"].append(f"{pcb_rel}: PCB file not found")
        return result

    try:
        tree = parse_sexpr(pcb_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        result["errors"].append(f"{pcb_rel}: unreadable KiCad PCB ({exc})")
        return result
    if tree[0] != "kicad_pcb":
        result["errors"].append(f"{pcb_rel}: expected a (kicad_pcb ...) file")
        return result

    pro_rel = project.get("project")
    pro_path = (root / pro_rel) if pro_rel else pcb_path.with_suffix(".kicad_pro")
    if not pro_path.is_file():
        result["errors"].append(f"{pro_path.name}: sibling .kicad_pro file not found")
        return result
    try:
        pro_data = json.loads(pro_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        result["errors"].append(f"{pro_path.name}: unreadable KiCad project JSON ({exc})")
        return result

    # 1. Stack-up
    stackup_errs = check_stackup(tree)
    result["checks"].append(("4-layer JLC04161H-7628 stack-up", "pass" if not stackup_errs else f"{len(stackup_errs)} issue(s)", not stackup_errs))

    # 2. KEEPOUT_ANTENNA
    keepout_zones = find_keepout_antenna_zones(tree)
    keepout_errs = check_keepout_antenna(tree)
    result["checks"].append(("KEEPOUT_ANTENNA rule area", "pass" if not keepout_errs else f"{len(keepout_errs)} issue(s)", not keepout_errs))

    # 3. Net classes
    pcb_nets = parse_pcb_nets(tree)
    crit_nets = resolve_crit_net_classes(pcb_nets, pro_data)

    try:
        # 4 & 6. Copper locks & layer/via rules
        copper_lock_errs, layer_via_errs = check_copper_items(tree, pcb_nets, crit_nets)
        result["checks"].append(("CRIT_* copper locks", "pass" if not copper_lock_errs else f"{len(copper_lock_errs)} unlocked", not copper_lock_errs))
        result["checks"].append(("Layer & via rules", "pass" if not layer_via_errs else f"{len(layer_via_errs)} violation(s)", not layer_via_errs))

        # 5. Footprint locks
        fp_errs, required_fps = check_footprints(tree, pcb_nets, crit_nets)
        result["checks"].append(("Footprint locks", "pass" if not fp_errs else f"{len(fp_errs)} issue(s)", not fp_errs))

        # Compute manifest + count CRIT_* and non-critical copper
        manifest_path = pcb_path.parent / MANIFEST_NAME
        manifest_exists = manifest_path.is_file()
        computed_manifest, crit_copper_count = compute_manifest(
            pcb_path.name, tree, pcb_nets, crit_nets, required_fps, keepout_zones
        )
        _, non_crit_copper_count = count_copper_items(tree, pcb_nets, crit_nets)
    except ValueError as exc:
        result["errors"].append(f"{pcb_rel}: malformed PCB geometry ({exc})")
        return result
    has_crit_copper = crit_copper_count > 0

    vacuous_errs: list[str] = []
    if non_crit_copper_count > 0 and crit_copper_count == 0:
        if crit_nets:
            vacuous_errs.append(
                f"board has {non_crit_copper_count} routed non-critical copper item(s) and "
                f"{len(crit_nets)} CRIT_* net(s), but zero CRIT_* copper; verify net-class "
                f"patterns and KiCad net format"
            )
        elif _pro_defines_crit_classes(pro_data) or not pcb_nets:
            reason = (
                "0 parsed PCB nets"
                if not pcb_nets
                else "CRIT_* net classes configured in .kicad_pro"
            )
            vacuous_errs.append(
                f"board has {non_crit_copper_count} routed copper item(s) and {reason}, "
                f"but 0 PCB nets resolved to CRIT_*; verify net-class patterns and KiCad net format"
            )
        if vacuous_errs:
            result["checks"].append(("CRIT_* copper coverage", "0 CRIT_* copper", False))

    # 7. Unrouted CRIT_* nets from DRC JSON
    drc_errs: list[str] = []
    drc_data, drc_load_err, drc_path = _load_drc_json(drc_json, out_dir, slug)
    if drc_load_err:
        drc_errs.append(drc_load_err)
        result["checks"].append(("Unrouted CRIT_* nets (DRC)", "error", False))
    elif drc_data is not None:
        unrouted = sorted(find_unrouted_crit_nets(drc_data, crit_nets))
        enforce_unrouted = (
            write_manifest
            or manifest_exists
            or require_manifest
            or has_crit_copper
            or non_crit_copper_count > 0
        )
        if unrouted and enforce_unrouted:
            for net in unrouted:
                cls_str = ", ".join(sorted(crit_nets[net]))
                drc_errs.append(
                    f"unrouted critical net '{net}' ({cls_str}) reported in {drc_path.name}"
                )
            result["checks"].append(("Unrouted CRIT_* nets (DRC)", f"{len(unrouted)} unrouted", False))
        elif unrouted:
            result["notes"].append(
                f"pre-layout: {len(unrouted)} unrouted CRIT_* net(s) in {drc_path.name} (allowed until routed/manifested)"
            )
            result["checks"].append(("Unrouted CRIT_* nets (DRC)", "pre-layout", True))
        else:
            result["checks"].append(("Unrouted CRIT_* nets (DRC)", "pass", True))
    else:
        result["notes"].append("DRC JSON not found; unrouted CRIT_* net check skipped")
        result["checks"].append(("Unrouted CRIT_* nets (DRC)", "no DRC JSON", None))

    structural_errors = (
        stackup_errs + keepout_errs + copper_lock_errs + fp_errs + layer_via_errs + vacuous_errs + drc_errs
    )
    result["errors"].extend(structural_errors)

    # 8. Lock manifest (--write or verify)
    if write_manifest:
        if structural_errors:
            result["errors"].append(
                f"refusing to write {MANIFEST_NAME} while {len(structural_errors)} check error(s) remain"
            )
            result["checks"].append(("Lock manifest", "refused (--write)", False))
        else:
            manifest_path.write_text(
                json.dumps(computed_manifest, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            result["notes"].append(f"wrote {MANIFEST_NAME}")
            result["checks"].append(("Lock manifest", "written", True))
    else:
        if manifest_exists:
            try:
                stored = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                m_errs = [f"{MANIFEST_NAME}: unreadable JSON ({exc})"]
            else:
                m_errs = compare_manifests(stored, computed_manifest, check_keepout=bool(keepout_zones))
            result["errors"].extend(m_errs)
            result["checks"].append(("Lock manifest", "verified" if not m_errs else f"{len(m_errs)} diff(s)", not m_errs))
        elif require_manifest or has_crit_copper:
            result["errors"].append(
                f"missing {MANIFEST_NAME}; run check_critical_locks.py --write"
            )
            result["checks"].append(("Lock manifest", "missing", False))
        elif vacuous_errs:
            result["checks"].append(("Lock manifest", "not verified (0 CRIT_* copper)", False))
        else:
            result["notes"].append(
                f"pre-layout: no {MANIFEST_NAME} yet (0 CRIT_* copper items)"
            )
            result["checks"].append(("Lock manifest", "pre-layout", True))

    return result


def summary_markdown(results: list[dict]) -> str:
    lines: list[str] = []
    for r in results:
        lines += [f"### Critical lock check: `{r['name']}`", ""]
        if r["checks"]:
            lines += ["| Check | Detail | Result |", "|---|---|---|"]
            for label, detail, ok in r["checks"]:
                status = "✅ pass" if ok is True else ("⚠️ skipped" if ok is None else "❌ fail")
                lines.append(f"| {label} | {detail} | {status} |")
            lines.append("")
        for note in r["notes"]:
            lines.append(f"- {note}")
        if r["errors"]:
            lines += [f"❌ {len(r['errors'])} problem(s):", ""]
            for e in r["errors"][:MAX_LISTED]:
                lines.append(f"- {e}")
            if len(r["errors"]) > MAX_LISTED:
                lines.append(f"- …and {len(r['errors']) - MAX_LISTED} more (see the job log)")
        elif r["checks"]:
            lines.append("✅ all critical lock checks passed")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--root", default=".", help="repository root")
    ap.add_argument(
        "--project-json",
        default=os.environ.get("PROJECT_JSON"),
        help="one plan entry from select_projects.py (default: $PROJECT_JSON, else every project)",
    )
    ap.add_argument(
        "--drc-json",
        default=None,
        help="explicit path to kicad-cli pcb drc JSON report (default: auto-discover <out>/<slug>-drc.json)",
    )
    ap.add_argument(
        "--out",
        default="kicad-reports",
        help="directory where <slug>-drc.json reports are auto-discovered (default: kicad-reports)",
    )
    ap.add_argument(
        "--summary",
        default=os.environ.get("GITHUB_STEP_SUMMARY"),
        help="append a Markdown summary to this file (default: $GITHUB_STEP_SUMMARY)",
    )
    ap.add_argument(
        "--write",
        action="store_true",
        help="write critical-routing.lock.json if and only if all checks pass",
    )
    ap.add_argument(
        "--require-manifest",
        action="store_true",
        help="fail if critical-routing.lock.json is missing even with 0 CRIT_* copper",
    )
    args = ap.parse_args(argv)
    root = Path(args.root)
    out_dir = Path(args.out)

    if args.project_json:
        projects = [json.loads(args.project_json)]
    else:
        projects = select([], find_projects(root), root, run_all=True)

    if not projects:
        print("Critical lock check passed: 0 project(s) checked (nothing to check)")
        return 0

    annotate = os.environ.get("GITHUB_ACTIONS") == "true"
    results = [
        check_project(
            p,
            root,
            out_dir,
            drc_json=args.drc_json,
            write_manifest=args.write,
            require_manifest=args.require_manifest,
        )
        for p in projects
    ]

    failed = 0
    checked_count = 0
    for r in results:
        if not r["skipped"]:
            checked_count += 1
        for note in r["notes"]:
            print(f"{r['name']}: {note}")
        for e in r["errors"]:
            failed += 1
            print(f"::error::{r['name']}: {e}" if annotate else f"error: {r['name']}: {e}")

    checked_results = [r for r in results if not r["skipped"]]
    if checked_results and args.summary:
        with open(args.summary, "a", encoding="utf-8") as fh:
            fh.write(summary_markdown(checked_results))

    if failed:
        print(f"Critical lock check failed: {failed} problem(s)")
        return 1

    suffix = "" if checked_count else " (nothing to check)"
    print(f"Critical lock check passed: {checked_count} project(s) checked{suffix}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
