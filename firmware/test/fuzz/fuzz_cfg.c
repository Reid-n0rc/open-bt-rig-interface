/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * cfg_deserialize: the stored configuration blob, which may be corrupt or
 * written by other firmware (cfg.h).
 *
 * Input: a mode byte, then
 *   bit 0 = 0  a raw blob (the header and CRC checks), or
 *   bit 0 = 1  a record count and the records; the harness adds the header
 *              (taken from cfg_serialize, not hard-coded) and a good CRC, so
 *              the fuzzer reaches the record parser.
 *   bits 1-7   pick the board: radio-port isolation, RX attenuator, the PTT
 *              outputs and the SERIAL-jack modes, which cfg_set checks against.
 *
 * Checks: the result is -1 or a reject count no larger than the record
 * count; an invalid blob leaves exactly the defaults; BLE TX power stays in
 * range (never above the cap, whatever was stored); the loaded config
 * serializes, and that blob loads with no rejects to the same config.
 */
#include <string.h>

#include "ble_power.h"
#include "cfg.h"
#include "fuzz_common.h"

static void make_board(uint8_t mode, board_t *b)
{
    memset(b, 0, sizeof(*b));
    b->variant = 'D';
    b->hw_revision = 'A';
    b->features = PROTO_F_CAT | PROTO_F_PTT_CLOSURE | PROTO_F_BLE_TX_POWER;
    if (mode & 0x04u) {
        b->features |= PROTO_F_RX_ATTENUATOR;
    }
    b->radio_port_isolation = (mode & 0x02u) != 0;
    b->ptt_outputs = (mode & 0x08u) ? PTT_TARGET_CLOSURE
                                    : (PTT_TARGET_CLOSURE | PTT_TARGET_RTS | PTT_TARGET_DTR);
    b->serial_modes = (uint8_t)(0x01u | ((mode >> 4) << 1));
    b->serial_min_baud = 4800;
    b->serial_max_baud = 115200;
    b->cat_tx_buffer = 256;
    b->pairing_triggers = BOARD_PAIR_POWER_ON;
    b->max_bonds = 4;
}

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    static uint8_t blob[4u + 1024u + 2u];
    static uint8_t ser[CFG_BLOB_MAX], ser2[CFG_BLOB_MAX], def[CFG_BLOB_MAX];
    if (size < 1) {
        return 0;
    }
    uint8_t mode = data[0];
    board_t board;
    make_board(mode, &board);
    cfg_t cfg, cfg2;

    /* The defaults, serialized: the header to copy and the -1 reference. */
    cfg_defaults(&cfg, &board);
    size_t def_len = cfg_serialize(&cfg, def, sizeof(def));
    FUZZ_ASSERT(def_len >= 6);

    const uint8_t *in;
    size_t len;
    unsigned records;
    if (mode & 0x01u) {
        if (size < 2 || size - 2 > 1024u) {
            return 0;
        }
        memcpy(blob, def, 3); /* magic and version */
        blob[3] = data[1];
        memcpy(blob + 4, data + 2, size - 2);
        len = 4 + (size - 2);
        uint16_t crc = proto_crc16(blob, len);
        blob[len++] = (uint8_t)(crc & 0xFFu);
        blob[len++] = (uint8_t)(crc >> 8);
        /* An exact-size copy, so an over-read is an ASan finding. */
        uint8_t *copy = malloc(len);
        FUZZ_ASSERT(copy);
        memcpy(copy, blob, len);
        in = copy;
        records = data[1];
    } else {
        in = data + 1;
        len = size - 1;
        records = len >= 4 ? in[3] : 0;
    }

    int rc = cfg_deserialize(&cfg, &board, in, len);
    if (mode & 0x01u) {
        free((void *)(uintptr_t)in);
    }
    FUZZ_ASSERT(rc >= -1 && rc <= (int)records);

    FUZZ_ASSERT(cfg.ble_tx_power >= BLE_TX_POWER_MIN_DBM &&
                cfg.ble_tx_power <= BLE_TX_POWER_CAP_DBM);

    size_t n = cfg_serialize(&cfg, ser, sizeof(ser));
    FUZZ_ASSERT(n >= 6 && n <= CFG_BLOB_MAX);
    if (rc == -1) {
        FUZZ_ASSERT(n == def_len && memcmp(ser, def, n) == 0);
    }

    FUZZ_ASSERT(cfg_deserialize(&cfg2, &board, ser, n) == 0);
    size_t n2 = cfg_serialize(&cfg2, ser2, sizeof(ser2));
    FUZZ_ASSERT(n2 == n && memcmp(ser2, ser, n) == 0);

    ptt_config_t ptt;
    cfg_to_ptt(&cfg, &board, &ptt);
    return 0;
}
