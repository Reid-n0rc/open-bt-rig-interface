<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Security build guards (`tools/security`)

[`check_efuse_config.py`](check_efuse_config.py) verifies the ESP-IDF eFuse
profile separation
([ADR-0014 §5](../../docs/decisions/ADR-0014-rev-a-regulatory-scope.md#5-efuse-and-secure-boot-strategy),
[ADR-0017](../../docs/decisions/ADR-0017-update-signing-deferred.md),
[ADR-0018](../../docs/decisions/ADR-0018-firmware-update-policy.md),
`REQ-FW-006`, `REQ-FW-008`, `REQ-FW-009`) and the Wi-Fi exclusion guard
(`REQ-REG-016`).

> [!CAUTION]
> **NOT FOR SHIPPING UNITS UNTIL SIGNED OTA LANDS**
> ([ADR-0017](../../docs/decisions/ADR-0017-update-signing-deferred.md),
> [ADR-0018](../../docs/decisions/ADR-0018-firmware-update-policy.md), #183 / #44).
> Release-mode flash encryption with a device-generated key plus Secure ROM
> Download Mode means the host cannot pre-encrypt an image, making serial
> re-flash impossible. Until signed over-the-air (OTA) updates exist and are
> verified, a locked (Class P) unit cannot be serviced or updated.

## Firmware update and locking policy ([ADR-0018](../../docs/decisions/ADR-0018-firmware-update-policy.md))

- **Public releases and standard units stay unlocked and unsigned.** Owners may
  build and install custom firmware over USB, and default builds burn zero
  eFuses.
- **`sdkconfig.production` is an optional build profile only.** The project
  never requires Secure Boot v2, flash encryption, or locked units.
- **Commercial licensees** under [`COMMERCIAL.md`](../../COMMERCIAL.md) may
  lock their own units only after signed OTA exists and is tested, and only if
  they provide signed OTA updates and inform buyers that custom firmware cannot
  be installed.

## Usage

### 1. Static repository check (no ESP-IDF toolchain required)

```sh
python3 tools/security/check_efuse_config.py --check-repo
```

Checks:

- `firmware/platform/esp-idf/sdkconfig.defaults` enables no eFuse-burning or
  production-lock options (Unit Classes D and T stay unlockable), rejecting any
  enabled `CONFIG_SECURE_*`, `CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK`,
  `CONFIG_NVS_ENCRYPTION`, `CONFIG_NVS_SEC_*`, or
  `CONFIG_ESP_CRYPTO_FORCE_ECC_CONSTANT_TIME_POINT_MUL`.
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

In `--profile dev`, the script rejects any enabled `CONFIG_SECURE_*` (other
than ESP-IDF read-only SoC capability symbols in resolved `sdkconfig`),
`CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK`, `CONFIG_NVS_ENCRYPTION`,
`CONFIG_NVS_SEC_*`, and `CONFIG_ESP_CRYPTO_FORCE_ECC_CONSTANT_TIME_POINT_MUL`.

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

## Building the opt-in production profile

> [!WARNING]
> **Opt-in Unit Class P build only — NOT FOR SHIPPING UNITS UNTIL SIGNED OTA
> LANDS** ([ADR-0017](../../docs/decisions/ADR-0017-update-signing-deferred.md),
> [ADR-0018](../../docs/decisions/ADR-0018-firmware-update-policy.md), #183 / #44).
> Never flash an image built with `sdkconfig.production` onto
> development/self-build (Class D) or RF/EMC test (Class T) units. First boot
> permanently burns ESP32-S3 eFuses, and release-mode flash encryption with a
> device-generated key plus Secure ROM Download Mode makes serial re-flash
> impossible.

From `firmware/platform/esp-idf` with ESP-IDF v6.0.3 exported:

```sh
RIG_PRODUCTION_OPT_IN=1 idf.py -B build-prod -DSDKCONFIG=build-prod/sdkconfig \
  -DSDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.production" build
```

Two build-time safeguards protect against accidental locking:

- **Compiler-enforced opt-in guard (`RIG_PRODUCTION_OPT_IN=1`):**
  `components/rig_app/prod_guard.c` refuses to compile any build that enables
  eFuse-burning or production-lock options unless `RIG_PRODUCTION_OPT_IN=1` is
  explicitly set for that build.
- **Isolated build and config paths (`-B build-prod -DSDKCONFIG=build-prod/sdkconfig`):**
  Always pass both flags. Omitting them writes production options into the
  default `firmware/platform/esp-idf/sdkconfig` and `build/` directory, where
  ESP-IDF treats them as sticky on subsequent ordinary `idf.py build` /
  `idf.py flash` runs — risking an accidental eFuse burn on a development board.

### Offline signing and multi-key digest slots

Because `CONFIG_SECURE_BOOT_BUILD_SIGNED_BINARIES=n`, the build emits unsigned
bootloader and application binaries. A commercial manufacturer under
[`COMMERCIAL.md`](../../COMMERCIAL.md) signs them offline with its own guarded
Secure Boot v2 key using `espsecure sign-data` before end-of-line flashing.
Never commit a signing key to this repository.

Because `CONFIG_SECURE_BOOT_INSECURE=n` (and
`CONFIG_SECURE_BOOT_ALLOW_UNUSED_DIGEST_SLOTS` is not set), the bootloader
**revokes all unused Secure Boot v2 key digest slots on first boot**. If key
rotation or multiple signing keys are required, every secondary/rotation key
digest must be flashed (or explicitly retained in the manufacturer's eFuse
provisioning sequence) **before first boot**, after which unused slots cannot
be programmed.

## Running the unit tests

```sh
python3 -m unittest discover -v -s tools/security -p 'test_*.py'
```
