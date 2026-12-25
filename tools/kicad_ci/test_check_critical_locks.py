# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Tests for check_critical_locks.py (ADR-0013 Decision 3 / REQ-TOOL-006).

TEST FIXTURES: every KiCad board, project, DRC report, and manifest below is an
in-memory Python string written to a temporary directory at test time so no
.kicad_* fixture file is ever committed.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_critical_locks as ccl  # noqa: E402

BOARD_DIR = "hardware/boards/interface/revA"
PCB_REL = f"{BOARD_DIR}/interface.kicad_pcb"
PRO_REL = f"{BOARD_DIR}/interface.kicad_pro"
SCH_REL = f"{BOARD_DIR}/interface.kicad_sch"
LOCK_REL = f"{BOARD_DIR}/critical-routing.lock.json"
PROJECT_SLUG = "hardware__boards__interface__revA__interface"

PROJECT_ENTRY = {
    "name": BOARD_DIR,
    "slug": PROJECT_SLUG,
    "project": PRO_REL,
    "schematic": SCH_REL,
    "pcb": PCB_REL,
    "erc": True,
    "drc": True,
}


def stackup_sexpr(
    f_cu=0.035,
    prepreg_top=(0.2104,),
    in1_cu=0.0152,
    core=(1.065,),
    in2_cu=0.0152,
    prepreg_bot=(0.2104,),
    b_cu=0.035,
    copper_layers=None,
    use_addsublayer=False,
    dielectric_type="prepreg",
):
    """Build a (setup (stackup ...)) s-expression."""
    if copper_layers is not None:
        inner = "\n".join(copper_layers)
        return f"\t(setup\n\t\t(stackup\n{inner}\n\t\t)\n\t)\n"

    def diel_block(name, thicknesses, ltype):
        if use_addsublayer and len(thicknesses) > 1:
            subs = " ".join(f'(addsublayer (thickness {t}) (material "FR4"))' for t in thicknesses[1:])
            return f'\t\t\t(layer "{name}" (type "{ltype}") (thickness {thicknesses[0]}) (material "FR4") {subs})'
        return "\n".join(
            f'\t\t\t(layer "{name}" (type "{ltype}") (thickness {t}) (material "FR4"))'
            for t in thicknesses
        )

    lines = [
        '\t\t\t(layer "F.SilkS" (type "Top Silk Screen"))',
        '\t\t\t(layer "F.Paste" (type "Top Solder Paste"))',
        '\t\t\t(layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))',
        f'\t\t\t(layer "F.Cu" (type "copper") (thickness {f_cu}))',
        diel_block("dielectric 1", prepreg_top, dielectric_type),
        f'\t\t\t(layer "In1.Cu" (type "copper") (thickness {in1_cu}))',
        diel_block("dielectric 2", core, "core"),
        f'\t\t\t(layer "In2.Cu" (type "copper") (thickness {in2_cu}))',
        diel_block("dielectric 3", prepreg_bot, dielectric_type),
        f'\t\t\t(layer "B.Cu" (type "copper") (thickness {b_cu}))',
        '\t\t\t(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))',
        '\t\t\t(layer "B.Paste" (type "Bottom Solder Paste"))',
        '\t\t\t(layer "B.SilkS" (type "Bottom Silk Screen"))',
    ]
    return "\t(setup\n\t\t(stackup\n" + "\n".join(lines) + "\n\t\t)\n\t)\n"


def keepout_zone(
    name="KEEPOUT_ANTENNA",
    layers=('"F.Cu"', '"In1.Cu"', '"In2.Cu"', '"B.Cu"'),
    single_layer=None,
    locked="yes",
    keepout_rules=None,
    pts=((0, 0), (15, 0), (15, 10), (0, 10)),
    uuid="11111111-1111-1111-1111-111111111111",
):
    """Build a KiCad keepout (zone ...)."""
    if single_layer is not None:
        layer_str = f'(layer "{single_layer}")'
    else:
        layer_str = "(layers " + " ".join(layers) + ")"

    if locked == "yes":
        lock_str = "(locked yes)"
    elif locked == "bare":
        lock_str = "locked"
    elif locked == "no":
        lock_str = "(locked no)"
    else:
        lock_str = ""

    if keepout_rules is None:
        keepout_rules = {
            "tracks": "not_allowed",
            "vias": "not_allowed",
            "pads": "not_allowed",
            "copperpour": "not_allowed",
            "footprints": "not_allowed",
        }
    if keepout_rules is False:
        ko_str = ""
    else:
        rules = " ".join(f"({k} {v})" for k, v in keepout_rules.items())
        ko_str = f"(keepout {rules})"

    pts_str = " ".join(f"(xy {x} {y})" for x, y in pts)
    return (
        f'\t(zone (net 0) (net_name "") {layer_str} (uuid "{uuid}") '
        f'(name "{name}") {lock_str} {ko_str} (polygon (pts {pts_str})))\n'
    )


def footprint_sexpr(
    ref,
    lib="obri:TestPart",
    at=(10, 20, 0),
    layer="F.Cu",
    locked="yes",
    pads=(),
    props=None,
    legacy_ref=False,
    uuid="22222222-2222-2222-2222-222222222222",
    pad_locked=False,
):
    """Build a KiCad (footprint ...). pads is list of (num, net_id, net_name)."""
    if locked == "yes":
        lock_str = "(locked yes)"
    elif locked == "bare":
        lock_str = "locked"
    elif locked == "no":
        lock_str = "(locked no)"
    else:
        lock_str = ""

    at_str = " ".join(str(v) for v in at)
    parts = [f'\t(footprint "{lib}" {lock_str} (layer "{layer}") (uuid "{uuid}") (at {at_str})']
    if legacy_ref:
        parts.append(f'\t\t(fp_text reference "{ref}" (at 0 0) (layer "F.SilkS"))')
    else:
        parts.append(f'\t\t(property "Reference" "{ref}" (at 0 0) (layer "F.SilkS"))')
    for k, v in (props or {}).items():
        parts.append(f'\t\t(property "{k}" "{v}" (at 0 0) (layer "F.Fab"))')
    pad_lock_str = " (locked yes)" if pad_locked else ""
    for num, net_id, net_name in pads:
        parts.append(
            f'\t\t(pad "{num}" smd rect (at 0 0) (size 1 1) (layers "F.Cu"){pad_lock_str} '
            f'(net {net_id} "{net_name}"))'
        )
    parts.append("\t)\n")
    return "\n".join(parts)


def segment_sexpr(start, end, width=0.25, layer="F.Cu", net=1, locked="yes", uuid="33333333-3333-3333-3333-333333333333"):
    lock_str = {"yes": "(locked yes)", "bare": "locked", "no": "(locked no)", None: ""}[locked]
    return (
        f'\t(segment (start {start[0]} {start[1]}) (end {end[0]} {end[1]}) '
        f'(width {width}) (layer "{layer}") (net {net}) {lock_str} (uuid "{uuid}"))\n'
    )


def arc_sexpr(start, mid, end, width=0.25, layer="F.Cu", net=1, locked="yes", uuid="44444444-4444-4444-4444-444444444444"):
    lock_str = {"yes": "(locked yes)", "bare": "locked", "no": "(locked no)", None: ""}[locked]
    return (
        f'\t(arc (start {start[0]} {start[1]}) (mid {mid[0]} {mid[1]}) (end {end[0]} {end[1]}) '
        f'(width {width}) (layer "{layer}") (net {net}) {lock_str} (uuid "{uuid}"))\n'
    )


def via_sexpr(at, size=0.6, drill=0.3, layers=("F.Cu", "B.Cu"), net=1, locked="yes", uuid="55555555-5555-5555-5555-555555555555"):
    lock_str = {"yes": "(locked yes)", "bare": "locked", "no": "(locked no)", None: ""}[locked]
    l_str = " ".join(f'"{layer}"' for layer in layers)
    return (
        f'\t(via (at {at[0]} {at[1]}) (size {size}) (drill {drill}) '
        f'(layers {l_str}) (net {net}) {lock_str} (uuid "{uuid}"))\n'
    )


DEFAULT_NETS = [
    (0, ""),
    (1, "GND"),
    (2, "SW_BUCK"),
    (3, "CLK_18M432"),
    (4, "USB_D+"),
    (5, "USB_D-"),
    (6, "AUD_IN"),
    (7, "HV_IN_M"),
    (8, "PTT_REQ"),
    (9, "GPIO1"),
]

DEFAULT_PRO = {
    "net_settings": {
        "netclass_assignments": {
            "SW_BUCK": ["CRIT_SW"],
            "HV_IN_M": "CRIT_HV",
            "PTT_REQ": ["CRIT_PTT"],
            "GPIO1": ["Default"],
        },
        "netclass_patterns": [
            {"pattern": "CLK_*", "netclass": "CRIT_CLK"},
            {"pattern": "USB_D?", "netclass": "CRIT_USB"},
            {"pattern": "AUD_*", "netclass": "CRIT_AUDIO"},
        ],
    }
}


def build_pcb(
    nets=DEFAULT_NETS,
    setup=None,
    zones=None,
    footprints=None,
    copper=None,
    extra="",
):
    """Build a complete KiCad 10 .kicad_pcb fixture string."""
    if setup is None:
        setup = stackup_sexpr()
    if zones is None:
        zones = [keepout_zone()]
    if footprints is None:
        footprints = [
            footprint_sexpr("U100", lib="obri:ESP32", at=(5, 5, 0), locked="yes", props={"LayoutLock": "yes"}),
            footprint_sexpr(
                "U400",
                lib="obri:USBHub",
                at=(20, 20, 90),
                locked="yes",
                pads=[("1", 4, "USB_D+"), ("2", 5, "USB_D-"), ("3", 1, "GND")],
            ),
            footprint_sexpr(
                "R1",
                lib="Resistor_SMD:R_0402",
                at=(30, 30, 0),
                locked=None,
                pads=[("1", 9, "GPIO1"), ("2", 1, "GND")],
            ),
        ]
    if copper is None:
        copper = [
            segment_sexpr((10, 10), (15, 10), net=2, layer="F.Cu", locked="yes"),  # SW_BUCK
            via_sexpr((15, 10), net=2, locked="yes"),  # SW_BUCK via allowed
            segment_sexpr((10, 12), (18, 12), net=3, layer="F.Cu", locked="yes"),  # CLK_18M432
            segment_sexpr((20, 20), (25, 20), net=4, layer="F.Cu", locked="yes"),  # USB_D+
            arc_sexpr((20, 21), (22, 22), (25, 21), net=5, layer="F.Cu", locked="yes"),  # USB_D-
            segment_sexpr((10, 30), (20, 30), net=6, layer="F.Cu", locked="yes"),  # AUD_IN
            segment_sexpr((40, 10), (45, 10), net=7, layer="B.Cu", locked="yes"),  # HV_IN_M off-L1 allowed
            segment_sexpr((40, 15), (45, 15), net=8, layer="In2.Cu", locked="yes"),  # PTT_REQ off-L1 allowed
            segment_sexpr((50, 50), (55, 50), net=9, layer="B.Cu", locked=None),  # GPIO1 unlocked allowed
        ]
    net_lines = "".join(f'\t(net {nid} "{name}")\n' for nid, name in nets)
    body = setup + net_lines + "".join(footprints) + "".join(copper) + "".join(zones) + extra
    return (
        '(kicad_pcb\n\t(version 20260206)\n\t(generator "pcbnew")\n\t(generator_version "10.0")\n'
        f"{body})\n"
    )


class BaseFixtureTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.root = self.tmp / "repo"
        self.root.mkdir()
        self.out = self.tmp / "reports"
        self.summary = self.tmp / "summary.md"

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def write_project(self, pcb_text=None, pro_data=None, drc_data=None, write_sch=True):
        if pcb_text is None:
            pcb_text = build_pcb()
        if pro_data is None:
            pro_data = DEFAULT_PRO
        self.write(PCB_REL, pcb_text)
        self.write(PRO_REL, json.dumps(pro_data, indent=2))
        if write_sch:
            self.write(SCH_REL, '(kicad_sch (version 20260206) (generator "eeschema"))\n')
        if drc_data is not None:
            self.out.mkdir(parents=True, exist_ok=True)
            (self.out / f"{PROJECT_SLUG}-drc.json").write_text(json.dumps(drc_data), encoding="utf-8")

    def run_cli(self, *extra, env=None, use_project_json=False):
        argv = ["--root", str(self.root), "--out", str(self.out), *extra]
        if use_project_json:
            argv += ["--project-json", json.dumps(PROJECT_ENTRY)]
        buf = io.StringIO()
        patch_env = dict(env or {})
        with mock.patch.dict(os.environ, patch_env, clear=False), contextlib.redirect_stdout(buf):
            if "GITHUB_ACTIONS" not in patch_env:
                os.environ.pop("GITHUB_ACTIONS", None)
            if "PROJECT_JSON" not in patch_env:
                os.environ.pop("PROJECT_JSON", None)
            if "GITHUB_STEP_SUMMARY" not in patch_env:
                os.environ.pop("GITHUB_STEP_SUMMARY", None)
            code = ccl.main(argv)
        return code, buf.getvalue()


class StackupTests(BaseFixtureTestCase):
    def check_stackup(self, setup_text):
        tree = ccl.parse_sexpr(build_pcb(setup=setup_text))
        return ccl.check_stackup(tree)

    def test_exact_jlc04161h_7628_passes(self):
        self.assertEqual(self.check_stackup(stackup_sexpr()), [])

    def test_within_five_percent_tolerance_passes(self):
        setup = stackup_sexpr(
            f_cu=0.035 * 1.049,
            prepreg_top=(0.2104 * 0.951,),
            in1_cu=0.0152 * 1.049,
            core=(1.065 * 0.951,),
            in2_cu=0.0152 * 0.951,
            prepreg_bot=(0.2104 * 1.049,),
            b_cu=0.035 * 0.951,
        )
        self.assertEqual(self.check_stackup(setup), [])

    def test_multi_ply_prepreg_consecutive_layers_passes(self):
        setup = stackup_sexpr(prepreg_top=(0.1052, 0.1052), prepreg_bot=(0.1052, 0.1052))
        self.assertEqual(self.check_stackup(setup), [])

    def test_multi_ply_prepreg_addsublayer_passes(self):
        setup = stackup_sexpr(
            prepreg_top=(0.1052, 0.1052),
            prepreg_bot=(0.1052, 0.1052),
            use_addsublayer=True,
        )
        self.assertEqual(self.check_stackup(setup), [])

    def test_bare_atom_addsublayer_real_kicad_syntax_passes(self):
        real_kicad = stackup_sexpr(
            copper_layers=[
                '\t\t\t(layer "F.Cu" (type "copper") (thickness 0.035))',
                '\t\t\t(layer "dielectric 1" (type "prepreg") (thickness 0.1052) (material "FR4") addsublayer (thickness 0.1052) (material "FR4"))',
                '\t\t\t(layer "In1.Cu" (type "copper") (thickness 0.0152))',
                '\t\t\t(layer "dielectric 2" (type "core") (thickness 1.065) (material "FR4"))',
                '\t\t\t(layer "In2.Cu" (type "copper") (thickness 0.0152))',
                '\t\t\t(layer "dielectric 3" (type "prepreg") (thickness 0.1052) (material "FR4") addsublayer (thickness 0.1052) (material "FR4"))',
                '\t\t\t(layer "B.Cu" (type "copper") (thickness 0.035))',
            ]
        )
        self.assertEqual(self.check_stackup(real_kicad), [])

    def test_bare_atom_addsublayer_out_of_tolerance_and_missing_thickness_fail(self):
        out_of_tol = stackup_sexpr(
            copper_layers=[
                '\t\t\t(layer "F.Cu" (type "copper") (thickness 0.035))',
                '\t\t\t(layer "dielectric 1" (type "prepreg") (thickness 0.1052) (material "FR4") addsublayer (thickness 0.15) (material "FR4"))',
                '\t\t\t(layer "In1.Cu" (type "copper") (thickness 0.0152))',
                '\t\t\t(layer "dielectric 2" (type "core") (thickness 1.065) (material "FR4"))',
                '\t\t\t(layer "In2.Cu" (type "copper") (thickness 0.0152))',
                '\t\t\t(layer "dielectric 3" (type "prepreg") (thickness 0.2104) (material "FR4"))',
                '\t\t\t(layer "B.Cu" (type "copper") (thickness 0.035))',
            ]
        )
        errs = self.check_stackup(out_of_tol)
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("0.2552", errs[0])

        missing_sub = stackup_sexpr(
            copper_layers=[
                '\t\t\t(layer "F.Cu" (type "copper") (thickness 0.035))',
                '\t\t\t(layer "dielectric 1" (type "prepreg") (thickness 0.2104) (material "FR4") addsublayer (material "FR4"))',
                '\t\t\t(layer "In1.Cu" (type "copper") (thickness 0.0152))',
                '\t\t\t(layer "dielectric 2" (type "core") (thickness 1.065) (material "FR4"))',
                '\t\t\t(layer "In2.Cu" (type "copper") (thickness 0.0152))',
                '\t\t\t(layer "dielectric 3" (type "prepreg") (thickness 0.2104) (material "FR4"))',
                '\t\t\t(layer "B.Cu" (type "copper") (thickness 0.035))',
            ]
        )
        errs2 = self.check_stackup(missing_sub)
        self.assertEqual(len(errs2), 1, errs2)
        self.assertIn("missing thickness", errs2[0])

    def test_generic_dielectric_type_accepted(self):
        setup = stackup_sexpr(dielectric_type="dielectric")
        self.assertEqual(self.check_stackup(setup), [])

    def test_missing_stackup_fails(self):
        errors = self.check_stackup("")
        self.assertTrue(any("stackup" in e.lower() for e in errors), errors)
        errors2 = self.check_stackup("\t(setup (pad_to_mask_clearance 0))\n")
        self.assertTrue(any("stackup" in e.lower() for e in errors2), errors2)

    def test_wrong_copper_layer_count_fails(self):
        two_layer = stackup_sexpr(
            copper_layers=[
                '\t\t\t(layer "F.Cu" (type "copper") (thickness 0.035))',
                '\t\t\t(layer "dielectric 1" (type "core") (thickness 1.5))',
                '\t\t\t(layer "B.Cu" (type "copper") (thickness 0.035))',
            ]
        )
        errors = self.check_stackup(two_layer)
        self.assertTrue(any("4 copper" in e or "copper layers" in e.lower() for e in errors), errors)

    def test_wrong_copper_layer_order_fails(self):
        swapped = stackup_sexpr(
            copper_layers=[
                '\t\t\t(layer "F.Cu" (type "copper") (thickness 0.035))',
                '\t\t\t(layer "dielectric 1" (type "prepreg") (thickness 0.2104))',
                '\t\t\t(layer "In2.Cu" (type "copper") (thickness 0.0152))',
                '\t\t\t(layer "dielectric 2" (type "core") (thickness 1.065))',
                '\t\t\t(layer "In1.Cu" (type "copper") (thickness 0.0152))',
                '\t\t\t(layer "dielectric 3" (type "prepreg") (thickness 0.2104))',
                '\t\t\t(layer "B.Cu" (type "copper") (thickness 0.035))',
            ]
        )
        errors = self.check_stackup(swapped)
        self.assertTrue(errors)

    def test_copper_thickness_out_of_tolerance_fails(self):
        errors = self.check_stackup(stackup_sexpr(in1_cu=0.035))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("In1.Cu", errors[0])
        self.assertIn("0.0152", errors[0])
        self.assertIn("0.035", errors[0])

    def test_dielectric_thickness_out_of_tolerance_fails(self):
        errors = self.check_stackup(stackup_sexpr(prepreg_top=(0.10,), core=(0.90,), prepreg_bot=(0.30,)))
        self.assertEqual(len(errors), 3, errors)
        self.assertTrue(any("F.Cu" in e and "In1.Cu" in e and "0.2104" in e for e in errors), errors)
        self.assertTrue(any("In1.Cu" in e and "In2.Cu" in e and "1.065" in e for e in errors), errors)
        self.assertTrue(any("In2.Cu" in e and "B.Cu" in e and "0.2104" in e for e in errors), errors)

    def test_missing_dielectric_between_copper_layers_fails(self):
        no_core = stackup_sexpr(
            copper_layers=[
                '\t\t\t(layer "F.Cu" (type "copper") (thickness 0.035))',
                '\t\t\t(layer "dielectric 1" (type "prepreg") (thickness 0.2104))',
                '\t\t\t(layer "In1.Cu" (type "copper") (thickness 0.0152))',
                '\t\t\t(layer "In2.Cu" (type "copper") (thickness 0.0152))',
                '\t\t\t(layer "dielectric 3" (type "prepreg") (thickness 0.2104))',
                '\t\t\t(layer "B.Cu" (type "copper") (thickness 0.035))',
            ]
        )
        errors = self.check_stackup(no_core)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("In1.Cu", errors[0])
        self.assertIn("In2.Cu", errors[0])


