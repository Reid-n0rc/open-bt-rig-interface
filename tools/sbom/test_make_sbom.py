# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Tests for make_sbom.py (run: python3 -m unittest discover -v -s tools/sbom -p 'test_*.py').

Synthetic repository fixtures are written to temporary directories with short
stand-in license texts. No network calls.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_sbom as sb  # noqa: E402

LEDGER = """\
# Third-party material and notices

## Currently included

| Name | Source | License | Copyright | Used in | Modifications | Obligations | Added in |
|---|---|---|---|---|---|---|---|
| ESP-IDF | https://github.com/espressif/esp-idf, tag `v6.0.3` | Apache-2.0 | Copyright (C) 2015-2023 Espressif Systems | Firmware binary (`firmware/platform/esp-idf`) | None | Apache-2.0 text | #14 |
| Components bundled with ESP-IDF v6.0.3 that the image links | As listed in ESP-IDF's [COPYRIGHT](docs/references/index.md#esp-idf-copyright) document | MIT, BSD-3-Clause | Per-component | Firmware binary: FreeRTOS, Picolibc | None | License texts | #14 |
| esp-usb: `espressif/usb` 1.6.0, `usb_host_cdc_acm` 2.4.1 | https://github.com/espressif/esp-usb, from the ESP Component Registry | Apache-2.0 | Copyright 2015-2026 Espressif Systems (Shanghai) CO LTD | Firmware binary (`firmware/platform/esp-idf`) | None | Apache-2.0 text | #43 |
| Unity | https://github.com/ThrowTheSwitch/Unity, tag `v2.7.0` | MIT | Copyright (c) Unity authors | Host test build only (`firmware/test`); never in a firmware image | None | Keep notice | #14 |
| Some footprint | https://gitlab.com/kicad/libraries | CC-BY-SA-4.0 | KiCad library contributors | `hardware/lib/third_party/footprints/x.pretty` | None | Attribution | #200 |

## Release notices

| Component | Version | Scope | License | Copyright | Notice file | Ledger entry |
|---|---|---|---|---|---|---|
| ESP-IDF (drivers, FreeRTOS port) | v6.0.3 (`76f5dedd`) | firmware | Apache-2.0 | Copyright (C) 2015-2023 Espressif Systems | | ESP-IDF |
| FreeRTOS Kernel (ESP-IDF SMP modified) | V10.5.1 (in ESP-IDF v6.0.3) | firmware | MIT | Copyright (C) 2021 Amazon.com, Inc. or its affiliates.<br>All Rights Reserved. | | Components bundled with ESP-IDF v6.0.3 that the image links |
| esp-usb: `espressif/usb`, `usb_host_cdc_acm` | 1.6.0, 2.4.1 | firmware | Apache-2.0 | Copyright 2015-2026 Espressif Systems (Shanghai) CO LTD | | esp-usb |
| Some KiCad footprint | `abc123` | hardware | CC-BY-SA-4.0 | KiCad library contributors | | Some footprint |
"""

IDF_COMPONENT_YML = """\
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
dependencies:
  idf: ">=6.0.3"
  espressif/usb: "==1.6.0"
  espressif/usb_host_cdc_acm: "==2.4.1"
"""

TEXTS = {
    "Apache-2.0": "Apache License\nVersion 2.0\n",
    "MIT": "MIT License\n",
    "BSD-3-Clause": "BSD 3-Clause License\n",
    "CC-BY-SA-4.0": "CC-BY-SA-4.0\n",
    "PolyForm-Noncommercial-1.0.0": "PolyForm Noncommercial License 1.0.0\n",
}


class Repo:
    """Temporary repository root with THIRD_PARTY.md, idf_component.yml, and LICENSES/."""

    def __init__(
        self,
        ledger: str | bytes | None = LEDGER,
        idf_yml: str | bytes | None = IDF_COMPONENT_YML,
        texts: dict[str, str] | None = None,
        managed: dict[str, str | bytes] | None = None,
    ):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        if ledger is not None:
            path = self.root / "THIRD_PARTY.md"
            if isinstance(ledger, bytes):
                path.write_bytes(ledger)
            else:
                path.write_text(ledger, encoding="utf-8")
        if idf_yml is not None:
            path = self.root / "firmware" / "platform" / "esp-idf" / "main" / "idf_component.yml"
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(idf_yml, bytes):
                path.write_bytes(idf_yml)
            else:
                path.write_text(idf_yml, encoding="utf-8")
        (self.root / "LICENSES").mkdir(exist_ok=True)
        for spdx, text in (TEXTS if texts is None else texts).items():
            (self.root / "LICENSES" / f"{spdx}.txt").write_text(text, encoding="utf-8")
        self.managed_dir: Path | None = None
        if managed is not None:
            self.managed_dir = self.root / "managed_components"
            self.managed_dir.mkdir(parents=True, exist_ok=True)
            for rel, content in managed.items():
                target = self.managed_dir / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                if isinstance(content, bytes):
                    target.write_bytes(content)
                else:
                    target.write_text(content, encoding="utf-8")

    def close(self) -> None:
        self._tmp.cleanup()


