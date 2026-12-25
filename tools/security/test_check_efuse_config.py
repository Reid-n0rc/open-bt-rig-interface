# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Tests for check_efuse_config.py (run: python3 -m unittest discover -v -s tools/security)."""

from __future__ import annotations

import contextlib
import io
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_efuse_config as guard  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]

VALID_DEV_DEFAULTS = """\
# Development defaults
CONFIG_IDF_TARGET="esp32s3"
CONFIG_BT_ENABLED=y
CONFIG_BT_NIMBLE_ENABLED=y
"""

VALID_PROD_DEFAULTS = """\
CONFIG_SECURE_BOOT=y
CONFIG_SECURE_BOOT_V2_ENABLED=y
CONFIG_SECURE_BOOT_BUILD_SIGNED_BINARIES=n
CONFIG_SECURE_BOOT_INSECURE=n
CONFIG_SECURE_FLASH_ENC_ENABLED=y
CONFIG_SECURE_FLASH_ENCRYPTION_MODE_RELEASE=y
CONFIG_NVS_ENCRYPTION=y
CONFIG_NVS_SEC_KEY_PROTECT_USING_FLASH_ENC=y
CONFIG_SECURE_ENABLE_SECURE_ROM_DL_MODE=y
CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y
CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK=y
CONFIG_PARTITION_TABLE_CUSTOM=y
CONFIG_PARTITION_TABLE_CUSTOM_FILENAME="partitions_production.csv"
CONFIG_PARTITION_TABLE_OFFSET=0x10000
"""

VALID_PARTITIONS = """\
# Name,   Type, SubType, Offset,   Size,   Flags
nvs,      data, nvs,     ,         0x6000,
otadata,  data, ota,     ,         0x2000,
phy_init, data, phy,     ,         0x1000,
nvs_key,  data, nvs_keys,,         0x1000, encrypted
ota_0,    app,  ota_0,   ,         3M,
ota_1,    app,  ota_1,   ,         3M,
"""

VALID_CMAKE = """\
idf_component_register(
    SRCS "main.c" "ble.c"
    INCLUDE_DIRS "."
    REQUIRES rig_app bt nvs_flash esp_timer
)
"""


def make_fake_repo(
    root: Path,
    dev_cfg: str = VALID_DEV_DEFAULTS,
    prod_cfg: str = VALID_PROD_DEFAULTS,
    partitions: str | None = VALID_PARTITIONS,
    cmake: str = VALID_CMAKE,
) -> Path:
    esp_dir = root / "firmware" / "platform" / "esp-idf"
    main_dir = esp_dir / "main"
    main_dir.mkdir(parents=True, exist_ok=True)
    (esp_dir / "sdkconfig.defaults").write_text(dev_cfg, encoding="utf-8")
    (esp_dir / "sdkconfig.production").write_text(prod_cfg, encoding="utf-8")
    if partitions is not None:
        (esp_dir / "partitions_production.csv").write_text(partitions, encoding="utf-8")
    (main_dir / "CMakeLists.txt").write_text(cmake, encoding="utf-8")
    return esp_dir


def make_stub_nm(directory: Path, output: str, exit_code: int = 0, stderr: str = "") -> Path:
    script = directory / "fake_nm.py"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        f"sys.stdout.write({output!r})\n"
        f"sys.stderr.write({stderr!r})\n"
        f"sys.exit({exit_code})\n",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return script


