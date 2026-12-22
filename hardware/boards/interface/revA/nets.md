<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-NC-SA-4.0
-->

# Revision A: nets between sheets

Every net that crosses a sheet boundary is listed here. Use exactly this name.
Rails are power symbols (`GND`, `+3V3`) or global labels; signals are global
labels. Nets that stay inside one sheet use local labels and are not listed.
A net that a sheet needs but this table lacks is added here in the same PR,
with its owner.

Net-name prefixes set the net class (`hardware/boards/README.md`):
`SW_` buck switching, `CLK_` clocks, `USB*_DP`/`USB*_DN` USB pairs, `AUD_`
analog audio, `HV_` above 50 V, `PTT_` PTT drive. Active-low names end in
`_N`.

## Rails

| Net | Kind | Source (sheet) | Loads (sheets) | Notes |
|---|---|---|---|---|
| `GND` | power symbol | — | all | One ground on both variants (ADR-0012 D6) |
| `+3V3` | power symbol | core_clock (buck) | all | 3.27–3.33 V synchronized (ADR-0004) |
| `VSYS` | global label | power_in_R / power_in_M | core_clock (buck input), usb (TPS7B8250) | Protected input rail: TPS2121 output (R), pi-filter output (M) |
| `VBUS_C` | global label | usb (USB-C receptacle, after the ferrite) | power_in_R, power_in_M | USB-C VBUS into the power input stage (ADR-0011 M4, R1) |
| `VIN_RADIO5V` | global label | power_in_M (join node ahead of the pi filter), power_in_R (0 Ω from `VSYS`) | usb (TPS7B8250) | ADR-0011 U2 |

## Signals

Direction is seen from the ESP32-S3 (module sheet). Pin numbers are fixed by
#66 in the GPIO table on the module sheet.

| Net | Dir | Other sheet | Reset state / rule |
|---|---|---|---|
| `USB_MCU_DP`, `USB_MCU_DN` | bidir | usb | ESP32-S3 native USB (GPIO20 D+, GPIO19 D−) to the routing switch S2 |
| `I2S_BCLK`, `I2S_WCLK` | in | audio | Codec is I²S master (ADR-0002) |
| `I2S_DOUT` | out | audio | MCU to codec DIN |
| `I2S_DIN` | in | audio | Codec DOUT to MCU |
| `I2C_SDA`, `I2C_SCL` | bidir / out | audio, serial_ptt, usb | Codec and TCA9534 on one bus; pull-ups on the module sheet |
| `CODEC_RESET_N` | out | audio | Low = reset; pull-down keeps the codec in reset while the MCU is |
| `CODEC_LDO_EN` | out | audio | Codec analog LDO enable (ADR-0011 table, staged power-up); pull-down = off |
| `RX_ATT_EN` | out | audio | RX attenuator PhotoMOS LED; pull-down = off (ADR-0012 D9) |
| `PTT_REQ` | out | serial_ptt | GPIO4 (fixed). Not a strapping or high-glitch pin |
| `PTT_LED_SENSE` | in (ADC1_CH5) | serial_ptt | PhotoMOS LED anode (PTT_LED_A) through R302 47 kΩ: PTT drive readback (ADR-0016 D3) |
| `PTT_STATUS` | in | serial_ptt | Gate output through 10 kΩ |
| `NRESET` | — | serial_ptt | ESP32-S3 EN (CHIP_PU). TLV803EA29 (serial_ptt) pulls it low; 10 kΩ pull-up and the UART0 header on the module sheet |
| `UART_TXD`, `UART_RXD` | out / in | serial_ptt | Data UART to the SERIAL-jack transceivers (not UART0) |
| `SERIAL_PWR_EN` | out | serial_ptt | MAX14778 load switch (0 Ω fitted by default) |
| `RING2_EN` | out | serial_ptt | Ring-2 3.3 V output; pull-down = off |
| `RING2_LIMIT` | in | serial_ptt | Limiter flag |
| `S1_OE`, `S2_OE` | out | usb | 10 kΩ pull-ups on the usb sheet = disconnected; glitch-free pins only (ADR-0012 D3) |
| `S1_SEL`, `S2_SEL` | out | usb | Switch selects |
| `HUB_RESET_N` | out | usb | Pull-down on the usb sheet; glitch-free pin |
| `HUB_SUSP_IND` | in | usb | USB2422 SUSP_IND through 1 kΩ; plain input, no pull |
| `RADIO_VBUS_EN` | out | usb | TPS2553-1 EN; 10 kΩ pull-down; glitch-free pin |
| `RADIO_VBUS_FAULT_N` | in | usb | TPS2553-1 FAULT, open drain, pull-up on the usb sheet |
| `RADIO_5V_EN` | out | usb | TPS7B8250 enable; pull-down = off |
| `VBUS_C_SENSE` | in (ADC) | usb | Divided USB-C VBUS level |
| `CHG_DET` | in (ADC) | usb | BQ24392 CHG_DET, divided |
| `CHG_AL_N` | in | usb | BQ24392 CHG_AL_N, open drain, pull-up |
| `USB_PWR_OFF` | out (open drain) | power_in_M | TPS26600 SHDN (internal pull-up: on when the MCU is off) |
| `EFUSE_FLT_N` | in | power_in_R, power_in_M | TPS26600 FLT, open drain, pull-up; both sheets may drive it (only one is fitted per variant) |
| `PWR_MUX_ST` | in | power_in_R | TPS2121 status (R only; the M build leaves it pulled up) |
| `IGN_SENSE` | in | power_in_M | Ignition sense, divided and clamped |
| `PWR_HOLD` | out | power_in_M | Holds the LM74800-Q1 on after ignition off; pull-down = off |
| `OSC_EN` | out | core_clock | 18.432 MHz oscillator enable |
| `BUCK_MODE` | out | core_clock | Selects PFM in suspend (ADR-0011 R3) by gating the sync clock; see core_clock |
| `CLK_MCLK` | — | core_clock → audio | 2.304 MHz to the codec MCLK through 33 Ω (ADR-0004) |
| `LED_STATUS` | — | serial_ptt expander U315 → module LED | Active low, sinks the LED |
| `CC1_SENSE`, `CC2_SENSE` | in (ADC) | usb | GPIO10 / GPIO7; CC through 1 kΩ, no capacitor |
| `PTT_OUT_A` | — | serial_ptt → audio | PhotoMOS closure to AUDIO ring 2 |

On the second I²C expander (serial_ptt U315), not on a GPIO: `S1_SEL`, `S2_SEL`, `OSC_EN`, `LED_STATUS`, `PTT_STATUS`, `RING2_LIMIT`, `CHG_AL_N`, `PWR_MUX_ST`. The pairing button (`PAIR_BTN_N`, GPIO9) stays on the module sheet.
