# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Tests for notices.py (run: python -m unittest discover -s tools/notices).

The THIRD_PARTY.md fixtures are strings written to temporary directories, with
short stand-in license texts. No network.
"""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import notices as nt  # noqa: E402

LEDGER = """\
# Third-party material and notices

## Rules

Some text with a | pipe that is not a table.

## Currently included

| Name | Source | License | Copyright | Used in | Modifications | Obligations | Added in |
|---|---|---|---|---|---|---|---|
| ESP-IDF | https://example.invalid/idf, tag `v6.0.3` | Apache-2.0 ([LICENSE](x.md#l)) | Copyright (C) 2015 Espressif | Firmware binary (`firmware/platform/esp-idf`) | None | Apache-2.0 text | #14 |
| esp-usb: `espressif/usb` 1.6.0 | https://example.invalid/usb | Apache-2.0 | Copyright Espressif | Firmware binary: USB host | None | Apache-2.0 text | #43 |
| Unity | https://example.invalid/unity | MIT | Copyright (c) Unity authors | Host test build only (`firmware/test`); never in a firmware image | None | Keep notice | #14 |
| Some footprint | https://example.invalid/fp | CC-BY-SA-4.0 | KiCad library contributors | `hardware/lib/third_party/footprints/x.pretty` | Pad size | Attribution | #200 |

## Release notices

