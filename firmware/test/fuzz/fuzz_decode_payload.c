/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * proto_decode_payload for every message type (SPEC §4 to §16).
 *
 * Input: type, token, then the payload (passed in place, so an over-read
 * past the input is an ASan finding). Checks: see fuzz_check_payload.
 */
#include "fuzz_common.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    if (size < 2) {
        return 0;
    }
    fuzz_check_payload(data[0], data[1], data + 2, size - 2);
    return 0;
}