class RepoTestCase(unittest.TestCase):
    def repo(self, **kwargs) -> Repo:
        repo = Repo(**kwargs)
        self.addCleanup(repo.close)
        return repo

    def run_main(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sb.main(list(argv))
        return code, out.getvalue(), err.getvalue()


class RealRepoTests(RepoTestCase):
    """Validate against the actual repository's THIRD_PARTY.md and idf_component.yml."""

    def setUp(self) -> None:
        self.real_root = Path(__file__).resolve().parents[2]

    def test_real_repo_check_passes(self) -> None:
        code, out, err = self.run_main("--root", str(self.real_root), "--check")
        self.assertEqual(code, 0, f"stderr: {err}")
        self.assertIn("OK", out)

    def test_real_repo_sbom_structure_and_components(self) -> None:
        bom, errors = sb.build_sbom(self.real_root, release="fw-v1.0.0")
        self.assertEqual(errors, [])

        self.assertEqual(bom["$schema"], "http://cyclonedx.org/schema/bom-1.5.schema.json")
        self.assertEqual(bom["bomFormat"], "CycloneDX")
        self.assertEqual(bom["specVersion"], "1.5")
        self.assertEqual(bom["version"], 1)

        meta = bom["metadata"]
        self.assertNotIn("timestamp", meta)
        self.assertEqual(
            meta["tools"],
            {
                "components": [
                    {
                        "type": "application",
                        "name": "open-bt-rig-interface make_sbom.py",
                        "version": "1.0.0",
                    }
                ]
            },
        )
        root_comp = meta["component"]
        self.assertEqual(root_comp["type"], "firmware")
        self.assertEqual(root_comp["bom-ref"], "open-bt-rig-interface-firmware")
        self.assertEqual(root_comp["name"], "open-bt-rig-interface-firmware")
        self.assertEqual(root_comp["version"], "1.0.0")
        self.assertEqual(root_comp["author"], "Reid Crowe, N0RC")
        self.assertEqual(
            root_comp["licenses"],
            [{"license": {"id": "PolyForm-Noncommercial-1.0.0"}}],
        )

        components = bom["components"]
        # Canonical sort order by (name.casefold(), version)
        sort_keys = [(c["name"].casefold(), c["version"]) for c in components]
        self.assertEqual(sort_keys, sorted(sort_keys))

        # All 5 esp-usb packages expanded with exact versions and PURLs
        expected_usb = {
            "espressif/usb": "1.6.0",
            "espressif/usb_host_cdc_acm": "2.4.1",
            "espressif/usb_host_cp210x_vcp": "2.2.0",
            "espressif/usb_host_ftdi_vcp": "2.1.1",
            "espressif/usb_host_ch34x_vcp": "2.2.1",
        }
        by_name = {c["name"]: c for c in components}
        for pkg, ver in expected_usb.items():
            self.assertIn(pkg, by_name)
            comp = by_name[pkg]
            self.assertEqual(comp["type"], "library")
            self.assertEqual(comp["version"], ver)
            self.assertEqual(comp["purl"], f"pkg:generic/{pkg}@{ver}")
            self.assertNotIn("cpe", comp)
            self.assertEqual(comp["licenses"], [{"license": {"id": "Apache-2.0"}}])
            self.assertTrue(
                any(
                    ref["url"] == "https://github.com/espressif/esp-usb"
                    for ref in comp.get("externalReferences", [])
                ),
                comp,
            )

        # SDK + bundled components present (7 rows + 5 expanded usb packages = 12)
        self.assertEqual(len(components), 12)
        expected_sdk = {
            "esp-idf": (
                "v6.0.3",
                "pkg:github/espressif/esp-idf@v6.0.3",
                "cpe:2.3:a:espressif:esp-idf:6.0.3:*:*:*:*:*:*:*",
            ),
            "esp-nimble": (
                "6330413d856dd5427c14a3570e09b2e114d38c53",
                "pkg:github/espressif/esp-nimble@6330413d856dd5427c14a3570e09b2e114d38c53",
                None,
            ),
            "mbedtls": (
                "ce3f3485",
                "pkg:github/espressif/mbedtls@ce3f3485",
                None,
            ),
            "freertos-kernel": (
                "10.5.1",
                "pkg:github/freertos/freertos-kernel@V10.5.1",
                "cpe:2.3:o:amazon:freertos:10.5.1:*:*:*:*:*:*:*",
            ),
            "xtensa-headers": (
                "v6.0.3",
                "pkg:github/espressif/esp-idf@v6.0.3#components/xtensa",
                None,
            ),
            "tlsf": (
                "2867f688",
                "pkg:github/espressif/tlsf@2867f688",
                None,
            ),
            "picolibc": (
                "1.8.10",
                "pkg:github/picolibc/picolibc@1.8.10",
                "cpe:2.3:a:picolibc_project:picolibc:1.8.10:*:*:*:*:*:*:*",
            ),
        }
        for cname, (ver, purl, cpe) in expected_sdk.items():
            self.assertIn(cname, by_name, f"missing {cname} in {sorted(by_name)}")
            comp = by_name[cname]
            self.assertEqual(comp["version"], ver, cname)
            self.assertEqual(comp.get("purl"), purl, cname)
            self.assertEqual(comp.get("cpe"), cpe, cname)

        # Host-only Unity must NEVER be in the firmware SBOM
        rendered = sb.render_sbom(bom)
        self.assertNotIn("Unity", rendered)
        self.assertNotIn("open source", rendered.lower())

        # Dependencies graph lists every component bom-ref sorted
        all_refs = sorted(c["bom-ref"] for c in components)
        self.assertEqual(len(all_refs), len(set(all_refs)))
        self.assertEqual(
            bom["dependencies"],
            [
                {
                    "ref": "open-bt-rig-interface-firmware",
                    "dependsOn": all_refs,
                }
            ],
        )

    def test_deterministic_output(self) -> None:
        code1, out1, err1 = self.run_main("--root", str(self.real_root), "--release", "fw-v1.0.0")
        code2, out2, err2 = self.run_main("--root", str(self.real_root), "--release", "fw-v1.0.0")
        self.assertEqual(code1, 0, err1)
        self.assertEqual(code2, 0, err2)
        self.assertEqual(out1, out2)
        self.assertEqual(out1.encode("utf-8"), out2.encode("utf-8"))


class ValidationTests(RepoTestCase):
    def test_missing_idf_component_in_third_party_fails(self) -> None:
        idf_yml = IDF_COMPONENT_YML + '  espressif/led_strip: "==2.5.3"\n'
        repo = self.repo(idf_yml=idf_yml)
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("espressif/led_strip", err)

    def test_version_mismatch_between_idf_component_and_third_party_fails(self) -> None:
        idf_yml = IDF_COMPONENT_YML.replace("==1.6.0", "==1.7.0")
        repo = self.repo(idf_yml=idf_yml)
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("espressif/usb", err)
        self.assertIn("1.7.0", err)
        self.assertIn("1.6.0", err)

    def test_non_exact_pin_in_idf_component_fails(self) -> None:
        idf_yml = IDF_COMPONENT_YML.replace("==1.6.0", ">=1.6.0")
        repo = self.repo(idf_yml=idf_yml)
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("espressif/usb", err)

    def test_unresolved_or_license_fails(self) -> None:
        ledger = LEDGER.replace("| firmware | MIT |", "| firmware | MIT OR GPL-2.0-or-later |")
        repo = self.repo(ledger=ledger)
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("OR", err)

    def test_missing_license_text_file_fails(self) -> None:
        texts = {k: v for k, v in TEXTS.items() if k != "MIT"}
        repo = self.repo(texts=texts)
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("LICENSES/MIT.txt", err)

    def test_and_license_expression_uses_expression_format(self) -> None:
        ledger = LEDGER.replace("| firmware | MIT |", "| firmware | MIT AND BSD-3-Clause |")
        repo = self.repo(ledger=ledger)
        bom, errors = sb.build_sbom(repo.root)
        self.assertEqual(errors, [])
        freertos = next(c for c in bom["components"] if c["name"] == "freertos-kernel")
        self.assertEqual(freertos["licenses"], [{"expression": "MIT AND BSD-3-Clause"}])

    def test_nested_idf_component_yaml_mapping_supported(self) -> None:
        idf_yml = """\
dependencies:
  idf:
    version: ">=6.0.3"
  espressif/usb:
    version: "==1.6.0"
  espressif/usb_host_cdc_acm: "==2.4.1"
"""
        repo = self.repo(idf_yml=idf_yml)
        code, out, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 0, err)
        self.assertIn("OK", out)

    def test_hardware_only_and_host_only_excluded(self) -> None:
        repo = self.repo()
        bom, errors = sb.build_sbom(repo.root)
        self.assertEqual(errors, [])
        rendered = sb.render_sbom(bom)
        self.assertNotIn("Unity", rendered)
        self.assertNotIn("KiCad footprint", rendered)
        self.assertNotIn("CC-BY-SA-4.0", rendered)

    def test_no_firmware_rows_fails(self) -> None:
        ledger = """\
## Currently included

| Name | Source | License | Copyright | Used in | Modifications | Obligations | Added in |
|---|---|---|---|---|---|---|---|
| Some footprint | https://gitlab.com/kicad/libraries | CC-BY-SA-4.0 | KiCad | `hardware/lib/third_party/x` | None | Attribution | #200 |

## Release notices

| Component | Version | Scope | License | Copyright | Notice file | Ledger entry |
|---|---|---|---|---|---|---|
| Some footprint | `abc` | hardware | CC-BY-SA-4.0 | KiCad | | Some footprint |
"""
        repo = self.repo(ledger=ledger, idf_yml='dependencies:\n  idf: ">=6.0.3"\n')
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("firmware", err.lower())

    def test_mismatched_multi_package_version_count_fails(self) -> None:
        ledger = LEDGER.replace("| 1.6.0, 2.4.1 |", "| 1.6.0 |")
        repo = self.repo(ledger=ledger)
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("version", err.lower())

    def test_unlisted_currently_included_firmware_row_fails(self) -> None:
        ledger = LEDGER.replace(
            "| Unity |",
            "| Extra lib | https://example.invalid/extra | MIT | Copyright Extra | Firmware binary (`firmware/platform`) | None | MIT | #99 |\n| Unity |",
        )
        repo = self.repo(ledger=ledger)
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("Extra lib", err)

    def test_validate_bom_catches_schema_violations(self) -> None:
        repo = self.repo()
        bom, errors = sb.build_sbom(repo.root)
        self.assertEqual(errors, [])

        bad = json.loads(json.dumps(bom))
        bad["bomFormat"] = "SPDX"
        bad["specVersion"] = "1.4"
        bad["components"][0]["name"] = ""
        bad["components"][1]["bom-ref"] = bad["components"][0]["bom-ref"]
        bad["dependencies"] = []
        v_errors = sb.validate_bom(bad, repo.root)
        self.assertGreaterEqual(len(v_errors), 4)

    def test_license_ref_uses_expression_format(self) -> None:
        ledger = LEDGER.replace("| firmware | MIT |", "| firmware | LicenseRef-Custom |")
        texts = dict(TEXTS)
        texts["LicenseRef-Custom"] = "Custom License\n"
        repo = self.repo(ledger=ledger, texts=texts)
        bom, errors = sb.build_sbom(repo.root)
        self.assertEqual(errors, [])
        freertos = next(c for c in bom["components"] if c["name"] == "freertos-kernel")
        self.assertEqual(freertos["licenses"], [{"expression": "LicenseRef-Custom"}])

    def test_validate_bom_rejects_malformed_license_choices(self) -> None:
        repo = self.repo()
        bom, errors = sb.build_sbom(repo.root)
        self.assertEqual(errors, [])

        # Both "expression" and "license" in one entry
        both = json.loads(json.dumps(bom))
        both["components"][0]["licenses"] = [
            {"expression": "Apache-2.0", "license": {"id": "Apache-2.0"}}
        ]
        self.assertTrue(
            any("both" in e.lower() or "malformed" in e.lower() for e in sb.validate_bom(both, repo.root)),
            sb.validate_bom(both, repo.root),
        )

        # Unexpected key on a license entry
        extra_key = json.loads(json.dumps(bom))
        extra_key["components"][0]["licenses"] = [
            {"license": {"id": "Apache-2.0"}, "unexpected": True}
        ]
        self.assertTrue(sb.validate_bom(extra_key, repo.root))

        # Expression entry alongside another license entry violates CycloneDX 1.5 oneOf
        mixed = json.loads(json.dumps(bom))
        mixed["components"][0]["licenses"] = [
            {"expression": "Apache-2.0 AND MIT"},
            {"license": {"id": "BSD-3-Clause"}},
        ]
        self.assertTrue(
            any("expression" in e.lower() for e in sb.validate_bom(mixed, repo.root)),
            sb.validate_bom(mixed, repo.root),
        )

        # LicenseRef-* under license.id instead of expression
        texts = dict(TEXTS)
        texts["LicenseRef-Custom"] = "Custom\n"
        repo2 = self.repo(texts=texts)
        ref_id = json.loads(json.dumps(bom))
        ref_id["components"][0]["licenses"] = [{"license": {"id": "LicenseRef-Custom"}}]
        self.assertTrue(
            any("LicenseRef-" in e for e in sb.validate_bom(ref_id, repo2.root)),
            sb.validate_bom(ref_id, repo2.root),
        )

    def test_parse_idf_dependencies_empty_block_followed_by_other_mapping(self) -> None:
        yml = (
            "dependencies:\n"
            "other_section:\n"
            '  espressif/fake: "==9.9.9"\n'
        )
        self.assertEqual(sb.parse_idf_dependencies(yml), {})

    def test_purl_percent_encodes_plus_in_version(self) -> None:
        ledger = LEDGER.replace("1.6.0, 2.4.1", "1.6.0+esp.1, 2.4.1")
        idf_yml = IDF_COMPONENT_YML.replace("==1.6.0", "==1.6.0+esp.1")
        repo = self.repo(ledger=ledger, idf_yml=idf_yml)
        bom, errors = sb.build_sbom(repo.root)
        self.assertEqual(errors, [])
        usb = next(c for c in bom["components"] if c["name"] == "espressif/usb")
        self.assertEqual(usb["version"], "1.6.0+esp.1")
        self.assertEqual(usb["purl"], "pkg:generic/espressif/usb@1.6.0%2Besp.1")
        self.assertEqual(usb["bom-ref"], "pkg:generic/espressif/usb@1.6.0%2Besp.1")


