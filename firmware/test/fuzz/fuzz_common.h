/*
 * SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Shared pieces of the libFuzzer targets (#114).
 *
 * Each target defines LLVMFuzzerTestOneInput. It is linked either with
 * libFuzzer (-fsanitize=fuzzer) or with replay_main.c, which runs files and
 * directories of inputs through it once (for compilers without libFuzzer).
 * A broken invariant aborts, so both report it like a sanitizer finding.
 */
#ifndef FUZZ_COMMON_H
#define FUZZ_COMMON_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "proto.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size);

#define FUZZ_ASSERT(cond)                                                                          \
    do {                                                                                           \
        if (!(cond)) {                                                                             \
            fprintf(stderr, "%s:%d: invariant failed: %s\n", __FILE__, __LINE__, #cond);          \
            abort();                                                                               \
        }                                                                                          \
    } while (0)

/* Decodes one payload as the device would and checks what the protocol
 * guarantees for a payload that decodes: the result code is one the decoder
 * documents, re-encoding gives the same bytes, and the encoded frame comes
 * back unchanged through a fresh stream receiver. */
void fuzz_check_payload(uint8_t type, uint8_t token, const uint8_t *payload, size_t len);

#endif /* FUZZ_COMMON_H */