def run_cli(*argv: str) -> tuple[int, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = guard.main(list(argv))
    return rc, out.getvalue(), err.getvalue()


class RealRepoTests(unittest.TestCase):
    def test_real_repo_passes_check_repo(self) -> None:
        rc, out, err = run_cli("--root", str(REPO_ROOT), "--check-repo")
        self.assertEqual(rc, 0, f"Expected pass, got rc={rc}\nstdout:\n{out}\nstderr:\n{err}")

    def test_default_root_resolves_repo_from_subdirectory(self) -> None:
        old_cwd = os.getcwd()
        try:
            os.chdir(REPO_ROOT / "firmware" / "platform" / "esp-idf")
            rc, out, err = run_cli("--check-repo")
        finally:
            os.chdir(old_cwd)
        self.assertEqual(rc, 0, f"Expected pass without --root, got rc={rc}\nstdout:\n{out}\nstderr:\n{err}")


class DevProfileTests(unittest.TestCase):
    def test_every_forbidden_efuse_flag_fails_in_sdkconfig_defaults(self) -> None:
        for flag in guard.DEV_FORBIDDEN_OPTIONS:
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                make_fake_repo(root, dev_cfg=VALID_DEV_DEFAULTS + f"{flag}=y\n")
                rc, out, err = run_cli("--root", str(root), "--check-repo")
                self.assertNotEqual(rc, 0, f"Flag {flag}=y should fail --check-repo")
                self.assertIn(flag, out + err)

    def test_non_empty_value_for_forbidden_flag_fails_in_dev(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_fake_repo(root, dev_cfg=VALID_DEV_DEFAULTS + "CONFIG_SECURE_BOOT=1\n")
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertIn("CONFIG_SECURE_BOOT", out + err)

    def test_explicitly_disabled_efuse_flag_passes_in_dev(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dev_cfg = (
                VALID_DEV_DEFAULTS
                + "CONFIG_SECURE_BOOT=n\n"
                + "# CONFIG_SECURE_FLASH_ENC_ENABLED is not set\n"
            )
            make_fake_repo(root, dev_cfg=dev_cfg)
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertEqual(rc, 0, out + err)

    def test_resolved_dev_sdkconfig_passes_when_all_disabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdkconfig = Path(tmp) / "sdkconfig"
            lines = ['CONFIG_IDF_TARGET="esp32s3"', "CONFIG_BT_ENABLED=y"]
            lines += [f"# {opt} is not set" for opt in guard.DEV_FORBIDDEN_OPTIONS]
            sdkconfig.write_text("\n".join(lines) + "\n", encoding="utf-8")
            rc, out, err = run_cli("--profile", "dev", "--sdkconfig", str(sdkconfig))
            self.assertEqual(rc, 0, out + err)

    def test_every_forbidden_efuse_flag_fails_in_resolved_dev_sdkconfig(self) -> None:
        for flag in guard.DEV_FORBIDDEN_OPTIONS:
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as tmp:
                sdkconfig = Path(tmp) / "sdkconfig"
                sdkconfig.write_text(f"{flag}=y\n", encoding="utf-8")
                rc, out, err = run_cli("--profile", "dev", "--sdkconfig", str(sdkconfig))
                self.assertNotEqual(rc, 0, f"Flag {flag}=y should fail --profile dev")
                self.assertIn(flag, out + err)

    def test_resolved_dev_sdkconfig_allows_verified_esp_idf_v6_capability_symbols(self) -> None:
        resolved = (
            'CONFIG_IDF_TARGET="esp32s3"\n'
            "CONFIG_BT_ENABLED=y\n"
            "CONFIG_SECURE_BOOT_V1_SUPPORTED=y\n"
            "CONFIG_SECURE_BOOT_V2_RSA_SUPPORTED=y\n"
            "CONFIG_SECURE_BOOT_V2_ECC_SUPPORTED=y\n"
            "CONFIG_SECURE_BOOT_V2_PREFERRED=y\n"
            "CONFIG_SECURE_BOOT_IMAGE_DIGEST_LEN=32\n"
            "CONFIG_SECURE_ROM_DL_MODE_ENABLED=y\n"
            "# CONFIG_SECURE_BOOT is not set\n"
            "# CONFIG_SECURE_FLASH_ENC_ENABLED is not set\n"
            "# CONFIG_NVS_ENCRYPTION is not set\n"
            "# CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK is not set\n"
            "# CONFIG_ESP_CRYPTO_FORCE_ECC_CONSTANT_TIME_POINT_MUL is not set\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            sdkconfig = Path(tmp) / "sdkconfig"
            sdkconfig.write_text(resolved, encoding="utf-8")
            rc, out, err = run_cli("--profile", "dev", "--sdkconfig", str(sdkconfig))
            self.assertEqual(rc, 0, out + err)

    def test_sdkconfig_defaults_rejects_even_capability_symbols(self) -> None:
        capability_assignments = (
            ("CONFIG_SECURE_BOOT_V1_SUPPORTED", "y"),
            ("CONFIG_SECURE_BOOT_V2_RSA_SUPPORTED", "y"),
            ("CONFIG_SECURE_BOOT_V2_ECC_SUPPORTED", "y"),
            ("CONFIG_SECURE_BOOT_V2_PREFERRED", "y"),
            ("CONFIG_SECURE_BOOT_IMAGE_DIGEST_LEN", "32"),
            ("CONFIG_SECURE_ROM_DL_MODE_ENABLED", "y"),
        )
        for flag, val in capability_assignments:
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                make_fake_repo(root, dev_cfg=VALID_DEV_DEFAULTS + f"{flag}={val}\n")
                rc, out, err = run_cli("--root", str(root), "--check-repo")
                self.assertNotEqual(
                    rc,
                    0,
                    f"Capability symbol {flag}={val} must be rejected in sdkconfig.defaults",
                )
                self.assertIn(flag, out + err)

    def test_arbitrary_config_secure_options_fail_in_dev_defaults_and_resolved(self) -> None:
        secure_cases = (
            ("CONFIG_SECURE_SIGNED_APPS_NO_SECURE_BOOT", "y"),
            ("CONFIG_SECURE_FLASH_REQUIRE_ALREADY_ENABLED", "y"),
            ("CONFIG_SECURE_BOOT_SIGNING_KEY", '"signing_key.pem"'),
            ("CONFIG_SECURE_FUTURE_EFUSE_OPTION", "y"),
        )
        for flag, val in secure_cases:
            with self.subTest(mode="defaults", flag=flag), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                make_fake_repo(root, dev_cfg=VALID_DEV_DEFAULTS + f"{flag}={val}\n")
                rc, out, err = run_cli("--root", str(root), "--check-repo")
                self.assertNotEqual(rc, 0, f"{flag}={val} should fail in sdkconfig.defaults")
                self.assertIn(flag, out + err)
            with self.subTest(mode="resolved", flag=flag), tempfile.TemporaryDirectory() as tmp:
                sdkconfig = Path(tmp) / "sdkconfig"
                sdkconfig.write_text(f"{flag}={val}\n", encoding="utf-8")
                rc, out, err = run_cli("--profile", "dev", "--sdkconfig", str(sdkconfig))
                self.assertNotEqual(rc, 0, f"{flag}={val} should fail in resolved dev sdkconfig")
                self.assertIn(flag, out + err)

    def test_nvs_sec_prefix_options_fail_in_dev_defaults_and_resolved(self) -> None:
        nvs_sec_cases = (
            ("CONFIG_NVS_SEC_KEY_PROTECT_USING_HMAC", "y"),
            ("CONFIG_NVS_SEC_KEY_PROTECT_USING_FLASH_ENC", "y"),
            ("CONFIG_NVS_SEC_HMAC_EFUSE_KEY_ID", "1"),
            ("CONFIG_NVS_SEC_FUTURE_OPTION", "y"),
        )
        for flag, val in nvs_sec_cases:
            with self.subTest(mode="defaults", flag=flag), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                make_fake_repo(root, dev_cfg=VALID_DEV_DEFAULTS + f"{flag}={val}\n")
                rc, out, err = run_cli("--root", str(root), "--check-repo")
                self.assertNotEqual(rc, 0, f"{flag}={val} should fail in sdkconfig.defaults")
                self.assertIn(flag, out + err)
            with self.subTest(mode="resolved", flag=flag), tempfile.TemporaryDirectory() as tmp:
                sdkconfig = Path(tmp) / "sdkconfig"
                sdkconfig.write_text(f"{flag}={val}\n", encoding="utf-8")
                rc, out, err = run_cli("--profile", "dev", "--sdkconfig", str(sdkconfig))
                self.assertNotEqual(rc, 0, f"{flag}={val} should fail in resolved dev sdkconfig")
                self.assertIn(flag, out + err)

    def test_anti_rollback_nvs_enc_and_ecc_const_time_fail_in_dev(self) -> None:
        extra_forbidden = (
            "CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK",
            "CONFIG_NVS_ENCRYPTION",
            "CONFIG_ESP_CRYPTO_FORCE_ECC_CONSTANT_TIME_POINT_MUL",
        )
        for flag in extra_forbidden:
            with self.subTest(mode="defaults", flag=flag), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                make_fake_repo(root, dev_cfg=VALID_DEV_DEFAULTS + f"{flag}=y\n")
                rc, out, err = run_cli("--root", str(root), "--check-repo")
                self.assertNotEqual(rc, 0, f"{flag}=y should fail in sdkconfig.defaults")
                self.assertIn(flag, out + err)
            with self.subTest(mode="resolved", flag=flag), tempfile.TemporaryDirectory() as tmp:
                sdkconfig = Path(tmp) / "sdkconfig"
                sdkconfig.write_text(f"{flag}=y\n", encoding="utf-8")
                rc, out, err = run_cli("--profile", "dev", "--sdkconfig", str(sdkconfig))
                self.assertNotEqual(rc, 0, f"{flag}=y should fail in resolved dev sdkconfig")
                self.assertIn(flag, out + err)

    def test_check_dev_config_allow_capability_symbols_kwarg(self) -> None:
        cfg = {
            "CONFIG_SECURE_BOOT_V2_RSA_SUPPORTED": "y",
            "CONFIG_SECURE_ROM_DL_MODE_ENABLED": "y",
            "CONFIG_SECURE_BOOT_IMAGE_DIGEST_LEN": "32",
        }
        self.assertEqual(guard.check_dev_config(cfg, Path("sdkconfig")), [])
        self.assertEqual(
            guard.check_dev_config(cfg, Path("sdkconfig"), allow_capability_symbols=True),
            [],
        )
        errs = guard.check_dev_config(
            cfg, Path("sdkconfig.defaults"), allow_capability_symbols=False
        )
        self.assertEqual(len(errs), 3)


class ProductionProfileTests(unittest.TestCase):
    def test_every_missing_required_flag_fails_in_sdkconfig_production(self) -> None:
        for flag in guard.PROD_REQUIRED_OPTIONS:
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                filtered = "\n".join(
                    line for line in VALID_PROD_DEFAULTS.splitlines()
                    if not line.startswith(f"{flag}=")
                ) + "\n"
                make_fake_repo(root, prod_cfg=filtered)
                rc, out, err = run_cli("--root", str(root), "--check-repo")
                self.assertNotEqual(rc, 0, f"Missing {flag} should fail --check-repo")
                self.assertIn(flag, out + err)

    def test_every_forbidden_insecure_flag_fails_in_sdkconfig_production(self) -> None:
        for flag in guard.PROD_FORBIDDEN_OPTIONS:
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                make_fake_repo(root, prod_cfg=VALID_PROD_DEFAULTS + f"{flag}=y\n")
                rc, out, err = run_cli("--root", str(root), "--check-repo")
                self.assertNotEqual(rc, 0, f"Insecure flag {flag}=y should fail --check-repo")
                self.assertIn(flag, out + err)

    def test_committed_signing_key_fails_in_sdkconfig_production(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            esp_dir = make_fake_repo(
                root,
                prod_cfg=VALID_PROD_DEFAULTS
                + 'CONFIG_SECURE_BOOT_SIGNING_KEY="signing_key.pem"\n',
            )
            (esp_dir / "signing_key.pem").write_text("PRIVATE KEY", encoding="utf-8")
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertIn("CONFIG_SECURE_BOOT_SIGNING_KEY", out + err)

    def test_nvs_sec_key_flash_enc_required_in_production(self) -> None:
        self.assertEqual(
            guard.PROD_REQUIRED_OPTIONS.get("CONFIG_NVS_SEC_KEY_PROTECT_USING_FLASH_ENC"),
            "y",
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            filtered = "\n".join(
                line for line in VALID_PROD_DEFAULTS.splitlines()
                if not line.startswith("CONFIG_NVS_SEC_KEY_PROTECT_USING_FLASH_ENC=")
            ) + "\n"
            make_fake_repo(root, prod_cfg=filtered)
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertIn("CONFIG_NVS_SEC_KEY_PROTECT_USING_FLASH_ENC", out + err)

    def test_production_hardening_options_are_forbidden(self) -> None:
        hardening_flags = (
            "CONFIG_SECURE_BOOT_V2_ALLOW_EFUSE_RD_DIS",
            "CONFIG_SECURE_FLASH_SKIP_WRITE_PROTECTION_CACHE",
            "CONFIG_EFUSE_VIRTUAL",
        )
        for flag in hardening_flags:
            self.assertIn(flag, guard.PROD_FORBIDDEN_OPTIONS)

    def test_resolved_production_sdkconfig_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdkconfig = Path(tmp) / "sdkconfig"
            resolved = (
                "CONFIG_SECURE_BOOT=y\n"
                "CONFIG_SECURE_BOOT_V2_ENABLED=y\n"
                "# CONFIG_SECURE_BOOT_BUILD_SIGNED_BINARIES is not set\n"
                "# CONFIG_SECURE_BOOT_INSECURE is not set\n"
                "CONFIG_SECURE_FLASH_ENC_ENABLED=y\n"
                "CONFIG_SECURE_FLASH_ENCRYPTION_MODE_RELEASE=y\n"
                "CONFIG_NVS_ENCRYPTION=y\n"
                "CONFIG_NVS_SEC_KEY_PROTECT_USING_FLASH_ENC=y\n"
                "CONFIG_SECURE_ENABLE_SECURE_ROM_DL_MODE=y\n"
                "CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y\n"
                "CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK=y\n"
                "CONFIG_PARTITION_TABLE_CUSTOM=y\n"
                'CONFIG_PARTITION_TABLE_CUSTOM_FILENAME="partitions_production.csv"\n'
            )
            sdkconfig.write_text(resolved, encoding="utf-8")
            rc, out, err = run_cli("--profile", "production", "--sdkconfig", str(sdkconfig))
            self.assertEqual(rc, 0, out + err)

    def test_every_missing_required_enabled_flag_fails_in_resolved_production(self) -> None:
        required_y = [k for k, v in guard.PROD_REQUIRED_OPTIONS.items() if v == "y"]
        base_lines = [f"{k}=y" for k in required_y] + [
            "# CONFIG_SECURE_BOOT_BUILD_SIGNED_BINARIES is not set",
            "# CONFIG_SECURE_BOOT_INSECURE is not set",
        ]
        for flag in required_y:
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as tmp:
                sdkconfig = Path(tmp) / "sdkconfig"
                lines = [
                    f"# {flag} is not set" if line == f"{flag}=y" else line
                    for line in base_lines
                ]
                sdkconfig.write_text("\n".join(lines) + "\n", encoding="utf-8")
                rc, out, err = run_cli("--profile", "production", "--sdkconfig", str(sdkconfig))
                self.assertNotEqual(rc, 0, f"Disabled {flag} should fail --profile production")
                self.assertIn(flag, out + err)

    def test_every_forbidden_insecure_flag_fails_in_resolved_production(self) -> None:
        base_lines = [
            f"{k}=y" for k, v in guard.PROD_REQUIRED_OPTIONS.items() if v == "y"
        ]
        for flag in guard.PROD_FORBIDDEN_OPTIONS:
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as tmp:
                sdkconfig = Path(tmp) / "sdkconfig"
                sdkconfig.write_text("\n".join(base_lines + [f"{flag}=y"]) + "\n", encoding="utf-8")
                rc, out, err = run_cli("--profile", "production", "--sdkconfig", str(sdkconfig))
                self.assertNotEqual(rc, 0, f"Enabled {flag} should fail --profile production")
                self.assertIn(flag, out + err)


class PartitionTableTests(unittest.TestCase):
    def test_missing_partition_file_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_fake_repo(root, partitions=None)
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertIn("partitions_production.csv", out + err)

    def test_missing_nvs_keys_fails(self) -> None:
        partitions = """\
nvs,      data, nvs,     ,         0x6000,
otadata,  data, ota,     ,         0x2000,
ota_0,    app,  ota_0,   ,         3M,
ota_1,    app,  ota_1,   ,         3M,
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_fake_repo(root, partitions=partitions)
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertIn("nvs_keys", out + err)

    def test_unencrypted_nvs_keys_fails(self) -> None:
        partitions = """\
nvs,      data, nvs,     ,         0x6000,
otadata,  data, ota,     ,         0x2000,
nvs_key,  data, nvs_keys,,         0x1000,
ota_0,    app,  ota_0,   ,         3M,
ota_1,    app,  ota_1,   ,         3M,
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_fake_repo(root, partitions=partitions)
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertIn("encrypted", out + err)

    def test_factory_partition_present_fails(self) -> None:
        partitions = VALID_PARTITIONS + "factory,  app,  factory, ,         1M,\n"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_fake_repo(root, partitions=partitions)
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertIn("factory", out + err)

    def test_missing_ota_0_fails(self) -> None:
        partitions = """\
nvs,      data, nvs,     ,         0x6000,
otadata,  data, ota,     ,         0x2000,
nvs_key,  data, nvs_keys,,         0x1000, encrypted
ota_1,    app,  ota_1,   ,         3M,
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_fake_repo(root, partitions=partitions)
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertIn("ota_0", out + err)

    def test_missing_ota_1_fails(self) -> None:
        partitions = """\
nvs,      data, nvs,     ,         0x6000,
otadata,  data, ota,     ,         0x2000,
nvs_key,  data, nvs_keys,,         0x1000, encrypted
ota_0,    app,  ota_0,   ,         3M,
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_fake_repo(root, partitions=partitions)
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertIn("ota_1", out + err)

    def test_missing_otadata_fails(self) -> None:
        partitions = """\
nvs,      data, nvs,     ,         0x6000,
phy_init, data, phy,     ,         0x1000,
nvs_key,  data, nvs_keys,,         0x1000, encrypted
ota_0,    app,  ota_0,   ,         3M,
ota_1,    app,  ota_1,   ,         3M,
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_fake_repo(root, partitions=partitions)
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertIn("ota", (out + err).lower())


class WifiGuardTests(unittest.TestCase):
    def test_cmake_requires_esp_wifi_fails(self) -> None:
        cmake = """\
idf_component_register(
    SRCS "main.c"
    REQUIRES rig_app bt esp_wifi nvs_flash
)
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_fake_repo(root, cmake=cmake)
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertIn("esp_wifi", out + err)

    def test_cmake_priv_requires_esp_wifi_fails(self) -> None:
        cmake = """\
idf_component_register(
    SRCS "main.c"
    REQUIRES rig_app bt
    PRIV_REQUIRES "esp_wifi"
)
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_fake_repo(root, cmake=cmake)
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertIn("esp_wifi", out + err)

    def test_cmake_comment_mentioning_esp_wifi_passes(self) -> None:
        cmake = """\
# esp_wifi must never be listed in REQUIRES
idf_component_register(
    SRCS "main.c"
    REQUIRES rig_app bt nvs_flash
)
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_fake_repo(root, cmake=cmake)
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertEqual(rc, 0, out + err)

    def test_elf_with_clean_ble_symbols_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            elf = tmp_path / "rig_interface.elf"
            elf.write_bytes(b"\x7fELF")
            nm_out = (
                "42000100 T app_main\n"
                "42000200 T ble_hs_init\n"
                "42000300 T esp_bt_controller_init\n"
            )
            fake_nm = make_stub_nm(tmp_path, nm_out)
            rc, out, err = run_cli("--elf", str(elf), "--nm", str(fake_nm))
            self.assertEqual(rc, 0, out + err)

    def test_elf_with_forbidden_wifi_symbols_fails(self) -> None:
        for sym in ("esp_wifi_init", "esp_wifi_start", "esp_wifi_set_mode", "esp_wifi_init_internal"):
            with self.subTest(sym=sym), tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                elf = tmp_path / "rig_interface.elf"
                elf.write_bytes(b"\x7fELF")
                nm_out = f"42000100 T app_main\n42000200 T {sym}\n"
                fake_nm = make_stub_nm(tmp_path, nm_out)
                rc, out, err = run_cli("--elf", str(elf), "--nm", str(fake_nm))
                self.assertNotEqual(rc, 0, f"ELF with {sym} should fail")
                self.assertIn(sym, out + err)

    def test_elf_check_fails_cleanly_when_nm_returns_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            elf = tmp_path / "rig_interface.elf"
            elf.write_bytes(b"corrupt")
            fake_nm = make_stub_nm(tmp_path, "", exit_code=1, stderr="file format not recognized\n")
            rc, out, err = run_cli("--elf", str(elf), "--nm", str(fake_nm))
            self.assertNotEqual(rc, 0)
            self.assertIn("nm", (out + err).lower())

    def test_elf_check_fails_cleanly_when_nm_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            elf = tmp_path / "rig_interface.elf"
            elf.write_bytes(b"\x7fELF")
            rc, out, err = run_cli("--elf", str(elf), "--nm", str(tmp_path / "no-such-nm"))
            self.assertNotEqual(rc, 0)
            self.assertNotIn("Traceback", out + err)

    def test_elf_check_fails_cleanly_when_elf_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_nm = make_stub_nm(tmp_path, "")
            rc, out, err = run_cli("--elf", str(tmp_path / "missing.elf"), "--nm", str(fake_nm))
            self.assertNotEqual(rc, 0)
            self.assertNotIn("Traceback", out + err)


class ErrorHandlingTests(unittest.TestCase):
    def test_non_utf8_sdkconfig_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "sdkconfig"
            bad.write_bytes(b"\xff\xfe\x00\x80")
            rc, out, err = run_cli("--profile", "dev", "--sdkconfig", str(bad))
            self.assertNotEqual(rc, 0)
            self.assertNotIn("Traceback", out + err)

    def test_missing_sdkconfig_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rc, out, err = run_cli("--profile", "dev", "--sdkconfig", str(Path(tmp) / "nope"))
            self.assertNotEqual(rc, 0)
            self.assertNotIn("Traceback", out + err)

    def test_missing_repo_files_fail_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rc, out, err = run_cli("--root", tmp, "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertNotIn("Traceback", out + err)

    def test_non_utf8_repo_file_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            esp_dir = make_fake_repo(root)
            (esp_dir / "partitions_production.csv").write_bytes(b"\xff\xfe\x80")
            rc, out, err = run_cli("--root", str(root), "--check-repo")
            self.assertNotEqual(rc, 0)
            self.assertNotIn("Traceback", out + err)

    def test_no_mode_selected_fails_cleanly(self) -> None:
        rc, out, err = run_cli()
        self.assertNotEqual(rc, 0)
        self.assertNotIn("Traceback", out + err)

    def test_profile_without_sdkconfig_fails_cleanly(self) -> None:
        rc, out, err = run_cli("--profile", "dev")
        self.assertNotEqual(rc, 0)
        self.assertNotIn("Traceback", out + err)

    def test_sdkconfig_without_profile_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdkconfig = Path(tmp) / "sdkconfig"
            sdkconfig.write_text("CONFIG_BT_ENABLED=y\n", encoding="utf-8")
            rc, out, err = run_cli("--sdkconfig", str(sdkconfig))
            self.assertNotEqual(rc, 0)
            self.assertNotIn("Traceback", out + err)

    def test_combined_profile_and_elf_passes_and_catches_wifi(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            sdkconfig = tmp_path / "sdkconfig"
            sdkconfig.write_text("# CONFIG_SECURE_BOOT is not set\n", encoding="utf-8")
            elf = tmp_path / "rig_interface.elf"
            elf.write_bytes(b"\x7fELF")

            clean_nm = make_stub_nm(tmp_path, "42000100 T app_main\n42000200 T ble_hs_init\n")
            rc, out, err = run_cli(
                "--profile", "dev", "--sdkconfig", str(sdkconfig),
                "--elf", str(elf), "--nm", str(clean_nm),
            )
            self.assertEqual(rc, 0, out + err)

            wifi_nm = make_stub_nm(tmp_path, "42000100 T app_main\n42000200 T esp_wifi_start\n")
            rc, out, err = run_cli(
                "--profile", "dev", "--sdkconfig", str(sdkconfig),
                "--elf", str(elf), "--nm", str(wifi_nm),
            )
            self.assertNotEqual(rc, 0)
            self.assertIn("esp_wifi_start", out + err)


if __name__ == "__main__":
    unittest.main()
