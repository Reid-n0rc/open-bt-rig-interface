#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""eFuse production-profile and Wi-Fi build guard (ADR-0014 §5, REQ-FW-006/-008/-009, REQ-REG-016).

Two complementary modes:
  --check-repo
      Fast static check (no ESP-IDF toolchain required):
      1. Ensures firmware/platform/esp-idf/sdkconfig.defaults enables no
         eFuse-burning or production-lock options.
      2. Ensures firmware/platform/esp-idf/sdkconfig.production enables all
         required ADR-0014 §5 production options, disables insecure overrides,
         references no committed signing key, and points to a valid production
         partition table (encrypted nvs_keys, otadata, ota_0, ota_1, no factory).
      3. Ensures firmware/platform/esp-idf/main/CMakeLists.txt does not list
         esp_wifi in REQUIRES or PRIV_REQUIRES.

  --profile dev|production --sdkconfig PATH [--elf PATH] [--nm NM_BIN]
      Post-build verification on a resolved ESP-IDF build/sdkconfig and
      optional firmware ELF binary (checks that forbidden Wi-Fi symbols are
      not linked into the image).
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ESP_IDF_REL = Path("firmware") / "platform" / "esp-idf"

DEV_FORBIDDEN_OPTIONS: tuple[str, ...] = (
    "CONFIG_SECURE_BOOT",
    "CONFIG_SECURE_BOOT_V1_ENABLED",
    "CONFIG_SECURE_BOOT_V2_ENABLED",
    "CONFIG_SECURE_FLASH_ENC_ENABLED",
    "CONFIG_SECURE_FLASH_ENCRYPTION_MODE_RELEASE",
    "CONFIG_SECURE_FLASH_ENCRYPTION_MODE_DEVELOPMENT",
    "CONFIG_SECURE_DISABLE_ROM_DL_MODE",
    "CONFIG_SECURE_ENABLE_SECURE_ROM_DL_MODE",
    "CONFIG_NVS_ENCRYPTION",
    "CONFIG_NVS_SEC_KEY_PROTECT_USING_HMAC",
    "CONFIG_NVS_SEC_KEY_PROTECT_USING_FLASH_ENC",
    "CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK",
    "CONFIG_ESP_CRYPTO_FORCE_ECC_CONSTANT_TIME_POINT_MUL",
)

DEV_FORBIDDEN_PREFIXES: tuple[str, ...] = (
    "CONFIG_SECURE_",
    "CONFIG_NVS_SEC_",
)

DEV_FORBIDDEN_EXACT_OPTIONS: frozenset[str] = frozenset(
    {
        "CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK",
        "CONFIG_NVS_ENCRYPTION",
        "CONFIG_ESP_CRYPTO_FORCE_ECC_CONSTANT_TIME_POINT_MUL",
    }
)

# Verified ESP-IDF v6.0.3 read-only SoC capability/constant symbols present in a
# resolved esp32s3 development sdkconfig. Disallowed in sdkconfig.defaults.
DEV_ALLOWED_CAPABILITY_SYMBOLS: frozenset[str] = frozenset(
    {
        "CONFIG_SECURE_BOOT_V1_SUPPORTED",
        "CONFIG_SECURE_BOOT_V2_RSA_SUPPORTED",
        "CONFIG_SECURE_BOOT_V2_ECC_SUPPORTED",
        "CONFIG_SECURE_BOOT_V2_PREFERRED",
        "CONFIG_SECURE_BOOT_IMAGE_DIGEST_LEN",
        "CONFIG_SECURE_ROM_DL_MODE_ENABLED",
    }
)

PROD_REQUIRED_OPTIONS: dict[str, str] = {
    "CONFIG_SECURE_BOOT": "y",
    "CONFIG_SECURE_BOOT_V2_ENABLED": "y",
    "CONFIG_SECURE_BOOT_BUILD_SIGNED_BINARIES": "n",
    "CONFIG_SECURE_BOOT_INSECURE": "n",
    "CONFIG_SECURE_FLASH_ENC_ENABLED": "y",
    "CONFIG_SECURE_FLASH_ENCRYPTION_MODE_RELEASE": "y",
    "CONFIG_NVS_ENCRYPTION": "y",
    "CONFIG_NVS_SEC_KEY_PROTECT_USING_FLASH_ENC": "y",
    "CONFIG_SECURE_ENABLE_SECURE_ROM_DL_MODE": "y",
    "CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE": "y",
    "CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK": "y",
    "CONFIG_PARTITION_TABLE_CUSTOM": "y",
}

