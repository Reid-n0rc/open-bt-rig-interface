# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Tests for check_pinmap.py (ADR-0013 Decision 4, REQ-TOOL-007).

All KiCad schematics, symbol libraries, footprints, netlist XML files and
pin-map CSV fixtures are strings inside this test module written to a
TemporaryDirectory; kicad-cli is a stub (no KiCad install needed).
"""

import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_pinmap as cp  # noqa: E402

# Stub mimicking `kicad-cli sch export netlist [--variant V] --format kicadxml -o OUT SCH`.
STUB = textwrap.dedent("""\
    #!/usr/bin/env python3
    import os, shutil, sys
    args = sys.argv[1:]
    with open(os.environ["STUB_LOG"], "a") as log:
        log.write(" ".join(args) + "\\n")
    variant = args[args.index("--variant") + 1] if "--variant" in args else "default"
    src = os.path.join(os.environ["STUB_NETLISTS"], variant + ".xml")
    if not os.path.isfile(src):
        print("Failed to load schematic", file=sys.stderr)
        sys.exit(3)
    shutil.copyfile(src, args[args.index("-o") + 1])
    """)


MANIFEST_DATA = {
    "references": [
        {"id": "espressif-esp32-s3-mini-1", "title": "ESP32-S3-MINI-1 Datasheet"},
        {"id": "diodes-bat54", "title": "BAT54 Schottky Diode Datasheet"},
        {"id": "ti-tps54302", "title": "TPS54302 Buck Converter Datasheet"},
        {"id": "molex-usb-c", "title": "USB-C Receptacle Datasheet"},
    ]
}


def make_pinmap(
    footprint="obri_radio:ESP32-S3-MINI-1-N8",
    datasheet_ref="espressif-esp32-s3-mini-1",
    datasheet_rev="v1.6",
    datasheet_page="10-13",
    entered_by="agent-a",
    checked_by="agent-b",
    rows=(
        ("1", "GND", "power_in", "GND"),
        ("2", "3V3", "power_in", "+3V3"),
        ("3", "EN", "input", ""),
        ("EP", "GND", "power_in", "GND"),
    ),
    extra_headers=None,
    omit_headers=(),
    csv_header="pad,pin_name,electrical_type,expected_net",
):
    # REUSE-IgnoreStart
    lines = [
        "# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC",
        "# SPDX-License-Identifier: CC-BY-NC-SA-4.0",
    ]
    # REUSE-IgnoreEnd
    headers = [
        ("Footprint", footprint),
        ("Datasheet-Ref", datasheet_ref),
        ("Datasheet-Rev", datasheet_rev),
        ("Datasheet-Page", datasheet_page),
        ("Entered-by", entered_by),
        ("Checked-by", checked_by),
    ]
    if extra_headers:
        headers.extend(extra_headers)
    for k, v in headers:
        if k in omit_headers:
            continue
        lines.append(f"# {k}: {v}")
    lines.append("")
    if csv_header is not None:
        lines.append(csv_header)
    for row in rows:
        lines.append(",".join(row))
    return "\n".join(lines) + "\n"


def make_footprint_mod(name, pads=("1", "2", "3", "EP"), npth_holes=1):
    lines = [f'(footprint "{name}" (version 20260101) (generator "pcbnew") (layer "F.Cu")']
    for i, pad in enumerate(pads):
        lines.append(f'  (pad "{pad}" smd rect (at {i} 0) (size 1 1) (layers "F.Cu" "F.Paste" "F.Mask"))')
    for j in range(npth_holes):
        lines.append(f'  (pad "" np_thru_hole circle (at {-1 - j} 0) (size 1 1) (drill 1) (layers "*.Cu" "*.Mask"))')
    lines.append(")")
    return "\n".join(lines) + "\n"


def make_sym_pins(pins):
    """pins: iterable of (num, name, etype)."""
    out = []
    for i, (num, name, etype) in enumerate(pins):
        out.append(
            f'      (pin {etype} line (at 0 {-i * 2.54:.2f} 0) (length 2.54)'
            f' (name "{name}" (effects (font (size 1.27 1.27))))'
            f' (number "{num}" (effects (font (size 1.27 1.27)))))'
        )
    return "\n".join(out)


def make_symbol_block(name, units, extends=None):
    """units: dict[str, list[(num, name, etype)]] keyed by sub-symbol suffix e.g. '1_1'."""
    lines = [f'  (symbol "{name}"']
    if extends:
        lines.append(f'    (extends "{extends}")')
    for suffix, pins in units.items():
        base = name.split(":", 1)[-1]
        lines.append(f'    (symbol "{base}_{suffix}"')
        if pins:
            lines.append(make_sym_pins(pins))
        lines.append("    )")
    lines.append("  )")
    return "\n".join(lines)


def make_sym_lib(symbol_blocks):
    return (
        '(kicad_symbol_lib (version 20241209) (generator "kicad_symbol_editor")\n'
        + "\n".join(symbol_blocks)
        + "\n)\n"
    )


def make_schematic(variants=("R", "M"), lib_symbols=(), subsheets=()):
    var_sexpr = ""
    if variants:
        var_sexpr = "(variants " + " ".join(f'(variant (name "{v}"))' for v in variants) + ")"
    ls_sexpr = "(lib_symbols\n" + "\n".join(lib_symbols) + "\n)" if lib_symbols else "(lib_symbols)"
    sheets_sexpr = "\n".join(
        f'  (sheet (at 0 0) (size 10 10) (property "Sheetname" "{s}") (property "Sheetfile" "{s}"))'
        for s in subsheets
    )
    return (
        f'(kicad_sch (version 20260101) (generator "eeschema") {var_sexpr}\n'
        f"{ls_sexpr}\n"
        f"{sheets_sexpr}\n)\n"
    )


def make_pcb(variants=("R", "M")):
    var_sexpr = ""
    if variants:
        var_sexpr = "(variants " + " ".join(f'(variant (name "{v}"))' for v in variants) + ")"
    return f'(kicad_pcb (version 20260101) (generator "pcbnew") {var_sexpr})\n'


def xml_comp(
    ref,
    value="10k",
    footprint="Resistor_SMD:R_0603_1608Metric",
    lib="Device",
    part="R",
    description="",
    fields=None,
    dnp=None,
    variants=None,
):
    """Build a kicadxml <comp> element string.
    dnp: None (omitted), True (<property name="dnp"/>), or string value ("1", "0", "yes", "no", "true", "false").
    variants: {variant_name: {"dnp": bool|str, "fields": {k: v}, "value": str, "footprint": str}}
    """
    lines = [f'    <comp ref="{ref}">']
    lines.append(f"      <value>{value}</value>")
    if footprint is not None:
        lines.append(f"      <footprint>{footprint}</footprint>")
    if description:
        lines.append(f"      <description>{description}</description>")
    all_fields = {}
    if footprint is not None:
        all_fields["Footprint"] = footprint
    if fields:
        all_fields.update(fields)
    if all_fields:
        lines.append("      <fields>")
        for k, v in all_fields.items():
            lines.append(f'        <field name="{k}">{v}</field>')
        lines.append("      </fields>")
    lines.append(f'      <libsource lib="{lib}" part="{part}" description="{description}"/>')
    if dnp is True:
        lines.append('      <property name="dnp"/>')
    elif isinstance(dnp, str):
        lines.append(f'      <property name="dnp" value="{dnp}"/>')
    if variants:
        lines.append("      <variants>")
        for vname, vdata in variants.items():
            lines.append(f'        <variant name="{vname}">')
            if "dnp" in vdata:
                vd = vdata["dnp"]
                if vd is True:
                    lines.append('          <property name="dnp" value="1"/>')
                elif vd is False:
                    lines.append('          <property name="dnp" value="0"/>')
                else:
                    lines.append(f'          <property name="dnp" value="{vd}"/>')
            if "value" in vdata:
                lines.append(f'          <value>{vdata["value"]}</value>')
            if "footprint" in vdata:
                lines.append(f'          <footprint>{vdata["footprint"]}</footprint>')
            if vdata.get("fields"):
                lines.append("          <fields>")
                for fk, fv in vdata["fields"].items():
                    lines.append(f'            <field name="{fk}">{fv}</field>')
                lines.append("          </fields>")
            lines.append("        </variant>")
        lines.append("      </variants>")
    lines.append("    </comp>")
    return "\n".join(lines)


def xml_libpart(lib, part, pins, description=""):
    lines = [f'    <libpart lib="{lib}" part="{part}">']
    if description:
        lines.append(f"      <description>{description}</description>")
    lines.append("      <pins>")
    for num, name, etype in pins:
        lines.append(f'        <pin num="{num}" name="{name}" type="{etype}"/>')
    lines.append("      </pins>")
    lines.append("    </libpart>")
    return "\n".join(lines)


def make_kicadxml(comps, libparts, nets, variants=None):
    """nets: dict[net_name, list[(ref, pin)]]."""
    var_xml = ""
    if variants:
        var_xml = "  <variants>\n" + "\n".join(f'    <variant name="{v}"/>' for v in variants) + "\n  </variants>\n"
    net_lines = []
    for code, (net_name, nodes) in enumerate(nets.items(), 1):
        net_lines.append(f'    <net code="{code}" name="{net_name}">')
        for ref, pin in nodes:
            net_lines.append(f'      <node ref="{ref}" pin="{pin}"/>')
        net_lines.append("    </net>")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<export version="E">\n'
        "  <design><source>interface.kicad_sch</source><tool>Eeschema 10.0.6</tool></design>\n"
        f"{var_xml}"
        "  <components>\n" + "\n".join(comps) + "\n  </components>\n"
        "  <libparts>\n" + "\n".join(libparts) + "\n  </libparts>\n"
        "  <nets>\n" + "\n".join(net_lines) + "\n  </nets>\n"
        "</export>\n"
    )


class PinmapCsvTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.valid_refs = {r["id"] for r in MANIFEST_DATA["references"]}

    def tearDown(self):
        self._tmp.cleanup()

    def write_csv(self, text, name="part.csv"):
        p = self.tmp / name
        p.write_text(text, encoding="utf-8")
        return p

    def test_valid_pinmap_passes(self):
        p = self.write_csv(make_pinmap())
        pm = cp.parse_pinmap(p, self.valid_refs)
        self.assertEqual(pm.errors, [])
        self.assertEqual(pm.headers["footprint"], "obri_radio:ESP32-S3-MINI-1-N8")
        self.assertEqual(set(pm.pins), {"1", "2", "3", "EP"})
        self.assertEqual(pm.pins["2"].pin_name, "3V3")
        self.assertEqual(pm.pins["2"].electrical_type, "power_in")
        self.assertEqual(pm.pins["2"].expected_net, "+3V3")
        self.assertEqual(pm.pins["3"].expected_net, "")

    def test_case_insensitive_header_keys_accepted(self):
        # REUSE-IgnoreStart
        text = textwrap.dedent("""\
            # SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
            # spdx-license-identifier: CC-BY-NC-SA-4.0
            # footprint: obri_radio:ESP32-S3-MINI-1-N8
            # DATASHEET-REF: espressif-esp32-s3-mini-1
            # datasheet-rev: v1.6
            # Datasheet-page: 10
            # entered-by: alice
            # CHECKED-BY: bob
            pad,pin_name,electrical_type,expected_net
            1,GND,power_in,GND
        """)
        # REUSE-IgnoreEnd
        pm = cp.parse_pinmap(self.write_csv(text), self.valid_refs)
        self.assertEqual(pm.errors, [])

    def test_all_12_kicad_electrical_types_valid(self):
        types = [
            "input", "output", "bidirectional", "tri_state", "passive", "free",
            "unspecified", "power_in", "power_out", "open_collector", "open_emitter", "no_connect",
        ]
        rows = [(str(i), f"P{i}", t, "") for i, t in enumerate(types, 1)]
        pm = cp.parse_pinmap(self.write_csv(make_pinmap(rows=rows)), self.valid_refs)
        self.assertEqual(pm.errors, [])

    def test_missing_or_empty_required_headers_fail(self):
        for hdr in ("Footprint", "Datasheet-Ref", "Datasheet-Rev", "Datasheet-Page", "Entered-by", "Checked-by"):
            pm = cp.parse_pinmap(self.write_csv(make_pinmap(omit_headers=(hdr,))), self.valid_refs)
            self.assertTrue(any(hdr.lower() in e.lower() for e in pm.errors), (hdr, pm.errors))

        pm_empty = cp.parse_pinmap(self.write_csv(make_pinmap(datasheet_page="   ")), self.valid_refs)
        self.assertTrue(any("datasheet-page" in e.lower() for e in pm_empty.errors), pm_empty.errors)

    def test_checked_by_equals_entered_by_fails(self):
        pm1 = cp.parse_pinmap(self.write_csv(make_pinmap(entered_by="agent-a", checked_by="agent-a")), self.valid_refs)
        self.assertTrue(any("checked-by" in e.lower() for e in pm1.errors), pm1.errors)

        # Case-insensitive and whitespace-stripped equality must also fail
        pm2 = cp.parse_pinmap(
            self.write_csv(make_pinmap(entered_by="Agent-A", checked_by="  agent-a  ")), self.valid_refs
        )
        self.assertTrue(any("checked-by" in e.lower() for e in pm2.errors), pm2.errors)

    def test_unknown_datasheet_ref_fails(self):
        pm = cp.parse_pinmap(self.write_csv(make_pinmap(datasheet_ref="nonexistent-ds")), self.valid_refs)
        self.assertTrue(any("nonexistent-ds" in e for e in pm.errors), pm.errors)

    def test_missing_csv_columns_fails(self):
        pm = cp.parse_pinmap(
            self.write_csv(make_pinmap(csv_header="pad,pin_name,electrical_type")), self.valid_refs
        )
        self.assertTrue(any("expected_net" in e for e in pm.errors), pm.errors)

    def test_empty_pin_rows_fails(self):
        pm = cp.parse_pinmap(self.write_csv(make_pinmap(rows=())), self.valid_refs)
        self.assertTrue(pm.errors)

    def test_duplicate_pad_fails(self):
        rows = [("1", "GND", "power_in", "GND"), ("1", "GND", "power_in", "GND")]
        pm = cp.parse_pinmap(self.write_csv(make_pinmap(rows=rows)), self.valid_refs)
        self.assertTrue(any("duplicate" in e.lower() and "1" in e for e in pm.errors), pm.errors)

    def test_invalid_electrical_type_fails(self):
        rows = [("1", "VCC", "power_supply", "+3V3")]
        pm = cp.parse_pinmap(self.write_csv(make_pinmap(rows=rows)), self.valid_refs)
        self.assertTrue(any("power_supply" in e for e in pm.errors), pm.errors)

    def test_empty_pad_or_pin_name_fails(self):
        pm_pad = cp.parse_pinmap(self.write_csv(make_pinmap(rows=[("", "GND", "power_in", "")])), self.valid_refs)
        self.assertTrue(pm_pad.errors)
        pm_name = cp.parse_pinmap(self.write_csv(make_pinmap(rows=[("1", "", "power_in", "")])), self.valid_refs)
        self.assertTrue(pm_name.errors)

    def test_latin1_bytes_in_pinmap_csv_reports_clean_error(self):
        # M6: Latin-1 bytes (e.g. 0xb5 'µ' or 0xa9) must not raise UnicodeDecodeError
        p = self.tmp / "latin1.csv"
        p.write_bytes(make_pinmap().encode("utf-8") + b"5,10\xb5F,passive,\n")
        pm = cp.parse_pinmap(p, self.valid_refs)
        self.assertTrue(pm.errors)
        self.assertTrue(any("utf-8" in e.lower() or "decode" in e.lower() or "read" in e.lower() for e in pm.errors), pm.errors)

    def test_csv_error_reports_physical_line_number(self):
        # L5: Error message must report exact physical 1-based file line number (accounting for comments & blanks)
        text = "\n".join([
            "# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC",       # line 1
            "# Footprint: obri_radio:ESP32-S3-MINI-1-N8",             # line 2
            "# Datasheet-Ref: espressif-esp32-s3-mini-1",             # line 3
            "# Datasheet-Rev: v1.6",                                  # line 4
            "# Datasheet-Page: 10",                                   # line 5
            "# Entered-by: alice",                                    # line 6
            "# Checked-by: bob",                                      # line 7
            "",                                                       # line 8
            "pad,pin_name,electrical_type,expected_net",              # line 9
            "1,GND,power_in,GND",                                     # line 10
            "",                                                       # line 11
            "# inline comment",                                       # line 12
            "2,BAD,not_a_real_type,",                                 # line 13
        ]) + "\n"
        pm = cp.parse_pinmap(self.write_csv(text, "phys.csv"), self.valid_refs)
        self.assertTrue(any("line 13" in e.lower() for e in pm.errors), pm.errors)


class ExemptAndPathTests(unittest.TestCase):
    def _comp(self, ref, lib="Device", part="R", fp="Resistor_SMD:R_0603", desc="", fields=None):
        return cp.Component(
            ref=ref, value="10k", footprint=fp, lib=lib, part=part, description=desc, fields=fields or {}
        )

    def test_two_pad_non_polarised_passives_are_exempt(self):
        two_passive = [cp.SymbolPin("1", "~", "passive"), cp.SymbolPin("2", "~", "passive")]
        for ref, part, fp, desc in [
            ("R1", "R", "Resistor_SMD:R_0603_1608Metric", "Resistor"),
            ("C42", "C_Small", "Capacitor_SMD:C_0402_1005Metric", "Unpolarized capacitor, small symbol"),
            ("C43", "C", "Capacitor_SMD:C_0603_1608Metric", "Unpolarized capacitor"),
            ("C44", "C", "Capacitor_SMD:C_0805_2012Metric", "Non-polarized capacitor"),
            ("C45", "C_Polypropylene", "Capacitor_THT:C_Polypropylene_5mm", "Film capacitor"),
            ("C46", "C_Polyester", "Capacitor_THT:C_Polyester_5mm", "Bipolar film cap"),
            ("L3", "L", "Inductor_SMD:L_0805_2012Metric", "Inductor"),
            ("FB10", "FerriteBead", "Inductor_SMD:L_0603_1608Metric", "Ferrite bead"),
        ]:
            c = self._comp(ref, part=part, fp=fp, desc=desc)
            self.assertTrue(cp.is_exempt_passive(c, two_passive), (ref, part, fp, desc))

    def test_polarised_capacitors_are_not_exempt(self):
        two_passive = [cp.SymbolPin("1", "~", "passive"), cp.SymbolPin("2", "~", "passive")]
        cases = [
            ("C1", "C_Polarized", "Capacitor_SMD:C_0805", "", two_passive),
            ("C2", "CP1", "Capacitor_SMD:C_0805", "", two_passive),
            ("C3", "CP2_Small", "Capacitor_SMD:C_0805", "", two_passive),
            ("C4", "C", "Capacitor_SMD:CP_Elec_4x5.4", "", two_passive),
            ("C4b", "C", "Capacitor_THT:CP_Radial_D5.0mm", "", two_passive),
            ("C5", "C", "Capacitor_Tantalum_SMD:CP_EIA-3216", "", two_passive),
            ("C6", "C", "Custom:Cap_Pol_0805", "", two_passive),
            ("C7", "C", "Capacitor_SMD:C_0805", "Electrolytic capacitor", two_passive),
            ("C8", "C", "Capacitor_SMD:C_0805", "Tantalum 10uF", two_passive),
            ("C9", "C", "Capacitor_SMD:C_0805", "Polarized cap", two_passive),
            ("C10", "C", "Capacitor_SMD:C_0805", "", [cp.SymbolPin("1", "+", "passive"), cp.SymbolPin("2", "-", "passive")]),
            ("C11", "C", "Capacitor_SMD:C_0805", "", [cp.SymbolPin("1", "A", "passive"), cp.SymbolPin("2", "K", "passive")]),
            ("C12", "C", "Capacitor_SMD:C_0805", "", [cp.SymbolPin("1", "Anode", "passive"), cp.SymbolPin("2", "Cathode", "passive")]),
        ]
        for ref, part, fp, desc, pins in cases:
            c = self._comp(ref, part=part, fp=fp, desc=desc)
            self.assertFalse(cp.is_exempt_passive(c, pins), (ref, part, fp, desc, pins))

    def test_non_passive_ref_prefixes_and_pad_counts_are_not_exempt(self):
        two_passive = [cp.SymbolPin("1", "1", "passive"), cp.SymbolPin("2", "2", "passive")]
        for ref in ("D1", "LED1", "TVS1", "F1", "J1", "U1", "Q1", "Y1", "SW1", "TP1", "RN1"):
            self.assertFalse(cp.is_exempt_passive(self._comp(ref), two_passive), ref)

        # 3-pad R (potentiometer) and 1-pad R are NOT exempt
        three_passive = [cp.SymbolPin(str(i), str(i), "passive") for i in (1, 2, 3)]
        one_passive = [cp.SymbolPin("1", "1", "passive")]
        self.assertFalse(cp.is_exempt_passive(self._comp("R1"), three_passive))
        self.assertFalse(cp.is_exempt_passive(self._comp("R1"), one_passive))

        # 2-pad R with non-passive electrical type is NOT exempt
        mixed = [cp.SymbolPin("1", "1", "passive"), cp.SymbolPin("2", "2", "input")]
        self.assertFalse(cp.is_exempt_passive(self._comp("R1"), mixed))

    def test_path_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            pdir = Path(td) / "pinmaps"
            pdir.mkdir()
            for bad in ("../outside", "../outside.csv", "/etc/passwd", "sub/../../x", "..\\outside", "sub/part", "a\\b"):
                path, err = cp.resolve_pinmap_path(pdir, bad)
                self.assertIsNone(path, bad)
                self.assertIsNotNone(err, bad)

            ok1, err1 = cp.resolve_pinmap_path(pdir, "esp32-s3-mini-1")
            self.assertIsNone(err1)
            self.assertEqual(ok1, (pdir / "esp32-s3-mini-1.csv").resolve())

            ok2, err2 = cp.resolve_pinmap_path(pdir, "esp32-s3-mini-1.csv")
            self.assertIsNone(err2)
            self.assertEqual(ok2, (pdir / "esp32-s3-mini-1.csv").resolve())

    def test_resolve_footprint_mod_rejects_traversal_and_symlink_escape(self):
        # M3: Reject traversal payloads in fp_lib / fp_name and symlinks escaping fp root
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            outside = root / "outside.kicad_mod"
            outside.write_text(make_footprint_mod("outside", ("1", "2")), encoding="utf-8")
            fp_dir = root / "fps"
            pretty = fp_dir / "lib.pretty"
            pretty.mkdir(parents=True)
            (pretty / "escape.kicad_mod").symlink_to(outside)

            fp_table = {"lib": pretty}
            for bad in (
                "lib:../../outside",
                "lib:../outside",
                f"lib:{outside.with_suffix('')}",
                "../fps:outside",
                "lib:sub/fp",
                "lib:a\\b",
                "lib:a:b",
                "lib:escape",
            ):
                self.assertIsNone(cp.resolve_footprint_mod(bad, fp_table, [fp_dir]), bad)

    def test_stock_kicad_dirs_and_var_expansion(self):
        # M1: STOCK_FP_DIRS includes macOS + /usr/local/share + /usr/share and expands ${KICAD10_*_DIR}
        self.assertIn(Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"), cp.STOCK_FP_DIRS)
        self.assertIn(Path("/usr/local/share/kicad/footprints"), cp.STOCK_FP_DIRS)
        self.assertIn(Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"), cp.STOCK_SYM_DIRS)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            stock_fp = root / "stock_fps"
            stock_sym = root / "stock_syms"
            (stock_fp / "Package_SO.pretty").mkdir(parents=True)
            (stock_fp / "Package_SO.pretty" / "SOIC-8.kicad_mod").write_text(
                make_footprint_mod("SOIC-8", ("1", "2")), encoding="utf-8"
            )
            stock_sym.mkdir()
            (stock_sym / "Device.kicad_sym").write_text(
                make_sym_lib([make_symbol_block("Fuse", {"1_1": [("1", "", "passive"), ("2", "", "passive")]})]),
                encoding="utf-8",
            )
            with mock.patch.object(cp, "STOCK_FP_DIRS", (stock_fp,)), mock.patch.object(
                cp, "STOCK_SYM_DIRS", (stock_sym,)
            ), mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("KICAD10_FOOTPRINT_DIR", None)
                os.environ.pop("KICAD10_SYMBOL_DIR", None)
                self.assertEqual(
                    cp._expand_vars("${KICAD10_FOOTPRINT_DIR}/Package_SO.pretty", root),
                    str(stock_fp / "Package_SO.pretty"),
                )
                self.assertEqual(
                    cp._expand_vars("${KICAD10_SYMBOL_DIR}/Device.kicad_sym", root),
                    str(stock_sym / "Device.kicad_sym"),
                )
                found = cp.resolve_footprint_mod("Package_SO:SOIC-8", {}, [])
                self.assertEqual(found, stock_fp / "Package_SO.pretty" / "SOIC-8.kicad_mod")


class ExpectedNetTests(unittest.TestCase):
    def test_exact_hierarchical_leading_slash_and_pipe_patterns(self):
        self.assertTrue(cp.net_matches_pattern("GND", "GND"))
        self.assertTrue(cp.net_matches_pattern("/GND", "GND"))
        self.assertTrue(cp.net_matches_pattern("/power_in_M/VIN", "VIN"))
        self.assertTrue(cp.net_matches_pattern("/power_in_M/VIN", "/power_in_M/VIN"))
        self.assertTrue(cp.net_matches_pattern("/power_in_M/VIN", "*/VIN"))
        self.assertTrue(cp.net_matches_pattern("+3V3A", "+3V3|+3V3A|VDD"))
        self.assertTrue(cp.net_matches_pattern("VDD_CORE", "+3V3|VDD_*"))
        self.assertFalse(cp.net_matches_pattern("+5V", "+3V3|+3V3A"))
        self.assertFalse(cp.net_matches_pattern("gnd", "GND"))  # fnmatchcase is case-sensitive

    def test_unconnected_never_matches(self):
        self.assertFalse(cp.net_matches_pattern("", "*"))
        self.assertFalse(cp.net_matches_pattern(None, "*"))
        self.assertFalse(cp.net_matches_pattern("unconnected-(U1-EN-Pad4)", "*"))
        self.assertFalse(cp.net_matches_pattern("/sub/unconnected-(U1-EN-Pad4)", "*"))


class EndToEndProjectTests(unittest.TestCase):
    PROJECT = {
        "name": "hardware/boards/interface/revA",
        "slug": "hardware__boards__interface__revA__interface",
        "project": "hardware/boards/interface/revA/interface.kicad_pro",
        "schematic": "hardware/boards/interface/revA/interface.kicad_sch",
        "pcb": "hardware/boards/interface/revA/interface.kicad_pcb",
        "erc": True,
        "drc": False,
    }

    ESP_PINS = [
        ("1", "GND", "power_in"),
        ("2", "3V3", "power_in"),
        ("3", "EN", "input"),
        ("EP", "GND", "power_in"),
    ]
    DIODE_PINS = [
        ("1", "K", "passive"),
        ("2", "A", "passive"),
    ]
    PASSIVE_PINS = [
        ("1", "~", "passive"),
        ("2", "~", "passive"),
    ]

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.root = self.tmp / "repo"
        self.root.mkdir()
        self.stub = self.tmp / "kicad-cli"
        self.stub.write_text(STUB, encoding="utf-8")
        self.stub.chmod(self.stub.stat().st_mode | stat.S_IEXEC)
        self.log = self.tmp / "calls.log"
        self.netlists = self.tmp / "netlists"
        self.netlists.mkdir()
        self.summary = self.tmp / "summary.md"
        self.out = self.tmp / "reports"
        self.write_manifest()

    def tearDown(self):
        self._tmp.cleanup()

    def write_manifest(self, data=MANIFEST_DATA):
        m = self.root / "docs/references/manifest.json"
        m.parent.mkdir(parents=True, exist_ok=True)
        m.write_text(json.dumps(data), encoding="utf-8")

    def write_pinmap(self, name, content):
        p = self.root / "hardware/lib/pinmaps" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return p

    def write_sym_lib(self, lib_name, symbol_blocks):
        p = self.root / "hardware/lib/symbols" / f"{lib_name}.kicad_sym"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(make_sym_lib(symbol_blocks), encoding="utf-8")
        return p

    def write_fp_mod(self, lib_name, fp_name, content):
        p = self.root / "hardware/lib/footprints" / f"{lib_name}.pretty" / f"{fp_name}.kicad_mod"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return p

    def setup_good_project(
        self,
        variants=("R", "M"),
        sch_variants=("R", "M"),
        pcb_variants=("R", "M"),
        sym_lib_esp_pins=None,
        emb_esp_pins=None,
        xml_esp_pins=None,
        esp_fp_pads=("1", "2", "3", "EP"),
        esp_pinmap_rows=None,
        extra_comps=(),
        extra_libparts=(),
        extra_nets=None,
        variant_xml_overrides=None,
    ):
        proj_dir = self.root / "hardware/boards/interface/revA"
        proj_dir.mkdir(parents=True, exist_ok=True)
        (proj_dir / "interface.kicad_pro").write_text("{}", encoding="utf-8")

        sym_pins = sym_lib_esp_pins if sym_lib_esp_pins is not None else self.ESP_PINS
        emb_pins = emb_esp_pins if emb_esp_pins is not None else self.ESP_PINS
        xml_pins = xml_esp_pins if xml_esp_pins is not None else self.ESP_PINS

        # Project sym-lib-table & fp-lib-table using ${KIPRJMOD}
        (proj_dir / "sym-lib-table").write_text(
            '(sym_lib_table (version 7)\n'
            '  (lib (name "obri_radio")(type "KiCad")(uri "${KIPRJMOD}/../../../lib/symbols/obri_radio.kicad_sym")(options "")(descr ""))\n'
            ')\n',
            encoding="utf-8",
        )
        (proj_dir / "fp-lib-table").write_text(
            '(fp_lib_table (version 7)\n'
            '  (lib (name "obri_radio")(type "KiCad")(uri "${KIPRJMOD}/../../../lib/footprints/obri_radio.pretty")(options "")(descr ""))\n'
            '  (lib (name "obri_discrete")(type "KiCad")(uri "${KIPRJMOD}/../../../lib/footprints/obri_discrete.pretty")(options "")(descr ""))\n'
            ')\n',
            encoding="utf-8",
        )

        # Symbol lib
        self.write_sym_lib("obri_radio", [make_symbol_block("ESP32-S3-MINI-1-N8", {"1_1": sym_pins})])

        # Footprints
        self.write_fp_mod("obri_radio", "ESP32-S3-MINI-1-N8", make_footprint_mod("ESP32-S3-MINI-1-N8", esp_fp_pads))
        self.write_fp_mod("obri_discrete", "SOD-323", make_footprint_mod("SOD-323", ("1", "2")))

        # Pinmaps
        pm_rows = esp_pinmap_rows if esp_pinmap_rows is not None else [
            ("1", "GND", "power_in", "GND"),
            ("2", "3V3", "power_in", "+3V3"),
            ("3", "EN", "input", ""),
            ("EP", "GND", "power_in", "GND"),
        ]
        self.write_pinmap("esp32-s3-mini-1.csv", make_pinmap(rows=pm_rows))
        self.write_pinmap(
            "bat54.csv",
            make_pinmap(
                footprint="obri_discrete:SOD-323",
                datasheet_ref="diodes-bat54",
                datasheet_rev="Rev 10",
                datasheet_page="1",
                entered_by="alice",
                checked_by="bob",
                rows=[("1", "K", "passive", "+3V3|VIN"), ("2", "A", "passive", "")],
            ),
        )

        # Schematic & PCB
        emb_blocks = [make_symbol_block("obri_radio:ESP32-S3-MINI-1-N8", {"1_1": emb_pins})]
        (proj_dir / "interface.kicad_sch").write_text(
            make_schematic(variants=sch_variants, lib_symbols=emb_blocks), encoding="utf-8"
        )
        if pcb_variants is not None:
            (proj_dir / "interface.kicad_pcb").write_text(make_pcb(variants=pcb_variants), encoding="utf-8")

        base_comps = [
            xml_comp("#PWR01", value="GND", footprint="", lib="power", part="GND"),
            xml_comp("H1", value="MountingHole", footprint="MountingHole:MH_3.2mm", lib="Mechanical", part="MountingHole"),
            xml_comp("R1", value="10k", footprint="Resistor_SMD:R_0603", lib="Device", part="R"),
            xml_comp("C1", value="100n", footprint="Capacitor_SMD:C_0402", lib="Device", part="C"),
            xml_comp("L1", value="10u", footprint="Inductor_SMD:L_0805", lib="Device", part="L"),
            xml_comp("FB1", value="600R", footprint="Inductor_SMD:L_0603", lib="Device", part="FerriteBead"),
            xml_comp(
                "U1",
                value="ESP32-S3-MINI-1-N8",
                footprint="obri_radio:ESP32-S3-MINI-1-N8",
                lib="obri_radio",
                part="ESP32-S3-MINI-1-N8",
                fields={"Pinmap": "esp32-s3-mini-1"},
            ),
            xml_comp(
                "D1",
                value="BAT54",
                footprint="obri_discrete:SOD-323",
                lib="Device",
                part="D_Schottky",
                fields={"Pinmap": "bat54.csv"},
                variants={"R": {"dnp": True}},
            ),
            *extra_comps,
        ]
        base_libparts = [
            xml_libpart("power", "GND", [("1", "GND", "power_in")]),
            xml_libpart("Mechanical", "MountingHole", []),
            xml_libpart("Device", "R", self.PASSIVE_PINS),
            xml_libpart("Device", "C", self.PASSIVE_PINS),
            xml_libpart("Device", "L", self.PASSIVE_PINS),
            xml_libpart("Device", "FerriteBead", self.PASSIVE_PINS),
            xml_libpart("obri_radio", "ESP32-S3-MINI-1-N8", xml_pins),
            xml_libpart("Device", "D_Schottky", self.DIODE_PINS),
            *extra_libparts,
        ]
        nets = {
            "GND": [("U1", "1"), ("U1", "EP"), ("R1", "2"), ("C1", "2")],
            "+3V3": [("U1", "2"), ("R1", "1"), ("C1", "1"), ("D1", "1")],
            "/sheet/EN_NET": [("U1", "3"), ("D1", "2"), ("L1", "1"), ("L1", "2"), ("FB1", "1"), ("FB1", "2")],
        }
        if extra_nets:
            nets.update(extra_nets)

        default_xml = make_kicadxml(base_comps, base_libparts, nets)
        (self.netlists / "default.xml").write_text(default_xml, encoding="utf-8")
        for v in variants:
            vxml = (variant_xml_overrides or {}).get(v, default_xml)
            (self.netlists / f"{v}.xml").write_text(vxml, encoding="utf-8")
        return proj_dir

    def run_main(self, *extra, project=True, env_extra=None):
        argv = [
            "--root", str(self.root),
            "--kicad-cli", str(self.stub),
            "--out", str(self.out),
            "--summary", str(self.summary),
            *extra,
        ]
        if project is True:
            argv += ["--project-json", json.dumps(self.PROJECT)]
        elif isinstance(project, dict):
            argv += ["--project-json", json.dumps(project)]
        buf = io.StringIO()
        env = {"STUB_LOG": str(self.log), "STUB_NETLISTS": str(self.netlists)}
        if env_extra:
            env.update(env_extra)
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(buf):
            if not env_extra or "GITHUB_ACTIONS" not in env_extra:
                os.environ.pop("GITHUB_ACTIONS", None)
            if not env_extra or "PROJECT_JSON" not in env_extra:
                os.environ.pop("PROJECT_JSON", None)
            code = cp.main(argv)
        return code, buf.getvalue()

    def calls(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.is_file() else []

    # --- Happy path & CLI modes ---

    def test_happy_path_default_r_m_passes(self):
        self.setup_good_project()
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        calls = self.calls()
        self.assertEqual(len(calls), 3)
        self.assertTrue(all("--format kicadxml" in c for c in calls))
        self.assertNotIn("--variant", calls[0])
        self.assertIn("--variant R", calls[1])
        self.assertIn("--variant M", calls[2])
        # M2: export XML and .log files use -pinmap- suffix so they never collide with check_variant_netlists.py
        slug = self.PROJECT["slug"]
        for suffix in ("default", "R", "M"):
            self.assertTrue((self.out / f"{slug}-pinmap-{suffix}.xml").is_file(), suffix)
            self.assertTrue((self.out / f"{slug}-pinmap-{suffix}.log").is_file(), suffix)
            self.assertFalse((self.out / f"{slug}-{suffix}.log").exists(), suffix)
        self.assertIn("passed", out)
        self.assertIn("✅", self.summary.read_text(encoding="utf-8"))

    def test_zero_projects_and_zero_pinmaps_exits_zero(self):
        code, out = self.run_main(project=False)
        self.assertEqual(code, 0, out)
        self.assertIn("Pin-map check passed: 0 project(s), 0 pinmap(s) checked (nothing to check)", out)
        self.assertEqual(self.calls(), [])

    def test_pinmaps_only_mode_no_dir_or_empty_passes(self):
        code, out = self.run_main("--pinmaps-only", project=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls(), [])

        (self.root / "hardware/lib/pinmaps").mkdir(parents=True)
        code, out = self.run_main("--pinmaps-only", project=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls(), [])

    def test_pinmaps_only_validates_csvs_without_kicad_cli(self):
        self.write_pinmap("good.csv", make_pinmap())
        code, out = self.run_main("--pinmaps-only", project=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls(), [])
        self.assertIn("1 pinmap(s)", out)

        self.write_pinmap("bad.csv", make_pinmap(entered_by="same", checked_by="same"))
        code, out = self.run_main("--pinmaps-only", project=False)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.calls(), [])
        self.assertIn("bad.csv", out)

    def test_erc_false_skips_netlist_export_but_validates_pinmaps(self):
        self.write_pinmap("good.csv", make_pinmap())
        proj = {**self.PROJECT, "erc": False}
        code, out = self.run_main(project=proj)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls(), [])

        self.write_pinmap("bad.csv", make_pinmap(datasheet_ref="unknown-id"))
        code, out = self.run_main(project=proj)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.calls(), [])
        self.assertIn("unknown-id", out)

    def test_github_actions_annotations_and_env_project_json(self):
        self.write_pinmap("bad.csv", make_pinmap(datasheet_ref="missing-ref"))
        code, out = self.run_main(
            "--pinmaps-only",
            project=False,
            env_extra={"GITHUB_ACTIONS": "true"},
        )
        self.assertEqual(code, 1)
        self.assertIn("::error::", out)

        # PROJECT_JSON env var used when --project-json is omitted
        (self.root / "hardware/lib/pinmaps/bad.csv").unlink()
        self.setup_good_project()
        code2, out2 = self.run_main(
            project=False,
            env_extra={"PROJECT_JSON": json.dumps(self.PROJECT)},
        )
        self.assertEqual(code2, 0, out2)
        self.assertEqual(len(self.calls()), 3)

    def test_auto_discovers_project_without_project_json(self):
        self.setup_good_project()
        code, out = self.run_main(project=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.calls()), 3)
        self.assertIn("1 project(s)", out)

    def test_missing_manifest_fails_when_pinmaps_exist(self):
        (self.root / "docs/references/manifest.json").unlink()
        self.write_pinmap("good.csv", make_pinmap())
        code, out = self.run_main("--pinmaps-only", project=False)
        self.assertEqual(code, 1, out)
        self.assertIn("manifest", out.lower())

    def test_unreferenced_invalid_pinmap_fails_in_normal_mode(self):
        self.setup_good_project()
        self.write_pinmap("orphan_bad.csv", make_pinmap(entered_by="x", checked_by="x"))
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("orphan_bad.csv", out)

    def test_fallback_variants_from_pcb_and_no_variants_checks_default(self):
        # Schematic omits (variants ...), PCB declares R and M
        self.setup_good_project(sch_variants=(), pcb_variants=("R", "M"))
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.calls()), 3)

    def test_no_variants_still_checks_default(self):
        self.setup_good_project(variants=(), sch_variants=(), pcb_variants=())
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.calls()), 1)
        self.assertNotIn("--variant", self.calls()[0])

    # --- Check 1: Missing Pinmap / DNP / Exempt with Pinmap ---

    def test_missing_pinmap_on_non_exempt_part_fails(self):
        self.setup_good_project(
            extra_comps=[xml_comp("F1", value="2A", footprint="obri_discrete:SOD-323", lib="Device", part="Fuse")],
            extra_libparts=[xml_libpart("Device", "Fuse", self.PASSIVE_PINS)],
        )
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("F1", out)
        self.assertIn("Pinmap", out)

    def test_dnp_non_exempt_part_is_skipped_in_dnp_variant(self):
        # F1 has no Pinmap, is DNP via bare dnp or 1/yes/true -> skipped everywhere
        for val in (True, "1", "yes", "true"):
            self.setup_good_project(
                extra_comps=[xml_comp("F1", value="2A", footprint="obri_discrete:SOD-323", lib="Device", part="Fuse", dnp=val)],
                extra_libparts=[xml_libpart("Device", "Fuse", self.PASSIVE_PINS)],
            )
            code, out = self.run_main()
            self.assertEqual(code, 0, (val, out))

        # Base DNP overridden to fitted in variant M -> caught in variant M only
        self.setup_good_project(
            extra_comps=[
                xml_comp(
                    "F1",
                    value="2A",
                    footprint="obri_discrete:SOD-323",
                    lib="Device",
                    part="Fuse",
                    dnp=True,
                    variants={"M": {"dnp": False}},
                )
            ],
            extra_libparts=[xml_libpart("Device", "Fuse", self.PASSIVE_PINS)],
        )
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("variant M", out)
        self.assertIn("F1", out)
        self.assertNotIn("variant R", out)

    def test_zero_pin_mechanical_part_with_pinmap_is_validated(self):
        # MountingHole (0 pins) with a Pinmap specifying 1 pad fails symbol/footprint checks
        self.write_pinmap(
            "mh_bad.csv",
            make_pinmap(
                footprint="obri_discrete:SOD-323",
                datasheet_ref="diodes-bat54",
                rows=[("1", "SHIELD", "passive", "GND")],
            ),
        )
        self.setup_good_project(
            extra_comps=[
                xml_comp(
                    "H2",
                    value="MountingHole",
                    footprint="obri_discrete:SOD-323",
                    lib="Mechanical",
                    part="MountingHole",
                    fields={"Pinmap": "mh_bad"},
                )
            ]
        )
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("H2", out)

    def test_subsheet_stale_embedded_symbol_caught(self):
        proj_dir = self.setup_good_project(variants=(), sch_variants=(), pcb_variants=())
        # Root sheet has fresh embedded symbol; child subsheet has stale embedded symbol
        (proj_dir / "interface.kicad_sch").write_text(
            make_schematic(
                variants=(),
                lib_symbols=[make_symbol_block("obri_radio:ESP32-S3-MINI-1-N8", {"1_1": self.ESP_PINS})],
                subsheets=("radio.kicad_sch",),
            ),
            encoding="utf-8",
        )
        stale = [("1", "STALE_GND", "power_in"), ("2", "3V3", "power_in"), ("3", "EN", "input"), ("EP", "GND", "power_in")]
        (proj_dir / "radio.kicad_sch").write_text(
            make_schematic(
                variants=(),
                lib_symbols=[make_symbol_block("obri_radio:ESP32-S3-MINI-1-N8", {"1_1": stale})],
            ),
            encoding="utf-8",
        )
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("STALE_GND", out)
        self.assertIn("radio.kicad_sch", out)

    def test_dnp_false_values_are_still_fitted(self):
        for val in ("0", "no", "false"):
            self.setup_good_project(
                extra_comps=[xml_comp("F1", value="2A", footprint="obri_discrete:SOD-323", lib="Device", part="Fuse", dnp=val)],
                extra_libparts=[xml_libpart("Device", "Fuse", self.PASSIVE_PINS)],
            )
            code, out = self.run_main()
            self.assertEqual(code, 1, (val, out))
            self.assertIn("F1", out)

    def test_exempt_part_with_pinmap_is_validated(self):
        # R99 is exempt (2-pad passive R), but explicitly specifies a Pinmap that disagrees with its symbol
        self.write_pinmap(
            "bad_r.csv",
            make_pinmap(
                footprint="obri_discrete:SOD-323",
                datasheet_ref="diodes-bat54",
                rows=[("1", "WRONG", "passive", ""), ("2", "~", "passive", "")],
            ),
        )
        self.setup_good_project(
            extra_comps=[
                xml_comp("R99", value="10k", footprint="obri_discrete:SOD-323", lib="Device", part="R", fields={"Pinmap": "bad_r"})
            ]
        )
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("R99", out)

    def test_path_traversal_in_pinmap_field_fails(self):
        self.setup_good_project(
            extra_comps=[
                xml_comp("F1", value="2A", footprint="obri_discrete:SOD-323", lib="Device", part="Fuse", fields={"Pinmap": "../escape"})
            ],
            extra_libparts=[xml_libpart("Device", "Fuse", self.PASSIVE_PINS)],
        )
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("F1", out)

    # --- Check 2: Symbol pins, stacked pins, extends, stale embedded, multi-unit ---

    def test_symbol_pin_name_and_type_and_number_mismatches_fail(self):
        # Wrong pin name
        bad_name = [("1", "VSS", "power_in"), ("2", "3V3", "power_in"), ("3", "EN", "input"), ("EP", "GND", "power_in")]
        self.setup_good_project(sym_lib_esp_pins=bad_name, emb_esp_pins=bad_name, xml_esp_pins=bad_name)
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("VSS", out)

        # Wrong electrical type
        bad_type = [("1", "GND", "passive"), ("2", "3V3", "power_in"), ("3", "EN", "input"), ("EP", "GND", "power_in")]
        self.setup_good_project(sym_lib_esp_pins=bad_type, emb_esp_pins=bad_type, xml_esp_pins=bad_type)
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("passive", out)

        # Extra pin number in symbol
        extra_pin = self.ESP_PINS + [("99", "NC", "no_connect")]
        self.setup_good_project(sym_lib_esp_pins=extra_pin, emb_esp_pins=extra_pin, xml_esp_pins=extra_pin)
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("99", out)

    def test_stale_embedded_symbol_caught_even_when_sym_lib_matches(self):
        stale = [("1", "OLD_GND", "power_in"), ("2", "3V3", "power_in"), ("3", "EN", "input"), ("EP", "GND", "power_in")]
        self.setup_good_project(sym_lib_esp_pins=self.ESP_PINS, emb_esp_pins=stale, xml_esp_pins=stale)
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("OLD_GND", out)

    def test_stale_sym_lib_caught_even_when_netlist_matches(self):
        stale = [("1", "OLD_GND", "power_in"), ("2", "3V3", "power_in"), ("3", "EN", "input"), ("EP", "GND", "power_in")]
        self.setup_good_project(sym_lib_esp_pins=stale, emb_esp_pins=self.ESP_PINS, xml_esp_pins=self.ESP_PINS)
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("OLD_GND", out)

    def test_stacked_pins_on_same_pad(self):
        # Matching stacked pin on pad 1 passes
        stacked_ok = self.ESP_PINS + [("1", "GND", "power_in")]
        self.setup_good_project(sym_lib_esp_pins=stacked_ok, emb_esp_pins=stacked_ok, xml_esp_pins=stacked_ok)
        code, out = self.run_main()
        self.assertEqual(code, 0, out)

        # Mismatched stacked pin on pad 1 fails
        stacked_bad = self.ESP_PINS + [("1", "WRONG", "power_in")]
        self.setup_good_project(sym_lib_esp_pins=stacked_bad, emb_esp_pins=stacked_bad, xml_esp_pins=stacked_bad)
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("WRONG", out)

    def test_multi_unit_and_extends_inheritance(self):
        proj_dir = self.setup_good_project(variants=(), sch_variants=(), pcb_variants=())
        # Add BaseIC (multi-unit _1_1 and _2_1 + De Morgan _1_2) and DerivedIC extending BaseIC
        base_blk = make_symbol_block(
            "BaseIC",
            {
                "1_1": [("1", "GND", "power_in"), ("2", "VCC", "power_in")],
                "1_2": [("1", "GND", "power_in"), ("2", "VCC", "power_in")],
                "2_1": [("3", "OUT", "output")],
            },
        )
        derived_blk = make_symbol_block("DerivedIC", {}, extends="BaseIC")
        self.write_sym_lib(
            "obri_radio",
            [make_symbol_block("ESP32-S3-MINI-1-N8", {"1_1": self.ESP_PINS}), base_blk, derived_blk],
        )
        self.write_fp_mod("obri_radio", "SOT-23-3", make_footprint_mod("SOT-23-3", ("1", "2", "3")))
        self.write_pinmap(
            "derived.csv",
            make_pinmap(
                footprint="obri_radio:SOT-23-3",
                datasheet_ref="ti-tps54302",
                rows=[("1", "GND", "power_in", "GND"), ("2", "VCC", "power_in", "+3V3"), ("3", "OUT", "output", "")],
            ),
        )
        emb = [
            make_symbol_block("obri_radio:ESP32-S3-MINI-1-N8", {"1_1": self.ESP_PINS}),
            make_symbol_block("obri_radio:BaseIC", {
                "1_1": [("1", "GND", "power_in"), ("2", "VCC", "power_in")],
                "2_1": [("3", "OUT", "output")],
            }),
            make_symbol_block("obri_radio:DerivedIC", {}, extends="BaseIC"),
        ]
        (proj_dir / "interface.kicad_sch").write_text(make_schematic(variants=(), lib_symbols=emb), encoding="utf-8")

        comps = [
            xml_comp("U2", value="DerivedIC", footprint="obri_radio:SOT-23-3", lib="obri_radio", part="DerivedIC", fields={"Pinmap": "derived"}),
        ]
        libparts = [
            xml_libpart("obri_radio", "DerivedIC", [("1", "GND", "power_in"), ("2", "VCC", "power_in"), ("3", "OUT", "output")]),
        ]
        nets = {"GND": [("U2", "1")], "+3V3": [("U2", "2")], "SIG": [("U2", "3")]}
        (self.netlists / "default.xml").write_text(make_kicadxml(comps, libparts, nets), encoding="utf-8")

        code, out = self.run_main()
        self.assertEqual(code, 0, out)

    # --- Check 3: Footprint pads & resolution ---

    def test_footprint_missing_extra_or_exposed_pad_fails(self):
        # Missing exposed pad EP in footprint
        self.setup_good_project(esp_fp_pads=("1", "2", "3"))
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("EP", out)

        # Extra unmapped mounting/shield pad S1 in footprint
        self.setup_good_project(esp_fp_pads=("1", "2", "3", "EP", "S1"))
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("S1", out)

    def test_segmented_exposed_pad_and_fp_lib_dir_and_header_without_lib_prefix(self):
        # Repeated pad number EP (segmented thermal pad) + footprint resolved via --fp-lib-dir
        self.setup_good_project(variants=(), sch_variants=(), pcb_variants=())
        ext_fp_dir = self.tmp / "extra_fps"
        ext_mod = ext_fp_dir / "ext_lib.pretty" / "USB_C.kicad_mod"
        ext_mod.parent.mkdir(parents=True)
        ext_mod.write_text(make_footprint_mod("USB_C", ("A1", "B1", "SH", "SH"), npth_holes=2), encoding="utf-8")
        self.write_pinmap(
            "usbc.csv",
            make_pinmap(
                footprint="USB_C",  # omits library prefix
                datasheet_ref="molex-usb-c",
                rows=[("A1", "GND", "power_in", "GND"), ("B1", "VBUS", "power_in", "VBUS"), ("SH", "SHIELD", "passive", "GND")],
            ),
        )
        comps = [
            xml_comp("J1", value="USB_C", footprint="ext_lib:USB_C", lib="Connector", part="USB_C", fields={"Pinmap": "usbc"}),
        ]
        libparts = [
            xml_libpart("Connector", "USB_C", [("A1", "GND", "power_in"), ("B1", "VBUS", "power_in"), ("SH", "SHIELD", "passive")]),
        ]
        nets = {"GND": [("J1", "A1"), ("J1", "SH")], "VBUS": [("J1", "B1")]}
        (self.netlists / "default.xml").write_text(make_kicadxml(comps, libparts, nets), encoding="utf-8")

        code, out = self.run_main("--fp-lib-dir", str(ext_fp_dir))
        self.assertEqual(code, 0, out)

        # Without --fp-lib-dir, missing .kicad_mod must fail
        code2, out2 = self.run_main()
        self.assertEqual(code2, 1, out2)
        self.assertIn("USB_C", out2)

    def test_footprint_header_mismatch_fails(self):
        self.setup_good_project()
        self.write_pinmap("esp32-s3-mini-1.csv", make_pinmap(footprint="obri_radio:DIFFERENT_FP"))
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("DIFFERENT_FP", out)

    # --- Check 4: Expected-net checks ---

    def test_expected_net_mismatch_and_unconnected_fail(self):
        # Wrong net on pad 2 (expected +3V3, actual +5V)
        self.setup_good_project(
            esp_pinmap_rows=[
                ("1", "GND", "power_in", "GND"),
                ("2", "3V3", "power_in", "+5V"),
                ("3", "EN", "input", ""),
                ("EP", "GND", "power_in", "GND"),
            ]
        )
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("+5V", out)
        self.assertIn("+3V3", out)

        # Unconnected pin with expected_net pattern fails
        self.setup_good_project(
            esp_pinmap_rows=[
                ("1", "GND", "power_in", "GND"),
                ("2", "3V3", "power_in", "+3V3"),
                ("3", "EN", "input", "*"),
                ("EP", "GND", "power_in", "GND"),
            ],
            extra_nets={"/sheet/EN_NET": [("D1", "2")], "unconnected-(U1-EN-Pad3)": [("U1", "3")]},
        )
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("U1", out)
        self.assertIn("unconnected", out.lower())

    def test_expected_net_hierarchical_and_pipe_alternatives_pass(self):
        self.setup_good_project(
            esp_pinmap_rows=[
                ("1", "GND", "power_in", "GND"),
                ("2", "3V3", "power_in", "+3V3A|+3V3"),
                ("3", "EN", "input", "EN_*"),
                ("EP", "GND", "power_in", "GND"),
            ],
        )
        code, out = self.run_main()
        self.assertEqual(code, 0, out)

    # --- Check 5: Variant override check ---

    def test_variant_override_matching_pad_for_pad_passes(self):
        # Variant M overrides U1 Footprint & Pinmap to an alternate package with identical pads/names/types
        self.write_fp_mod("obri_radio", "ESP32-ALT", make_footprint_mod("ESP32-ALT", ("1", "2", "3", "EP")))
        self.write_pinmap(
            "esp32-alt.csv",
            make_pinmap(
                footprint="obri_radio:ESP32-ALT",
                datasheet_ref="espressif-esp32-s3-mini-1",
                rows=[
                    ("1", "GND", "power_in", "GND"),
                    ("2", "3V3", "power_in", "+3V3"),
                    ("3", "EN", "input", ""),
                    ("EP", "GND", "power_in", "GND"),
                ],
            ),
        )
        m_comps = [
            xml_comp(
                "U1",
                value="ESP32-S3-MINI-1-N8-ALT",
                footprint="obri_radio:ESP32-ALT",
                lib="obri_radio",
                part="ESP32-S3-MINI-1-N8",
                fields={"Pinmap": "esp32-alt"},
            ),
        ]
        m_libparts = [xml_libpart("obri_radio", "ESP32-S3-MINI-1-N8", self.ESP_PINS)]
        m_nets = {"GND": [("U1", "1"), ("U1", "EP")], "+3V3": [("U1", "2")], "EN": [("U1", "3")]}
        self.setup_good_project(variant_xml_overrides={"M": make_kicadxml(m_comps, m_libparts, m_nets)})
        code, out = self.run_main()
        self.assertEqual(code, 0, out)

    def test_variant_override_pad_swap_fails(self):
        # Variant M overrides U1 to an alternate pinmap where pads 1 and 2 are swapped
        self.write_fp_mod("obri_radio", "ESP32-SWAPPED", make_footprint_mod("ESP32-SWAPPED", ("1", "2", "3", "EP")))
        swapped_pins = [
            ("1", "3V3", "power_in"),
            ("2", "GND", "power_in"),
            ("3", "EN", "input"),
            ("EP", "GND", "power_in"),
        ]
        self.write_pinmap(
            "esp32-swapped.csv",
            make_pinmap(
                footprint="obri_radio:ESP32-SWAPPED",
                datasheet_ref="espressif-esp32-s3-mini-1",
                rows=[
                    ("1", "3V3", "power_in", "+3V3"),
                    ("2", "GND", "power_in", "GND"),
                    ("3", "EN", "input", ""),
                    ("EP", "GND", "power_in", "GND"),
                ],
            ),
        )
        m_comps = [
            xml_comp(
                "U1",
                value="ESP32-SWAPPED",
                footprint="obri_radio:ESP32-SWAPPED",
                lib="obri_alt",
                part="ESP32-SWAPPED",
                fields={"Pinmap": "esp32-swapped"},
            ),
        ]
        m_libparts = [xml_libpart("obri_alt", "ESP32-SWAPPED", swapped_pins)]
        m_nets = {"+3V3": [("U1", "1")], "GND": [("U1", "2"), ("U1", "EP")], "EN": [("U1", "3")]}
        self.setup_good_project(variant_xml_overrides={"M": make_kicadxml(m_comps, m_libparts, m_nets)})
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("U1", out)
        self.assertIn("variant M", out)

    def test_variant_override_electrical_type_and_pad_count_mismatch_fail(self):
        # Electrical type mismatch on pad 3 (bidirectional vs input in <Default>)
        self.write_fp_mod("obri_radio", "ESP32-ET", make_footprint_mod("ESP32-ET", ("1", "2", "3", "EP")))
        et_pins = [("1", "GND", "power_in"), ("2", "3V3", "power_in"), ("3", "EN", "bidirectional"), ("EP", "GND", "power_in")]
        self.write_pinmap(
            "esp32-et.csv",
            make_pinmap(
                footprint="obri_radio:ESP32-ET",
                datasheet_ref="espressif-esp32-s3-mini-1",
                rows=[("1", "GND", "power_in", "GND"), ("2", "3V3", "power_in", "+3V3"), ("3", "EN", "bidirectional", ""), ("EP", "GND", "power_in", "GND")],
            ),
        )
        m_comps = [
            xml_comp("U1", value="ESP32-ET", footprint="obri_radio:ESP32-ET", lib="obri_alt", part="ESP32-ET", fields={"Pinmap": "esp32-et"}),
        ]
        m_libparts = [xml_libpart("obri_alt", "ESP32-ET", et_pins)]
        m_nets = {"GND": [("U1", "1"), ("U1", "EP")], "+3V3": [("U1", "2")], "EN": [("U1", "3")]}
        self.setup_good_project(variant_xml_overrides={"M": make_kicadxml(m_comps, m_libparts, m_nets)})
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("electrical_type", out)

        # Extra pad in variant override pinmap vs <Default>
        self.write_fp_mod("obri_radio", "ESP32-5P", make_footprint_mod("ESP32-5P", ("1", "2", "3", "4", "EP")))
        five_pins = self.ESP_PINS + [("4", "NC", "no_connect")]
        self.write_pinmap(
            "esp32-5p.csv",
            make_pinmap(
                footprint="obri_radio:ESP32-5P",
                datasheet_ref="espressif-esp32-s3-mini-1",
                rows=[
                    ("1", "GND", "power_in", "GND"),
                    ("2", "3V3", "power_in", "+3V3"),
                    ("3", "EN", "input", ""),
                    ("4", "NC", "no_connect", ""),
                    ("EP", "GND", "power_in", "GND"),
                ],
            ),
        )
        m_comps2 = [
            xml_comp("U1", value="ESP32-5P", footprint="obri_radio:ESP32-5P", lib="obri_alt", part="ESP32-5P", fields={"Pinmap": "esp32-5p"}),
        ]
        m_libparts2 = [xml_libpart("obri_alt", "ESP32-5P", five_pins)]
        self.setup_good_project(variant_xml_overrides={"M": make_kicadxml(m_comps2, m_libparts2, m_nets)})
        code2, out2 = self.run_main()
        self.assertEqual(code2, 1, out2)
        self.assertIn("extra pad", out2)

    def test_variant_override_via_xml_variants_block_and_exempt_value_override(self):
        # Both <variants><variant name="M"><fields>...</fields> override AND exempt passive Value override
        self.write_fp_mod("obri_radio", "ESP32-ALT2", make_footprint_mod("ESP32-ALT2", ("1", "2", "3", "EP")))
        self.write_pinmap(
            "esp32-alt2.csv",
            make_pinmap(
                footprint="obri_radio:ESP32-ALT2",
                datasheet_ref="espressif-esp32-s3-mini-1",
                rows=[
                    ("1", "GND", "power_in", "GND"),
                    ("2", "3V3", "power_in", "+3V3"),
                    ("3", "EN", "input", ""),
                    ("EP", "GND", "power_in", "GND"),
                ],
            ),
        )
        self.setup_good_project(
            extra_comps=[
                xml_comp(
                    "R2",
                    value="10k",
                    footprint="Resistor_SMD:R_0603",
                    lib="Device",
                    part="R",
                    variants={"M": {"fields": {"Value": "22k"}}},
                ),
                xml_comp(
                    "U2",
                    value="ESP32-S3-MINI-1-N8",
                    footprint="obri_radio:ESP32-S3-MINI-1-N8",
                    lib="obri_radio",
                    part="ESP32-S3-MINI-1-N8",
                    fields={"Pinmap": "esp32-s3-mini-1"},
                    variants={"M": {"fields": {"Footprint": "obri_radio:ESP32-ALT2", "Pinmap": "esp32-alt2"}}},
                ),
            ],
            extra_nets={
                "GND": [("U1", "1"), ("U1", "EP"), ("U2", "1"), ("U2", "EP"), ("R1", "2"), ("C1", "2"), ("R2", "2")],
                "+3V3": [("U1", "2"), ("U2", "2"), ("R1", "1"), ("C1", "1"), ("D1", "1"), ("R2", "1")],
                "/sheet/EN_NET": [("U1", "3"), ("U2", "3"), ("D1", "2"), ("L1", "1"), ("L1", "2"), ("FB1", "1"), ("FB1", "2")],
            },
        )
        code, out = self.run_main()
        self.assertEqual(code, 0, out)

    def test_export_failure_and_missing_schematic_fail(self):
        # Missing schematic
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("interface.kicad_sch", out)

        # kicad-cli fails for variant M
        self.setup_good_project(variants=("R",))  # no M.xml in stub dir
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("variant M", out)
        self.assertIn("exit 3", out)

    def test_unnamed_stock_symbol_pins_match_tilde_in_pinmap(self):
        # H2: KiCad 10 stock Device:Fuse and Device:C_Polarized use (name "") instead of "~"
        proj_dir = self.setup_good_project(variants=(), sch_variants=(), pcb_variants=())
        self.write_fp_mod("obri_discrete", "Fuse_1206", make_footprint_mod("Fuse_1206", ("1", "2")))
        self.write_fp_mod("obri_discrete", "CP_Elec_4x5.4", make_footprint_mod("CP_Elec_4x5.4", ("1", "2")))
        self.write_pinmap(
            "fuse_1206.csv",
            make_pinmap(
                footprint="obri_discrete:Fuse_1206",
                datasheet_ref="diodes-bat54",
                rows=[("1", "~", "passive", "VIN"), ("2", "~", "passive", "")],
            ),
        )
        self.write_pinmap(
            "c_pol.csv",
            make_pinmap(
                footprint="obri_discrete:CP_Elec_4x5.4",
                datasheet_ref="diodes-bat54",
                rows=[("1", "~", "passive", "+3V3"), ("2", "~", "passive", "GND")],
            ),
        )
        unnamed_pins = [("1", "", "passive"), ("2", "", "passive")]
        emb = [
            make_symbol_block("Device:Fuse", {"1_1": unnamed_pins}),
            make_symbol_block("Device:C_Polarized", {"1_1": unnamed_pins}),
        ]
        (proj_dir / "interface.kicad_sch").write_text(make_schematic(variants=(), lib_symbols=emb), encoding="utf-8")
        comps = [
            xml_comp("F1", value="2A", footprint="obri_discrete:Fuse_1206", lib="Device", part="Fuse", fields={"Pinmap": "fuse_1206"}),
            xml_comp(
                "C10",
                value="10uF",
                footprint="obri_discrete:CP_Elec_4x5.4",
                lib="Device",
                part="C_Polarized",
                description="Polarized capacitor",
                fields={"Pinmap": "c_pol"},
            ),
        ]
        libparts = [
            xml_libpart("Device", "Fuse", unnamed_pins),
            xml_libpart("Device", "C_Polarized", unnamed_pins, description="Polarized capacitor"),
        ]
        nets = {"VIN": [("F1", "1")], "PROT": [("F1", "2")], "+3V3": [("C10", "1")], "GND": [("C10", "2")]}
        (self.netlists / "default.xml").write_text(make_kicadxml(comps, libparts, nets), encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 0, out)

    def test_duplicate_comp_ref_in_kicadxml_fails(self):
        # M5: Duplicate <comp ref="..."> must fail explicitly rather than silently overwriting
        self.setup_good_project(
            variants=(),
            sch_variants=(),
            pcb_variants=(),
            extra_comps=[
                xml_comp("U1", value="DUP", footprint="obri_radio:ESP32-S3-MINI-1-N8", lib="obri_radio", part="ESP32-S3-MINI-1-N8", fields={"Pinmap": "esp32-s3-mini-1"}),
            ],
        )
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("duplicate", out.lower())
        self.assertIn("U1", out)

    def test_symlink_escaping_pinmaps_dir_rejected_in_standalone_scan(self):
        # L4: Symlink in pinmaps_dir pointing outside pinmaps_dir must be rejected
        outside = self.tmp / "outside.csv"
        outside.write_text(make_pinmap(), encoding="utf-8")
        pdir = self.root / "hardware/lib/pinmaps"
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "escaped.csv").symlink_to(outside)
        code, out = self.run_main("--pinmaps-only", project=False)
        self.assertEqual(code, 1, out)
        self.assertIn("escaped.csv", out)

    def test_missing_local_sym_lib_file_reports_error(self):
        # L4/L5: Referenced project-local sym-lib-table entry pointing to missing .kicad_sym must fail
        self.setup_good_project(variants=(), sch_variants=(), pcb_variants=())
        (self.root / "hardware/lib/symbols/obri_radio.kicad_sym").unlink()
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn("obri_radio", out)
        self.assertIn("not found", out.lower())


if __name__ == "__main__":
    unittest.main()
