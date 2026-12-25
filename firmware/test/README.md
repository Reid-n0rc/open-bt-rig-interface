<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
-->

# firmware/test

Host build of [`../app/`](../app/) against a fake HAL, with
[Unity](https://github.com/ThrowTheSwitch/Unity) tests. CI runs it as
`Firmware host tests` on every PR and push.

```sh
cmake -S firmware/test -B build/fw-test
cmake --build build/fw-test
ctest --test-dir build/fw-test --output-on-failure
```

Needs CMake 3.16 or newer, a C11 compiler (GCC or Clang), Python 3 and git.
The build fetches Unity v2.7.0 (MIT,
[LICENSE](../../docs/references/index.md#unity-license)) at a pinned commit;
it is used only here, never in a firmware image. The tests build with
AddressSanitizer and UndefinedBehaviorSanitizer; pass
`-DFW_TEST_SANITIZE=OFF` where they aren't available.

| Test | Covers |
|---|---|
| `test_ptt` | Every PTT path of SPEC §8: boot and watchdog reset, `PTT_SET`, keepalive (and what counts), arming (BLOCKED/ARMED/KEYING, both lines rising), native wired lines, pass-through, targets, max TX with lockout, max TX disabled, session end, mode change, faults, configuration changes that never assert PTT, tone source |
| `test_proto` | The codec against **every** vector in `protocol/vectors/` (messages both ways, CRC, COBS, invalid frames, the resync stream, GATT Info and chunking), plus limits and error paths |
| `test_cfg` | Every config key's default, range and errors; the storage format and its checks |
| `test_app` | Sessions, replies and tokens, version mismatch, frame errors, CAPS, PTT over the protocol, link loss, serial ports and CAT (credit returned as bytes leave, overflow, batching, session end), configuration with persistence, wired-mode rules, security (authorization, AUTH), the pairing window (no message opens it), the LED pattern |
| `test_ble_power` | Regional BLE TX power (#128): both regions, open/absent jumper → EU, the clamp, `CONFIG_SET`, stored configuration, the boot read and `CAPS` never above the active cap |
| `test_modules` | BLE TX power cap, pairing window, clock sync, CAT bridge (queues, credit, batching by size and time, overflow, deadlines), audio and security stubs, the reset-reason mapping |
| `test_fw_version` | `../cmake/fw_version.cmake` (a CMake script) |

`gen_vectors.py` turns the golden vectors into C at build time, using the
field kinds of the reference codec (`tools/protocol/proto_codec.py`), so the
tests always use the current JSON. `fake_hal.c` records every output;
`fake_security.c` and `fake_audio.c` stand in for the #64 security hooks and
the #16 audio pipeline in `test_app` only; `test_modules` tests the real stubs.

## Coverage

Every line and branch of `firmware/app/` must be run by these tests (#90).
The coverage build instruments the core with gcov (no sanitizers: their
checks add branches of their own) and fails below 100%:

```sh
pip install gcovr==8.8
cmake -S firmware/test -B build/fw-cov -DFW_TEST_COVERAGE=ON
cmake --build build/fw-cov
cmake --build build/fw-cov --target coverage   # report: build/fw-cov/coverage.txt
```

CI runs it as `Firmware coverage`. gcovr (BSD-3-Clause) is a host tool, never
part of a firmware image. A branch no test can reach is removed, or made a
compile-time check, rather than excluded from the report.

## Fuzzing

[`fuzz/`](fuzz/) has [libFuzzer](https://llvm.org/docs/LibFuzzer.html)
targets for the parsers that take bytes from outside the device (#114), built
with AddressSanitizer and UndefinedBehaviorSanitizer (any report aborts):

| Target | Fuzzes | Also checks |
|---|---|---|
| `fuzz_rx_stream` | `proto_rx_feed`: a byte stream split into chunks, with `max_payload` 1024 or 256 | Each non-empty delimited frame is delivered or counted exactly once; delivered frames are in bounds with a good CRC; a delimiter and a good frame always resynchronise |
| `fuzz_decode_payload` | `proto_decode_payload` for every type | A payload that decodes re-encodes to the same bytes and survives `proto_encode` → `proto_rx_feed`; CAPS TLV and TRUST_LIST walks |
| `fuzz_codec` | COBS (with tight output room), `proto_config_decode`, `proto_info_decode`, `proto_frame_check`, `proto_tlv_next`, `proto_trust_next` | Round trips through the matching encoder |
| `fuzz_cfg` | `cfg_deserialize`, raw or with a good header and CRC added, on several boards | Reject count in range; an invalid blob leaves the defaults; BLE TX power never above the cap; the result serializes and reloads unchanged |

The first input byte(s) steer each target; see the comment at the top of each
file. `fuzz/gen_corpus.py` builds the seed corpus from `protocol/vectors/` at
build time (nothing binary is committed).

The fuzz build needs LLVM Clang with libFuzzer (`-fsanitize=fuzzer`). Apple
Clang and GCC have none: with them the targets link `fuzz/replay_main.c`
instead, which only replays the seeds under the sanitizers.

```sh
# Linux: clang from the distribution. macOS: Homebrew LLVM, for example
# CC=$(brew --prefix llvm@22)/bin/clang (llvm@21's ASan hung on macOS 27)
CC=clang cmake -S firmware/test -B build/fw-fuzz -DFW_FUZZ=ON
cmake --build build/fw-fuzz
ctest --test-dir build/fw-fuzz -L fuzz --output-on-failure   # every seed once
cmake --build build/fw-fuzz --target fuzz-smoke             # 60 s per target
```

`-DFW_FUZZ_SECONDS=<n>` sets the time per target and
`-DFW_FUZZ_REQUIRE_LIBFUZZER=ON` (CI) fails the configure without libFuzzer.
Findings go to `build/fw-fuzz/fuzz/artifacts/`; replay one with
`build/fw-fuzz/fuzz/fuzz_<target> <file>`. `FW_FUZZ` is off by default and
can't be combined with `FW_TEST_COVERAGE`, so the host tests and the
coverage gate are unchanged. CI runs it as `Firmware fuzz smoke`.