class ManagedComponentsTests(RepoTestCase):
    def test_managed_components_passes_and_records_url(self) -> None:
        managed = {
            "espressif__usb/idf_component.yml": (
                'version: "1.6.0"\n'
                "url: https://components.espressif.com/components/espressif/usb\n"
                "repository: https://github.com/espressif/esp-usb.git\n"
            ),
            "espressif__usb_host_cdc_acm/idf_component.yml": (
                'version: "2.4.1"\n'
                "repository: https://github.com/espressif/esp-usb.git\n"
            ),
        }
        repo = self.repo(managed=managed)
        code, out, err = self.run_main(
            "--root", str(repo.root),
            "--managed-components", str(repo.managed_dir),
        )
        self.assertEqual(code, 0, err)
        bom = json.loads(out)
        usb = next(c for c in bom["components"] if c["name"] == "espressif/usb")
        urls = {ref["url"] for ref in usb.get("externalReferences", [])}
        self.assertIn("https://components.espressif.com/components/espressif/usb", urls)
        self.assertIn("https://github.com/espressif/esp-usb.git", urls)

    def test_managed_components_unlisted_component_fails(self) -> None:
        managed = {
            "espressif__usb/idf_component.yml": 'version: "1.6.0"\n',
            "acme__unlisted/idf_component.yml": 'version: "0.1.0"\n',
        }
        repo = self.repo(managed=managed)
        code, _, err = self.run_main(
            "--root", str(repo.root),
            "--managed-components", str(repo.managed_dir),
            "--check",
        )
        self.assertEqual(code, 1)
        self.assertIn("acme/unlisted", err)

    def test_managed_components_version_mismatch_fails(self) -> None:
        managed = {
            "espressif__usb/idf_component.yml": 'version: "1.5.9"\n',
        }
        repo = self.repo(managed=managed)
        code, _, err = self.run_main(
            "--root", str(repo.root),
            "--managed-components", str(repo.managed_dir),
            "--check",
        )
        self.assertEqual(code, 1)
        self.assertIn("espressif/usb", err)
        self.assertIn("1.5.9", err)

    def test_managed_components_missing_version_fails(self) -> None:
        managed = {
            "espressif__usb/idf_component.yml": (
                "url: https://components.espressif.com/components/espressif/usb\n"
            ),
        }
        repo = self.repo(managed=managed)
        code, _, err = self.run_main(
            "--root", str(repo.root),
            "--managed-components", str(repo.managed_dir),
            "--check",
        )
        self.assertEqual(code, 1)
        self.assertIn("espressif/usb", err)
        self.assertIn("version", err.lower())

    def test_managed_components_missing_dir_fails(self) -> None:
        repo = self.repo()
        code, _, err = self.run_main(
            "--root", str(repo.root),
            "--managed-components", str(repo.root / "does-not-exist"),
            "--check",
        )
        self.assertEqual(code, 1)
        self.assertIn("does-not-exist", err)

    def test_managed_components_missing_pinned_dep_fails(self) -> None:
        managed = {
            "espressif__usb/idf_component.yml": 'version: "1.6.0"\n',
        }
        repo = self.repo(managed=managed)
        code, _, err = self.run_main(
            "--root", str(repo.root),
            "--managed-components", str(repo.managed_dir),
            "--check",
        )
        self.assertEqual(code, 1)
        self.assertIn("espressif/usb_host_cdc_acm", err)
        self.assertIn("was not found", err)