| Component | Version | Scope | License | Copyright | Notice file | Ledger entry |
|---|---|---|---|---|---|---|
| ESP-IDF | v6.0.3 (`76f5dedd`) | firmware | Apache-2.0 | Copyright (C) 2015-2023 Espressif Systems | | ESP-IDF |
| FreeRTOS Kernel | V10.5.1 | firmware | MIT | Copyright (C) 2021 Amazon.com, Inc. or its affiliates.<br>Second line | | ESP-IDF |
| esp-usb `usb` | 1.6.0 | firmware | Apache-2.0 | Copyright 2015-2026 Espressif Systems (Shanghai) CO LTD | `upstream/usb-NOTICE.txt` | esp-usb |
| A [linked](https://example.invalid) footprint | `abc123` | hardware | CC-BY-SA-4.0 | KiCad library contributors | | Some footprint |

## Known candidates (not yet included)

| Name | Source | License |
|---|---|---|
| ft8_lib | https://example.invalid/ft8 | MIT |
"""

TEXTS = {
    "Apache-2.0": "Apache License\nVersion 2.0\n",
    "MIT": "MIT License\n\nPermission is hereby granted\n",
    "CC-BY-SA-4.0": "Attribution-ShareAlike 4.0 International\n",
}


class Repo:
    """A temporary repository root with THIRD_PARTY.md and LICENSES/."""

    def __init__(self, ledger=LEDGER, texts=None, files=None):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "THIRD_PARTY.md").write_text(ledger, encoding="utf-8")
        (self.root / "LICENSES").mkdir()
        for spdx, text in (TEXTS if texts is None else texts).items():
            (self.root / "LICENSES" / f"{spdx}.txt").write_text(text, encoding="utf-8")
        files = {"upstream/usb-NOTICE.txt": "USB NOTICE line\n"} if files is None else files
        for rel, text in files.items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(text, encoding="utf-8")

    def close(self):
        self._tmp.cleanup()


class RepoTestCase(unittest.TestCase):
    def repo(self, **kwargs):
        repo = Repo(**kwargs)
        self.addCleanup(repo.close)
        return repo

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = nt.main(list(argv))
        return code, out.getvalue(), err.getvalue()


class MarkdownTests(unittest.TestCase):
    def test_tables_by_section(self):
        tables = nt.parse_tables(LEDGER)
        self.assertEqual([r["Name"] for r in tables["Currently included"]][:1], ["ESP-IDF"])
        self.assertEqual(len(tables["Release notices"]), 4)
        self.assertEqual(len(tables["Known candidates (not yet included)"]), 1)
        self.assertNotIn("Rules", tables)

    def test_escaped_pipe_stays_in_the_cell(self):
        md = "## T\n\n| A | B |\n|---|---|\n| x \\| y | z |\n"
        self.assertEqual(nt.parse_tables(md)["T"], [{"A": "x | y", "B": "z"}])

    def test_strip_markdown(self):
        self.assertEqual(nt.strip_md("A [linked](https://x) `code` **bold**"), "A linked code bold")

    def test_ledger_key(self):
        self.assertEqual(nt.ledger_key("esp-usb: `espressif/usb` 1.6.0, `usb_host_cdc_acm` 2.4.1"),
                         "esp-usb")
        self.assertEqual(nt.ledger_key("ESP-IDF"), "ESP-IDF")

    def test_license_ids(self):
        self.assertEqual(nt.license_ids("Apache-2.0"), ["Apache-2.0"])
        self.assertEqual(nt.license_ids("MIT AND BSD-3-Clause"), ["MIT", "BSD-3-Clause"])
        self.assertEqual(nt.license_ids("(MIT AND BSD-3-Clause)"), ["MIT", "BSD-3-Clause"])


class LoadTests(unittest.TestCase):
    def test_components_and_scopes(self):
        comps = nt.load_components(LEDGER)
        self.assertEqual([c.name for c in comps if "firmware" in c.scopes],
                         ["ESP-IDF", "FreeRTOS Kernel", "esp-usb usb"])
        self.assertEqual([c.name for c in comps if "hardware" in c.scopes], ["A linked footprint"])

    def test_copyright_lines_split_on_br(self):
        rtos = nt.load_components(LEDGER)[1]
        self.assertEqual(rtos.copyright,
                         ["Copyright (C) 2021 Amazon.com, Inc. or its affiliates.", "Second line"])

    def test_notice_file_path(self):
        usb = nt.load_components(LEDGER)[2]
        self.assertEqual(usb.notice_file, "upstream/usb-NOTICE.txt")
        self.assertIsNone(nt.load_components(LEDGER)[0].notice_file)

    def test_missing_section_is_an_error(self):
        with self.assertRaises(nt.LedgerError):
            nt.load_components("## Currently included\n\n| Name |\n|---|\n| x |\n")


class CheckTests(RepoTestCase):
    def test_good_ledger_has_no_errors(self):
        repo = self.repo()
        self.assertEqual(nt.check(repo.root), [])

    def test_missing_license_text(self):
        repo = self.repo(texts={"Apache-2.0": "a\n", "CC-BY-SA-4.0": "c\n"})
        errors = nt.check(repo.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("LICENSES/MIT.txt", errors[0])
        self.assertIn("FreeRTOS Kernel", errors[0])

    def test_required_fields(self):
        for column in ("Version", "Scope", "License", "Copyright", "Ledger entry"):
            with self.subTest(column=column):
                ledger = blank_cell(LEDGER, "FreeRTOS Kernel", column)
                errors = nt.check(self.repo(ledger=ledger).root)
                self.assertTrue(any("FreeRTOS Kernel" in e and column in e for e in errors), errors)

    def test_dash_counts_as_blank(self):
        ledger = LEDGER.replace("| V10.5.1 |", "| — |")
        self.assertTrue(any("Version" in e for e in nt.check(self.repo(ledger=ledger).root)))

    def test_unknown_scope(self):
        ledger = LEDGER.replace("| V10.5.1 | firmware |", "| V10.5.1 | firmwear |")
        errors = nt.check(self.repo(ledger=ledger).root)
        self.assertTrue(any("firmwear" in e for e in errors), errors)

    def test_or_expression_must_record_the_chosen_license(self):
        ledger = LEDGER.replace("| firmware | MIT |", "| firmware | MIT OR GPL-2.0-or-later |")
        errors = nt.check(self.repo(ledger=ledger).root)
        self.assertTrue(any("OR" in e and "FreeRTOS Kernel" in e for e in errors), errors)

    def test_bad_spdx_id(self):
        ledger = LEDGER.replace("| firmware | MIT |", "| firmware | MIT License |")
        errors = nt.check(self.repo(ledger=ledger).root)
        self.assertTrue(any("FreeRTOS Kernel" in e and "SPDX" in e for e in errors), errors)

    def test_missing_notice_file(self):
        errors = nt.check(self.repo(files={}).root)
        self.assertTrue(any("upstream/usb-NOTICE.txt" in e for e in errors), errors)

    def test_notice_file_must_stay_inside_the_repo(self):
        ledger = LEDGER.replace("`upstream/usb-NOTICE.txt`", "`../outside.txt`")
        errors = nt.check(self.repo(ledger=ledger).root)
        self.assertTrue(any("../outside.txt" in e for e in errors), errors)

    def test_unknown_ledger_entry(self):
        ledger = LEDGER.replace("| | Some footprint |", "| | Other footprint |")
        errors = nt.check(self.repo(ledger=ledger).root)
        self.assertTrue(any("Other footprint" in e for e in errors), errors)

    def test_distributed_ledger_row_without_notice_rows(self):
        # esp-usb is in the firmware binary, so it needs a firmware notice row.
        ledger = LEDGER.replace("| `upstream/usb-NOTICE.txt` | esp-usb |", "| | ESP-IDF |")
        errors = nt.check(self.repo(ledger=ledger, files={}).root)
        self.assertTrue(any("esp-usb" in e and "firmware" in e for e in errors), errors)

    def test_hardware_ledger_row_needs_a_hardware_notice_row(self):
        ledger = LEDGER.replace("| hardware | CC-BY-SA-4.0 |", "| firmware | CC-BY-SA-4.0 |")
        errors = nt.check(self.repo(ledger=ledger).root)
        self.assertTrue(any("Some footprint" in e and "hardware" in e for e in errors), errors)

    def test_host_only_rows_need_no_notice(self):
        # Unity is "Host test build only": not distributed, no row needed.
        self.assertEqual(nt.distributed_scopes("Host test build only (`firmware/test`)"), set())
        self.assertEqual(nt.distributed_scopes("Firmware binary (`firmware/platform`)"), {"firmware"})
        self.assertEqual(nt.distributed_scopes("`hardware/lib/third_party/x.kicad_sym`"), {"hardware"})


class RenderTests(RepoTestCase):
    def test_firmware_notices(self):
        repo = self.repo()
        text = nt.render(nt.load_components(LEDGER), "firmware", repo.root, release="fw-v1.2.3")
        self.assertIn("fw-v1.2.3", text)
        for expected in ("ESP-IDF", "v6.0.3 (76f5dedd)", "FreeRTOS Kernel", "esp-usb usb",
                         "Copyright (C) 2021 Amazon.com, Inc. or its affiliates.\n",
                         "Second line", "USB NOTICE line", "Apache License\nVersion 2.0",
                         "Permission is hereby granted"):
            self.assertIn(expected, text)
        self.assertNotIn("footprint", text)
        self.assertNotIn("ShareAlike", text)

    def test_each_license_text_once(self):
        repo = self.repo()
        text = nt.render(nt.load_components(LEDGER), "firmware", repo.root)
        self.assertEqual(text.count("Apache License\nVersion 2.0"), 1)

    def test_license_texts_in_first_use_order(self):
        repo = self.repo()
        text = nt.render(nt.load_components(LEDGER), "firmware", repo.root)
        self.assertLess(text.index("Apache License\nVersion 2.0"), text.index("MIT License\n"))

    def test_hardware_notices(self):
        repo = self.repo()
        text = nt.render(nt.load_components(LEDGER), "hardware", repo.root)
        self.assertIn("A linked footprint", text)
        self.assertIn("Attribution-ShareAlike 4.0 International", text)
        self.assertNotIn("FreeRTOS", text)

    def test_empty_scope_says_so(self):
        repo = self.repo()
        comps = [c for c in nt.load_components(LEDGER) if "hardware" not in c.scopes]
        text = nt.render(comps, "hardware", repo.root)
        self.assertIn("no third-party components", text)

    def test_deterministic(self):
        repo = self.repo()
        comps = nt.load_components(LEDGER)
        self.assertEqual(nt.render(comps, "firmware", repo.root),
                         nt.render(comps, "firmware", repo.root))


class MainTests(RepoTestCase):
    def test_check_ok(self):
        repo = self.repo()
        code, out, _ = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 0)
        self.assertIn("OK", out)

    def test_check_fails(self):
        repo = self.repo(texts={})
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("LICENSES/Apache-2.0.txt", err)

    def test_write_output(self):
        repo = self.repo()
        out_file = repo.root / "build" / "THIRD_PARTY_NOTICES"
        code, _, _ = self.run_main("--root", str(repo.root), "--scope", "firmware",
                                   "--release", "fw-v1.0.0", "--output", str(out_file))
        self.assertEqual(code, 0)
        self.assertIn("FreeRTOS Kernel", out_file.read_text(encoding="utf-8"))

    def test_stdout_when_no_output(self):
        repo = self.repo()
        code, out, _ = self.run_main("--root", str(repo.root), "--scope", "hardware")
        self.assertEqual(code, 0)
        self.assertIn("A linked footprint", out)

    def test_refuses_to_write_when_the_ledger_is_broken(self):
        repo = self.repo(texts={})
        out_file = repo.root / "N"
        code, _, err = self.run_main("--root", str(repo.root), "--scope", "firmware",
                                     "--output", str(out_file))
        self.assertEqual(code, 1)
        self.assertFalse(out_file.exists())
        self.assertIn("LICENSES/", err)

    def test_scope_or_check_is_required(self):
        repo = self.repo()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            nt.main(["--root", str(repo.root)])

    def test_broken_markdown_is_reported(self):
        repo = self.repo(ledger="# nothing here\n")
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("Release notices", err)


class RealLedgerTests(unittest.TestCase):
    """The repository's own THIRD_PARTY.md and LICENSES/ pass the check."""

    def test_repository_ledger(self):
        root = Path(__file__).resolve().parents[2]
        self.assertEqual(nt.check(root), [])


def blank_cell(ledger: str, component: str, column: str) -> str:
    """LEDGER with one Release notices cell emptied."""
    lines = ledger.splitlines(keepends=True)
    header = next(line for line in lines if line.startswith("| Component |"))
    names = [c.strip() for c in header.strip().strip("|").split("|")]
    for i, line in enumerate(lines):
        if line.startswith(f"| {component} |"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            cells[names.index(column)] = ""
            lines[i] = "| " + " | ".join(cells) + " |\n"
    return "".join(lines)


if __name__ == "__main__":
    unittest.main()
