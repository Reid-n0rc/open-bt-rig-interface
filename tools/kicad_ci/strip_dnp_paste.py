#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Remove the solder paste of a variant's DNP parts from paste-layer Gerbers.

KiCad plots the same paste layer for every design variant: the pads of parts
that are DNP in the variant keep their paste apertures (ADR-0006). This tool
post-processes the exported F_Paste/B_Paste Gerbers for one variant: it drops
the flashes, draws and regions that belong to the DNP components and leaves
every other byte as it was.

It relies on the component attribute KiCad writes around each footprint's
objects, `%TO.C,<refdes>*%` ... `%TD*%` (or `G04 #@! TO.C,<refdes>*` without
X2). A paste Gerber that has objects but no such attribute is refused: export
with netlist attributes on (`kicad-cli pcb export gerbers` without
`--no-netlist`; "Include netlist attributes" in the Plot dialog). Files that
are not paste layers are refused too. Only the graphical operations inside a
DNP component's block are removed; aperture selections and other state set
there are kept, and the tool stops if a kept object would depend on a removed
one.

The DNP list comes from the variant's netlist (--netlist FILE --variant V, as
exported by check_variant_netlists.py or `kicad-cli sch export netlist
--variant V --format kicadsexpr`), from --dnp-file (one refdes per line, such
as the <slug>-<variant>.dnp.txt that check writes) or from --dnp R1,R2.

  strip_dnp_paste.py --netlist interface-M.net --variant M \\
      --out-dir gerbers-M/ gerbers/interface-F_Paste.gtp gerbers/interface-B_Paste.gbp
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

OPERATION = re.compile(r"(?P<g>G0?[123])?(?P<x>X[+-]?\d+)?(?P<y>Y[+-]?\d+)?(?:I[+-]?\d+)?(?:J[+-]?\d+)?"
                       r"D0?(?P<d>[123])\*")
ATTRIBUTE = re.compile(r"(?:%(?P<x2>T[FAOD][^*]*)\*%|G04 #@! (?P<x1>T[FAOD][^*]*)\*)")
# Kept inside a removed block: comments, interpolation and quadrant modes, aperture selection.
KEPT_IN_BLOCK = re.compile(r"(?:G04[^*]*|G0?[123]|G7[45]|(?:G54)?D[1-9]\d+)\*")
# Extended commands that can't sit in a block we edit (block apertures, step and repeat, macros).
UNSUPPORTED = re.compile(r"%(?:AB|SR|AM)")
ESCAPE = re.compile(r"\\u([0-9A-Fa-f]{4})")
NO_ATTRIBUTES = (
    "the paste layer has objects but no component attributes (%TO.C,<refdes>*%), so the DNP parts' paste "
    "can't be told apart; export the Gerbers with netlist attributes on (`kicad-cli pcb export gerbers` "
    "without --no-netlist; \"Include netlist attributes\" in KiCad's Plot dialog)")


class GerberError(ValueError):
    pass


def _unescape(text: str) -> str:
    return ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), text)


def strip_paste(data: bytes, dnp: set[str]) -> tuple[bytes, dict[str, int]]:
    """Return (the Gerber without the objects of the `dnp` components,
    {refdes: objects removed}). Raises GerberError when the file isn't a paste
    Gerber with component attributes, or can't be edited safely."""
    lines = data.splitlines(keepends=True)
    texts = [raw.decode("utf-8", errors="surrogateescape").strip() for raw in lines]
    if not any(t.startswith("%FS") for t in texts):
        raise GerberError("not a Gerber file (no %FS format statement)")
    function = None
    for t in texts:
        m = ATTRIBUTE.fullmatch(t)
        name = (m.group("x2") or m.group("x1")) if m else ""
        if name.startswith("TF.FileFunction,"):
            function = name.split(",", 1)[1]
            break
    if function is None:
        raise GerberError("no TF.FileFunction attribute, so this can't be confirmed to be a paste layer")
    if function.split(",")[0] != "Paste":
        raise GerberError(f"not a paste layer: its TF.FileFunction is {function!r}, expected Paste,Top or Paste,Bot")

    out: list[bytes] = []
    removed: dict[str, int] = {}
    current: str | None = None       # component the following objects belong to
    seen_component = seen_object = False
    in_region = False                # inside a G36/G37 region being removed
    orphaned_by: str | None = None   # ref whose removed operations last moved the current point

    def leave_block(number: int) -> None:
        if in_region:
            raise GerberError(f"line {number}: the block of DNP component {current} ends inside a G36/G37 "
                              "region, so the region can't be removed cleanly")

    for number, (raw, text) in enumerate(zip(lines, texts), 1):
        m = ATTRIBUTE.fullmatch(text)
        if m:
            name = m.group("x2") or m.group("x1")
            if name.startswith("TO.C,"):
                leave_block(number)
                current = _unescape(name[len("TO.C,"):])
                seen_component = True
            elif name in ("TD", "TD.C"):
                leave_block(number)
                current = None
            out.append(raw)
            continue

        op = OPERATION.fullmatch(text)
        stripping = current is not None and current in dnp
        if not stripping:
            if op:
                seen_object = True
                absolute = op.group("x") and op.group("y") and op.group("d") in "23"
                if orphaned_by is not None and not absolute:
                    raise GerberError(
                        f"line {number}: {text!r} takes its current point from an operation removed with DNP "
                        f"component {orphaned_by}; the file can't be edited safely")
                orphaned_by = None
            out.append(raw)
            continue

        if op:
            seen_object = True
            if op.group("g"):
                raise GerberError(f"line {number}: {text!r} in the block of DNP component {current} combines an "
                                  "interpolation mode with an operation; unsupported")
            if not in_region and op.group("d") in "13":
                removed[current] = removed.get(current, 0) + 1
            orphaned_by = current
        elif text == "G36*":
            if in_region:
                raise GerberError(f"line {number}: nested G36 region")
            in_region = True
            removed[current] = removed.get(current, 0) + 1
        elif text == "G37*":
            if not in_region:
                raise GerberError(f"line {number}: G37 without G36 in the block of DNP component {current}")
            in_region = False
        elif text == "M02*":
            leave_block(number)
            out.append(raw)
        elif (not text or KEPT_IN_BLOCK.fullmatch(text)
              or (text.startswith("%") and text.endswith("*%") and not UNSUPPORTED.match(text))):
            out.append(raw)
        else:
            raise GerberError(f"line {number}: unsupported command {text!r} in the block of DNP component "
                              f"{current}; nothing was changed")

    if seen_object and not seen_component:
        raise GerberError(NO_ATTRIBUTES)
    return b"".join(out), removed


