# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
#
# ESP-IDF project for the ESP32-S3 (pinned ESP-IDF: see README.md).
#
#   idf.py set-target esp32s3 && idf.py build

cmake_minimum_required(VERSION 3.22)

# Firmware version from the fw-v* tags; ESP-IDF embeds PROJECT_VER in the
# app description (build-system guide, PROJECT_VER).
include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/fw_version.cmake)
fw_version_from_git(${CMAKE_CURRENT_LIST_DIR}/../../.. FW)
set(PROJECT_VER "${FW_BUILD}")

# Guard against accidentally overwriting the default dev sdkconfig or build/
# directory before project() runs confgen.py.
if("$ENV{RIG_PRODUCTION_OPT_IN}" STREQUAL "1")
    if(DEFINED SDKCONFIG AND NOT "${SDKCONFIG}" STREQUAL "")
        get_filename_component(_rig_sdkconfig_abs "${SDKCONFIG}" ABSOLUTE BASE_DIR "${CMAKE_CURRENT_LIST_DIR}")
    else()
        get_filename_component(_rig_sdkconfig_abs "${CMAKE_CURRENT_LIST_DIR}/sdkconfig" ABSOLUTE)
    endif()
    get_filename_component(_rig_default_sdkconfig_abs "${CMAKE_CURRENT_LIST_DIR}/sdkconfig" ABSOLUTE)
    get_filename_component(_rig_bin_abs "${CMAKE_BINARY_DIR}" ABSOLUTE)
    get_filename_component(_rig_default_bin_abs "${CMAKE_CURRENT_LIST_DIR}/build" ABSOLUTE)
    if(_rig_sdkconfig_abs STREQUAL _rig_default_sdkconfig_abs OR _rig_bin_abs STREQUAL _rig_default_bin_abs)
        message(FATAL_ERROR
            "Refusing RIG_PRODUCTION_OPT_IN=1 with the default build/ or sdkconfig; "
            "build in an isolated directory with -B build-prod -DSDKCONFIG=build-prod/sdkconfig.")
    endif()
endif()

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
idf_build_set_property(MINIMAL_BUILD ON)
project(rig_interface)
