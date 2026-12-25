/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Compiler-enforced opt-in guard against accidental eFuse-burning builds
 * (Secure Boot v2 / Flash Encryption). See sdkconfig.production and ADR-0018.
 */
#include "sdkconfig.h"

#if (defined(CONFIG_SECURE_BOOT) || defined(CONFIG_SECURE_FLASH_ENC_ENABLED) || \
     defined(CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK) || defined(CONFIG_NVS_ENCRYPTION) || \
     defined(CONFIG_ESP_CRYPTO_FORCE_ECC_CONSTANT_TIME_POINT_MUL)) && \
    !defined(RIG_PRODUCTION_OPT_IN)
#error "Production eFuse-burning options require RIG_PRODUCTION_OPT_IN=1 with an isolated build directory (-B build-prod -DSDKCONFIG=build-prod/sdkconfig)."
#endif

typedef int rig_prod_guard_tu_nonempty_t;