def read_refs(text: str) -> set[str]:
    """Refdes list: one per line or separated by commas/spaces; '#' starts a comment."""
    refs: set[str] = set()
    for line in text.splitlines():
        refs.update(r for r in re.split(r"[,\s]+", line.split("#", 1)[0]) if r)
    return refs


def refs_from_netlist(path: Path, variant: str) -> set[str]:
    from check_variant_netlists import not_fitted, parse_netlist
    netlist = parse_netlist(path.read_text(encoding="utf-8"))
    if variant not in netlist.variants:
        raise ValueError(f"{path}: {variant!r} is not a design variant declared in this netlist "
                         f"({', '.join(netlist.variants) or 'none declared'})")
    return set(not_fitted(netlist, variant))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gerbers", nargs="+", type=Path, help="paste-layer Gerbers (F_Paste / B_Paste)")
    ap.add_argument("--netlist", type=Path, help="the variant's s-expression netlist; needs --variant")
    ap.add_argument("--variant", help="design variant whose DNP parts are read from --netlist")
    ap.add_argument("--dnp-file", type=Path, action="append", default=[],
                    help="file listing DNP reference designators; repeatable")
    ap.add_argument("--dnp", action="append", metavar="REFS",
                    help="comma-separated DNP reference designators; repeatable")
    dest = ap.add_mutually_exclusive_group(required=True)
    dest.add_argument("--out-dir", type=Path, help="write the stripped files here, under the same names")
    dest.add_argument("--in-place", action="store_true", help="overwrite the input files")
    args = ap.parse_args(argv)
    if bool(args.netlist) != bool(args.variant):
        ap.error("--netlist and --variant go together")
    if not (args.netlist or args.dnp_file or args.dnp is not None):
        ap.error("give the DNP parts with --netlist/--variant, --dnp-file or --dnp")

    dnp: set[str] = set()
    try:
        if args.netlist:
            dnp |= refs_from_netlist(args.netlist, args.variant)
        for path in args.dnp_file:
            dnp |= read_refs(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for item in args.dnp or []:
        dnp |= read_refs(item)

    errors = []
    if args.out_dir is not None:
        clash = [g for g in args.gerbers if g.resolve().parent == args.out_dir.resolve()]
        if clash:
            errors.append(f"--out-dir {args.out_dir} holds the input file(s) {', '.join(g.name for g in clash)}; "
                          "choose another directory or use --in-place")
        names = [g.name for g in args.gerbers]
        if len(set(names)) != len(names):
            errors.append("two input files share a name, so they would overwrite each other in --out-dir")
    results = []
    for path in args.gerbers:
        try:
            results.append((path, *strip_paste(path.read_bytes(), dnp)))
        except (OSError, GerberError) as exc:
            errors.append(f"{path}: {exc}")
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        print("DNP paste stripping failed; no file was written", file=sys.stderr)
        return 1

    if args.out_dir is not None:
        args.out_dir.mkdir(parents=True, exist_ok=True)
    found: set[str] = set()
    for path, data, removed in results:
        target = path if args.in_place else args.out_dir / path.name
        target.write_bytes(data)
        found |= set(removed)
        detail = ", ".join(f"{ref} ({n})" for ref, n in removed.items()) or "nothing to remove"
        print(f"{target}: removed {sum(removed.values())} paste object(s): {detail}")
    without_paste = sorted(dnp - found)
    if without_paste:
        print(f"DNP parts with no paste in these files (through-hole, other side, or already stripped): "
              f"{', '.join(without_paste)}")
    print(f"DNP paste stripped: {len(results)} file(s), {len(dnp)} DNP part(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