class KeepoutAntennaTests(BaseFixtureTestCase):
    def check_ko(self, zones):
        tree = ccl.parse_sexpr(build_pcb(zones=zones))
        return ccl.check_keepout_antenna(tree)

    def test_valid_explicit_four_layers_passes(self):
        self.assertEqual(self.check_ko([keepout_zone()]), [])

    def test_wildcard_cu_layers_passes(self):
        self.assertEqual(self.check_ko([keepout_zone(layers=('"*.Cu"',))]), [])

    def test_legacy_bare_locked_atom_passes(self):
        self.assertEqual(self.check_ko([keepout_zone(locked="bare")]), [])

    def test_missing_keepout_antenna_fails(self):
        errors = self.check_ko([])
        self.assertTrue(any("KEEPOUT_ANTENNA" in e for e in errors), errors)

    def test_unlocked_keepout_fails(self):
        for lock_mode in (None, "no"):
            with self.subTest(lock_mode=lock_mode):
                errors = self.check_ko([keepout_zone(locked=lock_mode)])
                self.assertTrue(any("KEEPOUT_ANTENNA" in e and "lock" in e.lower() for e in errors), errors)

    def test_partial_copper_layers_fails(self):
        errors = self.check_ko([keepout_zone(layers=('"F.Cu"', '"B.Cu"'))])
        self.assertTrue(any("In1.Cu" in e and "In2.Cu" in e for e in errors), errors)

    def test_single_layer_keepout_fails(self):
        errors = self.check_ko([keepout_zone(single_layer="F.Cu")])
        self.assertTrue(any("In1.Cu" in e and "B.Cu" in e for e in errors), errors)

    def test_missing_keepout_block_fails(self):
        errors = self.check_ko([keepout_zone(keepout_rules=False)])
        self.assertTrue(any("keepout" in e.lower() for e in errors), errors)

    def test_keepout_allowing_tracks_vias_or_copperpour_fails(self):
        for rule in ("tracks", "vias", "copperpour"):
            with self.subTest(rule=rule):
                rules = {"tracks": "not_allowed", "vias": "not_allowed", "copperpour": "not_allowed"}
                rules[rule] = "allowed"
                errors = self.check_ko([keepout_zone(keepout_rules=rules)])
                self.assertTrue(any(rule in e for e in errors), errors)

    def test_keepout_empty_or_degenerate_polygon_fails(self):
        # Fewer than 3 vertices
        errors_two = self.check_ko([keepout_zone(pts=((0, 0), (10, 0)))])
        self.assertTrue(any("polygon" in e.lower() and "3" in e for e in errors_two), errors_two)
        # No polygon at all
        no_poly_zone = (
            '\t(zone (net 0) (net_name "") (layers "F.Cu" "In1.Cu" "In2.Cu" "B.Cu") '
            '(name "KEEPOUT_ANTENNA") (locked yes) '
            '(keepout (tracks not_allowed) (vias not_allowed) (copperpour not_allowed)))\n'
        )
        errors_none = self.check_ko([no_poly_zone])
        self.assertTrue(any("polygon" in e.lower() and "3" in e for e in errors_none), errors_none)


class NetClassResolutionTests(BaseFixtureTestCase):
    def test_assignments_and_patterns_resolve_full_crit_set(self):
        pro = {
            "net_settings": {
                "netclass_assignments": {
                    "SW_BUCK": ["CRIT_SW", "Power"],
                    "HV_NODE": "CRIT_HV",
                    "DUAL_NET": ["CRIT_SW", "CRIT_HV"],
                    "NORMAL": ["Default"],
                },
                "netclass_patterns": [
                    {"pattern": "USB_D*", "netclass": "CRIT_USB"},
                    {"pattern": "CLK_?", "netclass": "CRIT_CLK"},
                    {"pattern": "^AUD_(L|R)$", "netclass": "CRIT_AUDIO"},
                    {"pattern": "SW_*", "netclass": "CRIT_CLK"},
                ],
            }
        }
        pcb_nets = {
            0: "",
            1: "GND",
            2: "SW_BUCK",
            3: "HV_NODE",
            4: "DUAL_NET",
            5: "NORMAL",
            6: "USB_D+",
            7: "USB_D-",
            8: "CLK_1",
            9: "CLK_12",
            10: "AUD_L",
            11: "AUD_X",
        }
        crit = ccl.resolve_crit_net_classes(pcb_nets, pro)
        self.assertEqual(crit["SW_BUCK"], {"CRIT_SW", "CRIT_CLK"})
        self.assertEqual(crit["HV_NODE"], {"CRIT_HV"})
        self.assertEqual(crit["DUAL_NET"], {"CRIT_SW", "CRIT_HV"})
        self.assertEqual(crit["USB_D+"], {"CRIT_USB"})
        self.assertEqual(crit["USB_D-"], {"CRIT_USB"})
        self.assertEqual(crit["CLK_1"], {"CRIT_CLK"})
        self.assertEqual(crit["AUD_L"], {"CRIT_AUDIO"})
        for non_crit in ("", "GND", "NORMAL", "CLK_12", "AUD_X"):
            self.assertNotIn(non_crit, crit)

    def test_kicad_wildcard_parens_and_brackets_are_literal(self):
        pro = {
            "net_settings": {
                "netclass_patterns": [
                    {"pattern": "Net-(U500-*)", "netclass": "CRIT_SW"},
                    {"pattern": "USB_D+", "netclass": "CRIT_USB"},
                    {"pattern": "BUS[0]", "netclass": "CRIT_CLK"},
                    {"pattern": "/AUD_(L|R)/", "netclass": "CRIT_AUDIO"},
                ],
            }
        }
        pcb_nets = {
            1: "Net-(U500-BOOT)",
            2: "Net-U500",
            3: "Net-U500-",
            4: "USB_D+",
            5: "USB_DD",
            6: "BUS[0]",
            7: "BUS0",
            8: "AUD_L",
            9: "AUD_X",
        }
        crit = ccl.resolve_crit_net_classes(pcb_nets, pro)
        self.assertEqual(
            crit,
            {
                "Net-(U500-BOOT)": {"CRIT_SW"},
                "USB_D+": {"CRIT_USB"},
                "BUS[0]": {"CRIT_CLK"},
                "AUD_L": {"CRIT_AUDIO"},
            },
        )


