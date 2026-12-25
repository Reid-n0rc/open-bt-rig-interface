# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
#
# The portable core (firmware/app) as an ESP-IDF component, built from the
# same sources as the host tests.

set(APP_DIR ${CMAKE_CURRENT_LIST_DIR}/../../../../app)
file(GLOB RIG_APP_SOURCES ${APP_DIR}/src/*.c)

idf_component_register(SRCS ${RIG_APP_SOURCES} prod_guard.c
                       INCLUDE_DIRS ${APP_DIR}/include)

if("$ENV{RIG_PRODUCTION_OPT_IN}" STREQUAL "1")
    idf_build_get_property(_rig_sdkconfig SDKCONFIG)
    get_filename_component(_rig_sdkconfig_abs "${_rig_sdkconfig}" ABSOLUTE BASE_DIR "${CMAKE_SOURCE_DIR}")
    get_filename_component(_rig_default_sdkconfig_abs "${CMAKE_SOURCE_DIR}/sdkconfig" ABSOLUTE)
    get_filename_component(_rig_bin_abs "${CMAKE_BINARY_DIR}" ABSOLUTE)
    get_filename_component(_rig_default_bin_abs "${CMAKE_SOURCE_DIR}/build" ABSOLUTE)
    if(_rig_sdkconfig_abs STREQUAL _rig_default_sdkconfig_abs OR _rig_bin_abs STREQUAL _rig_default_bin_abs)
        message(FATAL_ERROR
            "Refusing RIG_PRODUCTION_OPT_IN=1 with the default build/ or sdkconfig "
            "(${CMAKE_SOURCE_DIR}/sdkconfig); build in an isolated directory "
            "with -B build-prod -DSDKCONFIG=build-prod/sdkconfig.")
    endif()
    target_compile_definitions(${COMPONENT_LIB} PRIVATE RIG_PRODUCTION_OPT_IN=1)
endif()

include(${CMAKE_CURRENT_LIST_DIR}/../../../../cmake/fw_version.cmake)
fw_version_from_git(${APP_DIR}/../.. FW)
target_compile_definitions(${COMPONENT_LIB} PUBLIC
    FW_VERSION_MAJOR=${FW_MAJOR}
    FW_VERSION_MINOR=${FW_MINOR}
    FW_VERSION_PATCH=${FW_PATCH}
    FW_VERSION_BUILD="${FW_BUILD}")
