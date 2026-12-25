/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * BLE TX power caps per region (SPEC §6.3, #128). See ble_power.h.
 */
#include "ble_power.h"

/* Written once at boot, before the BLE host starts; EU until then. */
static ble_region_t s_region = BLE_REGION_EU;

ble_region_t ble_power_region_from_jumper(hal_region_t jumper)
{
    return jumper == HAL_REGION_US ? BLE_REGION_US : BLE_REGION_EU;
}

int8_t ble_power_region_cap_dbm(ble_region_t region)
{
    return region == BLE_REGION_US ? BLE_TX_POWER_US_CAP_DBM : BLE_TX_POWER_EU_CAP_DBM;
}

void ble_power_init(hal_region_t jumper)
{
    s_region = ble_power_region_from_jumper(jumper);
}

ble_region_t ble_power_region(void)
{
    return s_region;
}

int8_t ble_power_cap_dbm(void)
{
    return ble_power_region_cap_dbm(s_region);
}

int8_t ble_power_step_dbm(int dbm)
{
    int cap = ble_power_cap_dbm();
    if (dbm > cap) {
        dbm = cap;
    }
    if (dbm < BLE_TX_POWER_MIN_DBM) {
        dbm = BLE_TX_POWER_MIN_DBM;
    }
    /* Round down to a controller step, so the result never exceeds the request. */
    int steps = (dbm - BLE_TX_POWER_MIN_DBM) / BLE_TX_POWER_STEP_DB;
    return (int8_t)(BLE_TX_POWER_MIN_DBM + steps * BLE_TX_POWER_STEP_DB);
}
