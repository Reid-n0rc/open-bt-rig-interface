# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Tests for strip_dnp_paste.py. The Gerbers are strings in the shape
`kicad-cli pcb export gerbers` writes paste layers (Gerber X2, KiCad 10)."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import strip_dnp_paste as sdp  # noqa: E402
from test_check_variant_netlists import comp, netlist  # noqa: E402

HEADER = """\
%TF.GenerationSoftware,KiCad,Pcbnew,10.0.6*%
%TF.CreationDate,2026-01-01T00:00:00+00:00*%
%TF.ProjectId,interface,696e7465-7266-4616-9365-2e6b69636164,A*%
%TF.SameCoordinates,Original*%
%TF.FileFunction,Paste,Top*%
%TF.FilePolarity,Positive*%
%FSLAX46Y46*%
G04 Gerber Fmt 4.6, Leading zero omitted, Abs format (unit mm)*
%MOMM*%
%LPD*%
G01*
G04 APERTURE LIST*
%AMRoundRect*
0 Rectangle with rounded corners*
4,1,4,$2,$3,$4,$5,$6,$7,$8,$9,$2,$3,0*
1,1,$1+$1,$2,$3*%
%ADD10C,0.100000*%
%ADD11RoundRect,0.225000X-0.225000X-0.250000X0.225000X-0.250000X0.225000X0.250000X-0.225000X0.250000X0*%
%ADD12R,0.900000X0.950000*%
%ADD13C,0.900000*%
G04 APERTURE END LIST*
"""

# Board-level paste graphics (no component), then U1 with a drawn outline and a
# filled region, R1 (two flashes), C1 (an aperture change inside its block), R2.
BODY = """\
D10*
X112000000Y-104000000D02*
X114000000Y-104000000D01*
%TO.C,U1*%
X109000000Y-104000000D02*
X110000000Y-104000000D01*
G36*
X110000000Y-106000000D02*
G01*
X109000000Y-106000000D01*
X109000000Y-104000000D01*
X110000000Y-106000000D01*
G37*
%TD*%
D11*
%TO.C,R1*%
X99200000Y-100000000D03*
X100800000Y-100000000D03*
%TD*%
D12*
%TO.C,C1*%
X109200000Y-100000000D03*
D13*
X110800000Y-100000000D03*
%TD*%
%TO.C,R2*%
X104200000Y-100000000D03*
X105800000Y-100000000D03*
%TD*%
M02*
"""
PASTE = (HEADER + BODY).encode()


def without(text: str, *lines: str) -> bytes:
    kept = text.splitlines(keepends=True)
    for line in lines:
        kept.remove(line + "\n")
    return "".join(kept).encode()