class CliTests(RepoTestCase):
    def test_output_writes_utf8_json_and_release_tag(self) -> None:
        repo = self.repo()
        out_path = repo.root / "dist" / "sbom" / "firmware.cdx.json"
        code, _, err = self.run_main(
            "--root", str(repo.root),
            "--release", "fw-v1.2.3",
            "--output", str(out_path),
        )
        self.assertEqual(code, 0, err)
        self.assertTrue(out_path.is_file())
        raw = out_path.read_text(encoding="utf-8")
        self.assertTrue(raw.endswith("\n"))
        bom = json.loads(raw)
        self.assertEqual(bom["metadata"]["component"]["version"], "1.2.3")
        self.assertEqual(bom["bomFormat"], "CycloneDX")
        self.assertEqual(bom["specVersion"], "1.5")

    def test_stdout_when_no_check_and_no_output(self) -> None:
        repo = self.repo()
        code, out, err = self.run_main("--root", str(repo.root))
        self.assertEqual(code, 0, err)
        bom = json.loads(out)
        self.assertEqual(bom["metadata"]["component"]["version"], "0.0.0-dev")

    def test_release_version_normalized_to_semver(self) -> None:
        repo = self.repo()
        cases = [
            ("fw-v1.2.3", "1.2.3"),
            ("v1.2.3", "1.2.3"),
            ("1.2.3", "1.2.3"),
            ("fw-v1.2.3-rc.1", "1.2.3-rc.1"),
            ("v1.2.3-alpha.2+build.9", "1.2.3-alpha.2+build.9"),
            ("dev", "0.0.0-dev"),
        ]
        for raw_release, expected in cases:
            with self.subTest(release=raw_release):
                bom, errors = sb.build_sbom(repo.root, release=raw_release)
                self.assertEqual(errors, [])
                self.assertEqual(bom["metadata"]["component"]["version"], expected)

    def test_timestamp_option_included_and_normalized_to_utc(self) -> None:
        repo = self.repo()
        cases = [
            ("2026-12-22T12:00:00Z", "2026-12-22T12:00:00Z"),
            ("2026-12-22T12:00:00+00:00", "2026-12-22T12:00:00Z"),
            ("2026-12-22T12:00:00-06:00", "2026-12-22T18:00:00Z"),
            ("2026-12-22T22:30:00-06:00", "2026-12-23T04:30:00Z"),
            ("2026-12-22T01:30:00+05:30", "2026-12-21T20:00:00Z"),
        ]
        for raw_ts, expected_utc in cases:
            with self.subTest(timestamp=raw_ts):
                code, out, err = self.run_main("--root", str(repo.root), "--timestamp", raw_ts)
                self.assertEqual(code, 0, err)
                bom = json.loads(out)
                self.assertEqual(bom["metadata"]["timestamp"], expected_utc)

    def test_naive_timestamp_without_timezone_fails(self) -> None:
        repo = self.repo()
        code, _, err = self.run_main(
            "--root", str(repo.root), "--timestamp", "2026-12-22T12:00:00"
        )
        self.assertEqual(code, 1)
        self.assertIn("timestamp", err.lower())

    def test_invalid_timestamp_fails(self) -> None:
        repo = self.repo()
        code, _, err = self.run_main("--root", str(repo.root), "--timestamp", "not-a-timestamp")
        self.assertEqual(code, 1)
        self.assertIn("timestamp", err.lower())

    def test_refuses_to_write_output_when_invalid(self) -> None:
        repo = self.repo(texts={})
        out_path = repo.root / "should-not-exist.json"
        code, _, err = self.run_main(
            "--root", str(repo.root),
            "--output", str(out_path),
        )
        self.assertEqual(code, 1)
        self.assertFalse(out_path.exists())
        self.assertIn("LICENSES/", err)


