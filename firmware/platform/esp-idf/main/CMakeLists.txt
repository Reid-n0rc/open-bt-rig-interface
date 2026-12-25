# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0

idf_component_register(
    SRCS "main.c" "hal_esp.c" "ble.c" "status_led.c" "radio_usb.c" "watched_task.c"
    INCLUDE_DIRS "." "../board"
    REQUIRES rig_app bt nvs_flash esp_timer esp_driver_gpio esp_driver_uart esp_driver_rmt
             esp_driver_i2s esp_app_format
             espressif__usb espressif__usb_host_cdc_acm espressif__usb_host_cp210x_vcp
             espressif__usb_host_ftdi_vcp espressif__usb_host_ch34x_vcp)

# Force-include watched_task.h in every main/ translation unit so raw task,
# pthread, and timer creation APIs are poisoned at compile time even if a
# source file omits the header. Only watched_task.c may call raw xTaskCreate.
target_compile_options(${COMPONENT_LIB} PRIVATE -include "${CMAKE_CURRENT_LIST_DIR}/watched_task.h")
set_source_files_properties(watched_task.c PROPERTIES
    COMPILE_DEFINITIONS WATCHED_TASK_ALLOW_RAW_CREATE)