class CopperLockAndLayerViaTests(BaseFixtureTestCase):
    def check_copper(self, copper_items):
        tree = ccl.parse_sexpr(build_pcb(copper=copper_items))
        nets = ccl.parse_pcb_nets(tree)
        crit = ccl.resolve_crit_net_classes(nets, DEFAULT_PRO)
        lock_errs, layer_via_errs = ccl.check_copper_items(tree, nets, crit)
        return lock_errs, layer_via_errs

    def test_valid_locked_copper_passes(self):
        lock_errs, lv_errs = self.check_copper([
            segment_sexpr((1, 2), (3, 4), net=2, layer="F.Cu", locked="yes"),
            segment_sexpr((3, 4), (5, 6), net=2, layer="F.Cu", locked="bare"),
            via_sexpr((5, 6), net=2, locked="yes"),
            arc_sexpr((10, 10), (12, 12), (14, 10), net=4, layer="F.Cu", locked="yes"),
            segment_sexpr((20, 20), (25, 20), net=7, layer="B.Cu", locked="yes"),
            segment_sexpr((30, 30), (35, 30), net=8, layer="In2.Cu", locked="yes"),
            segment_sexpr((40, 40), (45, 40), net=9, layer="B.Cu", locked=None),
        ])
        self.assertEqual(lock_errs, [])
        self.assertEqual(lv_errs, [])

    def test_unlocked_segment_arc_via_on_crit_net_fail(self):
        lock_errs, lv_errs = self.check_copper([
            segment_sexpr((1.5, 2.5), (3.5, 4.5), net=2, layer="F.Cu", locked=None),
            arc_sexpr((5, 6), (7, 8), (9, 6), net=3, layer="F.Cu", locked="no"),
            via_sexpr((11, 12), net=6, locked=None),
        ])
        self.assertEqual(lv_errs, [])
        self.assertEqual(len(lock_errs), 3, lock_errs)
        self.assertTrue(any("SW_BUCK" in e and "segment" in e and "1.5" in e for e in lock_errs), lock_errs)
        self.assertTrue(any("CLK_18M432" in e and "arc" in e and "5" in e for e in lock_errs), lock_errs)
        self.assertTrue(any("AUD_IN" in e and "via" in e and "11" in e for e in lock_errs), lock_errs)

    def test_l1_only_classes_reject_non_f_cu_tracks_and_arcs(self):
        # SW_BUCK (2), CLK_18M432 (3), AUD_IN (6) are L1-only (F.Cu)
        for net_id, net_name, cls in (
            (2, "SW_BUCK", "CRIT_SW"),
            (3, "CLK_18M432", "CRIT_CLK"),
            (6, "AUD_IN", "CRIT_AUDIO"),
        ):
            for kind, item in (
                ("segment", segment_sexpr((1, 1), (5, 1), net=net_id, layer="B.Cu", locked="yes")),
                ("arc", arc_sexpr((1, 1), (3, 2), (5, 1), net=net_id, layer="In2.Cu", locked="yes")),
            ):
                with self.subTest(net=net_name, kind=kind):
                    lock_errs, lv_errs = self.check_copper([item])
                    self.assertEqual(lock_errs, [])
                    self.assertEqual(len(lv_errs), 1, lv_errs)
                    self.assertIn(net_name, lv_errs[0])
                    self.assertIn(cls, lv_errs[0])
                    self.assertIn("F.Cu", lv_errs[0])

    def test_clk_mclk_layer_exception_adr0016_d11(self):
        nets = DEFAULT_NETS + [
            (10, "CLK_MCLK"),
            (11, "/core_clock/CLK_MCLK"),
            (12, "CLK_SYNC"),
        ]
        pro = {
            "net_settings": {
                "netclass_patterns": [
                    {"pattern": "CLK_*", "netclass": "CRIT_CLK"},
                    {"pattern": "*/CLK_*", "netclass": "CRIT_CLK"},
                ],
            }
        }
        # CLK_MCLK and hierarchical /core_clock/CLK_MCLK pass on F.Cu and In2.Cu
        ok_copper = [
            segment_sexpr((1, 1), (5, 1), net=10, layer="F.Cu", locked="yes"),
            segment_sexpr((5, 1), (10, 1), net=10, layer="In2.Cu", locked="yes"),
            arc_sexpr((10, 1), (11, 2), (12, 1), net=11, layer="In2.Cu", locked="yes"),
            segment_sexpr((12, 1), (15, 1), net=11, layer="F.Cu", locked="yes"),
        ]
        tree = ccl.parse_sexpr(build_pcb(nets=nets, copper=ok_copper))
        parsed_nets = ccl.parse_pcb_nets(tree)
        crit = ccl.resolve_crit_net_classes(parsed_nets, pro)
        lock_errs, lv_errs = ccl.check_copper_items(tree, parsed_nets, crit)
        self.assertEqual(lock_errs, [])
        self.assertEqual(lv_errs, [])

        # CLK_MCLK fails on In1.Cu and B.Cu; CLK_SYNC still fails on In2.Cu
        for net_id, net_name, bad_layer, expected_hint in (
            (10, "CLK_MCLK", "In1.Cu", "F.Cu or In2.Cu"),
            (10, "CLK_MCLK", "B.Cu", "F.Cu or In2.Cu"),
            (11, "/core_clock/CLK_MCLK", "B.Cu", "F.Cu or In2.Cu"),
            (12, "CLK_SYNC", "In2.Cu", "F.Cu"),
        ):
            with self.subTest(net=net_name, layer=bad_layer):
                tree = ccl.parse_sexpr(
                    build_pcb(
                        nets=nets,
                        copper=[segment_sexpr((1, 1), (5, 1), net=net_id, layer=bad_layer, locked="yes")],
                    )
                )
                parsed_nets = ccl.parse_pcb_nets(tree)
                crit = ccl.resolve_crit_net_classes(parsed_nets, pro)
                lock_errs, lv_errs = ccl.check_copper_items(tree, parsed_nets, crit)
                self.assertEqual(lock_errs, [])
                self.assertEqual(len(lv_errs), 1, lv_errs)
                self.assertIn(net_name, lv_errs[0])
                self.assertIn(expected_hint, lv_errs[0])

        # Class-scoped exception: CLK_MCLK in BOTH CRIT_CLK and CRIT_USB intersects
        # {"F.Cu", "In2.Cu"} & {"F.Cu", "B.Cu"} = {"F.Cu"} only!
        pro_dual = {
            "net_settings": {
                "netclass_assignments": {
                    "CLK_MCLK": ["CRIT_CLK", "CRIT_USB"],
                }
            }
        }
        for layer, should_pass in (("F.Cu", True), ("In2.Cu", False), ("B.Cu", False)):
            with self.subTest(dual_layer=layer):
                tree = ccl.parse_sexpr(
                    build_pcb(
                        nets=nets,
                        copper=[segment_sexpr((1, 1), (5, 1), net=10, layer=layer, locked="yes")],
                    )
                )
                parsed_nets = ccl.parse_pcb_nets(tree)
                crit = ccl.resolve_crit_net_classes(parsed_nets, pro_dual)
                lock_errs, lv_errs = ccl.check_copper_items(tree, parsed_nets, crit)
                self.assertEqual(lock_errs, [])
                if should_pass:
                    self.assertEqual(lv_errs, [])
                else:
                    self.assertEqual(len(lv_errs), 1, lv_errs)
                    self.assertIn("must be on F.Cu", lv_errs[0])
                    self.assertNotIn("In2.Cu", lv_errs[0].split("must be on", 1)[1])

    def test_crit_usb_outer_layers_allowed_and_inner_layers_rejected_adr0017(self):
        # F.Cu and B.Cu allowed for CRIT_USB segments and arcs
        ok_items = [
            segment_sexpr((1, 1), (5, 1), net=4, layer="F.Cu", locked="yes"),
            segment_sexpr((5, 1), (10, 1), net=4, layer="B.Cu", locked="yes"),
            arc_sexpr((1, 2), (3, 3), (5, 2), net=5, layer="F.Cu", locked="yes"),
            arc_sexpr((5, 2), (7, 3), (10, 2), net=5, layer="B.Cu", locked="yes"),
        ]
        lock_errs, lv_errs = self.check_copper(ok_items)
        self.assertEqual(lock_errs, [])
        self.assertEqual(lv_errs, [])

        # In1.Cu and In2.Cu rejected for CRIT_USB segments and arcs
        for bad_layer in ("In1.Cu", "In2.Cu"):
            for kind, item in (
                ("segment", segment_sexpr((1, 1), (5, 1), net=4, layer=bad_layer, locked="yes")),
                ("arc", arc_sexpr((1, 1), (3, 2), (5, 1), net=5, layer=bad_layer, locked="yes")),
            ):
                with self.subTest(layer=bad_layer, kind=kind):
                    lock_errs, lv_errs = self.check_copper([item])
                    self.assertEqual(lock_errs, [])
                    self.assertEqual(len(lv_errs), 1, lv_errs)
                    self.assertIn("CRIT_USB", lv_errs[0])
                    self.assertIn("F.Cu or B.Cu", lv_errs[0])

    def test_crit_usb_paired_vias_adr0017(self):
        nets = DEFAULT_NETS + [
            (10, "USB_MCU_DP"),
            (11, "USB_MCU_DN"),
            (12, "/usb/USB_HUB_DP"),
            (13, "/usb/USB_HUB_DN"),
            (14, "USB_SINGLE"),
            (15, "USB_ORPHAN_DP"),
        ]
        pro = {
            "net_settings": {
                "netclass_patterns": [
                    {"pattern": "USB_*", "netclass": "CRIT_USB"},
                    {"pattern": "/usb/USB_*", "netclass": "CRIT_USB"},
                ],
            }
        }

        def run(items):
            tree = ccl.parse_sexpr(build_pcb(nets=nets, copper=items))
            parsed_nets = ccl.parse_pcb_nets(tree)
            crit = ccl.resolve_crit_net_classes(parsed_nets, pro)
            return ccl.check_copper_items(tree, parsed_nets, crit)

        # 1) Matched locked _DP/_DN, hierarchical _DP/_DN, and +/- vias pass
        lock_errs, lv_errs = run([
            via_sexpr((10, 10), net=10, locked="yes"),
            via_sexpr((10, 11), net=11, locked="yes"),
            via_sexpr((20, 10), net=12, locked="yes"),
            via_sexpr((20, 11), net=13, locked="yes"),
            via_sexpr((30, 10), net=4, locked="yes"),
            via_sexpr((30, 11), net=5, locked="yes"),
        ])
        self.assertEqual(lock_errs, [])
        self.assertEqual(lv_errs, [])

        # 2) Paired counts but one via unlocked fails on lock
        lock_errs, lv_errs = run([
            via_sexpr((10, 10), net=10, locked=None),
            via_sexpr((10, 11), net=11, locked="yes"),
        ])
        self.assertEqual(len(lock_errs), 1, lock_errs)
        self.assertIn("USB_MCU_DP", lock_errs[0])
        self.assertEqual(lv_errs, [])

        # 3) Unpaired 1 vs 0 fails (reported once)
        lock_errs, lv_errs = run([via_sexpr((10, 10), net=10, locked="yes")])
        self.assertEqual(lock_errs, [])
        self.assertEqual(len(lv_errs), 1, lv_errs)
        self.assertIn("USB_MCU_DP", lv_errs[0])
        self.assertIn("USB_MCU_DN", lv_errs[0])

        # 4) Unpaired 2 vs 1 fails (reported ONCE, not duplicated for both sides)
        lock_errs, lv_errs = run([
            via_sexpr((10, 10), net=10, locked="yes"),
            via_sexpr((12, 10), net=10, locked="yes"),
            via_sexpr((10, 11), net=11, locked="yes"),
        ])
        self.assertEqual(lock_errs, [])
        self.assertEqual(len(lv_errs), 1, lv_errs)
        self.assertIn("USB_MCU_DP", lv_errs[0])
        self.assertIn("USB_MCU_DN", lv_errs[0])

        # 5) Non-pair CRIT_USB net name with a via fails
        lock_errs, lv_errs = run([via_sexpr((15, 15), net=14, locked="yes")])
        self.assertEqual(lock_errs, [])
        self.assertEqual(len(lv_errs), 1, lv_errs)
        self.assertIn("USB_SINGLE", lv_errs[0])
        self.assertIn("partner", lv_errs[0].lower())

        # 6) Partner net absent from board fails
        lock_errs, lv_errs = run([via_sexpr((16, 16), net=15, locked="yes")])
        self.assertEqual(lock_errs, [])
        self.assertEqual(len(lv_errs), 1, lv_errs)
        self.assertIn("USB_ORPHAN_DP", lv_errs[0])
        self.assertIn("USB_ORPHAN_DN", lv_errs[0])

    def test_usb_partner_net_p_n_suffix_and_negative_cases(self):
        self.assertEqual(ccl._usb_partner_net("/module/USB_D_P"), "/module/USB_D_N")
        self.assertEqual(ccl._usb_partner_net("/module/USB_D_N"), "/module/USB_D_P")
        self.assertIsNone(ccl._usb_partner_net("USB_DN_TEST"))
        self.assertIsNone(ccl._usb_partner_net("USB_DP_AUX"))

        nets = DEFAULT_NETS + [
            (20, "/module/USB_D_P"),
            (21, "/module/USB_D_N"),
        ]
        pro = {
            "net_settings": {
                "netclass_patterns": [{"pattern": "/module/USB_D_*", "netclass": "CRIT_USB"}]
            }
        }
        tree = ccl.parse_sexpr(
            build_pcb(
                nets=nets,
                copper=[
                    via_sexpr((10, 10), net=20, locked="yes"),
                    via_sexpr((10, 11), net=21, locked="yes"),
                ],
            )
        )
        parsed_nets = ccl.parse_pcb_nets(tree)
        crit = ccl.resolve_crit_net_classes(parsed_nets, pro)
        lock_errs, lv_errs = ccl.check_copper_items(tree, parsed_nets, crit)
        self.assertEqual(lock_errs, [])
        self.assertEqual(lv_errs, [])

    def test_vias_allowed_on_sw_clk_audio_hv_ptt(self):
        lock_errs, lv_errs = self.check_copper([
            via_sexpr((10, 10), net=2, locked="yes"),
            via_sexpr((12, 10), net=3, locked="yes"),
            via_sexpr((14, 10), net=6, locked="yes"),
            via_sexpr((16, 10), net=7, locked="yes"),
            via_sexpr((18, 10), net=8, locked="yes"),
        ])
        self.assertEqual(lock_errs, [])
        self.assertEqual(lv_errs, [])

    def test_pour_zone_on_crit_sw_off_l1_is_allowed(self):
        sw_pour = '\t(zone (net 2) (net_name "SW_BUCK") (layer "In2.Cu") (polygon (pts (xy 0 0) (xy 5 0) (xy 5 5))))\n'
        tree = ccl.parse_sexpr(build_pcb(zones=[keepout_zone(), sw_pour], copper=[]))
        nets = ccl.parse_pcb_nets(tree)
        crit = ccl.resolve_crit_net_classes(nets, DEFAULT_PRO)
        lock_errs, lv_errs = ccl.check_copper_items(tree, nets, crit)
        self.assertEqual(lock_errs, [])
        self.assertEqual(lv_errs, [])


