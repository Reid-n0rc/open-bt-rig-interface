/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * BLE TX power caps per region (SPEC §6.3, docs/compliance/fcc.md §1.3,
 * docs/compliance/eu.md §3.1, ADR-0009, ADR-0014 §4, REQ-REG-008, #128).
 *
 * The board's region jumper (US / EU) selects one of two caps at boot:
 *   - US: the ESP32-S3-MINI-1 grant (FCC ID 2AC7Z-ESPS3MINI1) covers BLE at
 *     10.3 dBm conducted at most. The integral PCB antenna can't be changed,
 *     so the antenna gain doesn't change this limit.
 *   - EU: Espressif's EU-type examination certificate 0370-RED-4972 lists BLE
 *     at 9.96 dBm e.i.r.p.; staying at or below it keeps the device inside the
 *     module's EU test and under EN 300 328's 10 dBm e.i.r.p. threshold.
 *     Conducted limit = 9.96 dBm - antenna gain.
 * The working antenna-gain basis for the -1 PCB antenna is 3.96 dBi, from the
 * FCC module manual (docs/research/module-selection.md §3.1; it replaces the
 * 2.33 dBi of the -1U certification antenna) (verify, #115). A 4.54 dBi
 * figure also appears in that filing; with it the EU cap would become +3 dBm
 * (the static asserts below then fail until BLE_TX_POWER_EU_CAP_DBM is
 * lowered). The US cap doesn't depend on it.
 *
 * An open, unreadable or absent jumper selects EU: an unfitted jumper never
 * selects the higher power.
 *
 * The ESP32-S3 controller sets TX power in 3 dB steps from -24 dBm (ESP-IDF
 * v6.0.3 esp_bt.h, esp_power_level_t; the applied power may be 0-2 dB below
 * the request). Each cap is the highest step at or below its limit: EU +6 dBm
 * (ESP_PWR_LVL_P6), US +9 dBm (ESP_PWR_LVL_P9). The protocol can only lower
 * the power; nothing can raise it above the active cap.
 */
#ifndef BLE_POWER_H
#define BLE_POWER_H

#include <stdint.h>

#include "hal.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Limits in hundredths of a dB. */
#define BLE_TX_POWER_FCC_MAX_CDBM 1030     /* 10.3 dBm conducted (FCC grant) */
#define BLE_TX_POWER_EU_MAX_EIRP_CDBM 996  /* 9.96 dBm e.i.r.p. (EU certificate) */
#define BLE_ANTENNA_GAIN_CDBI 396          /* 3.96 dBi, working figure (verify, #115) */
#define BLE_TX_POWER_EU_MAX_CDBM (BLE_TX_POWER_EU_MAX_EIRP_CDBM - BLE_ANTENNA_GAIN_CDBI)

/* Controller steps: -24 dBm to +20 dBm in 3 dB steps. */
#define BLE_TX_POWER_STEP_DB 3
#define BLE_TX_POWER_MIN_DBM (-24)

/* The caps per region. */
#define BLE_TX_POWER_EU_CAP_DBM 6
#define BLE_TX_POWER_US_CAP_DBM 9

/* The default cap: the EU one, the lower. It is active until (and unless)
 * the jumper selects US. The cap in effect is ble_power_cap_dbm(). */
#define BLE_TX_POWER_CAP_DBM BLE_TX_POWER_EU_CAP_DBM

/* ESP-IDF esp_power_level_t index for a supported step (N24 = 0 ... P6 = 10, P9 = 11). */
#define BLE_DBM_TO_LEVEL(dbm) (((dbm) - BLE_TX_POWER_MIN_DBM) / BLE_TX_POWER_STEP_DB)

_Static_assert(BLE_TX_POWER_US_CAP_DBM * 100 <= BLE_TX_POWER_FCC_MAX_CDBM,
               "US BLE TX power cap exceeds the FCC grant (10.3 dBm conducted)");
_Static_assert((BLE_TX_POWER_US_CAP_DBM + BLE_TX_POWER_STEP_DB) * 100 > BLE_TX_POWER_FCC_MAX_CDBM,
               "US BLE TX power cap is not the highest step at or below the FCC grant");
_Static_assert(BLE_TX_POWER_EU_CAP_DBM * 100 + BLE_ANTENNA_GAIN_CDBI <=
                   BLE_TX_POWER_EU_MAX_EIRP_CDBM,
               "EU BLE TX power cap exceeds the module's EU e.i.r.p. (9.96 dBm)");
_Static_assert((BLE_TX_POWER_EU_CAP_DBM + BLE_TX_POWER_STEP_DB) * 100 > BLE_TX_POWER_EU_MAX_CDBM,
               "EU BLE TX power cap is not the highest step at or below the EU limit");
_Static_assert((BLE_TX_POWER_US_CAP_DBM - BLE_TX_POWER_MIN_DBM) % BLE_TX_POWER_STEP_DB == 0,
               "US BLE TX power cap is not a controller step");
_Static_assert((BLE_TX_POWER_EU_CAP_DBM - BLE_TX_POWER_MIN_DBM) % BLE_TX_POWER_STEP_DB == 0,
               "EU BLE TX power cap is not a controller step");
_Static_assert(BLE_TX_POWER_CAP_DBM <= BLE_TX_POWER_US_CAP_DBM,
               "the default BLE TX power cap must be the lower one");

typedef enum {
    BLE_REGION_EU = 0, /* the default */
    BLE_REGION_US = 1,
} ble_region_t;

/* The region a jumper reading selects: US only for HAL_REGION_US; open,
 * unreadable, absent or any other value is EU. */
ble_region_t ble_power_region_from_jumper(hal_region_t jumper);

/* A region's cap in dBm (any value other than BLE_REGION_US: the EU cap). */
int8_t ble_power_region_cap_dbm(ble_region_t region);

/* Selects the active region from the jumper. Called once at boot (app_init),
 * before anything uses the cap; until then the region is EU. */
void ble_power_init(hal_region_t jumper);

/* The active region and its cap. */
ble_region_t ble_power_region(void);
int8_t ble_power_cap_dbm(void);

/* Rounds a requested power down to a controller step and clamps it to
 * [BLE_TX_POWER_MIN_DBM, ble_power_cap_dbm()]. The result never exceeds the
 * active cap. */
int8_t ble_power_step_dbm(int dbm);

#ifdef __cplusplus
}
#endif

#endif /* BLE_POWER_H */