class MalformedInputTests(RepoTestCase):
    def test_non_utf8_third_party_md_returns_clean_error(self) -> None:
        repo = self.repo(ledger=b"\xff\xfe\x00invalid-utf8")
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("THIRD_PARTY.md", err)

    def test_non_utf8_idf_component_yml_returns_clean_error(self) -> None:
        repo = self.repo(idf_yml=b"\x80\x81\x82bad-utf8")
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("idf_component.yml", err)

    def test_malformed_idf_component_yml_returns_clean_error(self) -> None:
        repo = self.repo(idf_yml="just some random text without dependencies\n")
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("dependencies", err.lower())

    def test_non_utf8_managed_component_manifest_returns_clean_error(self) -> None:
        repo = self.repo(managed={"espressif__usb/idf_component.yml": b"\xff\xfe"})
        code, _, err = self.run_main(
            "--root", str(repo.root),
            "--managed-components", str(repo.managed_dir),
            "--check",
        )
        self.assertEqual(code, 1)
        self.assertIn("idf_component.yml", err)

    def test_missing_third_party_returns_clean_error(self) -> None:
        repo = self.repo(ledger=None)
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("THIRD_PARTY.md", err)

    def test_missing_idf_component_returns_clean_error(self) -> None:
        repo = self.repo(idf_yml=None)
        code, _, err = self.run_main("--root", str(repo.root), "--check")
        self.assertEqual(code, 1)
        self.assertIn("idf_component.yml", err)