PROD_FORBIDDEN_OPTIONS: tuple[str, ...] = (
    "CONFIG_SECURE_BOOT_INSECURE",
    "CONFIG_SECURE_BOOT_ALLOW_JTAG",
    "CONFIG_SECURE_BOOT_ALLOW_ROM_BASIC",
    "CONFIG_SECURE_BOOT_ALLOW_UNUSED_DIGEST_SLOTS",
    "CONFIG_SECURE_BOOT_V2_ALLOW_EFUSE_RD_DIS",
    "CONFIG_SECURE_FLASH_ENCRYPTION_MODE_DEVELOPMENT",
    "CONFIG_SECURE_FLASH_SKIP_WRITE_PROTECTION_CACHE",
    "CONFIG_SECURE_INSECURE_ALLOW_DL_MODE",
    "CONFIG_SECURE_BOOT_BUILD_SIGNED_BINARIES",
    "CONFIG_EFUSE_VIRTUAL",
)

FORBIDDEN_WIFI_SYMBOLS: tuple[str, ...] = (
    "esp_wifi_init",
    "esp_wifi_start",
    "esp_wifi_set_mode",
    "esp_wifi_init_internal",
)

_CMAKE_COMPONENT_KEYWORDS: frozenset[str] = frozenset(
    {
        "SRCS",
        "SRC_DIRS",
        "EXCLUDE_SRCS",
        "INCLUDE_DIRS",
        "PRIV_INCLUDE_DIRS",
        "LDFRAGMENTS",
        "REQUIRES",
        "PRIV_REQUIRES",
        "REQUIRED_IDF_TARGETS",
        "EMBED_FILES",
        "EMBED_TXTFILES",
        "KCONFIG",
        "KCONFIG_PROJBUILD",
        "WHOLE_ARCHIVE",
    }
)

_NOT_SET_RE = re.compile(r"^#\s*(CONFIG_[A-Za-z0-9_]+)\s+is not set\s*$")
_ASSIGN_RE = re.compile(r"^(CONFIG_[A-Za-z0-9_]+)\s*=\s*(.*)$")


def read_text_safe(path: Path) -> tuple[str | None, str | None]:
    """Read a UTF-8 text file, returning (content, error_message)."""
    try:
        return path.read_text(encoding="utf-8"), None
    except FileNotFoundError:
        return None, f"missing file: {path}"
    except UnicodeDecodeError as exc:
        return None, f"non-UTF-8 file {path}: {exc}"
    except OSError as exc:
        return None, f"cannot read {path}: {exc}"


def _parse_sdkconfig_value(raw: str) -> str:
    raw = raw.strip()
    if not raw:
        return ""
    if raw.startswith('"'):
        # Extract quoted string value, handling escaped quotes.
        chars: list[str] = []
        escaped = False
        for ch in raw[1:]:
            if escaped:
                chars.append(ch)
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                break
            else:
                chars.append(ch)
        return "".join(chars)
    # Strip trailing inline comment on unquoted values.
    if "#" in raw:
        raw = raw.split("#", 1)[0].strip()
    return raw


def parse_sdkconfig(text: str) -> dict[str, str]:
    """Parse an ESP-IDF sdkconfig or sdkconfig.defaults file into {CONFIG_X: value}.

    `# CONFIG_X is not set` is recorded as `"n"`. Last assignment wins.
    """
    config: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        m_not_set = _NOT_SET_RE.match(stripped)
        if m_not_set:
            config[m_not_set.group(1)] = "n"
            continue
        if stripped.startswith("#"):
            continue
        m_assign = _ASSIGN_RE.match(stripped)
        if m_assign:
            key, raw_val = m_assign.group(1), m_assign.group(2)
            config[key] = _parse_sdkconfig_value(raw_val)
    return config