class StripTests(unittest.TestCase):
    def test_nothing_to_strip_is_byte_identical(self):
        out, removed = sdp.strip_paste(PASTE, set())
        self.assertEqual(out, PASTE)
        self.assertEqual(removed, {})
        out, removed = sdp.strip_paste(PASTE, {"R99"})
        self.assertEqual(out, PASTE)

    def test_removes_only_the_dnp_components_flashes(self):
        out, removed = sdp.strip_paste(PASTE, {"R1"})
        self.assertEqual(out, without(HEADER + BODY, "X99200000Y-100000000D03*", "X100800000Y-100000000D03*"))
        self.assertEqual(removed, {"R1": 2})

    def test_keeps_aperture_selection_made_inside_a_removed_block(self):
        # R2 is flashed with D13, selected inside C1's block.
        out, removed = sdp.strip_paste(PASTE, {"C1"})
        self.assertEqual(out, without(HEADER + BODY, "X109200000Y-100000000D03*", "X110800000Y-100000000D03*"))
        self.assertIn(b"%TO.C,C1*%\nD13*\n%TD*%\n", out)
        self.assertEqual(removed, {"C1": 2})

    def test_removes_draws_and_regions(self):
        out, removed = sdp.strip_paste(PASTE, {"U1"})
        self.assertIn(b"%TO.C,U1*%\nG01*\n%TD*%\nD11*\n", out)
        self.assertIn(b"X112000000Y-104000000D02*\nX114000000Y-104000000D01*\n", out)  # board graphics stay
        self.assertEqual(removed, {"U1": 2})  # one drawn line, one region
        self.assertNotIn(b"G36", out)

    def test_several_components_and_idempotent(self):
        out, removed = sdp.strip_paste(PASTE, {"R1", "R2", "U1"})
        self.assertEqual(removed, {"U1": 2, "R1": 2, "R2": 2})
        self.assertEqual(out.count(b"D03*"), 2)
        again, removed = sdp.strip_paste(out, {"R1", "R2", "U1"})
        self.assertEqual(again, out)
        self.assertEqual(removed, {})

    def test_crlf_line_endings_are_preserved(self):
        crlf = PASTE.replace(b"\n", b"\r\n")
        out, removed = sdp.strip_paste(crlf, {"R1"})
        self.assertEqual(removed, {"R1": 2})
        self.assertEqual(out, without(HEADER + BODY, "X99200000Y-100000000D03*",
                                      "X100800000Y-100000000D03*").replace(b"\n", b"\r\n"))

    def test_component_split_over_several_blocks(self):
        body = BODY.replace("M02*\n", "%TO.C,R1*%\nX1000000Y1000000D03*\n%TD*%\nM02*\n")
        _, removed = sdp.strip_paste((HEADER + body).encode(), {"R1"})
        self.assertEqual(removed, {"R1": 3})

    def test_block_ended_by_the_next_component_or_td_c(self):
        body = ("D12*\n%TO.C,R1*%\nX1000000Y1000000D03*\n%TO.C,R2*%\nX2000000Y1000000D03*\n%TD.C*%\n"
                "X3000000Y1000000D03*\nM02*\n")
        out, removed = sdp.strip_paste((HEADER + body).encode(), {"R2"})
        self.assertEqual(removed, {"R2": 1})
        self.assertIn(b"X1000000Y1000000D03*", out)
        self.assertNotIn(b"X2000000Y1000000D03*", out)
        self.assertIn(b"X3000000Y1000000D03*", out)

    def test_x1_attribute_comments(self):
        # `--no-x2` writes the attributes as "G04 #@! ..." comments.
        x1 = (HEADER + BODY).replace("%TF.", "G04 #@! TF.").replace("%TO.", "G04 #@! TO.").replace("%TD*%", "G04 #@! TD*")
        x1 = "\n".join(l[:-1] if l.startswith("G04 #@!") and l.endswith("*%") else l for l in x1.split("\n"))
        out, removed = sdp.strip_paste(x1.encode(), {"R1"})
        self.assertEqual(removed, {"R1": 2})
        self.assertNotIn(b"X99200000Y-100000000D03*", out)

    def test_escaped_refdes(self):
        body = "D12*\n%TO.C,R\\u00311*%\nX1000000Y1000000D03*\n%TD*%\nM02*\n"
        _, removed = sdp.strip_paste((HEADER + body).encode(), {"R11"})
        self.assertEqual(removed, {"R11": 1})


class RefusalTests(unittest.TestCase):
    def assert_refused(self, data: bytes, dnp, *needles):
        with self.assertRaises(sdp.GerberError) as ctx:
            sdp.strip_paste(data, set(dnp))
        for needle in needles:
            self.assertIn(needle, str(ctx.exception))

    def test_no_component_attributes(self):
        bare = "\n".join(l for l in (HEADER + BODY).split("\n") if not l.startswith(("%TO", "%TD")))
        self.assert_refused(bare.encode(), {"R1"}, "TO.C", "--no-netlist", "netlist attributes")
        self.assert_refused(bare.encode(), set(), "TO.C")

    def test_empty_paste_layer_is_fine(self):
        empty = (HEADER + "M02*\n").encode()
        self.assertEqual(sdp.strip_paste(empty, {"R1"}), (empty, {}))

    def test_not_a_paste_layer(self):
        copper = PASTE.replace(b"%TF.FileFunction,Paste,Top*%", b"%TF.FileFunction,Copper,L1,Top*%")
        self.assert_refused(copper, {"R1"}, "Paste", "Copper,L1,Top")
        self.assert_refused(PASTE.replace(b"%TF.FileFunction,Paste,Top*%\n", b""), {"R1"}, "FileFunction")

    def test_unknown_command_in_a_removed_block(self):
        body = BODY.replace("X99200000Y-100000000D03*\n", "X99200000Y-100000000D03*\n%SRX2Y1I1.0J1.0*%\n")
        self.assert_refused((HEADER + body).encode(), {"R1"}, "line", "SR")
        sdp.strip_paste((HEADER + body).encode(), {"R2"})  # untouched blocks aren't inspected

    def test_region_left_open_at_the_end_of_a_removed_block(self):
        body = "%TO.C,R1*%\nG36*\nX1Y1D02*\nX2Y1D01*\n%TD*%\nX2Y2D01*\nG37*\nM02*\n"
        self.assert_refused((HEADER + body).encode(), {"R1"}, "region")

    def test_kept_object_relies_on_a_removed_one(self):
        # Modal coordinate: the kept flash takes its Y from the removed one.
        body = "D12*\n%TO.C,R1*%\nX1000000Y1000000D03*\n%TD*%\n%TO.C,R2*%\nX2000000D03*\n%TD*%\nM02*\n"
        self.assert_refused((HEADER + body).encode(), {"R1"}, "R1", "current point")
        # A kept draw continuing from a removed move.
        body = "D10*\n%TO.C,R1*%\nX1000000Y1000000D02*\n%TD*%\nX2000000Y1000000D01*\nM02*\n"
        self.assert_refused((HEADER + body).encode(), {"R1"}, "current point")

    def test_not_a_gerber(self):
        self.assert_refused(b"(kicad_pcb)\n", {"R1"}, "Gerber")


class CliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.front = self.tmp / "interface-F_Paste.gtp"
        self.front.write_bytes(PASTE)
        self.back = self.tmp / "interface-B_Paste.gbp"
        self.back.write_bytes((HEADER.replace("Paste,Top", "Paste,Bot") + "M02*\n").encode())
        self.out = self.tmp / "out"

    def tearDown(self):
        self._tmp.cleanup()

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = sdp.main([str(a) for a in argv])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue() + err.getvalue()

    def test_dnp_list_on_the_command_line(self):
        code, out = self.run_main("--dnp", "R1,R2", "--dnp", "TP7", "--out-dir", self.out, self.front, self.back)
        self.assertEqual(code, 0, out)
        stripped = (self.out / self.front.name).read_bytes()
        self.assertEqual(stripped.count(b"D03*"), 2)
        self.assertEqual((self.out / self.back.name).read_bytes(), self.back.read_bytes())
        self.assertEqual(self.front.read_bytes(), PASTE)  # input untouched
        self.assertIn("R1", out)
        self.assertIn("TP7", out)  # DNP part with no paste in any file is reported

    def test_dnp_file(self):
        dnp = self.tmp / "interface-M.dnp.txt"
        dnp.write_text("R1\n# comment\n\nC1\n")
        code, out = self.run_main("--dnp-file", dnp, "--out-dir", self.out, self.front)
        self.assertEqual(code, 0, out)
        self.assertEqual((self.out / self.front.name).read_bytes().count(b"D03*"), 2)

    def test_dnp_from_the_variant_netlist(self):
        net = self.tmp / "interface-M.net"
        net.write_text(netlist([comp("R1", variants={"M": {"dnp": True}}), comp("R2", dnp=True),
                                comp("C1", variants={"R": {"dnp": True}}), comp("U1")], {"GND": "R1.1"}))
        code, out = self.run_main("--netlist", net, "--variant", "M", "--out-dir", self.out, self.front)
        self.assertEqual(code, 0, out)
        stripped = (self.out / self.front.name).read_bytes()
        self.assertEqual(stripped, sdp.strip_paste(PASTE, {"R1", "R2"})[0])

    def test_netlist_needs_a_declared_variant(self):
        net = self.tmp / "interface-M.net"
        net.write_text(netlist([comp("R1")], {"GND": "R1.1"}))
        code, out = self.run_main("--netlist", net, "--out-dir", self.out, self.front)
        self.assertNotEqual(code, 0)
        code, out = self.run_main("--netlist", net, "--variant", "Q", "--out-dir", self.out, self.front)
        self.assertEqual(code, 1)
        self.assertIn("'Q'", out)

    def test_in_place(self):
        code, out = self.run_main("--dnp", "R1", "--in-place", self.front)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.front.read_bytes(), sdp.strip_paste(PASTE, {"R1"})[0])

    def test_needs_a_dnp_source_and_a_destination(self):
        self.assertNotEqual(self.run_main("--out-dir", self.out, self.front)[0], 0)
        self.assertNotEqual(self.run_main("--dnp", "R1", self.front)[0], 0)

    def test_refused_file_fails_and_writes_nothing(self):
        bad = self.tmp / "interface-F_Cu.gtl"
        bad.write_bytes(PASTE.replace(b"Paste,Top", b"Copper,L1,Top"))
        code, out = self.run_main("--dnp", "R1", "--out-dir", self.out, self.front, bad)
        self.assertEqual(code, 1)
        self.assertIn("interface-F_Cu.gtl", out)
        self.assertFalse(self.out.exists() and any(self.out.iterdir()))

    def test_out_dir_must_not_be_the_input_dir(self):
        code, out = self.run_main("--dnp", "R1", "--out-dir", self.tmp, self.front)
        self.assertEqual(code, 1)
        self.assertEqual(self.front.read_bytes(), PASTE)

    def test_empty_dnp_list_copies_unchanged(self):
        code, out = self.run_main("--dnp", "", "--out-dir", self.out, self.front)
        self.assertEqual(code, 0, out)
        self.assertEqual((self.out / self.front.name).read_bytes(), PASTE)


if __name__ == "__main__":
    unittest.main()