class NormalizationTests(RepoTestCase):
    def test_dynamic_version_and_sha_resolution(self) -> None:
        nimble_full = "aaaa1111bbbb2222cccc3333dddd4444eeee5555"
        mbedtls_full = "9999888877776666555544443333222211110000"
        ledger = f"""\
## Currently included

| Name | Source | License | Copyright | Used in | Modifications | Obligations | Added in |
|---|---|---|---|---|---|---|---|
| ESP-IDF | https://github.com/espressif/esp-idf, tag `v6.2.1` | Apache-2.0 | Copyright Espressif | Firmware binary (`firmware/platform/esp-idf`) | None | Apache-2.0 | #14 |
| Bundled SDK | NimBLE `{nimble_full}`, mbedtls `{mbedtls_full}`, tlsf `abcdef12` | Apache-2.0 | Per-component | Firmware binary | None | Notices | #14 |
| esp-usb: `espressif/usb` 1.6.0, `usb_host_cdc_acm` 2.4.1 | https://github.com/espressif/esp-usb | Apache-2.0 | Copyright Espressif | Firmware binary | None | Apache-2.0 | #43 |

## Release notices

| Component | Version | Scope | License | Copyright | Notice file | Ledger entry |
|---|---|---|---|---|---|---|
| ESP-IDF (drivers, bootloader) | v6.2.1 (`1234abcd`) | firmware | Apache-2.0 | Copyright Espressif | | ESP-IDF |
| Apache Mynewt NimBLE (Espressif's esp-nimble) | `aaaa1111` (ESP-IDF v6.2.1 submodule) | firmware | Apache-2.0 | Copyright ASF | | Bundled SDK |
| Mbed TLS / TF-PSA-Crypto (used under Apache-2.0) | espressif/mbedtls `99998888` (ESP-IDF v6.2.1 submodule) | firmware | Apache-2.0 | Copyright Mbed TLS | | Bundled SDK |
| FreeRTOS Kernel (ESP-IDF SMP modified) | V11.1.0 (in ESP-IDF v6.2.1) | firmware | MIT | Copyright Amazon | | Bundled SDK |
| Xtensa header files (ESP32-S3 core configuration) | in ESP-IDF v6.2.1 | firmware | MIT | Copyright Tensilica | | Bundled SDK |
| TLSF heap allocator | espressif/tlsf `abcdef12` (ESP-IDF v6.2.1 submodule) | firmware | BSD-3-Clause | Copyright Matthew Conte | | Bundled SDK |
| Picolibc C library (per-file terms) | 1.9.0 (ESP-IDF v6.2.1 toolchain default) | firmware | BSD-3-Clause | Copyright Keith Packard | | Bundled SDK |
| esp-usb: `espressif/usb`, `usb_host_cdc_acm` | 1.6.0, 2.4.1 | firmware | Apache-2.0 | Copyright Espressif | | esp-usb |
"""
        repo = self.repo(ledger=ledger)
        bom, errors = sb.build_sbom(repo.root)
        self.assertEqual(errors, [])
        by_name = {c["name"]: c for c in bom["components"]}

        self.assertEqual(by_name["esp-idf"]["version"], "v6.2.1")
        self.assertEqual(by_name["esp-idf"]["purl"], "pkg:github/espressif/esp-idf@v6.2.1")
        self.assertEqual(
            by_name["esp-idf"]["cpe"],
            "cpe:2.3:a:espressif:esp-idf:6.2.1:*:*:*:*:*:*:*",
        )
        self.assertEqual(by_name["esp-nimble"]["version"], nimble_full)
        self.assertEqual(
            by_name["esp-nimble"]["purl"], f"pkg:github/espressif/esp-nimble@{nimble_full}"
        )
        self.assertNotIn("cpe", by_name["esp-nimble"])

        self.assertEqual(by_name["mbedtls"]["version"], mbedtls_full)
        self.assertEqual(
            by_name["mbedtls"]["purl"], f"pkg:github/espressif/mbedtls@{mbedtls_full}"
        )
        self.assertNotIn("cpe", by_name["mbedtls"])

        self.assertEqual(by_name["freertos-kernel"]["version"], "11.1.0")
        self.assertEqual(
            by_name["freertos-kernel"]["purl"], "pkg:github/freertos/freertos-kernel@V11.1.0"
        )
        self.assertEqual(
            by_name["freertos-kernel"]["cpe"],
            "cpe:2.3:o:amazon:freertos:11.1.0:*:*:*:*:*:*:*",
        )

        self.assertEqual(by_name["xtensa-headers"]["version"], "v6.2.1")
        self.assertEqual(
            by_name["xtensa-headers"]["purl"],
            "pkg:github/espressif/esp-idf@v6.2.1#components/xtensa",
        )
        self.assertNotIn("cpe", by_name["xtensa-headers"])

        self.assertEqual(by_name["tlsf"]["version"], "abcdef12")
        self.assertEqual(by_name["tlsf"]["purl"], "pkg:github/espressif/tlsf@abcdef12")
        self.assertNotIn("cpe", by_name["tlsf"])

        self.assertEqual(by_name["picolibc"]["version"], "1.9.0")
        self.assertEqual(by_name["picolibc"]["purl"], "pkg:github/picolibc/picolibc@1.9.0")
        self.assertEqual(
            by_name["picolibc"]["cpe"],
            "cpe:2.3:a:picolibc_project:picolibc:1.9.0:*:*:*:*:*:*:*",
        )

    def test_nimble_falls_back_to_short_sha_when_no_full_sha_present(self) -> None:
        ledger = LEDGER.replace(
            "| FreeRTOS Kernel (ESP-IDF SMP modified) | V10.5.1 (in ESP-IDF v6.0.3) |",
            "| Apache Mynewt NimBLE (Espressif's esp-nimble) | `deadbeef` (submodule) | firmware | Apache-2.0 | Copyright ASF | | Components bundled with ESP-IDF v6.0.3 that the image links |\n"
            "| FreeRTOS Kernel (ESP-IDF SMP modified) | V10.5.1 (in ESP-IDF v6.0.3) |",
        )
        repo = self.repo(ledger=ledger)
        bom, errors = sb.build_sbom(repo.root)
        self.assertEqual(errors, [])
        nimble = next(c for c in bom["components"] if c["name"] == "esp-nimble")
        self.assertEqual(nimble["version"], "deadbeef")
        self.assertEqual(nimble["purl"], "pkg:github/espressif/esp-nimble@deadbeef")
        self.assertNotIn("cpe", nimble)

    def test_unknown_third_party_row_falls_back_gracefully(self) -> None:
        ledger = LEDGER.replace(
            "| FreeRTOS Kernel (ESP-IDF SMP modified) | V10.5.1 (in ESP-IDF v6.0.3) |",
            "| Custom DSP Lib (fixed-point helper) | 2.3.4 | firmware | MIT | Copyright DSP Authors | | Components bundled with ESP-IDF v6.0.3 that the image links |\n"
            "| FreeRTOS Kernel (ESP-IDF SMP modified) | V10.5.1 (in ESP-IDF v6.0.3) |",
        )
        repo = self.repo(ledger=ledger)
        bom, errors = sb.build_sbom(repo.root)
        self.assertEqual(errors, [])
        custom = next(c for c in bom["components"] if c["name"] == "Custom DSP Lib")
        self.assertEqual(custom["version"], "2.3.4")
        self.assertNotIn("cpe", custom)
        self.assertNotIn("purl", custom)

    def test_cpe_omitted_when_no_concrete_semver(self) -> None:
        ledger = LEDGER.replace("v6.0.3 (`76f5dedd`)", "`76f5dedd` (unreleased snapshot)")
        repo = self.repo(ledger=ledger)
        bom, errors = sb.build_sbom(repo.root)
        self.assertEqual(errors, [])
        idf = next(c for c in bom["components"] if c["name"] == "esp-idf")
        self.assertNotIn("cpe", idf)

    def test_validate_bom_checks_cpe_format(self) -> None:
        repo = self.repo()
        bom, errors = sb.build_sbom(repo.root)
        self.assertEqual(errors, [])

        for bad_cpe in ("", "cpe:/a:espressif:esp-idf:6.0.3", "cpe:2.3:", 12345):
            with self.subTest(bad_cpe=bad_cpe):
                mutated = json.loads(json.dumps(bom))
                mutated["components"][0]["cpe"] = bad_cpe
                v_errors = sb.validate_bom(mutated, repo.root)
                self.assertTrue(
                    any("cpe" in e.lower() for e in v_errors),
                    f"expected cpe error for {bad_cpe!r}, got {v_errors}",
                )


if __name__ == "__main__":
    unittest.main()