def is_enabled(value: str | None) -> bool:
    """Return True if a Kconfig value represents an enabled / non-empty active setting."""
    if value is None:
        return False
    return value.strip().lower() not in ("", "n", "0")


def check_dev_config(
    config: dict[str, str],
    source: Path,
    *,
    allow_capability_symbols: bool = True,
) -> list[str]:
    """Fail if any eFuse-burning / production-lock option is enabled in a dev config."""
    errors: list[str] = []
    for opt in sorted(config):
        val = config[opt]
        if not is_enabled(val):
            continue
        is_forbidden = (
            opt in DEV_FORBIDDEN_EXACT_OPTIONS
            or any(opt.startswith(prefix) for prefix in DEV_FORBIDDEN_PREFIXES)
        )
        if not is_forbidden:
            continue
        if allow_capability_symbols and opt in DEV_ALLOWED_CAPABILITY_SYMBOLS:
            continue
        errors.append(
            f"{source}: forbidden eFuse/production option enabled in development profile: "
            f"{opt}={val!r}"
        )
    return errors


def check_prod_config(
    config: dict[str, str],
    source: Path,
    *,
    require_explicit_disabled: bool,
    repo_root: Path | None = None,
    esp_idf_dir: Path | None = None,
) -> list[str]:
    """Validate production security options in sdkconfig.production or resolved sdkconfig."""
    errors: list[str] = []
    for opt, expected in PROD_REQUIRED_OPTIONS.items():
        actual = config.get(opt)
        if expected == "y":
            if actual != "y":
                errors.append(
                    f"{source}: required production option not enabled: "
                    f"{opt} (expected 'y', got {actual!r})"
                )
        elif expected == "n":
            if is_enabled(actual):
                if opt not in PROD_FORBIDDEN_OPTIONS:
                    errors.append(
                        f"{source}: required production option must be disabled: "
                        f"{opt} (got {actual!r})"
                    )
            elif require_explicit_disabled and actual != "n":
                errors.append(
                    f"{source}: required production option must be explicitly disabled: "
                    f"{opt}=n (got {actual!r})"
                )

    for opt in PROD_FORBIDDEN_OPTIONS:
        val = config.get(opt)
        if is_enabled(val):
            errors.append(
                f"{source}: forbidden insecure production option enabled: {opt}={val!r}"
            )

    key_val = config.get("CONFIG_SECURE_BOOT_SIGNING_KEY", "").strip()
    if key_val and repo_root is not None:
        resolved_root = repo_root.resolve()
        candidates: list[Path] = []
        key_path = Path(key_val)
        if key_path.is_absolute():
            candidates.append(key_path)
        else:
            if esp_idf_dir is not None:
                candidates.append(esp_idf_dir / key_path)
            candidates.append(repo_root / key_path)
        for cand in candidates:
            try:
                resolved_cand = cand.resolve()
            except OSError:
                continue
            if resolved_cand.exists() and (
                resolved_cand == resolved_root or resolved_root in resolved_cand.parents
            ):
                errors.append(
                    f"{source}: CONFIG_SECURE_BOOT_SIGNING_KEY points to a file inside the "
                    f"repository ({cand}); never commit Secure Boot signing keys"
                )
                break

    return errors