class FootprintLockTests(BaseFixtureTestCase):
    def check_fps(self, fps):
        tree = ccl.parse_sexpr(build_pcb(footprints=fps))
        nets = ccl.parse_pcb_nets(tree)
        crit = ccl.resolve_crit_net_classes(nets, DEFAULT_PRO)
        return ccl.check_footprints(tree, nets, crit)

    def test_locked_crit_and_layoutlock_footprints_pass(self):
        errs, req = self.check_fps([
            footprint_sexpr("U100", locked="yes", props={"LayoutLock": "yes"}),
            footprint_sexpr("J100", locked="bare", props={"LayoutLock": "TRUE"}),
            footprint_sexpr("H1", locked="yes", props={"LayoutLock": "1"}),
            footprint_sexpr("U400", locked="yes", pads=[("1", 4, "USB_D+")]),
            footprint_sexpr("R1", locked=None, props={"LayoutLock": "no"}, pads=[("1", 9, "GPIO1")]),
        ])
        self.assertEqual(errs, [])
        self.assertEqual(set(req.keys()), {"U100", "J100", "H1", "U400"})

    def test_unlocked_crit_pad_footprint_fails(self):
        errs, _ = self.check_fps([
            footprint_sexpr("U400", locked=None, pads=[("1", 4, "USB_D+"), ("2", 1, "GND")]),
        ])
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("U400", errs[0])
        self.assertIn("USB_D+", errs[0])

    def test_unlocked_layoutlock_footprint_fails(self):
        errs, _ = self.check_fps([
            footprint_sexpr("U100", locked="no", props={"LayoutLock": "yes"}),
        ])
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("U100", errs[0])
        self.assertIn("LayoutLock", errs[0])

    def test_locked_child_pad_does_not_count_as_locked_footprint(self):
        errs, _ = self.check_fps([
            footprint_sexpr("U401", locked=None, pads=[("1", 2, "SW_BUCK")], pad_locked=True),
        ])
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("U401", errs[0])

    def test_legacy_fp_text_reference_reported(self):
        errs, _ = self.check_fps([
            footprint_sexpr("U999", locked=None, legacy_ref=True, pads=[("1", 8, "PTT_REQ")]),
        ])
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("U999", errs[0])

    def test_quoted_locked_string_is_not_treated_as_bare_locked_atom(self):
        errs, _ = self.check_fps([
            footprint_sexpr("U402", lib="locked", locked=None, pads=[("1", 4, "USB_D+")]),
        ])
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("U402", errs[0])

    def test_duplicate_required_footprint_reference_fails(self):
        errs, _ = self.check_fps([
            footprint_sexpr("H?", at=(5, 5, 0), locked="yes", props={"LayoutLock": "yes"}),
            footprint_sexpr("H?", at=(60, 5, 0), locked="yes", props={"LayoutLock": "yes"}),
        ])
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("duplicate", errs[0].lower())
        self.assertIn("H?", errs[0])


class DrcUnroutedTests(BaseFixtureTestCase):
    def test_unrouted_crit_net_fails_when_copper_exists(self):
        drc = {
            "unconnected_items": [
                {
                    "description": "Unconnected items",
                    "type": "unconnected_items",
                    "items": [
                        {"description": "Pad 1 [USB_D+] of U400 on F.Cu"},
                        {"description": "Pad 2 [USB_D+] of J1 on F.Cu"},
                    ],
                }
            ]
        }
        self.write_project(drc_data=drc)
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("USB_D+", out)
        self.assertIn("unrouted", out.lower())

    def test_unrouted_detection_handles_net_fields_and_exact_brackets(self):
        crit = {"USB_D+": {"CRIT_USB"}, "SW_BUCK": {"CRIT_SW"}, "PTT_REQ": {"CRIT_PTT"}}
        drc = {
            "unconnected_items": [
                {"description": "Unconnected", "net": "SW_BUCK"},
                {"description": "Unconnected", "net_name": "PTT_REQ"},
                {"description": "Pad 1 [USB_D+_EXTRA] of U1"},  # must NOT match USB_D+
                {"description": "Pad 1 [GPIO1] of R1"},
            ]
        }
        found = ccl.find_unrouted_crit_nets(drc, crit)
        self.assertEqual(found, {"SW_BUCK", "PTT_REQ"})

    def test_unrouted_non_crit_net_does_not_fail(self):
        drc = {
            "unconnected_items": [
                {"description": "Unconnected", "items": [{"description": "Pad 1 [GPIO1] of R1"}]}
            ]
        }
        self.write_project(drc_data=drc)
        code, out = self.run_cli("--write")
        self.assertEqual(code, 0, out)
        code, out = self.run_cli()
        self.assertEqual(code, 0, out)

    def test_pre_layout_skeleton_ignores_unrouted_crit_without_manifest(self):
        drc = {
            "unconnected_items": [
                {"description": "Unconnected", "items": [{"description": "Pad 1 [USB_D+] of U400"}]}
            ]
        }
        self.write_project(pcb_text=build_pcb(copper=[]), drc_data=drc)
        code, out = self.run_cli()
        self.assertEqual(code, 0, out)
        self.assertIn("pre-layout", out.lower())

    def test_pre_layout_with_require_manifest_fails_on_unrouted_and_missing_manifest(self):
        drc = {
            "unconnected_items": [
                {"description": "Unconnected", "items": [{"description": "Pad 1 [USB_D+] of U400"}]}
            ]
        }
        self.write_project(pcb_text=build_pcb(copper=[]), drc_data=drc)
        code, out = self.run_cli("--require-manifest")
        self.assertEqual(code, 1)
        self.assertIn("USB_D+", out)
        self.assertIn("critical-routing.lock.json", out)

    def test_unrouted_crit_net_fails_when_manifest_exists_even_with_zero_copper(self):
        self.write_project(pcb_text=build_pcb(copper=[]))
        code, out = self.run_cli("--write")
        self.assertEqual(code, 0, out)
        drc = {"unconnected_items": [{"items": [{"description": "Pad 1 [USB_D+] of U400"}]}]}
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / f"{PROJECT_SLUG}-drc.json").write_text(json.dumps(drc), encoding="utf-8")
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("USB_D+", out)

    def test_explicit_drc_json_path_used_and_missing_fails(self):
        self.write_project()
        code, _ = self.run_cli("--write")
        self.assertEqual(code, 0)

        custom_drc = self.tmp / "custom-drc.json"
        custom_drc.write_text(json.dumps({"unconnected_items": [{"net": "SW_BUCK"}]}), encoding="utf-8")
        code, out = self.run_cli("--drc-json", str(custom_drc))
        self.assertEqual(code, 1)
        self.assertIn("SW_BUCK", out)

        code, out = self.run_cli("--drc-json", str(self.tmp / "does-not-exist.json"))
        self.assertEqual(code, 1)
        self.assertIn("does-not-exist.json", out)

    def test_missing_drc_json_emits_warning_note_and_skipped_summary(self):
        self.write_project()
        self.assertEqual(self.run_cli("--write")[0], 0)
        code, out = self.run_cli("--summary", str(self.summary))
        self.assertEqual(code, 0, out)
        self.assertIn("DRC JSON not found; unrouted CRIT_* net check skipped", out)
        summary_text = self.summary.read_text(encoding="utf-8")
        self.assertIn("⚠️ skipped", summary_text)
        # Ensure the DRC row specifically is skipped, not pass
        drc_rows = [line for line in summary_text.splitlines() if "Unrouted CRIT_* nets (DRC)" in line]
        self.assertEqual(len(drc_rows), 1, summary_text)
        self.assertIn("⚠️ skipped", drc_rows[0])
        self.assertNotIn("✅ pass", drc_rows[0])


