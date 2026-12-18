# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
#
# libFuzzer targets for the protocol and config parsers (#114). Built only
# with -DFW_FUZZ=ON (see ../README.md#fuzzing); the normal host tests and the
# coverage build never include this directory.
#
#   CC=clang cmake -S firmware/test -B build/fw-fuzz -DFW_FUZZ=ON
#   cmake --build build/fw-fuzz
#   ctest --test-dir build/fw-fuzz -L fuzz --output-on-failure   # seeds once
#   cmake --build build/fw-fuzz --target fuzz-smoke             # bounded fuzzing

include(CheckCSourceCompiles)

option(FW_FUZZ_REQUIRE_LIBFUZZER "Fail if the compiler has no libFuzzer (CI)" OFF)
set(FW_FUZZ_SECONDS 60 CACHE STRING "fuzz-smoke: seconds of fuzzing per target")
set(FW_FUZZ_MAX_LEN 2048 CACHE STRING "fuzz-smoke: largest input in bytes")

set(CMAKE_REQUIRED_FLAGS "-fsanitize=fuzzer,address,undefined")
set(CMAKE_REQUIRED_LINK_OPTIONS "-fsanitize=fuzzer,address,undefined")
check_c_source_compiles([=[
#include <stddef.h>
#include <stdint.h>
int LLVMFuzzerTestOneInput(const uint8_t *d, size_t n);
int LLVMFuzzerTestOneInput(const uint8_t *d, size_t n) { (void)d; (void)n; return 0; }
]=] FW_HAVE_LIBFUZZER)
unset(CMAKE_REQUIRED_FLAGS)
unset(CMAKE_REQUIRED_LINK_OPTIONS)

if(FW_HAVE_LIBFUZZER)
    set(FUZZ_ENGINE libFuzzer)
    set(FUZZ_INSTRUMENT -fsanitize=fuzzer-no-link)
    set(FUZZ_LINK -fsanitize=fuzzer)
elseif(FW_FUZZ_REQUIRE_LIBFUZZER)
    message(FATAL_ERROR "FW_FUZZ_REQUIRE_LIBFUZZER: ${CMAKE_C_COMPILER} has no libFuzzer "
                        "(-fsanitize=fuzzer). Use LLVM clang, not Apple clang or GCC.")
else()
    set(FUZZ_ENGINE replay)
    set(FUZZ_INSTRUMENT)
    set(FUZZ_LINK)
    message(WARNING "No libFuzzer in ${CMAKE_C_COMPILER}: the fuzz targets are built with "
                    "replay_main.c and only replay their seeds under ASan/UBSan.")
endif()
message(STATUS "Fuzz engine: ${FUZZ_ENGINE}")

# Any sanitizer report is a crash: the fuzzer stops and keeps the input.
set(FUZZ_SAN -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer)

# The portable core again, instrumented for the fuzzer; rig_app stays as the
# host tests build it.
add_library(rig_app_fuzz STATIC ${APP_SOURCES})
target_include_directories(rig_app_fuzz PUBLIC ${FW_ROOT}/app/include)
target_compile_options(rig_app_fuzz PRIVATE ${WARNINGS} ${FUZZ_SAN} ${FUZZ_INSTRUMENT})
target_compile_definitions(rig_app_fuzz PUBLIC
    FW_VERSION_MAJOR=${FW_MAJOR} FW_VERSION_MINOR=${FW_MINOR} FW_VERSION_PATCH=${FW_PATCH}
    FW_VERSION_BUILD="${FW_BUILD}")

# Seeds from the golden vectors, regenerated whenever the JSON changes.
set(FUZZ_DIR ${CMAKE_CURRENT_BINARY_DIR})
set(FUZZ_SEEDS ${FUZZ_DIR}/seeds)
add_custom_command(
    OUTPUT ${FUZZ_SEEDS}/stamp
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_LIST_DIR}/gen_corpus.py --out ${FUZZ_SEEDS}
    DEPENDS ${CMAKE_CURRENT_LIST_DIR}/gen_corpus.py ${VECTOR_JSON}
    COMMENT "Generating the fuzz seed corpus from protocol/vectors/*.json")
add_custom_target(fuzz_seeds ALL DEPENDS ${FUZZ_SEEDS}/stamp)

add_library(fuzz_common STATIC fuzz_common.c)
target_include_directories(fuzz_common PUBLIC ${CMAKE_CURRENT_LIST_DIR})
target_link_libraries(fuzz_common PUBLIC rig_app_fuzz)
target_compile_options(fuzz_common PRIVATE ${WARNINGS} ${FUZZ_SAN} ${FUZZ_INSTRUMENT})

set(FUZZ_TARGETS rx_stream decode_payload codec cfg)
set(SMOKE_COMMANDS)
foreach(t IN LISTS FUZZ_TARGETS)
    set(exe fuzz_${t})
    add_executable(${exe} ${exe}.c)
    if(FUZZ_ENGINE STREQUAL "replay")
        target_sources(${exe} PRIVATE replay_main.c)
    endif()
    target_link_libraries(${exe} PRIVATE fuzz_common)
    target_compile_options(${exe} PRIVATE ${WARNINGS} ${FUZZ_SAN} ${FUZZ_INSTRUMENT})
    target_link_options(${exe} PRIVATE ${FUZZ_SAN} ${FUZZ_LINK})
    add_dependencies(${exe} fuzz_seeds)

    # Every seed once (libFuzzer: -runs=0 runs the corpus, then stops).
    add_test(NAME ${exe}_seeds COMMAND ${exe} -runs=0 ${FUZZ_SEEDS}/${t})
    set_tests_properties(${exe}_seeds PROPERTIES LABELS fuzz)

    # Bounded fuzzing: new inputs go to corpus/<t>, findings to artifacts/.
    list(APPEND SMOKE_COMMANDS
        COMMAND ${CMAKE_COMMAND} -E make_directory ${FUZZ_DIR}/corpus/${t} ${FUZZ_DIR}/artifacts
        COMMAND $<TARGET_FILE:${exe}> -max_total_time=${FW_FUZZ_SECONDS}
                -max_len=${FW_FUZZ_MAX_LEN} -timeout=10 -rss_limit_mb=2048
                -print_final_stats=1 -artifact_prefix=${FUZZ_DIR}/artifacts/${t}-
                ${FUZZ_DIR}/corpus/${t} ${FUZZ_SEEDS}/${t})
endforeach()

if(FUZZ_ENGINE STREQUAL "libFuzzer")
    add_custom_target(fuzz-smoke
        ${SMOKE_COMMANDS}
        DEPENDS fuzz_rx_stream fuzz_decode_payload fuzz_codec fuzz_cfg
        USES_TERMINAL
        COMMENT "Fuzzing each target for ${FW_FUZZ_SECONDS} s (findings in ${FUZZ_DIR}/artifacts)")
else()
    add_custom_target(fuzz-smoke
        COMMAND ${CMAKE_COMMAND} -E echo "No libFuzzer: replaying the seeds only."
        COMMAND ${CMAKE_CTEST_COMMAND} --test-dir ${CMAKE_BINARY_DIR} -L fuzz --output-on-failure
        DEPENDS fuzz_rx_stream fuzz_decode_payload fuzz_codec fuzz_cfg
        USES_TERMINAL)
endif()