def check_partition_table(csv_path: Path) -> list[str]:
    """Verify production partition table has encrypted nvs_keys, otadata, ota_0, ota_1, and no factory."""
    text, read_err = read_text_safe(csv_path)
    if read_err is not None:
        return [read_err]
    assert text is not None

    errors: list[str] = []
    has_nvs_keys = False
    nvs_keys_encrypted = False
    has_otadata = False
    has_ota_0 = False
    has_ota_1 = False
    has_factory = False

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        fields = [f.strip() for f in line.split(",")]
        if len(fields) < 5:
            errors.append(f"{csv_path}:{lineno}: malformed partition entry: {raw_line!r}")
            continue
        ptype = fields[1].lower()
        subtype = fields[2].lower()
        flags_raw = fields[5].lower() if len(fields) >= 6 else ""
        flags = {tok for tok in re.split(r"[:;\s]+", flags_raw) if tok}

        if ptype == "data" and subtype == "nvs_keys":
            has_nvs_keys = True
            if "encrypted" in flags:
                nvs_keys_encrypted = True
        elif ptype == "data" and subtype == "ota":
            has_otadata = True
        elif ptype == "app" and subtype == "ota_0":
            has_ota_0 = True
        elif ptype == "app" and subtype == "ota_1":
            has_ota_1 = True
        elif ptype == "app" and subtype == "factory":
            has_factory = True

    if not has_nvs_keys:
        errors.append(f"{csv_path}: missing required 'data, nvs_keys' partition for NVS encryption")
    elif not nvs_keys_encrypted:
        errors.append(f"{csv_path}: 'nvs_keys' partition must carry the 'encrypted' flag")
    if not has_otadata:
        errors.append(f"{csv_path}: missing required 'data, ota' (otadata) partition for OTA rollback")
    if not has_ota_0:
        errors.append(f"{csv_path}: missing required 'app, ota_0' partition")
    if not has_ota_1:
        errors.append(f"{csv_path}: missing required 'app, ota_1' partition")
    if has_factory:
        errors.append(
            f"{csv_path}: contains an 'app, factory' partition, which breaks "
            "CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK"
        )
    return errors


def check_cmake_no_wifi(cmake_path: Path) -> list[str]:
    """Static Wi-Fi guard: fail if esp_wifi is listed in REQUIRES / PRIV_REQUIRES."""
    text, read_err = read_text_safe(cmake_path)
    if read_err is not None:
        return [read_err]
    assert text is not None

    # Strip CMake line comments.
    uncommented = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    errors: list[str] = []

    for match in re.finditer(r"\bidf_component_register\s*\((.*?)\)", uncommented, flags=re.DOTALL):
        body = match.group(1)
        tokens = re.findall(r'"[^"]*"|\S+', body)
        section: str | None = None
        for tok in tokens:
            cleaned = tok.strip('"')
            if cleaned in _CMAKE_COMPONENT_KEYWORDS:
                section = cleaned
                continue
            if section in ("REQUIRES", "PRIV_REQUIRES") and cleaned == "esp_wifi":
                errors.append(
                    f"{cmake_path}: forbidden component 'esp_wifi' listed in {section} "
                    "(REQ-REG-016)"
                )
    return errors


def check_repo(root: Path) -> list[str]:
    """Run all static repository checks without needing an ESP-IDF toolchain."""
    errors: list[str] = []
    esp_dir = root / ESP_IDF_REL

    dev_path = esp_dir / "sdkconfig.defaults"
    dev_text, err = read_text_safe(dev_path)
    if err is not None:
        errors.append(err)
    else:
        assert dev_text is not None
        errors.extend(
            check_dev_config(
                parse_sdkconfig(dev_text),
                dev_path,
                allow_capability_symbols=False,
            )
        )

    prod_path = esp_dir / "sdkconfig.production"
    prod_text, err = read_text_safe(prod_path)
    if err is not None:
        errors.append(err)
    else:
        assert prod_text is not None
        prod_cfg = parse_sdkconfig(prod_text)
        errors.extend(
            check_prod_config(
                prod_cfg,
                prod_path,
                require_explicit_disabled=True,
                repo_root=root,
                esp_idf_dir=esp_dir,
            )
        )
        part_name = prod_cfg.get("CONFIG_PARTITION_TABLE_CUSTOM_FILENAME", "").strip()
        if not part_name:
            errors.append(
                f"{prod_path}: missing required CONFIG_PARTITION_TABLE_CUSTOM_FILENAME"
            )
        else:
            errors.extend(check_partition_table(esp_dir / part_name))

    cmake_path = esp_dir / "main" / "CMakeLists.txt"
    errors.extend(check_cmake_no_wifi(cmake_path))

    return errors