class ManifestAndCliTests(BaseFixtureTestCase):
    def test_write_and_verify_round_trip(self):
        self.write_project()
        code, out = self.run_cli("--write")
        self.assertEqual(code, 0, out)

        lock_path = self.root / LOCK_REL
        self.assertTrue(lock_path.is_file())
        raw = lock_path.read_text(encoding="utf-8")
        self.assertTrue(raw.endswith("\n"))
        data = json.loads(raw)
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["pcb"], "interface.kicad_pcb")
        self.assertEqual(len(data["keepout_antenna"]), 64)
        self.assertEqual(
            set(data["crit_nets"].keys()),
            {"SW_BUCK", "CLK_18M432", "USB_D+", "USB_D-", "AUD_IN", "HV_IN_M", "PTT_REQ"},
        )
        self.assertEqual(set(data["locked_footprints"].keys()), {"U100", "U400"})
        # Deterministic formatting
        self.assertEqual(raw, json.dumps(data, indent=2, sort_keys=True) + "\n")

        code, out = self.run_cli("--summary", str(self.summary))
        self.assertEqual(code, 0, out)
        self.assertIn("passed", out.lower())
        summary_text = self.summary.read_text(encoding="utf-8")
        self.assertIn("interface/revA", summary_text)
        self.assertIn("✅", summary_text)

    def test_write_refuses_when_any_check_fails(self):
        bad_copper = [
            segment_sexpr((10, 10), (15, 10), net=2, layer="F.Cu", locked=None),  # unlocked!
        ]
        self.write_project(pcb_text=build_pcb(copper=bad_copper))
        code, out = self.run_cli("--write")
        self.assertEqual(code, 1)
        self.assertIn("SW_BUCK", out)
        self.assertFalse((self.root / LOCK_REL).exists())

    def test_write_refuses_on_unrouted_crit_in_drc(self):
        drc = {"unconnected_items": [{"net": "USB_D+"}]}
        self.write_project(pcb_text=build_pcb(copper=[]), drc_data=drc)
        code, out = self.run_cli("--write")
        self.assertEqual(code, 1)
        self.assertIn("USB_D+", out)
        self.assertFalse((self.root / LOCK_REL).exists())

    def test_uuid_and_order_invariance(self):
        self.write_project()
        self.assertEqual(self.run_cli("--write")[0], 0)

        # Re-save with completely different UUIDs, reversed copper/via layers, and sub-0.0001mm noise
        copper_resaved = [
            segment_sexpr((50, 50), (55, 50), net=9, layer="B.Cu", locked=None, uuid="aaaaaaaa-0000-0000-0000-000000000009"),
            segment_sexpr((40, 15), (45, 15), net=8, layer="In2.Cu", locked="yes", uuid="aaaaaaaa-0000-0000-0000-000000000008"),
            segment_sexpr((40, 10), (45, 10), net=7, layer="B.Cu", locked="yes", uuid="aaaaaaaa-0000-0000-0000-000000000007"),
            segment_sexpr((10, 30), (20, 30), net=6, layer="F.Cu", locked="yes", uuid="aaaaaaaa-0000-0000-0000-000000000006"),
            arc_sexpr((20, 21), (22, 22), (25, 21), net=5, layer="F.Cu", locked="yes", uuid="aaaaaaaa-0000-0000-0000-000000000005"),
            segment_sexpr((20.00001, 20), (25, 20), net=4, layer="F.Cu", locked="yes", uuid="aaaaaaaa-0000-0000-0000-000000000004"),
            segment_sexpr((10, 12), (18, 12), net=3, layer="F.Cu", locked="yes", uuid="aaaaaaaa-0000-0000-0000-000000000003"),
            via_sexpr((15, 10), layers=("B.Cu", "F.Cu"), net=2, locked="yes", uuid="aaaaaaaa-0000-0000-0000-000000000002"),
            segment_sexpr((10, 10), (15, 10), net=2, layer="F.Cu", locked="yes", uuid="aaaaaaaa-0000-0000-0000-000000000001"),
        ]
        fps_resaved = [
            footprint_sexpr("U400", lib="obri:USBHub", at=(20, 20, 90), locked="yes",
                            pads=[("1", 4, "USB_D+"), ("2", 5, "USB_D-"), ("3", 1, "GND")],
                            uuid="bbbbbbbb-0000-0000-0000-000000000002"),
            footprint_sexpr("U100", lib="obri:ESP32", at=(5, 5), locked="yes",
                            props={"LayoutLock": "yes"},
                            uuid="bbbbbbbb-0000-0000-0000-000000000001"),
        ]
        self.write(PCB_REL, build_pcb(
            copper=copper_resaved,
            footprints=fps_resaved,
            zones=[keepout_zone(layers=('"*.Cu"',), uuid="cccccccc-0000-0000-0000-000000000001")],
        ))
        code, out = self.run_cli()
        self.assertEqual(code, 0, out)

    def test_coordinate_change_in_track_footprint_and_keepout_detected(self):
        self.write_project()
        self.assertEqual(self.run_cli("--write")[0], 0)

        # 1) Move USB_D+ track by 0.1 mm
        modified_copper = [
            segment_sexpr((10, 10), (15, 10), net=2, layer="F.Cu", locked="yes"),
            via_sexpr((15, 10), net=2, locked="yes"),
            segment_sexpr((10, 12), (18, 12), net=3, layer="F.Cu", locked="yes"),
            segment_sexpr((20.1, 20), (25, 20), net=4, layer="F.Cu", locked="yes"),
            arc_sexpr((20, 21), (22, 22), (25, 21), net=5, layer="F.Cu", locked="yes"),
            segment_sexpr((10, 30), (20, 30), net=6, layer="F.Cu", locked="yes"),
            segment_sexpr((40, 10), (45, 10), net=7, layer="B.Cu", locked="yes"),
            segment_sexpr((40, 15), (45, 15), net=8, layer="In2.Cu", locked="yes"),
        ]
        self.write(PCB_REL, build_pcb(copper=modified_copper))
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("USB_D+", out)

        # 2) Move U100 footprint by 0.5 mm
        moved_fps = [
            footprint_sexpr("U100", lib="obri:ESP32", at=(5.5, 5, 0), locked="yes", props={"LayoutLock": "yes"}),
            footprint_sexpr("U400", lib="obri:USBHub", at=(20, 20, 90), locked="yes",
                            pads=[("1", 4, "USB_D+"), ("2", 5, "USB_D-"), ("3", 1, "GND")]),
        ]
        self.write(PCB_REL, build_pcb(footprints=moved_fps))
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("U100", out)

        # 3) Change KEEPOUT_ANTENNA polygon
        moved_ko = [keepout_zone(pts=((0, 0), (16, 0), (16, 10), (0, 10)))]
        self.write(PCB_REL, build_pcb(zones=moved_ko))
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("keepout_antenna", out)

    def test_added_and_removed_crit_net_or_footprint_detected(self):
        self.write_project()
        self.assertEqual(self.run_cli("--write")[0], 0)

        # Add a new locked footprint U101 and remove PTT_REQ from PCB nets
        nets_changed = [n for n in DEFAULT_NETS if n[1] != "PTT_REQ"] + [(10, "CLK_NEW")]
        fps_changed = [
            footprint_sexpr("U100", lib="obri:ESP32", at=(5, 5, 0), locked="yes", props={"LayoutLock": "yes"}),
            footprint_sexpr("U101", lib="obri:Conn", at=(1, 1, 0), locked="yes", props={"LayoutLock": "yes"}),
            footprint_sexpr("U400", lib="obri:USBHub", at=(20, 20, 90), locked="yes",
                            pads=[("1", 4, "USB_D+"), ("2", 5, "USB_D-"), ("3", 1, "GND")]),
        ]
        copper_changed = [
            segment_sexpr((10, 10), (15, 10), net=2, layer="F.Cu", locked="yes"),
            via_sexpr((15, 10), net=2, locked="yes"),
            segment_sexpr((10, 12), (18, 12), net=3, layer="F.Cu", locked="yes"),
            segment_sexpr((20, 20), (25, 20), net=4, layer="F.Cu", locked="yes"),
            arc_sexpr((20, 21), (22, 22), (25, 21), net=5, layer="F.Cu", locked="yes"),
            segment_sexpr((10, 30), (20, 30), net=6, layer="F.Cu", locked="yes"),
            segment_sexpr((40, 10), (45, 10), net=7, layer="B.Cu", locked="yes"),
        ]
        self.write(PCB_REL, build_pcb(nets=nets_changed, footprints=fps_changed, copper=copper_changed))
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("PTT_REQ", out)
        self.assertIn("CLK_NEW", out)
        self.assertIn("U101", out)

    def test_pre_layout_passes_with_note_but_still_checks_stackup_keepout_and_layoutlock(self):
        # Clean pre-layout skeleton (0 CRIT_* copper, no manifest)
        self.write_project(pcb_text=build_pcb(copper=[]))
        code, out = self.run_cli()
        self.assertEqual(code, 0, out)
        self.assertIn("pre-layout", out.lower())

        # Unlocked LayoutLock footprint in pre-layout MUST still fail
        bad_fps = [footprint_sexpr("U100", locked=None, props={"LayoutLock": "yes"})]
        self.write_project(pcb_text=build_pcb(copper=[], footprints=bad_fps))
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("U100", out)

        # Bad stackup in pre-layout MUST still fail
        self.write_project(pcb_text=build_pcb(copper=[], setup=stackup_sexpr(f_cu=0.070)))
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("F.Cu", out)

    def test_routed_without_manifest_fails(self):
        self.write_project()  # has CRIT_* copper, no manifest
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("critical-routing.lock.json", out)
        self.assertIn("--write", out)

    def test_project_json_drc_false_skips_cleanly(self):
        # Even if PCB would fail, drc=False skips cleanly
        self.write_project(pcb_text=build_pcb(setup=""))
        entry = {**PROJECT_ENTRY, "drc": False}
        code, out = self.run_cli("--project-json", json.dumps(entry))
        self.assertEqual(code, 0, out)
        self.assertIn("DRC not selected", out)

    def test_zero_projects_passes_cleanly(self):
        code, out = self.run_cli()
        self.assertEqual(code, 0, out)
        self.assertIn("Critical lock check passed: 0 project(s) checked (nothing to check)", out)

    def test_github_actions_annotations_and_step_summary_env(self):
        self.write_project(pcb_text=build_pcb(zones=[]))
        code, out = self.run_cli(
            env={"GITHUB_ACTIONS": "true", "GITHUB_STEP_SUMMARY": str(self.summary)},
            use_project_json=True,
        )
        self.assertEqual(code, 1)
        self.assertIn("::error::", out)
        self.assertTrue(self.summary.is_file())
        self.assertIn("❌", self.summary.read_text(encoding="utf-8"))

    def test_project_json_from_env(self):
        self.write_project(pcb_text=build_pcb(copper=[]))
        code, out = self.run_cli(env={"PROJECT_JSON": json.dumps(PROJECT_ENTRY)})
        self.assertEqual(code, 0, out)
        self.assertIn("1 project(s) checked", out)

    def test_corrupt_manifest_fails_cleanly(self):
        self.write_project()
        self.write(LOCK_REL, "{not valid json")
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("critical-routing.lock.json", out)

    def test_manifest_schema_version_and_pcb_name_mismatch_fail(self):
        self.write_project()
        self.assertEqual(self.run_cli("--write")[0], 0)
        lock_path = self.root / LOCK_REL
        data = json.loads(lock_path.read_text(encoding="utf-8"))
        data["schema_version"] = 99
        data["pcb"] = "other.kicad_pcb"
        lock_path.write_text(json.dumps(data), encoding="utf-8")
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("schema_version", out)
        self.assertIn("other.kicad_pcb", out)

    def test_missing_or_corrupt_pcb_and_pro_fail(self):
        # Missing PCB with explicit --project-json
        code, out = self.run_cli(use_project_json=True)
        self.assertEqual(code, 1)
        self.assertIn("PCB file not found", out)

        # Unreadable PCB
        self.write(PCB_REL, "(kicad_pcb (unclosed")
        self.write(PRO_REL, json.dumps(DEFAULT_PRO))
        code, out = self.run_cli(use_project_json=True)
        self.assertEqual(code, 1)
        self.assertIn("unreadable KiCad PCB", out)

        # Corrupt .kicad_pro
        self.write(PCB_REL, build_pcb(copper=[]))
        self.write(PRO_REL, "{bad json")
        code, out = self.run_cli(use_project_json=True)
        self.assertEqual(code, 1)
        self.assertIn("unreadable KiCad project JSON", out)

    def test_non_utf8_files_fail_cleanly_without_traceback(self):
        bad_bytes = b"\xff\xfe\x00\x80"

        # 1) Non-UTF-8 PCB
        self.write_project(pcb_text=build_pcb(copper=[]))
        (self.root / PCB_REL).write_bytes(bad_bytes)
        code, out = self.run_cli(use_project_json=True)
        self.assertEqual(code, 1)
        self.assertIn("unreadable KiCad PCB", out)

        # 2) Non-UTF-8 .kicad_pro
        self.write_project(pcb_text=build_pcb(copper=[]))
        (self.root / PRO_REL).write_bytes(bad_bytes)
        code, out = self.run_cli(use_project_json=True)
        self.assertEqual(code, 1)
        self.assertIn("unreadable KiCad project JSON", out)

        # 3) Non-UTF-8 DRC JSON
        self.write_project(pcb_text=build_pcb(copper=[]))
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / f"{PROJECT_SLUG}-drc.json").write_bytes(bad_bytes)
        code, out = self.run_cli(use_project_json=True)
        self.assertEqual(code, 1)
        self.assertIn("unreadable DRC JSON", out)

        # 4) Non-UTF-8 lock manifest
        (self.out / f"{PROJECT_SLUG}-drc.json").unlink()
        (self.root / LOCK_REL).write_bytes(bad_bytes)
        code, out = self.run_cli(use_project_json=True)
        self.assertEqual(code, 1)
        self.assertIn("critical-routing.lock.json", out)

    def test_segment_endpoint_swap_and_angle_modulo_360_are_hash_invariant(self):
        fps_orig = [
            footprint_sexpr("U100", lib="obri:ESP32", at=(5, 5, 0), locked="yes", props={"LayoutLock": "yes"}),
            footprint_sexpr(
                "U400",
                lib="obri:USBHub",
                at=(20, 20, -90),
                locked="yes",
                pads=[("1", 4, "USB_D+"), ("2", 5, "USB_D-"), ("3", 1, "GND")],
            ),
        ]
        copper_orig = [
            segment_sexpr((10, 10), (15, 20), net=2, layer="F.Cu", locked="yes"),
            segment_sexpr((20, 20), (25, 20), net=4, layer="F.Cu", locked="yes"),
        ]
        self.write_project(pcb_text=build_pcb(footprints=fps_orig, copper=copper_orig))
        code, out = self.run_cli("--write")
        self.assertEqual(code, 0, out)

        # Swap segment endpoints, change angle 0 -> 360 and -90 -> 270
        fps_equiv = [
            footprint_sexpr("U100", lib="obri:ESP32", at=(5, 5, 360), locked="yes", props={"LayoutLock": "yes"}),
            footprint_sexpr(
                "U400",
                lib="obri:USBHub",
                at=(20, 20, 270),
                locked="yes",
                pads=[("1", 4, "USB_D+"), ("2", 5, "USB_D-"), ("3", 1, "GND")],
            ),
        ]
        copper_equiv = [
            segment_sexpr((15, 20), (10, 10), net=2, layer="F.Cu", locked="yes"),
            segment_sexpr((25, 20), (20, 20), net=4, layer="F.Cu", locked="yes"),
        ]
        self.write(PCB_REL, build_pcb(footprints=fps_equiv, copper=copper_equiv))
        code, out = self.run_cli()
        self.assertEqual(code, 0, out)

    def test_malformed_non_numeric_coordinates_fail_cleanly(self):
        bad_seg = '\t(segment (start abc 10) (end 15 10) (width 0.25) (layer "F.Cu") (net 2) (locked yes))\n'
        self.write_project(pcb_text=build_pcb(copper=[bad_seg]))
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("abc", out)

    def test_vacuous_pass_guard_rejects_routed_non_crit_with_zero_crit_copper(self):
        # Routed GPIO1 track + footprints on CRIT_* nets + 0 CRIT_* copper must FAIL
        non_crit_only = [
            segment_sexpr((50, 50), (55, 50), net=9, layer="B.Cu", locked=None),
        ]
        self.write_project(pcb_text=build_pcb(copper=non_crit_only))
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("zero CRIT_* copper", out)

        # --write must also refuse to write manifest on vacuous routing
        code_w, out_w = self.run_cli("--write")
        self.assertEqual(code_w, 1)
        self.assertIn("zero CRIT_* copper", out_w)
        self.assertFalse((self.root / LOCK_REL).exists())

    def test_vacuous_pass_guard_empty_crit_nets_unrecognized_format_and_unmatched_patterns(self):
        # (a) Unrecognized net format (pcb_nets == {}) with routed copper MUST fail
        unrecognized_pcb = (
            '(kicad_pcb (version 20260206)\n'
            + stackup_sexpr()
            + '\t(segment (start 1 1) (end 5 1) (width 0.25) (layer "F.Cu") (net_v99 "SW_BUCK"))\n'
            + keepout_zone()
            + ')\n'
        )
        self.write_project(pcb_text=unrecognized_pcb, pro_data={"net_settings": {}})
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("0 parsed PCB nets", out)
        code_w, _ = self.run_cli("--write")
        self.assertEqual(code_w, 1)
        self.assertFalse((self.root / LOCK_REL).exists())

        # (b) .kicad_pro defines CRIT_* patterns/classes matching 0 PCB nets, with routed copper -> MUST fail
        pro_unmatched = {
            "net_settings": {
                "classes": [{"name": "Default"}, {"name": "CRIT_USB"}],
                "netclass_patterns": [{"pattern": "NO_SUCH_NET_*", "netclass": "CRIT_USB"}],
            }
        }
        routed_pcb = build_pcb(
            nets=[(0, ""), (1, "GND"), (9, "GPIO1")],
            footprints=[
                footprint_sexpr("U100", locked="yes", props={"LayoutLock": "yes"}),
            ],
            copper=[segment_sexpr((50, 50), (55, 50), net=9, layer="B.Cu", locked=None)],
        )
        self.write_project(pcb_text=routed_pcb, pro_data=pro_unmatched)
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("0 PCB nets resolved to CRIT_*", out)
        code_w, _ = self.run_cli("--write")
        self.assertEqual(code_w, 1)
        self.assertFalse((self.root / LOCK_REL).exists())

    def test_drc_unrouted_enforced_on_routed_board_with_zero_crit_copper(self):
        # Routed non-critical track + 0 CRIT_* copper + DRC reporting unrouted CRIT_*
        # must FAIL on unrouted CRIT_* (NOT mark DRC as pre-layout!).
        drc = {"unconnected_items": [{"items": [{"description": "Pad 1 [USB_D+] of U400"}]}]}
        non_crit_only = [segment_sexpr((50, 50), (55, 50), net=9, layer="B.Cu", locked=None)]
        self.write_project(pcb_text=build_pcb(copper=non_crit_only), drc_data=drc)
        code, out = self.run_cli("--summary", str(self.summary))
        self.assertEqual(code, 1)
        self.assertIn("unrouted critical net 'USB_D+'", out)
        self.assertNotIn("pre-layout", out.lower())

    def test_kicad10_synthetic_ids_are_negative_and_do_not_collide_with_legacy_ids(self):
        # Mixed board: KiCad 10 inline net "USB_MCU_DP" gets negative synthetic ID,
        # so legacy `(net 1)` without a top-level `(net 1 ...)` does NOT resolve to "USB_MCU_DP",
        # and `(net 0)` returns None (not "").
        pcb = (
            '(kicad_pcb (version 20260206)\n'
            + stackup_sexpr()
            + '\t(net 0 "")\n'
            + '\t(segment (start 1 1) (end 5 1) (width 0.25) (layer "F.Cu") (net "USB_MCU_DP") (locked yes))\n'
            + '\t(segment (start 1 2) (end 5 2) (width 0.25) (layer "F.Cu") (net 1))\n'
            + '\t(segment (start 1 3) (end 5 3) (width 0.25) (layer "F.Cu") (net 0))\n'
            + '\t(segment (start 1 4) (end 5 4) (width 0.25) (layer "F.Cu") (net -1))\n'
            + keepout_zone()
            + ')\n'
        )
        tree = ccl.parse_sexpr(pcb)
        nets = ccl.parse_pcb_nets(tree)
        synth_ids = [k for k, v in nets.items() if v == "USB_MCU_DP"]
        self.assertEqual(len(synth_ids), 1)
        self.assertLess(synth_ids[0], 0)
        segs = ccl.children(tree, "segment")
        self.assertEqual(ccl._resolve_node_net(segs[0], nets), "USB_MCU_DP")
        self.assertIsNone(ccl._resolve_node_net(segs[1], nets))
        self.assertIsNone(ccl._resolve_node_net(segs[2], nets))
        self.assertIsNone(ccl._resolve_node_net(segs[3], nets))

    def test_kicad10_empty_net_excluded_and_returns_none(self):
        pcb = (
            '(kicad_pcb (version 20260206)\n'
            + stackup_sexpr()
            + '\t(footprint "obri:P" (locked yes) (layer "F.Cu") (at 5 5 0)\n'
            + '\t\t(property "Reference" "U1" (at 0 0) (layer "F.SilkS"))\n'
            + '\t\t(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net ""))\n'
            + '\t)\n'
            + '\t(segment (start 1 1) (end 5 1) (width 0.25) (layer "F.Cu") (net ""))\n'
            + '\t(zone (net "") (layers "F.Cu" "In1.Cu" "In2.Cu" "B.Cu") (name "KEEPOUT_ANTENNA") (locked yes) '
            + '(keepout (tracks not_allowed) (vias not_allowed) (copperpour not_allowed)) '
            + '(polygon (pts (xy 0 0) (xy 15 0) (xy 15 10) (xy 0 10))))\n'
            + ')\n'
        )
        tree = ccl.parse_sexpr(pcb)
        nets = ccl.parse_pcb_nets(tree)
        self.assertEqual(nets, {})
        seg = ccl.children(tree, "segment")[0]
        self.assertIsNone(ccl._resolve_node_net(seg, nets))

    def test_cross_format_manifest_hash_determinism(self):
        # Identical geometry in KiCad <=9 `(net 2 "SW_BUCK")` vs KiCad 10 `(net "SW_BUCK")`
        # must produce byte-for-byte identical critical-routing.lock.json!
        pro = {
            "net_settings": {
                "netclass_assignments": {"SW_BUCK": ["CRIT_SW"]},
            }
        }
        pcb_v9 = (
            '(kicad_pcb (version 20240108)\n'
            + stackup_sexpr()
            + '\t(net 0 "")\n\t(net 2 "SW_BUCK")\n'
            + '\t(footprint "obri:Reg" (locked yes) (layer "F.Cu") (at 10 20 90)\n'
            + '\t\t(property "Reference" "U500" (at 0 0) (layer "F.SilkS"))\n'
            + '\t\t(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net 2 "SW_BUCK"))\n'
            + '\t)\n'
            + '\t(segment (start 10 20) (end 15 20) (width 0.3) (layer "F.Cu") (net 2) (locked yes))\n'
            + '\t(via (at 15 20) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 2) (locked yes))\n'
            + keepout_zone()
            + ')\n'
        )
        pcb_v10 = (
            '(kicad_pcb (version 20260206)\n'
            + stackup_sexpr()
            + '\t(footprint "obri:Reg" (locked yes) (layer "F.Cu") (at 10 20 90)\n'
            + '\t\t(property "Reference" "U500" (at 0 0) (layer "F.SilkS"))\n'
            + '\t\t(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "SW_BUCK"))\n'
            + '\t)\n'
            + '\t(segment (start 10 20) (end 15 20) (width 0.3) (layer "F.Cu") (net "SW_BUCK") (locked yes))\n'
            + '\t(via (at 15 20) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net "SW_BUCK") (locked yes))\n'
            + '\t(zone (net "") (layers "F.Cu" "In1.Cu" "In2.Cu" "B.Cu") (name "KEEPOUT_ANTENNA") (locked yes) '
            + '(keepout (tracks not_allowed) (vias not_allowed) (pads not_allowed) (copperpour not_allowed) (footprints not_allowed)) '
            + '(polygon (pts (xy 0 0) (xy 15 0) (xy 15 10) (xy 0 10))))\n'
            + ')\n'
        )
        self.write_project(pcb_text=pcb_v9, pro_data=pro)
        self.assertEqual(self.run_cli("--write")[0], 0)
        manifest_v9 = (self.root / LOCK_REL).read_text(encoding="utf-8")

        # Verify v10 board directly against v9 manifest AND re-write to confirm byte equality
        self.write(PCB_REL, pcb_v10)
        code_v, out_v = self.run_cli()
        self.assertEqual(code_v, 0, out_v)
        self.assertEqual(self.run_cli("--write")[0], 0)
        manifest_v10 = (self.root / LOCK_REL).read_text(encoding="utf-8")
        self.assertEqual(manifest_v9, manifest_v10)

    def test_kicad10_format_20260206_no_net_table(self):
        """Real KiCad 10 (format 20260206): no top-level (net N "name") table;
        pads, segments, arcs, vias, and zones carry (net "NAME") directly."""
        pro_v10 = {
            "net_settings": {
                "netclass_assignments": {
                    "SW_BUCK": ["CRIT_SW"],
                },
                "netclass_patterns": [
                    {"pattern": "USB_*", "netclass": "CRIT_USB"},
                    {"pattern": "CLK_*", "netclass": "CRIT_CLK"},
                ],
            }
        }

        def build_v10_pcb(usb_locked="yes"):
            lock_str = "(locked yes)" if usb_locked == "yes" else ""
            fps = [
                '\t(footprint "obri:ESP32" (locked yes) (layer "F.Cu") (at 5 5 0)\n'
                '\t\t(property "Reference" "U100" (at 0 0) (layer "F.SilkS"))\n'
                '\t\t(property "LayoutLock" "yes" (at 0 0) (layer "F.Fab"))\n'
                '\t\t(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "USB_MCU_DP"))\n'
                '\t\t(pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu") (net "USB_MCU_DN"))\n'
                '\t\t(pad "3" smd rect (at 2 0) (size 1 1) (layers "F.Cu") (net "GND"))\n'
                "\t)\n",
                '\t(footprint "obri:Reg" (locked yes) (layer "F.Cu") (at 25 10 0)\n'
                '\t\t(property "Reference" "U500" (at 0 0) (layer "F.SilkS"))\n'
                '\t\t(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "SW_BUCK"))\n'
                '\t\t(pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu") (net "CLK_MCLK"))\n'
                "\t)\n",
            ]
            copper = [
                f'\t(segment (start 5 5) (end 12 5) (width 0.25) (layer "F.Cu") (net "USB_MCU_DP") {lock_str} (uuid "u1"))\n',
                '\t(segment (start 5 6) (end 12 6) (width 0.25) (layer "B.Cu") (net "USB_MCU_DN") (locked yes) (uuid "u2"))\n',
                '\t(via (at 12 5) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net "USB_MCU_DP") (locked yes) (uuid "u3"))\n',
                '\t(via (at 12 6) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net "USB_MCU_DN") (locked yes) (uuid "u4"))\n',
                '\t(arc (start 25 10) (mid 27 11) (end 29 10) (width 0.3) (layer "F.Cu") (net "SW_BUCK") (locked yes) (uuid "u5"))\n',
                '\t(segment (start 26 10) (end 35 10) (width 0.2) (layer "In2.Cu") (net "CLK_MCLK") (locked yes) (uuid "u6"))\n',
                '\t(segment (start 40 40) (end 45 40) (width 0.2) (layer "B.Cu") (net "GND") (uuid "u7"))\n',
            ]
            zones = [
                '\t(zone (net "") (layers "F.Cu" "In1.Cu" "In2.Cu" "B.Cu") (name "KEEPOUT_ANTENNA") (locked yes) '
                '(keepout (tracks not_allowed) (vias not_allowed) (copperpour not_allowed)) '
                '(polygon (pts (xy 0 0) (xy 15 0) (xy 15 10) (xy 0 10))))\n',
                '\t(zone (net "GND") (layer "In1.Cu") (polygon (pts (xy 0 0) (xy 50 0) (xy 50 50) (xy 0 50))))\n',
            ]
            return (
                '(kicad_pcb\n\t(version 20260206)\n\t(generator "pcbnew")\n\t(generator_version "10.0")\n'
                + stackup_sexpr()
                + "".join(fps)
                + "".join(copper)
                + "".join(zones)
                + ")\n"
            )

        # 1) Exact PR #150 bug: unlocked CRIT_USB track on format 20260206 MUST fail
        self.write_project(pcb_text=build_v10_pcb(usb_locked=None), pro_data=pro_v10)
        code, out = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("USB_MCU_DP", out)
        self.assertIn("unlocked", out.lower())

        # 2) Properly locked format 20260206 board round-trips --write and verify cleanly
        self.write_project(pcb_text=build_v10_pcb(usb_locked="yes"), pro_data=pro_v10)
        code_w, out_w = self.run_cli("--write")
        self.assertEqual(code_w, 0, out_w)
        lock_data = json.loads((self.root / LOCK_REL).read_text(encoding="utf-8"))
        self.assertEqual(
            set(lock_data["crit_nets"].keys()),
            {"USB_MCU_DP", "USB_MCU_DN", "SW_BUCK", "CLK_MCLK"},
        )
        self.assertEqual(set(lock_data["locked_footprints"].keys()), {"U100", "U500"})

        code_v, out_v = self.run_cli()
        self.assertEqual(code_v, 0, out_v)

    def test_kicad10_numeric_quoted_net_names_resolve_as_strings(self):
        # Purely numeric quoted KiCad 10 net names (net "0") and (net "1") must resolve
        # as "0" and "1" even if a legacy top-level table has (net 0 "") and (net 1 "GND").
        pcb = (
            '(kicad_pcb (version 20260206)\n'
            + stackup_sexpr()
            + '\t(net 0 "")\n\t(net 1 "GND")\n'
            + '\t(segment (start 1 1) (end 5 1) (width 0.25) (layer "F.Cu") (net "0"))\n'
            + '\t(segment (start 1 2) (end 5 2) (width 0.25) (layer "F.Cu") (net "1"))\n'
            + keepout_zone()
            + ')\n'
        )
        pro = {
            "net_settings": {
                "netclass_assignments": {
                    "0": ["CRIT_SW"],
                    "1": ["CRIT_CLK"],
                }
            }
        }
        tree = ccl.parse_sexpr(pcb)
        nets = ccl.parse_pcb_nets(tree)
        self.assertIn("0", nets.values())
        self.assertIn("1", nets.values())
        crit = ccl.resolve_crit_net_classes(nets, pro)
        self.assertEqual(crit, {"0": {"CRIT_SW"}, "1": {"CRIT_CLK"}})
        lock_errs, lv_errs = ccl.check_copper_items(tree, nets, crit)
        self.assertEqual(lv_errs, [])
        self.assertEqual(len(lock_errs), 2, lock_errs)
        self.assertTrue(any("'0'" in e for e in lock_errs), lock_errs)
        self.assertTrue(any("'1'" in e for e in lock_errs), lock_errs)


if __name__ == "__main__":
    unittest.main()
