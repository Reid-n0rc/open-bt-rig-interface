# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Tests for check_variant_netlists.py. Netlists and boards are strings in the
shape KiCad 10 writes them; kicad-cli is a stub (no KiCad install needed)."""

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
import check_variant_netlists as cvn  # noqa: E402

# The stub mimics `kicad-cli sch export netlist [--variant V] --format kicadsexpr
# -o OUT SCH`: it copies $STUB_NETLISTS/<V or default>.net to OUT, or fails like
# a load error when that file is missing.
STUB = textwrap.dedent("""\
    #!/usr/bin/env python3
    import os, shutil, sys
    args = sys.argv[1:]
    with open(os.environ["STUB_LOG"], "a") as log:
        log.write(" ".join(args) + "\\n")
    variant = args[args.index("--variant") + 1] if "--variant" in args else "default"
    src = os.path.join(os.environ["STUB_NETLISTS"], variant + ".net")
    if not os.path.isfile(src):
        print("Failed to load schematic", file=sys.stderr)
        sys.exit(3)
    shutil.copyfile(src, args[args.index("-o") + 1])
    """)


def comp(ref, value="10k", dnp=False, variants=None, fields=None):
    """One (comp ...) as `kicad-cli sch export netlist --format kicadsexpr` writes it.

    variants: {name: {"dnp": bool, "fields": {name: value}}}.
    """
    out = [f'(comp (ref "{ref}") (value "{value}") (footprint "Resistor_SMD:R_0603_1608Metric")']
    out.append('(fields (field (name "Footprint") "Resistor_SMD:R_0603_1608Metric") (field (name "Datasheet"))')
    for name, val in (fields or {}).items():
        out.append(f'(field (name "{name}") "{val}")')
    out.append(')')
    out.append('(libsource (lib "Device") (part "R") (description ""))')
    out.append('(property (name "Sheetname") (value "Root")) (property (name "Sheetfile") (value "b.kicad_sch"))')
    if dnp:
        out.append('(property (name "dnp"))')
    if variants:
        out.append('(variants')
        for name, v in variants.items():
            out.append(f'(variant (name "{name}")')
            if "dnp" in v:
                out.append(f'(property (name "dnp") (value "{1 if v["dnp"] else 0}"))')
            if v.get("fields"):
                out.append('(fields ' + " ".join(f'(field (name "{k}") "{x}")' for k, x in v["fields"].items()) + ')')
            out.append(')')
        out.append(')')
    out.append(f'(sheetpath (names "/") (tstamps "/")) (tstamps "0000-{ref}"))')
    return "\n".join(out)


def netlist(comps, nets, variants=("R", "M")):
    """nets: {name: "R1.1 R2.2"}."""
    net_text = []
    for code, (name, nodes) in enumerate(nets.items(), 1):
        node_text = " ".join(f'(node (ref "{n.split(".")[0]}") (pin "{n.split(".")[1]}") (pintype "passive"))'
                             for n in nodes.split())
        net_text.append(f'(net (code "{code}") (name "{name}") (class "Default") {node_text})')
    declared = ""
    if variants is not None:
        declared = "(variants " + " ".join(f'(variant (name "{v}"))' for v in variants) + ")"
    return (
        '(export (version "E")\n'
        '(design (source "/w/b.kicad_sch") (date "2026-01-01T00:00:00") (tool "Eeschema 10.0.6"))\n'
        "(components\n" + "\n".join(comps) + ")\n(groups)\n" + declared + "\n"
        '(libparts (libpart (lib "Device") (part "R") (pins (pin (num "1") (name "") (type "passive")))))\n'
        "(nets\n" + "\n".join(net_text) + "))\n"
    )


def footprint(ref, attr="smd", variants=None):
    """variants: {name: bool dnp}."""
    var = "".join(f'(variant (name "{n}") (dnp {"yes" if d else "no"}))' for n, d in (variants or {}).items())
    return (f'(footprint "lib:R" (layer "F.Cu") (at 1 1) (property "Reference" "{ref}" (at 0 0) (layer "F.SilkS"))'
            f' (property "Value" "v" (at 0 0) (layer "F.Fab")) (attr {attr}) {var})')


def board(footprints, variants=("R", "M")):
    declared = "(variants " + " ".join(f'(variant (name "{v}"))' for v in variants) + ")" if variants else ""
    return f'(kicad_pcb (version 20260101) (generator "pcbnew") {declared}\n' + "\n".join(footprints) + ")\n"


# A two-domain design: F1/D1 are the M power input, F2 the R one; U5 is the
# isolator and C9 the Y capacitor across the barrier; R20 is the 0 ohm link that
# joins the grounds on R (no isolation fitted) and is DNP on M.
GOOD_COMPS = [
    comp("F1", "2A", variants={"R": {"dnp": True}}, fields={"VariantOnly": "M"}),
    comp("D1", "SMBJ33CA", variants={"R": {"dnp": True}}, fields={"VariantOnly": "M"}),
    comp("F2", "0.25A", variants={"M": {"dnp": True}}, fields={"VariantOnly": "R"}),
    comp("U5", "ISO7721", variants={"R": {"dnp": True}}, fields={"IsolationBarrier": "yes"}),
    comp("C9", "1n Y2"),
    comp("R20", "0R", variants={"M": {"dnp": True}}),
    comp("R1", "10k"),
]
GOOD_NETS = {
    "GND": "U5.4 C9.1 R20.1 R1.2 D1.2",
    "GND_ISO": "U5.5 C9.2 R20.2",
    "VIN_M": "F1.1 D1.1",
    "VIN_R": "F2.1",
    "+3V3": "U5.1 R1.1 F1.2 F2.2",
}
GOOD = netlist(GOOD_COMPS, GOOD_NETS)


class ParseTests(unittest.TestCase):
    def test_parses_components_variants_and_nets(self):
        nl = cvn.parse_netlist(GOOD)
        self.assertEqual(nl.variants, ["R", "M"])
        self.assertEqual(set(nl.components), {"F1", "D1", "F2", "U5", "C9", "R20", "R1"})
        self.assertEqual(nl.components["F1"].fields["VariantOnly"], "M")
        self.assertIn(("R20", "2"), nl.nets["GND_ISO"])

    def test_fitted_uses_variant_override_then_base_dnp(self):
        nl = cvn.parse_netlist(netlist([
            comp("R1"),
            comp("R2", dnp=True),
            comp("R3", dnp=True, variants={"M": {"dnp": False}}),
            comp("R4", variants={"M": {"dnp": True}}),
        ], {"A": "R1.1 R2.1 R3.1 R4.1"}))
        fitted = {ref: (c.fitted("R"), c.fitted("M")) for ref, c in nl.components.items()}
        self.assertEqual(fitted, {"R1": (True, True), "R2": (False, False),
                                  "R3": (False, True), "R4": (True, False)})
        self.assertEqual(cvn.not_fitted(nl, "M"), ["R2", "R4"])

    def test_variant_field_override(self):
        nl = cvn.parse_netlist(netlist(
            [comp("R1", "1M", variants={"R": {"fields": {"Value": "0R"}}})], {"A": "R1.1"}))
        self.assertEqual(nl.components["R1"].value_in("R"), "0R")
        self.assertEqual(nl.components["R1"].value_in("M"), "1M")

    def test_not_fitted_sorts_naturally(self):
        nl = cvn.parse_netlist(netlist([comp("R10", dnp=True), comp("R2", dnp=True), comp("C1", dnp=True)],
                                       {"A": "R2.1"}))
        self.assertEqual(cvn.not_fitted(nl, "R"), ["C1", "R2", "R10"])

    def test_rejects_other_files(self):
        with self.assertRaises(ValueError):
            cvn.parse_netlist('(kicad_sch (version 1))')
        with self.assertRaises(ValueError):
            cvn.parse_netlist('(export (version "E") (components')

    def test_board_fitting(self):
        variants, fps = cvn.parse_board(board([
            footprint("R1"),
            footprint("R2", attr="smd dnp"),
            footprint("R3", attr="smd dnp", variants={"M": False}),
            footprint("R4", variants={"M": True}),
            footprint("H1", attr="board_only exclude_from_pos_files exclude_from_bom"),
        ]))
        self.assertEqual(variants, ["R", "M"])
        self.assertNotIn("H1", fps)
        self.assertEqual({r: (f.fitted("R"), f.fitted("M")) for r, f in fps.items()},
                         {"R1": (True, True), "R2": (False, False), "R3": (False, True), "R4": (True, False)})


class FittingRuleTests(unittest.TestCase):
    def nets(self, comps):
        text = netlist(comps, {"A": " ".join(f"R{i}.1" for i in range(1, 4))})
        return {v: cvn.parse_netlist(text) for v in ("R", "M")}

    def test_good_design_has_no_errors(self):
        nls = {v: cvn.parse_netlist(GOOD) for v in ("R", "M")}
        self.assertEqual(cvn.check_only_field(nls, "VariantOnly"), [])

    def test_other_variants_part_left_fitted(self):
        errors = cvn.check_only_field(self.nets([comp("R1", fields={"VariantOnly": "M"})]), "VariantOnly")
        self.assertEqual(len(errors), 1)
        self.assertIn("variant R", errors[0])
        self.assertIn("R1", errors[0])
        self.assertIn("fitted", errors[0])

    def test_own_variants_part_is_dnp(self):
        errors = cvn.check_only_field(
            self.nets([comp("R1", dnp=True, variants={"R": {"dnp": True}}, fields={"VariantOnly": "M"})]),
            "VariantOnly")
        self.assertEqual(len(errors), 1)
        self.assertIn("variant M", errors[0])
        self.assertIn("not fitted", errors[0])

    def test_field_may_list_several_variants(self):
        self.assertEqual(cvn.check_only_field(self.nets([comp("R1", fields={"VariantOnly": "R, M"})]),
                                              "VariantOnly"), [])

    def test_unknown_variant_in_field(self):
        errors = cvn.check_only_field(self.nets([comp("R1", fields={"VariantOnly": "Q"})]), "VariantOnly")
        self.assertTrue(any("'Q'" in e and "not a declared" in e for e in errors), errors)

    def test_part_missing_from_a_variants_netlist_counts_as_not_fitted(self):
        # A future KiCad may drop a variant's unfitted parts from its netlist.
        nls = {"R": cvn.parse_netlist(netlist([comp("R2")], {"A": "R2.1"})),
               "M": cvn.parse_netlist(netlist([comp("R1", fields={"VariantOnly": "M"}), comp("R2")],
                                              {"A": "R2.1"}))}
        self.assertEqual(cvn.check_only_field(nls, "VariantOnly"), [])

    def test_board_parity(self):
        nls = self.nets([comp("R1", variants={"M": {"dnp": True}}), comp("R2"), comp("R3", dnp=True)])
        _, fps = cvn.parse_board(board([footprint("R1", variants={"M": True}), footprint("R2"),
                                        footprint("R3", attr="smd dnp"), footprint("H1")]))
        self.assertEqual(cvn.check_board_parity(nls, fps), [])

    def test_board_parity_mismatch(self):
        nls = self.nets([comp("R1", variants={"M": {"dnp": True}}), comp("R2")])
        _, fps = cvn.parse_board(board([footprint("R1"), footprint("R2", variants={"R": True})]))
        errors = cvn.check_board_parity(nls, fps)
        self.assertEqual(len(errors), 2)
        self.assertTrue(any("variant M" in e and "R1" in e for e in errors), errors)
        self.assertTrue(any("variant R" in e and "R2" in e for e in errors), errors)


class IsolationTests(unittest.TestCase):
    def check(self, comps, nets, variant="M", **kw):
        nl = cvn.parse_netlist(netlist(comps, nets))
        args = {"gnd": "GND", "iso": "GND_ISO", "allow": [], "barrier_field": "IsolationBarrier", **kw}
        return cvn.check_isolation(nl, variant, **args)

    def test_good_design_is_isolated_on_m(self):
        self.assertEqual(self.check(GOOD_COMPS, GOOD_NETS, allow=["C9"]), [])

    def test_fitted_link_bridges_the_grounds(self):
        errors = self.check(GOOD_COMPS, GOOD_NETS, variant="R", allow=["C9"])
        self.assertEqual(len(errors), 1)
        self.assertIn("R20", errors[0])
        self.assertIn("GND_ISO", errors[0])

    def test_unlisted_capacitor_is_a_bridge(self):
        errors = self.check(GOOD_COMPS, GOOD_NETS)
        self.assertEqual(len(errors), 1)
        self.assertIn("C9", errors[0])

    def test_allow_list_takes_globs(self):
        self.assertEqual(self.check(GOOD_COMPS, GOOD_NETS, allow=["C*"]), [])

    def test_barrier_field_allows_a_part(self):
        comps = [comp("U5", fields={"IsolationBarrier": "yes"}), comp("U6", fields={"IsolationBarrier": "no"})]
        errors = self.check(comps, {"GND": "U5.1 U6.1", "GND_ISO": "U5.2 U6.2"})
        self.assertEqual(len(errors), 1)
        self.assertIn("U6", errors[0])

    def test_dnp_bridge_is_ignored(self):
        self.assertEqual(self.check([comp("R1", "0R", variants={"M": {"dnp": True}}), comp("R2")],
                                    {"GND": "R1.1 R2.1", "GND_ISO": "R1.2", "X": "R2.2"}), [])

    def test_merged_or_missing_ground_net(self):
        errors = self.check([comp("R1"), comp("R2")], {"GND": "R1.1 R2.1", "X": "R1.2 R2.2"})
        self.assertEqual(len(errors), 1)
        self.assertIn("no net named 'GND_ISO'", errors[0])

    def test_chain_of_zero_ohm_links_is_continuity(self):
        comps = [comp("R1", "0R"), comp("R2", "0"), comp("R3", "10k")]
        errors = self.check(comps, {"GND": "R1.1 R3.1", "MID": "R1.2 R2.1", "GND_ISO": "R2.2", "X": "R3.2"})
        self.assertEqual(len(errors), 1)
        self.assertIn("R1", errors[0])
        self.assertIn("R2", errors[0])
        self.assertIn("MID", errors[0])

    def test_chain_through_a_real_resistor_is_not_a_short(self):
        comps = [comp("R1", "0R"), comp("R2", "1M")]
        self.assertEqual(self.check(comps, {"GND": "R1.1", "MID": "R1.2 R2.1", "GND_ISO": "R2.2"}), [])

    def test_link_value_overridden_to_zero_ohm_in_the_variant(self):
        comps = [comp("R1", "0R"), comp("R2", "1M", variants={"M": {"fields": {"Value": "0R"}}})]
        nets = {"GND": "R1.1", "MID": "R1.2 R2.1", "GND_ISO": "R2.2"}
        self.assertEqual(len(self.check(comps, nets, variant="M")), 1)
        self.assertEqual(self.check(comps, nets, variant="R"), [])

    def test_zero_ohm_values(self):
        for value in ("0", "0R", "0r0", "0 Ω", "0Ω", "0 ohm", "0E", "0R 1%"):
            self.assertTrue(cvn.is_zero_ohm(value), value)
        for value in ("10k", "0.1uF", "100", "0R1", "0.5R", "", "DNP"):
            self.assertFalse(cvn.is_zero_ohm(value), value)


class RunTests(unittest.TestCase):
    PROJECT = {"name": "hardware/boards/interface/revA",
               "slug": "hardware__boards__interface__revA__interface",
               "project": "hardware/boards/interface/revA/interface.kicad_pro",
               "schematic": "hardware/boards/interface/revA/interface.kicad_sch",
               "pcb": "hardware/boards/interface/revA/interface.kicad_pcb", "erc": True, "drc": False}

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.root = self.tmp / "repo"
        self.stub = self.tmp / "kicad-cli"
        self.stub.write_text(STUB)
        self.stub.chmod(self.stub.stat().st_mode | stat.S_IEXEC)
        self.log = self.tmp / "calls.log"
        self.netlists = self.tmp / "netlists"
        self.netlists.mkdir()
        self.summary = self.tmp / "summary.md"
        self.out = self.tmp / "reports"

    def tearDown(self):
        self._tmp.cleanup()

    def add_project(self, text=GOOD, pcb=None, variants=("default", "R", "M")):
        d = self.root / "hardware/boards/interface/revA"
        d.mkdir(parents=True)
        (d / "interface.kicad_pro").write_text("{}")
        (d / "interface.kicad_sch").write_text("(kicad_sch)")
        if pcb is not None:
            (d / "interface.kicad_pcb").write_text(pcb)
        for v in variants:
            (self.netlists / f"{v}.net").write_text(text)

    def run_main(self, *extra, project=True):
        argv = ["--root", str(self.root), "--kicad-cli", str(self.stub), "--out", str(self.out),
                "--summary", str(self.summary), *extra]
        if project:
            argv += ["--project-json", json.dumps(self.PROJECT)]
        buf = io.StringIO()
        env = {"STUB_LOG": str(self.log), "STUB_NETLISTS": str(self.netlists)}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(buf):
            os.environ.pop("GITHUB_ACTIONS", None)
            os.environ.pop("PROJECT_JSON", None)
            code = cvn.main(argv)
        return code, buf.getvalue()

    def calls(self):
        return self.log.read_text().splitlines() if self.log.is_file() else []

    def test_no_projects_passes_with_nothing_to_check(self):
        self.root.mkdir()
        code, out = self.run_main(project=False)
        self.assertEqual(code, 0)
        self.assertIn("nothing to check", out)
        self.assertEqual(self.calls(), [])

    def test_default_no_isolation_passes_without_gnd_iso(self):
        # ADR-0013: neither Rev A variant has galvanic isolation or a GND_ISO net.
        comps = [
            comp("F1", "2A", variants={"R": {"dnp": True}}, fields={"VariantOnly": "M"}),
            comp("F2", "0.25A", variants={"M": {"dnp": True}}, fields={"VariantOnly": "R"}),
            comp("R1", "10k"),
        ]
        nets = {"GND": "R1.2", "VIN_M": "F1.1", "VIN_R": "F2.1", "+3V3": "R1.1 F1.2 F2.2"}
        self.add_project(netlist(comps, nets))
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        self.assertIn("none configured", out)
        self.assertIn("passed", out)
        slug = self.PROJECT["slug"]
        self.assertEqual((self.out / f"{slug}-M.dnp.txt").read_text().split(), ["F2"])
        self.assertEqual((self.out / f"{slug}-R.dnp.txt").read_text().split(), ["F1"])

    def test_default_no_isolation_still_enforces_fitting(self):
        comps = [comp("F1", "2A", fields={"VariantOnly": "M"}), comp("R1", "10k")]
        self.add_project(netlist(comps, {"GND": "R1.2", "VIN": "F1.1 R1.1"}))
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("variant R", out)
        self.assertIn("F1", out)
        self.assertNotIn("GND_ISO", out)

    def test_good_project_passes_and_exports_each_variant(self):
        self.add_project()
        code, out = self.run_main("--isolated-variant", "M", "--allow-bridge", "C9")
        self.assertEqual(code, 0, out)
        calls = self.calls()
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(c.startswith("sch export netlist") and "--format kicadsexpr" in c for c in calls))
        self.assertNotIn("--variant", calls[0])
        self.assertIn("--variant R", calls[1])
        self.assertIn("--variant M", calls[2])
        self.assertTrue(all(c.endswith("interface.kicad_sch") for c in calls))
        slug = self.PROJECT["slug"]
        self.assertTrue((self.out / f"{slug}-M.net").is_file())
        self.assertEqual((self.out / f"{slug}-M.dnp.txt").read_text().split(), ["F2", "R20"])
        self.assertEqual((self.out / f"{slug}-R.dnp.txt").read_text().split(), ["D1", "F1", "U5"])
        self.assertIn("passed", out)
        self.assertIn("✅", self.summary.read_text())

    def test_discovers_projects_without_project_json(self):
        self.add_project()
        code, out = self.run_main("--isolated-variant", "M", "--allow-bridge", "C9", project=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.calls()), 3)

    def test_bridge_fails_the_isolated_variant_only(self):
        self.add_project()
        code, out = self.run_main("--isolated-variant", "M")  # C9 not allowed
        self.assertEqual(code, 1)
        self.assertIn("variant M", out)
        self.assertIn("C9", out)
        self.assertNotIn("R20", out)  # R is not listed in --isolated-variant
        self.assertIn("❌", self.summary.read_text())

    def test_isolated_variant_is_configurable(self):
        self.add_project()
        code, out = self.run_main("--allow-bridge", "C9", "--isolated-variant", "M", "--isolated-variant", "R")
        self.assertEqual(code, 1)
        self.assertIn("R20", out)

    def test_ground_names_are_configurable(self):
        self.add_project(netlist([comp("C1")], {"DGND": "C1.1", "RGND": "C1.2"}))
        code, out = self.run_main("--isolated-variant", "M", "--gnd-net", "DGND", "--iso-net", "RGND")
        self.assertEqual(code, 1)
        self.assertIn("C1", out)

    def test_other_variants_power_part_fitted_fails(self):
        comps = [comp("F1", fields={"VariantOnly": "M"}), comp("C9")]
        self.add_project(netlist(comps, {"GND": "F1.1 C9.1", "GND_ISO": "C9.2"}))
        code, out = self.run_main("--isolated-variant", "M", "--allow-bridge", "C9")
        self.assertEqual(code, 1)
        self.assertIn("variant R", out)
        self.assertIn("F1", out)

    def test_no_variants_declared_is_nothing_to_check(self):
        self.add_project(netlist([comp("R1")], {"GND": "R1.1"}, variants=None), variants=("default",))
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("nothing to check", out)
        self.assertEqual(len(self.calls()), 1)

    def test_board_declares_variants_the_netlist_omits(self):
        # A netlist without a (variants ...) list: the board's declaration is used.
        text = netlist(GOOD_COMPS, GOOD_NETS, variants=None)
        fps = [footprint("F1", variants={"R": True}), footprint("D1", variants={"R": True}),
               footprint("F2", variants={"M": True}), footprint("U5", variants={"R": True}),
               footprint("C9"), footprint("R20", variants={"M": True}), footprint("R1")]
        self.add_project(text, pcb=board(fps))
        code, out = self.run_main("--isolated-variant", "M", "--allow-bridge", "C9")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.calls()), 3)

    def test_board_and_schematic_variants_differ(self):
        self.add_project(pcb=board([footprint("R1")], variants=("R", "M", "X")), variants=("default", "R", "M", "X"))
        code, out = self.run_main("--isolated-variant", "M", "--allow-bridge", "C9")
        self.assertEqual(code, 1)
        self.assertIn("'X'", out)

    def test_board_fitting_differs_from_schematic(self):
        self.add_project(pcb=board([footprint("F1"), footprint("R1")]))
        code, out = self.run_main("--isolated-variant", "M", "--allow-bridge", "C9")
        self.assertEqual(code, 1)
        self.assertIn("F1", out)
        self.assertIn("board", out)

    def test_export_failure_fails(self):
        self.add_project(variants=("default", "R"))
        code, out = self.run_main("--isolated-variant", "M", "--allow-bridge", "C9")
        self.assertEqual(code, 1)
        self.assertIn("variant M", out)
        self.assertIn("exit 3", out)

    def test_isolated_variant_not_declared_is_noted(self):
        self.add_project(netlist([comp("R1")], {"GND": "R1.1"}, variants=("A", "B")),
                         variants=("default", "A", "B"))
        code, out = self.run_main("--isolated-variant", "M")
        self.assertEqual(code, 0, out)
        self.assertIn("no isolated variant", out)

    def test_missing_schematic_fails(self):
        self.root.mkdir()
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("interface.kicad_sch", out)


if __name__ == "__main__":
    unittest.main()
