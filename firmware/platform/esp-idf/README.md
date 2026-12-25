<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
-->

# firmware/platform/esp-idf (ESP32-S3)

The ESP-IDF project for the ESP32-S3-MINI-1
([ADR-0008](../../../docs/decisions/ADR-0008-host-links-esp32-s3.md)). It
implements [`hal.h`](../../app/include/hal.h) and runs the portable core in
[`firmware/app`](../../app/) (as the `rig_app` component). The board is the
ESP32-S3-DevKitM-1 for now: pin map in [`BOARD.md`](BOARD.md).

## ESP-IDF version (pinned)

**ESP-IDF v6.0.3** (tag `v6.0.3`, commit `76f5dedd9950a3012fee8fb7d5586df21fc67802`,
[release notes](../../../docs/references/index.md#esp-idf-v6-0-3)), Apache-2.0
([LICENSE](../../../docs/references/index.md#esp-idf-license)).

- v6.0 is the newest release series with patch releases (v6.0 was released
  on 2026-03-20, [release notes](../../../docs/references/index.md#esp-idf-v6-0)).
  Each ESP-IDF minor release is supported for 30 months from its first
  release: 12 months of service, then 18 of maintenance
  ([versions](../../../docs/references/index.md#esp-idf-versions)).
- CI builds in Espressif's official image `espressif/idf:v6.0.3`, pinned by
  digest in [`checks.yml`](../../../.github/workflows/checks.yml)
  ([Docker image guide](../../../docs/references/index.md#esp-idf-docker-image)).
- To move to a newer ESP-IDF: change the image tag and digest in CI, this
  section and [`THIRD_PARTY.md`](../../../THIRD_PARTY.md) in one PR, and
  re-check the references cited here.

## Build and flash

With ESP-IDF v6.0.3 installed and its environment exported
(`. $IDF_PATH/export.sh`):

```sh
cd firmware/platform/esp-idf
idf.py set-target esp32s3     # once
idf.py build
idf.py -p <UART port> flash monitor
```

Or with Docker, as CI does:

```sh
docker run --rm -v "$PWD":/project -w /project/firmware/platform/esp-idf \
  espressif/idf:v6.0.3 idf.py build
```

Flash through the DevKitM-1's **USB-to-UART** port (UART0). The ESP32-S3's
own USB port is the radio USB port in Bluetooth mode (#43,
[`BOARD.md`](BOARD.md#radio-usb-port)) and is never the console (REQ-FW-008). CI uploads the
images (`rig_interface.bin`, the bootloader, the partition table and
`flash_args`) as the `firmware-esp32s3-devkitm1` artifact; flash them with
`python -m esptool --chip esp32s3 write-flash @flash_args` from that folder.

On boot the log (UART0, 115200 baud) shows the firmware version, the
protocol version, the ESP-IDF version and the reset cause, and the device
advertises as "Rig Interface" with the Rig Interface service UUID
(SPEC §13.1).

## What runs

| Part | File | Notes |
|---|---|---|
| Boot | [`bootloader_components/ptt_boot_hook`](bootloader_components/ptt_boot_hook/hooks.c) | Drives the PTT pin low in the second-stage bootloader's first hook ([`BOARD.md`](BOARD.md#ptt-pin)) |
| App task | [`main/main.c`](main/main.c) | PTT pin low first, reset cause, NVS, the core, drivers, NimBLE. Then one loop: events from a queue, `app_tick()` at least every 10 ms, the status LED, the task watchdog |
| HAL | [`main/hal_esp.c`](main/hal_esp.c) | GPIO (PTT, button), UART1 (SERIAL jack), I2S (codec hooks for #16), `esp_timer` (device time), NVS (configuration) |
| Bluetooth | [`main/ble.c`](main/ble.c) | NimBLE host; the GATT service with the SPEC §13.1 UUIDs; LE Secure Connections, "Just Works", bonds only in the pairing window; the TX power cap |
| Status LED | [`main/status_led.c`](main/status_led.c) | The DevKitM-1's RGB LED via the RMT bytes encoder |
| Radio USB port | [`main/radio_usb.c`](main/radio_usb.c) | USB host (esp-usb, hubs on), pinned in [`main/idf_component.yml`](main/idf_component.yml). Each device that enumerates goes to the core, which picks its serial interfaces as ports 1–4 ([`usb_radio.h`](../../app/include/usb_radio.h)); a worker task opens them with the CP210x, FTDI, CH34x or CDC-ACM driver, sets RTS/DTR and line settings, and sends the bytes. RTS/DTR are inactive on open. Unplugging closes the ports, which drops any PTT from them |
| Task watchdog | [`main/watched_task.h`](main/watched_task.h), [`main/watched_task.c`](main/watched_task.c) | Authoritative registry (`k_watched_tasks[]`) and TWDT subscription trampoline (`watched_task_create()`) for all 6 long-lived application tasks; poisons raw `xTaskCreate*` calls at compile time |

**NimBLE, not Bluedroid:** the L2CAP CoC transport (SPEC §13.3) needs it.
The flow follows ESP-IDF's
[`bleprph`](../../../docs/references/index.md#esp-idf-nimble-bleprph) example.

**Pairing (SPEC §13.5):** power-on and the Boot button open the pairing
window (`PAIRING.triggers` = both). New bonds are stored only while it is
open; outside it an encrypted but unbonded link is dropped and RX refuses
unbonded writers. Up to 8 bonds (`CONFIG_BT_NIMBLE_MAX_BONDS`, kept in NVS);
when the store is full, NimBLE's `ble_store_util_status_rr` removes the
**oldest** bond for the new one
([source](../../../docs/references/index.md#esp-idf-nimble-store-util)).

**Radio USB port (#43):** USB transfers run in their own worker task
(`usb_serial`) so blocking transfers never stall `app_main` (which waits at
most 300 ms for a port open); `usb_serial` is itself watched by the 3 s task
watchdog (see [Task watchdog (TWDT)](#task-watchdog-twdt)). FTDI RTS/DTR are
sent by this code as the modem-control request (request 1, mask in the high
byte, as Linux's `ftdi_sio.h` defines it, facts only) because esp-usb's FTDI
driver sends request 2 with other values **(verify on an FTDI radio)**. The
CP210x, FTDI and CH34x drivers open a port by VID, PID and interface, not by
USB address, so two identical chips on the radio port can't be told apart;
CDC-ACM ports are opened by address.

Not yet here: L2CAP CoC, the radio USB sound card (UAC streaming, with #16),
the manual interface override, `MODEM_STATUS`, wired mode (#44), audio
(#16), tone sequences (#17), and the security stores and secure storage
(#64; the hooks in [`security.h`](../../app/include/security.h) and
`hal_secure_*` fail closed).

## BLE TX power cap

A cap per region, in [`ble_power.h`](../../app/include/ble_power.h) (#128,
[ADR-0014 §4](../../../docs/decisions/ADR-0014-rev-a-regulatory-scope.md#4-antenna-gain-and-module-integration-obligations)).
Each is the highest controller step at or below its limit:

| Region | Cap | Limit |
|---|---|---|
| **US** | **+9 dBm** (`ESP_PWR_LVL_P9`) | The module's FCC grant covers BLE at 10.3 dBm **conducted** ([`fcc.md` §1.3](../../../docs/compliance/fcc.md#13-rf-configuration-firmware)). The PCB antenna can't be changed, so its gain doesn't change this limit |
| **EU** (default) | **+6 dBm** (`ESP_PWR_LVL_P6`) | Espressif's EU-type examination certificate ([0370-RED-4972](../../../docs/references/index.md#espressif-s3-mini1-ce-cert)) lists BLE at 9.96 dBm **e.i.r.p.**, which keeps the device under EN 300 328's 10 dBm e.i.r.p. threshold ([`eu.md` §3.1](../../../docs/compliance/eu.md#31-spectrum-art-32-en-300-328), ADR-0009, REQ-REG-008). Conducted limit: 9.96 dBm − 3.96 dBi = 6.00 dBm |

The antenna gain is a working figure: **3.96 dBi** for the `-1` PCB antenna,
from the FCC module manual
([`module-selection.md`](../../../docs/research/module-selection.md) §3.1),
replacing the 2.33 dBi of the `-1U` certification antenna. **(verify, #115:**
a 4.54 dBi figure also appears in that filing; with it the EU cap would become
**+3 dBm**, and the static asserts in `ble_power.h` fail until it is lowered.)

The region comes from the board's US / EU jumper, read once at boot
(`hal_region_jumper()`, called from `app_init`; [`BOARD.md`](BOARD.md#region-jumper)).
An open, unreadable or absent jumper selects **EU**, so an unfitted jumper
never selects the higher power. The dev kit has no jumper and always uses the
EU cap.

The ESP32-S3 controller sets power in 3 dB steps from −24 dBm, and the
applied power may be up to 2 dB below the request
([`esp_bt.h`](../../../docs/references/index.md#esp-idf-esp-bt-h-s3)). How
it is enforced:

- `_Static_assert`s in `ble_power.h` check each cap against its limit, that
  it is the highest step within it and that it is a controller step; in
  `ble.c`, that the caps are `ESP_PWR_LVL_P6` and `ESP_PWR_LVL_P9` and that
  the controller's default level (`CONFIG_BT_CTRL_DFT_TX_POWER_LEVEL_EFF`,
  set to P6 in [`sdkconfig.defaults`](sdkconfig.defaults),
  [Kconfig](../../../docs/references/index.md#esp-idf-bt-ctrl-kconfig-s3)) is
  not above the lower (EU) cap;
- the protocol can only lower the power (`CONFIG_SET BLE_TX_POWER` above the
  active cap is `OUT_OF_RANGE`, a stored value above it isn't loaded, and
  `CAPS` reports the active cap as `max_dbm`; host-tested in `firmware/test`);
- after each setting the firmware reads the level back and restarts if it
  is above the active cap.

## Watchdogs

There is no separate hardware PTT timer (maintainer decision, 2026-09-25;
SPEC §8.5). A firmware lock-up is caught by the ESP32-S3's own watchdogs
([watchdogs](../../../docs/references/index.md#esp-idf-wdts)), set in
[`sdkconfig.defaults`](sdkconfig.defaults):

| Watchdog | Setting | Source |
|---|---|---|
| RTC watchdog, from the second-stage bootloader until `app_main()` | on, 9 s | `CONFIG_BOOTLOADER_WDT_ENABLE`, `CONFIG_BOOTLOADER_WDT_TIME_MS` ([Kconfig](../../../docs/references/index.md#esp-idf-bootloader-kconfig)) |
| Interrupt watchdog | on, 300 ms | `CONFIG_ESP_INT_WDT`, `CONFIG_ESP_INT_WDT_TIMEOUT_MS` ([Kconfig](../../../docs/references/index.md#esp-idf-system-kconfig)) |
| Task watchdog: all 6 application tasks and both idle tasks | on, 3 s, **panics (resets)** on timeout | `CONFIG_ESP_TASK_WDT_EN`, `_INIT`, `_PANIC`, `_TIMEOUT_S`, `_CHECK_IDLE_TASK_CPU0/1` |

- `main.c` refuses to build (`#error`) if the task watchdog isn't enabled at
  startup with a panic on timeout, if the interrupt or boot watchdog is off,
  or if the task watchdog timeout is above 5 s. No code path deinitializes
  them.
- **On-board GPIO PTT fail-safe:** a reset leaves the **on-board GPIO PTT
  closure output** (`BOARD_PTT_GPIO`, GPIO4) off through four layers:
  [`main/watched_task.c`](main/watched_task.c) overrides ESP-IDF's weak
  `esp_task_wdt_isr_user_handler()` in IRAM to drive `BOARD_PTT_GPIO` low via
  `gpio_ll_set_level()` immediately in the TWDT interrupt (before the
  50–150 ms panic backtrace runs), the external pull-down holds the pin low
  through chip reset and ROM boot, the second-stage bootloader hook drives it
  low again, and `app_main()` drives it low first on startup.
- **Radio USB RTS/DTR across reset (#191):** that reset fail-safe covers only
  the on-board GPIO PTT closure output. An external radio's USB-UART bridge
  (CP210x, FTDI, CH34x, or native CDC-ACM) may keep RTS/DTR asserted across an
  ESP32-S3 reset until a USB bus reset/suspend (chip-dependent) or until the
  port is reopened. Deasserting RTS/DTR at USB attach or cycling radio VBUS is
  tracked in **#191**.
- After a watchdog reset, `esp_reset_reason()`
  ([`esp_system.h`](../../../docs/references/index.md#esp-idf-esp-system-h))
  returns `ESP_RST_TASK_WDT`, `ESP_RST_INT_WDT` or `ESP_RST_WDT`; the core maps
  that to `PTT_STATUS` reason `WATCHDOG` and reports it to the next session
  (`app_boot_reason()`, host-tested). Brownout and panic resets report
  `FAULT`.

### Task watchdog (TWDT)

Every long-lived application task in `main/` is subscribed to the TWDT and
bounds its blocking waits to ≤ 500 ms so an idle task feeds the watchdog well
inside the 3 s window (#89):

| Task | Source | Role | Bounded wait |
|---|---|---|---|
| `main` (`app_main`) | [`main/main.c`](main/main.c) | App state machine, event loop, `app_tick()`, status LED, BLE publish | ≤ 10 ms (`xQueueReceive`, shorter for the CAT batch deadline); bounded startup wait in `radio_usb_start()` (feeds TWDT); intentional `portMAX_DELAY` TWDT tripwire on `s_uart_lock` in `hal_serial_open()`/`hal_serial_close()` |
| `button` | [`main/hal_esp.c`](main/hal_esp.c) | Polls the pairing button GPIO and posts `EVT_PAIR_BUTTON` | 50 ms (`vTaskDelay`) |
| `uart_rx` | [`main/hal_esp.c`](main/hal_esp.c) | Reads SERIAL-jack UART1 (port 0) and posts `EVT_SERIAL_RX` | 1 ms open / 20 ms closed (mutex wait ≤ 500 ms) |
| `usb_lib` | [`main/radio_usb.c`](main/radio_usb.c) | Pumps USB Host Library events (hubs included) | ≤ 500 ms (`usb_host_lib_handle_events`) |
| `usb_serial` | [`main/radio_usb.c`](main/radio_usb.c) | Opens, closes, and configures radio USB ports 1–4; applies RTS/DTR; drains TX buffers | ≤ 500 ms (`ulTaskNotifyTake`, 10 ms during TX backoff) |
| `usb_client` | [`main/radio_usb.c`](main/radio_usb.c) | Opens new USB devices, reads descriptors, and posts attach/detach to `app_main` | ≤ 500 ms (`usb_host_client_handle_events`); `post_until_queued()` feeds TWDT during queue-full retries |

- **Reset behavior:** `CONFIG_ESP_TASK_WDT_TIMEOUT_S=3` and
  `CONFIG_ESP_TASK_WDT_PANIC=y` reset the chip if any subscribed task hangs.
  A full chip reset is safer than restarting a single FreeRTOS task that holds
  driver or USB host state. On TWDT expiry, `esp_task_wdt_isr_user_handler()`
  in [`main/watched_task.c`](main/watched_task.c) drops `BOARD_PTT_GPIO` low
  in IRAM via `gpio_ll_set_level()` before the 50–150 ms panic backtrace runs.
  Any unexpected exit of a long-lived watched task also aborts to force a
  fail-safe reset. On reboot, the bootloader hook and `app_main()` keep the
  on-board GPIO PTT closure output low, and the next session receives reset
  reason `WATCHDOG` (SPEC §8.5; aborts report `FAULT`). External USB-UART
  RTS/DTR state across reset is tracked in **#191**.
- **Bounded waits and intentional tripwire:**
  - `radio_usb_start()` bounds its startup wait in `app_main` and feeds the
    TWDT rather than blocking unboundedly.
  - `hal_serial_open()` and `hal_serial_close()` acquire `s_uart_lock` with
    `portMAX_DELAY` as an intentional TWDT tripwire: `uart_rx_task` holds
    `s_uart_lock` only across a ≤ 1 ms critical section, so stalling there
    signals a stuck UART driver or deadlock that should trigger a TWDT reset.
  - `post_until_queued()` in `usb_client` feeds the TWDT during queue-full
    retries so heavy CAT RX bursts do not false-trip `usb_client`, while
    `app_main` remains watched and still trips the TWDT if it stops draining
    the event queue.
- **USB control-transfer timeout (#89):** `espressif/usb_host_cdc_acm` 2.4.1
  hardcodes `CDC_ACM_CTRL_TIMEOUT_MS = 5000` ms with no Kconfig override.
  Keeping `usb_serial` on the 3 s TWDT intentionally treats a >3 s radio USB
  stall as a fail-safe reset; healthy radios answer `SET_CONTROL_LINE_STATE`
  and `SET_LINE_CODING` in <5 ms.
- **Compile-time and startup enforcement:** every long-lived task in `main/`
  is listed in `k_watched_tasks[]` in [`main/watched_task.c`](main/watched_task.c)
  and created via `watched_task_create()`. [`main/CMakeLists.txt`](main/CMakeLists.txt)
  adds `-include watched_task.h` so every `main/` translation unit is covered
  automatically. [`main/watched_task.h`](main/watched_task.h) uses
  `#pragma GCC poison` on `xTaskCreate*`, `xTaskCreateRestricted*`,
  `pthread_create`, `xTimerCreate*`, and `esp_timer_create` to reject
  unregistered direct task and timer creation at compile time. At startup,
  `app_main()` verifies `watched_task_subscribed_mask()` to confirm all
  expected tasks subscribed. SDK-owned stack tasks (NimBLE's `host_task` and
  `cdc_acm_host`'s internal task) manage their own blocking loops outside this
  6-task `main/` registry.
- **Testing exception and hardware verification (#90):** automated hung-task
  TWDT reset verification (QEMU/HIL) is deferred to **#90**; current CI covers
  ESP-IDF builds and host unit tests (`app_boot_reason()`). Device-verification
  checklist on real hardware (from the #147 review):
  - Radio USB attach/detach during heavy CAT bursts.
  - Radios with internal USB hubs.
  - RTS/DTR state after an ESP32-S3 reset across CP210x, FTDI, CH34x, and
    native CDC-ACM bridges (see **#191**).
  - GPIO4 (`BOARD_PTT_GPIO`) observed on an oscilloscope through a TWDT reset
    to confirm the immediate low transition in the TWDT ISR before the panic
    backtrace and no high glitch through reboot.

## Firmware version

`CMakeLists.txt` sets `PROJECT_VER` from the `fw-v<semver>` tags
([`fw_version.cmake`](../../cmake/fw_version.cmake);
[build system guide](../../../docs/references/index.md#esp-idf-build-system)),
so the version is in the image's app description and in `DEVICE_INFO`.
