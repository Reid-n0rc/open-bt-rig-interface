<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Security build guards (`tools/security`)

[`check_efuse_config.py`](check_efuse_config.py) verifies the ESP-IDF eFuse
profile separation ([ADR-0014 §5](../../docs/decisions/ADR-0014-rev-a-regulatory-scope.md#5-efuse-and-secure-boot-strategy),
`REQ-FW-006`, `REQ-FW-008`, `REQ-FW-009`) and the Wi-Fi exclusion guard
(`REQ-REG-016`).

## Usage

### 1. Static repository check (no ESP-IDF toolchain required)

```sh
python3 tools/security/check_efuse_config.py --check-repo
```

Checks:

- `firmware/platform/esp-idf/sdkconfig.defaults` enables no eFuse-burning or
  production-lock options (Unit Classes D and T stay unlockable).
- `firmware/platform/esp-idf/sdkconfig.production` enables every required
  ADR-0014 §5 production option (Secure Boot v2, Flash Encryption in Release
  mode, NVS encryption, Secure ROM Download Mode, OTA rollback and
  anti-rollback, custom partition table), disables insecure overrides and
  build-time signing, references no committed signing key, and points to a
  partition table with an `encrypted` `nvs_keys` partition, `otadata`
  (`data, ota`), `ota_0`, `ota_1`, and no `factory` partition.
- `firmware/platform/esp-idf/main/CMakeLists.txt` does not list `esp_wifi` in
  `REQUIRES` or `PRIV_REQUIRES`.

### 2. Post-build check on resolved `sdkconfig` and ELF

Development profile (`firmware/platform/esp-idf/sdkconfig` + `build/`):

```sh
python3 tools/security/check_efuse_config.py \
  --profile dev \
  --sdkconfig firmware/platform/esp-idf/sdkconfig \
  --elf firmware/platform/esp-idf/build/rig_interface.elf \
  --nm xtensa-esp32s3-elf-nm
```

Production profile (`build-prod/`):

```sh
python3 tools/security/check_efuse_config.py \
  --profile production \
  --sdkconfig firmware/platform/esp-idf/build-prod/sdkconfig \
  --elf firmware/platform/esp-idf/build-prod/rig_interface.elf \
  --nm xtensa-esp32s3-elf-nm
```

When `--elf` is supplied, the script runs `nm -g --defined-only` and fails if
any forbidden Wi-Fi driver symbol (`esp_wifi_init`, `esp_wifi_start`,
`esp_wifi_set_mode`, `esp_wifi_init_internal`) is linked into the image.

## Building the opt-in commercial production profile

> [!WARNING]
> **Unit Class P (commercial production) only.** Never flash an image built
> with `sdkconfig.production` onto development/self-build (Class D) or RF/EMC
> test (Class T) units. First boot permanently burns ESP32-S3 eFuses.

From `firmware/platform/esp-idf` with ESP-IDF v6.0.3 exported:

```sh
idf.py -B build-prod -DSDKCONFIG=build-prod/sdkconfig \
  -DSDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.production" build
```

Because `CONFIG_SECURE_BOOT_BUILD_SIGNED_BINARIES=n`, the build emits unsigned
bootloader and application binaries. A commercial manufacturer under
[`COMMERCIAL.md`](../../COMMERCIAL.md) signs them offline with its own guarded
Secure Boot v2 key using `espsecure sign-data` before end-of-line flashing.
Never commit a signing key to this repository.

## Running the unit tests

```sh
python3 -m unittest discover -v -s tools/security -p 'test_*.py'
```