def check_resolved_sdkconfig(profile: str, sdkconfig_path: Path, repo_root: Path) -> list[str]:
    """Check a generated build/sdkconfig against the dev or production profile rules."""
    text, err = read_text_safe(sdkconfig_path)
    if err is not None:
        return [err]
    assert text is not None
    cfg = parse_sdkconfig(text)
    if profile == "dev":
        return check_dev_config(cfg, sdkconfig_path, allow_capability_symbols=True)
    if profile == "production":
        return check_prod_config(
            cfg,
            sdkconfig_path,
            require_explicit_disabled=False,
            repo_root=repo_root,
            esp_idf_dir=repo_root / ESP_IDF_REL,
        )
    return [f"unknown profile: {profile!r}"]


def _resolve_nm_binary(nm_arg: str | None) -> str:
    if nm_arg:
        return nm_arg
    for candidate in ("xtensa-esp32s3-elf-nm", "nm"):
        found = shutil.which(candidate)
        if found:
            return found
    return "xtensa-esp32s3-elf-nm"


def check_elf_no_wifi(elf_path: Path, nm_bin: str | None) -> list[str]:
    """Check a built firmware ELF with nm to verify no forbidden Wi-Fi symbols are linked."""
    if not elf_path.is_file():
        return [f"ELF binary not found: {elf_path}"]

    tool = _resolve_nm_binary(nm_bin)
    try:
        proc = subprocess.run(
            [tool, "-g", "--defined-only", str(elf_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as exc:
        return [f"failed to run nm binary {tool!r}: {exc}"]

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        msg = f"nm command {tool!r} failed (exit {proc.returncode}) on {elf_path}"
        if detail:
            msg += f": {detail}"
        return [msg]

    defined_symbols: set[str] = set()
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            sym_type = parts[-2]
            sym_name = parts[-1]
            if len(sym_type) == 1 and sym_type not in ("U", "u"):
                defined_symbols.add(sym_name)

    found = [sym for sym in FORBIDDEN_WIFI_SYMBOLS if sym in defined_symbols]
    if found:
        return [
            f"{elf_path}: forbidden Wi-Fi symbol(s) linked into firmware binary "
            f"(REQ-REG-016): {', '.join(found)}"
        ]
    return []


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Verify ESP-IDF dev/production eFuse configuration and Wi-Fi exclusion."
    )
    ap.add_argument(
        "--root",
        default=str(ROOT),
        help="Repository root directory (default: repository root inferred from script path).",
    )
    ap.add_argument(
        "--check-repo",
        action="store_true",
        help="Run static checks on repository sdkconfig files, partition CSV, and CMakeLists.txt.",
    )
    ap.add_argument(
        "--profile",
        choices=("dev", "production"),
        help="Profile to validate against --sdkconfig (dev or production).",
    )
    ap.add_argument(
        "--sdkconfig",
        help="Path to a resolved ESP-IDF sdkconfig file (requires --profile).",
    )
    ap.add_argument(
        "--elf",
        help="Path to a built firmware ELF binary to check for forbidden Wi-Fi symbols.",
    )
    ap.add_argument(
        "--nm",
        help="Path or name of the nm binary (default: xtensa-esp32s3-elf-nm or nm).",
    )
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)

    if not args.check_repo and not args.profile and not args.elf:
        print(
            "error: specify at least one check: --check-repo, --profile/--sdkconfig, or --elf",
            file=sys.stderr,
        )
        return 2
    if args.profile and not args.sdkconfig:
        print("error: --profile requires --sdkconfig", file=sys.stderr)
        return 2
    if args.sdkconfig and not args.profile:
        print("error: --sdkconfig requires --profile", file=sys.stderr)
        return 2

    root = Path(args.root)
    errors: list[str] = []

    if args.check_repo:
        errors.extend(check_repo(root))
    if args.profile and args.sdkconfig:
        errors.extend(check_resolved_sdkconfig(args.profile, Path(args.sdkconfig), root))
    if args.elf:
        errors.extend(check_elf_no_wifi(Path(args.elf), args.nm))

    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1

    print("OK: eFuse profile and Wi-Fi build guards passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
