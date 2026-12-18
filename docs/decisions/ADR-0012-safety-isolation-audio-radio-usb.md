<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# ADR-0012: Safety, isolation, audio drive and radio USB power: switched radio VBUS, one PTT supervisor, SN6505B isolated supplies, headphone-driver TX drive

- **Status:** proposed
- **Date:** 2026-12-18
- **Issue:** #106 (parent: #116)
- **Supersedes (in part):** [ADR-0002](ADR-0002-audio-codec.md) and
  [ADR-0003](ADR-0003-radio-interface-circuits.md); see
  [What is superseded](#what-is-superseded-and-what-stands). It also corrects
  one statement each in ADR-0005, ADR-0006 and ADR-0008.

## Context

The pre-revision-A review (#116) found four groups of problems in the radio
interface and audio decisions, listed in #106:

1. the radio USB port has no VBUS, so radios whose USB chips sense VBUS can't
   enumerate ([constraints §3.1, §7](../requirements/constraints.md#31-sources),
   REQ-RIF-011);
2. the hardware PTT fail-safe has contradictions between ADR-0003, ADR-0004
   and ADR-0005, and weak points ([constraints §5, §6](../requirements/constraints.md#6-safety-and-fail-safe));
3. the discrete 2.304 MHz isolated supply is unprotected, and stopping it
   also stops the ADuM4160's supply;
4. the codec's line output can't drive the 600 Ω transformer, the transformer
   isn't rated for the assembly reflow profile, and two circuits (the RX
   attenuator switch, the ring-2 fault case) weren't specified.

Maintainer direction (2026-12-18): **adopt the fixes proposed in #106 as the
decision**, verify each finding and each fix with numbers, and mark any point
where verification shows a proposed fix to be wrong, unsafe or not buyable as
a **Deviation**, with the evidence and the replacement, keeping the issue's
own proposal visible.

The power stage that makes a 5 V rail for the radio port belongs to #105
(ADR-0011, drafted in parallel). This ADR states what it needs from that rail
([Interface to ADR-0011](#interface-to-adr-0011-power)) and doesn't design it.

## Verification of the findings

Each claim in #106 was checked against the datasheets in the
[reference index](../references/index.md) (documents not yet in the index are
linked directly and listed for addition). "Holds" means the datasheet numbers
support the claim.

### 1. Radio VBUS

| Claim | Evidence | Verdict |
|---|---|---|
| CP2105, CP2102(N) and CH342 need VBUS to attach | CP2105: VBUS is a sense input, 2.5 V minimum at the pin; behind the datasheet's 24 kΩ / 47 kΩ self-powered divider that is 2.5 × 71/47 = **3.78 V at the connector** ([CP2105](../references/index.md#silabs-cp2105-ds) Table 5, §10). CP2102N: VBUS high is VIO − 0.6 V ([CP2102N](../references/index.md#silabs-cp2102n-ds)). CH342: "when the loss of USB power is detected, CH342 will turn off the USB and sleep"; 1.7 V minimum ([CH342](../references/index.md#wch-ch342-ds)). A hub inside a radio uses its upstream VBUS_DET the same way ([USB2422](../references/index.md#microchip-usb2422-ds), pin 16) | **Holds** from the datasheets. How each radio wires its chip is not documented, so the per-radio result is a bench item (#115) |
| The DNP 3.3 V → BAT54 → 4.7 kΩ feed gives about 1.9 V behind a CP2105 divider | 3.0 V × 47 / (4.7 + 24 + 47) = 1.86 V, below 2.5 V | **Holds** |
| Without switchable VBUS, a reset or unpowered ESP32-S3 can't release RTS/DTR held by the radio's own USB-serial chip | The radio's chip is powered by the radio and keeps its modem lines until its host changes them. Removing VBUS makes a VBUS-sensing chip leave the bus (CH342 text above); a bus-powered chip loses power. Whether a self-powered CP2105 releases RTS/DTR when VBUS drops isn't stated in its datasheet | **Partly holds.** Switching VBUS off is the only hardware action the device has on that path, but its effect on RTS/DTR is chip-dependent and unverified (#115) |

### 2. PTT fail-safe

| Claim | Evidence | Verdict |
|---|---|---|
| The TPS3710 (open drain) has no input on the 2-input AND gate and can't be wired onto the push-pull TPS3839; ADR-0005 says "no external supervisor" | ADR-0003 Decision 2 uses both AND inputs (PTT_REQ, TPS3839 RESET). The TPS3839 output is push-pull ([TPS3839](../references/index.md#ti-tps3839-ds) §1); the TPS3710 output is open drain ([TPS3710](../references/index.md#ti-tps3710-ds) §1). ADR-0005 Decision 5 ends "no external supervisor", although R uses the same core | **Holds** |
| The TPS3839G33 threshold collides with the rail | V<sub>IT−</sub> 3.003 / 3.08 / 3.126 V, hysteresis 31 mV (release up to 3.157 V). The rail is 3.27–3.33 V when the buck is synchronized, and "≥ 3.135 V in dropout" (ADR-0004 Decision 5) | **Partly holds.** 144 mV of margin at the synchronized minimum, before load-step droop; **9 mV** in dropout, where ADR-0004 intends the logic to keep running through a normal crank |
| A 100 kΩ pull-down lets about 20 µA key PTT | The gate's V<sub>IH</sub> is 2.0 V at 2.7–3.6 V ([SN74LVC1G08](../references/index.md#ti-sn74lvc1g08-ds)): 2.0 V / 100 kΩ = **20 µA**. The guaranteed-low level (V<sub>IL</sub> 0.8 V) is reached at 8 µA | **Holds** as arithmetic. Whether RF rectified in a reset MCU's pin delivers 20 µA depends on layout; the margin is too small to argue from |
| Below 1.65 V the gate can drive 1.3 mA into the PhotoMOS (1.2 mA typical operate current) | The gate is specified from 1.65 V only. (1.65 − 1.14) V / 390 Ω = 1.3 mA; LED operate current 1.2 mA typical, 3.0 mA maximum ([AQY212EH](../references/index.md#panasonic-aqy21eh-ds)) | **Holds** as a case the datasheets don't exclude (it needs the gate output high with an input low, outside its specified supply range) |
| The BAT54 clamp exceeds the TPS3839's sink rating | V<sub>OL</sub> is specified at 0.5 mA (1.2–2.8 V) and 2 mA (≥ 2.8 V); the clamp asks for up to 8.5 mA | **Holds** (there is no "8 mA rating"; the specified test currents are lower still) |
| S1 OE pulled low at power-on exposes the radio's USB-serial chip to the host before the firmware runs | ADR-0003 Decision 6: the radio-port switch "powers up connected to hub port 1". OE = H is "Disconnect" ([TS3USB221A](../references/index.md#ti-ts3usb221a-ds) Table 7-1). A host that opens the radio's serial port can raise DTR/RTS before `WIRED_PORT_LOCK` is applied | **Holds** |
| The pairing button must not be on GPIO0 | GPIO0 is the boot-mode strapping pin, weak pull-up, sampled at reset ([ESP32-S3 datasheet](../references/index.md#esp32s3-ds) Table 3-1); the dev kit uses it ([`BOARD.md`](../../firmware/platform/esp-idf/BOARD.md)). A reset (watchdog, brownout) while the button is held enters ROM download mode and the device stays down until power-cycled | **Holds.** PTT stays off in that state (GPIO4 has no pull at reset), so it is an availability fault, not a keying fault |
| The hub's SUSP_IND tells a host from a charger without stopping Bluetooth | SUSP_IND is "negated: unconfigured, or configured and in USB Suspend; asserted: hub is configured, and is active" ([USB2422](../references/index.md#microchip-usb2422-ds), pin 17). A charger never configures the hub. The ESP32-S3 has one USB PHY, so detecting a host with its own device port would mean stopping the USB host stack for the radio | **Holds.** The pin is the NON_REM0 strap during reset; its active level is to be confirmed (#115) |

### 3. Isolated supply

| Claim | Evidence | Verdict |
|---|---|---|
| The Würth 760390014 is rated 300–620 kHz; at 2.304 MHz it "flux-walks into saturation" | The Würth datasheet lists "Switching Frequency 300–620 kHz" ([760390014](https://www.we-online.com/components/products/datasheet/760390014.pdf)). But a higher frequency lowers the volt-seconds per half cycle (3.3 V / (2 × 2.304 MHz) = 0.72 Vµs against the 11 Vµs the SN6505B needs, [SN6505B](../references/index.md#ti-sn6505b-ds) §9.2.2.5.1), so frequency alone can't saturate it | **Partly holds; the stated mechanism is wrong.** What does hold: the part is uncharacterized at 2.3 MHz (core loss, leakage ringing), and a discrete stage with no current limit turns any duty imbalance into DC primary current limited only by winding and switch resistance. A 1 % imbalance at 3.3 V is 33 mV across about 0.25 Ω: about 0.13 A |
| No current limit, no soft start | ADR-0003 says so itself ("no built-in current limit or soft start") | **Holds** |
| Stopping the stage when SERIAL is unused cuts the ADuM4160's side-2 supply | ADR-0003 Decision 5 stops the stage "when the SERIAL jack is unused"; Decision 6 feeds ADuM4160 side 2 from "a second transformer on the 2.304 MHz push-pull stage" | **Holds.** A radio on USB only is exactly the case with SERIAL unused |

### 4. Audio and ring 2

| Claim | Evidence | Verdict |
|---|---|---|
| The line outputs can't drive 600 Ω | "Stereo line output load resistance: 10 kΩ minimum"; "headphone output load resistance: 16 Ω minimum" ([TLV320AIC3104](../references/index.md#ti-tlv320aic3104-ds) §8.3). 600 Ω is 16.7 times below the line-output minimum | **Holds.** ADR-0002 hadn't chosen the line outputs; it left "line-out or headphone-driver drive" open |
| The SM-LP-5001E allows 240 °C reflow | Solder profile: 240 °C peak, 30 s above 235 °C ([SM-LP-5001](../references/index.md#bourns-sm-lp-5001-ds)) | **Holds** |
| JLCPCB reflows SAC305 at 245–250 °C | JLCPCB's published guidance gives a 235–250 °C peak window ([reflow soldering](https://jlcpcb.com/blog/reflow-soldering)); no machine profile for the standard service was found | **Partly holds.** The published window reaches 10 °C above the part's limit, and the standard service gives no control over the profile |
| A PTC on ring 2 fixes the −15 V fault (0.42 W in the BC857BS) | (3.9 + 15) V × 22 mA = 0.42 W against 200 mW per transistor at 25 °C, about 104 mW derated to 85 °C ([BC857BS](../references/index.md#nexperia-bc857bs-ds)). **But the limiter holds the fault current at 22 mA, below the hold current of any 50–100 mA PTC, so the PTC never trips** | **The fault holds; the fix alone does not work.** See Deviation D-4 |
| LP5907 PSRR at 300 mV headroom is unverified | PSRR is specified at V<sub>IN</sub> = V<sub>OUT</sub> + 1 V only ([LP5907](../references/index.md#ti-lp5907-ds) §5.5); the TPS7A20 datasheet has PSRR-versus-V<sub>IN</sub> curves ([TPS7A20](../references/index.md#ti-tps7a20-ds) Fig. 5-61) | **Holds.** Not answerable from the LP5907 datasheet; bench item |
| MAX14778 and TRS3221E charge pumps may raise the HF noise floor | Neither datasheet gives a charge-pump frequency ([TRS3221E](../references/index.md#ti-trs3221e-ds); the MAX14778 datasheet couldn't be re-read, ADI blocks download) | **Unverified from datasheets.** Bench item (#115) |

## Options considered

Alternatives are short because the direction is to adopt the issue's fixes.

| Block | Option | Pros | Cons | Sources |
|---|---|---|---|---|
| Radio VBUS | **A. Switched, current-limited, reverse-blocking 5 V** (TPS2553-class) | VBUS-sensing radios attach; off by default; firmware can remove it | Needs a 5 V source in both host modes (#105); the device now supplies power on one more port | [TPS2553](../references/index.md#ti-tps2553-ds) |
| | B. Keep "no VBUS" with DNP test feeds (ADR-0003) | No power path | FT-891, FT-710, FT-991A and X6100 likely lose CAT; no way to detach the radio's chip | ADR-0003 |
| | C. Sense-only feed through a resistor | µA only | Fails behind a CP2105 divider from 3.3 V; from 5 V it works for sense inputs but not for bus-powered chips | Verification table 1 |
| PTT supervisor | **A. One open-drain 2.93 V supervisor, wired with the TPS3710 onto one PTT-enable node** | One circuit on both variants; valid from 0.7 V | The MCU can run up to 0.13 V below its 3.0 V minimum before reset | [TLV803E](https://www.ti.com/lit/ds/symlink/tlv803e.pdf) |
| | B. Keep the TPS3839G33 and add a 3-input gate | No new part type | 9 mV margin in dropout; push-pull can't share a node | [TPS3839](../references/index.md#ti-tps3839-ds) |
| | C. ESP32-S3 brown-out detector only (ADR-0005) | No part | Rejected in ADR-0003: approximate, set by firmware, nothing specified below the operating range | [ESP-IDF brownout](../references/index.md#esp-idf-s3-brownout-kconfig) |
| Host detection | **A. USB2422 SUSP_IND** | No part; Bluetooth and the radio USB host keep running | The hub must be out of reset whenever USB-C VBUS is present | [USB2422](../references/index.md#microchip-usb2422-ds) |
| | B. CC or BC1.2 sensing | Works with the hub in reset | CC shows current capability, not a data host; BC1.2 needs a detector on D+/D− | [USB Type-C R2.0](../references/index.md#usb-typec-r20) |
| Isolated supply | **A. SN6505B clocked at 1.152 MHz** (switches at 576 kHz) | 1.7 A current clamp, soft start, slew-rate control; transformer inside its rated range | Four harmonics in 15 m and 10 m | [SN6505B](../references/index.md#ti-sn6505b-ds) |
| | B. UCC12040 | No transformer to buy | 4.5–5.5 V input only; its converter runs near 8 MHz (16 MHz clock), inside HF | [UCC12040](https://www.ti.com/lit/ds/symlink/ucc12040.pdf) |
| | C. ISOW7721 | Supply and data isolator in one part | 60 mA maximum at 3.3 V → 3.3 V against a 60 mA design load; 25 MHz converter between the 12 m and 10 m bands; 46 % efficiency | [ISOW7721](https://www.ti.com/lit/ds/symlink/isow7721.pdf) |
| | D. Keep the discrete 2.304 MHz stage and add protection | Adds no HF line | Still unproven magnetics and a custom protection circuit | ADR-0003 |
| TX drive into 600 Ω | **A. Codec headphone drivers HPLOUT/HPLCOM, differential** | No part; 25 times current margin | Left channel only (TX is mono) | [TLV320AIC3104](../references/index.md#ti-tlv320aic3104-ds) §10.3.7 |
| | B. Op-amp buffer (OPA2322, TLV9062) | Rail-to-rail | Two more parts and a supply filter for nothing the codec can't do | [OPA2322](https://www.ti.com/lit/ds/symlink/opa2322.pdf), [TLV9062](https://www.ti.com/lit/ds/symlink/tlv9062.pdf) |

## Decision

Deviations from the fixes named in #106 are marked **Deviation D-n** and
collected in [Deviations](#deviations-from-the-fixes-named-in-106).

### 1. Radio USB VBUS: switched, current-limited 5 V (reverses REQ-RIF-011)

- The radio USB-A VBUS pin is fed from a 5 V rail (`5V_RADIO`, from ADR-0011)
  through a **TPS2553DBVR-1** (enable active high, latch-off on fault),
  R<sub>ILIM</sub> = 210 kΩ 1 %: current limit **110 / 130 / 150 mA**
  (minimum / typical / maximum, [TPS2553](../references/index.md#ti-tps2553-ds) §6.5).
  The minimum is above USB's 100 mA unit load; the maximum caps what an IC-705
  can take for charging, and the switch then latches off.
- **Off by default:** `RADIO_VBUS_EN` has a 10 kΩ pull-down, so VBUS is off at
  power-on, in reset and with the MCU unpowered. `RADIO_VBUS_FAULT` (open
  drain) goes to a GPIO.
- **Reverse blocking:** 1 µA maximum from a radio that drives its VBUS pin
  (V<sub>OUT</sub> 6.5 V, V<sub>IN</sub> 0 V), and a reverse-voltage comparator
  that opens the switch when the output is above the input.
- **Margin:** with 4.75 V at the switch input, a CP2105 behind its divider sees
  4.75 × 47/71 = 3.14 V against 2.5 V; the 3.78 V the connector needs is met
  with 0.97 V to spare.
- At the connector: 4.7 µF, a TVS with at least 5.5 V stand-off, and a ferrite.
- ADR-0003's three DNP test feeds (sense-only, 3.3 V bypass, USB-C bypass) are
  **removed**.
- **With the ADuM4160 fitted**, the radio's VBUS return is the isolated USB
  ground, so VBUS must come from the isolated side (Decision 7). A switch fed
  from the device's 5 V rail would bridge the barrier.
- **Deviation D-1:** the issue's alternate, AP22811, has a fixed 2.2–3.2 A
  limit and no adjustment ([AP22811](https://www.diodes.com/assets/Datasheets/AP22811.pdf)),
  so it can't give 100–250 mA. The alternate is recorded under
  [Sourcing](#sourcing).

### 2. One PTT supervisor and a two-switch PTT drive

```text
3V3 ─ 10 kΩ ─┬─ nRESET ── ESP32-S3 EN (CHIP_PU), UART0 header
             └─ TLV803EA29 RESET (open drain; asserts below 2.93 V, valid from 0.7 V)

3V3 ─ 22 kΩ ─┬─ PTT_EN ──┬── SN74LVC1G08 input A
   1 nF to GND┘           ├── Q1 gate (BSS138)
                          ├── BAT54 anode; cathode to nRESET   (reset pulls PTT_EN low, not the reverse)
                          ├── TPS3710 OUT (open drain; variant M: input below 7.0 V, ADR-0004)
                          └── 100 kΩ ── GPIO PTT_EN_SENSE

ESP32-S3 GPIO4 PTT_REQ ── ferrite ── 1 kΩ ──┬── SN74LVC1G08 input B
                                  4.7 kΩ to GND, 10 nF to GND

SN74LVC1G08 output Y ── 270 Ω ── PhotoMOS LED (AQY212EHAX) ── Q1 drain;  Q1 source to GND
                    └── 1 kΩ ── red status LED ── Q1 drain
                    └── 10 kΩ ── GPIO PTT_STATUS
```

- **Supervisor: TLV803EA29DBZR** (open drain, active low, SOT-23-3):
  V<sub>IT−</sub> 2.93 V ± 2 % over −40 to +125 °C (**2.871–2.989 V**),
  hysteresis 0.9–1.5 % (release at 3.034 V at most), output valid from
  V<sub>DD</sub> = 0.7 V, reset delay 130 / 200 / 270 ms, 10 µs glitch
  immunity at 5 % overdrive ([TLV803E](https://www.ti.com/lit/ds/symlink/tlv803e.pdf), electrical and timing tables).
  It replaces the TPS3839G33 and is fitted on **both variants** (this corrects
  ADR-0005's "no external supervisor").
  - Margin to the rail: 3.27 − 2.989 = **281 mV** synchronized; 3.135 − 2.989 =
    **146 mV** in dropout (was 144 mV and 9 mV).
  - Cost of the lower threshold: between 2.871 V and 3.0 V the ESP32-S3 runs up
    to 129 mV below its 3.0 V minimum
    ([module datasheet](../references/index.md#esp32s3-mini1-ds) Table 6-2).
    PTT doesn't depend on the MCU there (below), and the ESP-IDF brown-out
    detector stays enabled as a second reset source.
  - **Deviation D-2:** the issue names "2.93 V (TPS3840DL30 / TPS3808)".
    Neither part has that threshold: the TPS3840DL30 is 3.00 V ± 1.5 %
    (2.955–3.045 V; the TPS3840 comes in 100 mV steps), and the TPS3808 fixed
    options are 3.07 V (G33) and 2.79 V (G30). The TLV803EA29 is the open-drain
    2.93 V part, and its SOT-23-3 "803" pinout has other makers. The
    TPS3840DL30 remains a workable choice (90 mV margin in dropout, MCU at most
    45 mV under its minimum) but is single-source and a different footprint.
- **PTT_EN node:** the supervisor and, on variant M, the TPS3710 pull one node
  low. A BAT54 lets nRESET pull PTT_EN low without letting the TPS3710 reset
  the MCU (ADR-0004 keeps the logic running through a crank). With nRESET low,
  PTT_EN is at most V<sub>OL</sub> + V<sub>F</sub> ≈ 0.05 + 0.35 V = 0.4 V,
  below the gate's 0.8 V V<sub>IL</sub> and Q1's threshold (0.8 V minimum at
  25 °C, about 0.68 V at 85 °C, where V<sub>F</sub> is lower too).
- **Two switches in series with the PhotoMOS LED** (an addition to the issue's
  fix, which by itself leaves the gate's unspecified range open): the AND gate
  on the high side and Q1 on the low side, whose gate is PTT_EN directly. The
  BAT54 backup clamp of ADR-0003 is deleted.
- **PTT_REQ impedance:** 4.7 kΩ to ground at the gate input, with a ferrite,
  1 kΩ and 10 nF (corner 16 kHz). The input stays below V<sub>IL</sub> up to
  0.8 V / 4.7 kΩ = **170 µA** of injected current (8 µA before) and can't
  reach V<sub>IH</sub> below 425 µA (20 µA before). An ESP32-S3 weak pull-up
  enabled by mistake (about 45 kΩ) gives 0.31 V: still low. The driven high
  level is 3.3 × 4.7/5.7 = 2.72 V against 2.0 V.
- **LED current:** (3.1 − 1.14 − 0.06) V / 270 Ω ≈ 7 mA nominal; about 5 mA at
  a 3.0 V rail, V<sub>F</sub> 1.35 V (cold) and V<sub>OH</sub> 2.8 V, against
  3.0 mA maximum operate current and the 5–30 mA recommended range.
- **Hardware dead-man stage (the issue asks to evaluate it):** an AC-coupled
  drive (PTT_REQ toggled by the PTT task; series capacitor and diode pump into
  input B) would drop PTT within tens of milliseconds of a hung task or a
  stuck-high pin, instead of the watchdog's seconds. It does not bound TX time
  for firmware that runs but misbehaves, so it doesn't replace the max-TX
  timer, whether or not `MAX_TX_S = 0` is allowed. **Revision A reserves the
  footprints** (capacitor, dual Schottky, RC) with a 0 Ω link selecting static
  drive. Fitting it is a maintainer question, because ADR-0003 rejected
  external PTT hardware and the HAL would change.

### 3. USB switches and hub default to disconnected

- **S1 OE and S2 OE: 10 kΩ pull-ups to 3.3 V** ("Disconnect"). The radio port
  reaches neither the hub nor the MCU at power-on, in reset, or with the MCU
  unpowered. Firmware connects S1 after it has applied `WIRED_PORT_LOCK` and
  chosen the host mode. This reverses ADR-0003 Decision 6's "powers up
  connected to hub port 1"; plain-port use now starts about a second later.
- **Hub RESET_N: pull-down.** Firmware releases it when USB-C VBUS is present.
- These three signals, which are held by pull resistors while the MCU is in
  reset, go on GPIOs with **no power-up glitch and no strapping function**:
  GPIO21 or GPIO33–GPIO42 (the [ESP32-S3 datasheet](../references/index.md#esp32s3-ds)
  Table 2-2 lists glitches on GPIO1–GPIO20 only; GPIO18–GPIO20 have a
  high-level glitch).

### 4. Pairing button off the strapping pins

- The pairing button moves to an **RTC-capable GPIO that is not GPIO0, 3, 45
  or 46** (proposed: GPIO9), active low, 10 kΩ pull-up, 100 nF.
- GPIO0 keeps a 10 kΩ pull-up and goes only to the UART0 programming header
  (REQ-FW-008). No user control touches a strapping pin.

### 5. Host or charger: USB2422 SUSP_IND

- SUSP_IND (pin 17) goes to a GPIO through 1 kΩ. The pin is the NON_REM0
  strap while the hub is in reset (internal pull-down: both ports removable),
  so the GPIO stays a plain input with no pull.
- Firmware: USB-C VBUS present → release the hub from reset → SUSP_IND
  asserted means a host has configured the hub (REQ-HOST-006), negated means a
  charger or a suspended host. The ESP32-S3's own USB port keeps serving the
  radio in Bluetooth mode until a host is confirmed.

### 6. Isolated jack supply: SN6505B at 576 kHz

- **SN6505BDBVR**, CLK = 1.152 MHz (the 2.304 MHz master clock through one
  more SN74LVC1G80), so it switches at **576 kHz**; **Würth 760390014**
  (1:1.3), Schottky full-wave rectifier (about 3.9 V), LDO to 3.3 V_ISO.
  This is the fallback ADR-0003 already named, and the issue's first choice.
- **Numbers:** applied volt-seconds 3.3 V / (2 × 576 kHz) = 2.9 Vµs (5.0 Vµs
  if the clock fails and the part falls back to its internal 363 kHz minimum)
  against the 11 Vµs class of the transformer; 576 kHz is inside the
  transformer's 300–620 kHz; load 40 mA (design 60 mA) against a 1.42 A
  minimum current clamp; soft start 4 ms typical.
- `ISO_PWR_EN` (pull-down: off) stays, and firmware may still stop this stage
  when the SERIAL jack is unused, because the ADuM4160 no longer depends on it
  (Decision 7).
- **Cost that the maintainer must see:** 576 kHz has harmonics in two HF
  bands: 21.312 MHz (37th, 15 m), 28.224, 28.800 and 29.376 MHz (49th–51st,
  10 m). No clock from 50 to 800 kHz (the SN6505B's range) avoids every HF
  band, since the harmonic spacing is narrower than the 10 m band. ADR-0003's
  direction 3 ("every switching stage … must keep its harmonics out of the HF
  amateur bands") is therefore **not met** by the issue's fix. The lines are
  high-order, odd ones dominate, and slew-rate control, a centre-tap LC filter
  and a ground pour under the stage reduce them; their level is a bench item
  (#115). With spread spectrum (internal clock) the energy would land in every
  band instead, so the external clock is kept.
- UCC12040 and ISOW7721 (also named in the issue) are rejected for the reasons
  in the options table.

### 7. ADuM4160 supply, separate from the jack supply

Only when the ADuM4160 is fitted (a variant M option, REQ-ISO-003):

- **A second SN6505BDBVR** on the same 1.152 MHz clock, with its own enable
  (`USB_ISO_PWR_EN`, pull-down: off) and a **Würth 760390015** (1:2.1) →
  rectifier (about 6.2 V; Würth gives the ratio as 1:2, TI's table as 1:2.1) → 5 V LDO → `5V_USB_ISO`, referenced to the radio
  USB ground.
- `5V_USB_ISO` feeds ADuM4160 VBUS2 (its internal regulator makes VDD2) and,
  through a second TPS2553 on the isolated side with its enable tied on, the
  radio's VBUS. Turning `USB_ISO_PWR_EN` off removes the radio's VBUS and the
  isolator's downstream side together; that is the VBUS switch in this fitting.
- Side 1 runs from 3.3 V with VBUS1 tied to VDD1.
- When the ADuM4160 isn't fitted, its footprint is bridged by 0 Ω links and
  Decision 1's switch feeds VBUS from `5V_RADIO`.

### 8. TX drive: the codec's headphone drivers, differential

- The TX transformer primary is driven by **HPLOUT and HPLCOM**, with HPLCOM
  set as "differential of HPLOUT" (page 0, register 37, D5–D4 = 00). The line
  outputs are not used for TX. Short-circuit protection for the high-power
  drivers is enabled (§10.3.10).
- **Drive capability:** full scale is 0.707 Vrms per leg, 1.414 Vrms = 4.0 Vpp
  differential. The load is 600 Ω reflected plus two windings of 115 Ω ± 15 %:
  830 Ω, 2.4 mA peak. The drivers are rated for 30 mW into 16 Ω (61 mA peak).
- **Level at the radio:** 4.0 Vpp × 600 / 830 = **2.9 Vpp into 600 Ω**
  (2.78 Vpp at the highest winding resistance), above the 2.5 Vpp of
  REQ-AUD-010 at 0 dB output gain; 3.9 Vpp into a 10 kΩ input. Each leg swings
  1.35 ± 1.0 V on the 3.0 V supply.
- **Variant R with the 0 Ω bypass (single-ended, HPLOUT only):** 2.0 Vpp at
  full scale. 2.5 Vpp needs +2 dB of output gain and the 1.5 V common-mode
  setting, leaving 0.24 V to each rail; the datasheet doesn't specify the
  swing limit, so this is a bench item. Until then the non-isolated fitting
  guarantees **2.0 Vpp** (proposed REQ-AUD-010 edit).
- The op-amp buffer option is not used.

### 9. Audio transformer rated for the reflow profile

- **Deviation D-5: no 260 °C part was found.** The distributor search
  (2026-12-18) found no surface-mount 600 Ω : 600 Ω transformer that states a
  260 °C reflow peak and covers −40 to +85 °C:

  | Part | Reflow peak | Operating range | Stock |
  |---|---|---|---|
  | Bourns SM-LP-5001E (ADR-0002) | 240 °C | −40 to +85 °C (datasheet REV. 07/25; older copies say −20 °C) | Digi-Key 28,111; Mouser 17,974 |
  | Bourns SM-LP-5002 | 240 °C | −40 to +85 °C | In stock at both |
  | Vigortronix VTX-134-002 | 235 °C, 240 °C maximum | −25 to +95 °C | Digi-Key only |
  | Tamura TTC-5023 | Not readable | −20 to +85 °C | None; 32 weeks |
  | Pulse T6003NL | 245 °C | 0 to +70 °C | No offer |

- **Replacement: keep the SM-LP-5001E and keep it out of the reflow oven.** It
  is soldered by hand or by selective soldering **after** reflow, with pads
  lengthened for an iron. Only variant M fits the two transformers (variant R
  fits the 0 Ω bypass), so this is two parts on the lower-volume build.
- Through-hole fallback: **Triad TY-145P** (600 CT : 600 CT, −40 to +85 °C,
  +20 dBm, 44 / 58 Ω; Digi-Key 8,307, Mouser 2,667). At 20.6 × 17.8 × 18.8 mm
  it changes the board and the enclosure, so it is not the default.
- Asking the assembler for a 240 °C-peak profile is not available in the
  standard service the project targets (REQ-MFG-001).

### 10. RX attenuator switch (radio side)

```text
tip ── ferrite ── C0G to sleeve ── DC block ── R_A 1.5 kΩ ──┬── RX transformer primary ── sleeve
                                                            └── R_B 180 Ω ── PhotoMOS (AQY212EHAX) ── sleeve
RX transformer secondary ── 10 kΩ termination ── RC ── codec LINE1L differential input (dual Schottky clamp to AVDD/AGND)
```

- The switch is a second **AQY212EHAX**. Its LED is driven from the device
  side, so it needs no isolated supply and works with the jack supply off.
- **LED on = attenuated:** 180 Ω in parallel with the primary (at least
  3.5 kΩ) gives 173 Ω / (1.5 kΩ + 173 Ω) = **−19.7 dB**; full scale is then
  about 6.6 Vrms at the jack, and R_A dissipates 23 mW there (0603).
- **LED off = not attenuated** (also the power-on state): R_A costs 1.8–3.1 dB
  into the primary's 3.5–6.7 kΩ. Input impedance is about 5–8 kΩ; the
  transformer's 7.5 kΩ minimum shunt loss sets that ceiling
  ([SM-LP-5001](../references/index.md#bourns-sm-lp-5001-ds)), so "high
  impedance" in REQ-AUD-009 can't mean more with transformer coupling.
- A normally-closed PhotoMOS would make "attenuated" the power-on state, but
  the 60 V normally-closed parts were not in stock (AQW612EHAX: 0 at Mouser,
  234 days; AQY412EHAX: 11 at Mouser, 2026-12-18). A hot speaker output with
  the attenuator off overloads the input but damages nothing: R_A and the clamp
  limit the codec pin current to about 5 mA peak.
- On variant R with the bypass fitted, the same network feeds the codec input
  single-ended. Values are starting points for #67 (simulation, then bench).

### 11. Codec analog LDO

- **LP5907MFX-3.0/NOPB stays** the AVDD/DRVDD regulator, and
  **TPS7A2030PDBVR stays** its alternate; both are SOT-23-5 with the same
  pinout, so the choice is a BOM change.
- Both datasheets specify PSRR only at V<sub>IN</sub> = V<sub>OUT</sub> + 1 V
  (LP5907: 82 dB at 1 kHz, 60 dB at 100 kHz; TPS7A20: 95, 75 and 45 dB at
  1 kHz, 100 kHz and 1 MHz). Neither gives a figure at 300 mV, so the question
  in #106 can't be closed on paper. Dropout is not the limit (about 10 mV at
  the codec's 20 mA, by scaling). The bench comparison in #115 decides; no
  schematic change follows from either result.

### 12. Ring-2 3.3 V output: clamp plus PTC

- **Deviation D-4:** a 50–100 mA PTC alone doesn't trip, because the limiter
  holds 22 mA (verification table 4). The fix is two parts:
  1. a **Schottky clamp** (B5819W, 1 A, 40 V; already in the BOM) from
     jack-domain ground to the node between the BAT54 and the PhotoMOS, so a
     negative voltage on ring 2 can't pull that node below about −0.4 V. The
     pass transistor then sees about 4 V whatever the fault: 4 V × 22 mA =
     **90 mW**, inside the 104 mW it has at 85 °C;
  2. a **PTC** between the PhotoMOS and the 10 Ω jack resistor, 30 V or more,
     **Bourns MF-USMF010-2** (1210, 30 V, 0.10 A hold, 0.30 A trip, 0.8–15 Ω,
     0.6 s to trip at 0.5 A), which limits the clamp current when the −15 V
     source is stiff. The 100 mA class is needed: a 50 mA part holds only
     20 mA at 85 °C, below the limiter's 22 mA, and would trip in normal use;
     this one holds 50 mA at 85 °C
     ([MF-USMF](https://www.bourns.com/docs/Product-Datasheets/mfusmf.pdf)).
     Until it trips the current is about 15 V / (2.5 + 10 + 0.8) Ω ≈ 1.1 A,
     inside the PhotoMOS's 1.5 A peak rating but above its 0.55 A continuous
     rating, so the trip time matters (bench item 10); raising the jack
     resistor from 10 Ω to 22 Ω (0.6 A) is the fallback. The PTC adds about
     0.1 V of drop at 20 mA (0.3 V at its highest resistance).
- The clamp sits on the supply side of the PhotoMOS, so with ring 2 off the
  contact still sees only the open PhotoMOS (60 V, either polarity), as the
  KX2 cable requires.
- `RING2_LIMIT` still tells firmware to switch ring 2 off within milliseconds.
- A larger pass transistor (SOT-223) would also survive 0.42 W; the clamp was
  chosen because it also covers a stiff source.

### 13. SERIAL-jack charge pumps

- Ferrite (600 Ω at 100 MHz class) and 1 µF + 100 nF **π-filters on the
  MAX14778 and TRS3221E supply pins**, with the charge-pump capacitors inside
  the jack-domain pour.
- The TRS3221E stays in FORCEOFF outside RS-232 mode (ADR-0003), which stops
  its pump. If the MAX14778's pumps are audible on HF (#115), the jack-domain
  supply is switched off whenever the SERIAL jack is unused; the footprints
  already allow it (`ISO_PWR_EN`; on variant R a load switch footprint in place
  of the 0 Ω link).

### PTT fail-safe argument

The AUDIO-jack closure conducts only when the PhotoMOS LED carries current,
which needs **both** series switches on. Guaranteed off below 0.4 mA of LED
current ([AQY212EH](../references/index.md#panasonic-aqy21eh-ds)).

| Condition | PTT_EN / Q1 | Gate | Result |
|---|---|---|---|
| Rail below 0.7 V (supervisor not yet valid) | PTT_EN can't exceed the rail, below Q1's threshold and the LED's forward voltage (about 0.9–1.0 V at 0.4 mA) | Unpowered | **Open:** no path can carry 0.4 mA |
| 0.7 V to 1.65 V | Supervisor valid and low → Q1 off (leakage 0.5 µA) | Unspecified | **Open,** whatever the gate does (the case that ADR-0003 left to a bench test) |
| 1.65 V to V<sub>IT−</sub> (2.871–2.989 V): brownout, slow ramp | Low → Q1 off | Input A low → output low | **Open,** two ways |
| Rail back above 3.034 V | Low for 130–270 ms more | Low | **Open** during the delay |
| MCU in reset (EN low, software, watchdog or brown-out reset) | High | GPIO4 is high-impedance with no pull at reset; 4.7 kΩ holds input B low | **Open** |
| MCU unpowered or absent, GPIO4 trace open | High | 4.7 kΩ at the gate input holds B low | **Open** |
| GPIO4 floating with 170 µA injected (RF, leakage), or its weak pull-up enabled | High | B stays below V<sub>IL</sub> | **Open** |
| Boot: straps, ROM, bootloader | High after the delay | GPIO4 isn't a strapping pin; its only power-up glitch is low-level (60 µs); the bootloader hook drives it low | **Open** |
| Pairing button held through a reset | — | No strapping pin is on a user control | Normal boot; **open** |
| Variant M input below 7.0 V (crank) | TPS3710 pulls PTT_EN low; the MCU keeps running and reads `PTT_EN_SENSE` | Low | **Open;** firmware reports it |
| Firmware lock-up | High | Watchdog reset within seconds, then as "MCU in reset" | **Open** after the watchdog time (unchanged; the dead-man option would shorten it) |

Not covered, as before: a single hardware fault that turns a series switch on
(gate output stuck high **and** Q1 on is the normal keyed state, so a
stuck-high gate output keys the radio while the rail is good), and firmware
that runs but holds PTT_REQ high. The max-TX timer and the radio's own
time-out timer remain the defenses.

**PTT sent as RTS/DTR to the radio's own USB-serial chip** is outside this
circuit. At power-on, reset and MCU power loss the radio port is disconnected
(S1 OE high) and its VBUS is off (pull-down). Whether that makes a given
radio's chip release RTS/DTR is chip-dependent and unverified (#115); until
measured, it must not be described as a hardware fail-safe.

### Deviations from the fixes named in #106

| # | Issue's fix | Evidence | Replacement |
|---|---|---|---|
| D-1 | AP22811 as the VBUS switch alternate | Fixed 2.2–3.2 A limit | TPS2553DBVR-1; alternate under Sourcing |
| D-2 | "2.93 V" supervisor TPS3840DL30 or TPS3808 | TPS3840DL30 is 3.00 V; no TPS3808 option is 2.93 V | TLV803EA29DBZR (2.93 V, open drain) |
| D-3 | SN6505B, UCC12040 or ISOW7721 | UCC12040 needs 4.5–5.5 V and switches inside HF; ISOW7721 has no load margin and a 25 MHz converter | SN6505B only, with its four HF lines stated |
| D-4 | A PTC on ring 2 | The limiter holds 22 mA, below any such PTC's hold current | Schottky clamp plus the PTC |
| D-5 | A 260 °C reflow-rated audio transformer | None found that is surface-mount, 600:600 and −40 to +85 °C (Decision 9) | SM-LP-5001E soldered after reflow; TY-145P as the through-hole fallback |

## Sourcing

Digi-Key and Mouser, checked live on 2026-12-18; unit price at 100, USD.
"Active" is the Digi-Key lifecycle status; Mouser showed no lifecycle flag
unless noted.

| Part | Role | Digi-Key | Mouser | Alternate |
|---|---|---|---|---|
| TPS2553DBVR-1 (TI) | Radio VBUS switch | Active; **0**, 26 weeks; $0.72 | 240 (15,000 due 2027-01-06); $0.73 | Diodes **AP22653AW6-7** (latch-off; Active; 177,218 / 13,731; $0.26 / $0.22), the maker's replacement for the AP2553A, which is pin-compatible with the TPS2553 but **NRND**. AP22653 pinout against the TPS2553: **to verify** |
| TLV803EA29DBZR (TI) | Supervisor | Active; **0**, 26 weeks; $0.40 | **1**; $0.40 | Diodes **APX803S-29SA-7**: same pinout (GND / RESET / VCC), 2.89–2.97 V at 25 °C (no limits over temperature), 140–280 ms, −40 to +85 °C; Active; 6,000 at Digi-Key, 0 at Mouser (112 days); $0.15. Microchip MIC803-29D3VM3-TR: same pinout, 2.82–3.00 V; Active; no stock. onsemi's 803 parts are end of life |
| TPS3840DL30DBVR (TI) | Supervisor named in #106 | Active; **0** | 258; $0.69 | TPS3840DL29DBVR (2.9 V): 6,527 / 768 |
| SN6505BDBVR (TI) | Isolated supply driver | Active; **0**, 26 weeks; $1.76 | **0** | **SN6505BQDBVRQ1** (same part, AEC-Q100): Active; 110 / 6,960; $2.22 / $2.26. Buy this one until the commercial part is back |
| 760390014 (Würth, 1:1.3) | Jack supply transformer | Active; 42,406; $1.72 | 10,327; $1.61 | Würth 750313638 (1:1.3, TI table); Bourns HCT-SM-1.3-8-2 (TI table; stock not checked). Coilcraft DA2303-AL isn't at either distributor |
| 760390015 (Würth, 1:2) | USB isolated supply transformer | Active; 28,744; $1.62 | 24,500; $1.51 | Würth 750313626 (1:2.1, TI table) |
| SM-LP-5001E (Bourns) | Audio transformer | Active; 28,111; $1.95 | 17,974; $1.95 | SM-LP-5001 (tubes): 5,544 / 3,716; Triad TY-145P (through-hole): 8,307 / 2,667; $5.00 / $4.83 |
| MF-USMF010-2 (Bourns) | Ring-2 PTC | Active; 130,165; $0.24 | 84,281; $0.24 | A second maker's 1210, 30 V, 0.10 A part: **to choose** (Littelfuse 1210L series; the 0.05 A parts from Littelfuse and Bel were checked and are too small) |
| BSS138 | PTT low-side switch | Diodes BSS138-7-F: Active; 949,344; $0.09 | 971,569; $0.09 | onsemi BSS138 (Mouser 595,697), BSS138LT1G (Digi-Key 715,820); Nexperia BSS138BK |
| SN74LVC1G08DBVR (TI) | PTT gate (unchanged) | Active; 177,815; $0.07 | 106,843; $0.08 | Nexperia 74LVC1G08GW: 448,128 / 489,320 |
| AQY212EHAX (Panasonic) | RX attenuator switch (second use) | As ADR-0003; not rechecked | — | — |
| LP5907MFX-3.0/NOPB (TI) | Codec LDO (unchanged) | Active; 17,199; $0.41 | 21,770; $0.42 | TPS7A2030PDBVR: Active; 45,064 at Digi-Key, 0 at Mouser; $0.25 |
| TLV320AIC3104IRHBR (TI) | Codec (unchanged) | Active; **0**, 26 weeks; $3.17 | 51; $3.21 | As ADR-0002 |
| ADUM4160BRWZ (ADI) | USB isolator option (unchanged) | Tube: Active; 1,413; $11.91. Reel (-RL): 0, 41 weeks | **Not sold in this region** | None: one maker, one distributor |

All parts above are listed RoHS-compliant. Two-source status: met for the
transformers, PTC, FET, gate and LDO; met only through the listed alternate
for the VBUS switch, supervisor and SN6505B; **not met** for the ADuM4160.

## Consequences

### What is superseded and what stands

| Record | Superseded by this ADR | Stands |
|---|---|---|
| ADR-0002 | "Decide line-out or headphone-driver drive" and the level plan's differential **line-output** TX drive (→ Decision 8); the transformer part and its "verify with JLCPCB" (→ Decision 9); the unspecified attenuator switch (→ Decision 10) | Codec choice and alternates; clocking and PLL settings; supplies (LP5907-3.0, TPS7A2018); isolation fitting per variant and its open question; RF hardening; the RX level plan |
| ADR-0003 | Decision 2's drive circuit (TPS3839G33, 100 kΩ pull-down, backup clamp) (→ Decision 2); Decision 4 and maintainer decisions 1 and 5 in its Context ("no radio VBUS", DNP test feeds) (→ Decision 1); Decision 5's discrete 2.304 MHz stage (→ Decision 6); in Decision 6, the radio-port switch's power-on state and the ADuM4160 supply (→ Decisions 3, 7); the ring-2 fault handling in Decision 1 (→ Decision 12) | SERIAL-jack switching (MAX14778, TRS3221E, CI-V); the AQY212EHAX closure; Decision 3 (internal watchdogs, no external PTT timer); the hub and switch parts and topology; clocks; USB host drivers; the ring-2 output itself |
| ADR-0005 | Decision 5, last sentence ("no external supervisor"): the TLV803EA29 is on both variants. Decision 1's "Radio USB port: no VBUS" | Everything else |
| ADR-0006 | Open question 2's statement that the ADuM4160 "needs 4.5–5.5 V on both sides": the datasheet allows 3.3 V on either side with VBUSx tied to VDDx ("If only 3.3 V is available, it can be supplied to both VBUSx and VDDx", [ADuM4160](../references/index.md#adi-adum4160-ds) Rev. D). Side 2 gets 5 V here only because the radio's VBUS needs it | Everything else |
| ADR-0008 | Nothing; its consequence "the VBUS switch to the radio (TPS2553-class) stays", which ADR-0003 had superseded, is **restored** | Everything |

### Proposed requirement edits

For promotion after acceptance; `requirements.md` and `constraints.md` are not
edited by this PR.

| ID | Change | Proposed text or effect |
|---|---|---|
| REQ-RIF-011 | Rewrite | The device shall supply 5 V to the radio USB port's VBUS through a switch that is off at power-on, in reset and with the MCU unpowered, limits current to 150 mA or less, latches off on overcurrent, and blocks current from the radio's VBUS into the device. Firmware shall be able to switch it. |
| REQ-RIF-007 | Keep withdrawn | Its content returns as REQ-RIF-011 |
| REQ-RIF-012 (new) | Add | At power-on, in reset and with the MCU unpowered, the radio USB port's data lines shall be disconnected from the hub and from the MCU, until firmware has applied the port-lock setting. |
| REQ-RIF-003 | Extend | The ring-2 3.3 V output shall survive ±15 V applied while it is on, without relying on firmware. |
| REQ-GEN-003 | Rationale | Add "VBUS-sensing radio chips attach because the device supplies VBUS (ADR-0012); verified per radio in #115". |
| REQ-PTT-005 | Extend | Add "At the same events the radio USB port's VBUS shall be off and its data lines disconnected, or RTS/DTR on the radio's USB-serial chip shall be cleared by firmware." |
| REQ-PTT-008 | Tighten | Add "The PTT request input shall be held off by 4.7 kΩ or less, and the PhotoMOS LED shall be in series with a switch controlled only by the supply supervisor." |
| REQ-PTT-012 (new) | Add | A supply supervisor independent of firmware shall force the PTT closure open whenever the 3.3 V rail is below its threshold, with a valid output down to 0.7 V and for at least 130 ms after recovery; on variant M also whenever the protected input is below 7.0 V. |
| REQ-PTT-013 (new) | Add | No user control shall be connected to an MCU strapping pin, and no PTT, USB-switch, hub-reset or VBUS-enable signal to a strapping pin or a pin with a high-level power-up glitch. |
| REQ-EMC-001 | Verification | Add the analysis value: no PTT with 170 µA injected into the PTT request net. |
| REQ-EMC-004, REQ-EMC-005 | Note or waiver | The isolated supplies switch at 576 kHz and place harmonics at 21.312, 28.224, 28.800 and 29.376 MHz; acceptance is by measurement (#115). The maintainer decides between a waiver and Decision 6's alternatives. |
| REQ-HOST-006 | Method | Add "Host presence shall be detected from the hub's suspend indicator, without stopping Bluetooth or the radio USB host." |
| REQ-AUD-009 | Clarify | "About 19 dB of switchable attenuation, selected by firmware, default off; input impedance at least 4.7 kΩ without and 1.5 kΩ with attenuation." |
| REQ-AUD-010 | Split | "Up to 2.5 Vpp into 600 Ω with the transformers fitted; at least 2.0 Vpp in the non-isolated fitting." |
| REQ-ISO-003 | Extend | Add "With the isolator fitted, its radio-side supply and the radio's VBUS shall come from an isolated supply that doesn't depend on the SERIAL-jack supply." |
| REQ-PWR-003, REQ-PWR-004 | Budget | Add the radio VBUS load (150 mA at 5 V worst case) to the budget; owned by ADR-0011. |
| REQ-MFG-010 (new) | Add | Every part placed before reflow shall be rated for a 260 °C peak (J-STD-020), or be recorded as soldered after reflow. |

Constraints to edit with them: §3.1 (first bullet), §3.4 (last paragraph and
the USB-C budget), §6 (supervisor, two-switch drive) and §7 (USB host: "no
VBUS").

### Interface to ADR-0011 (power)

Assumptions this ADR makes; ADR-0011 (#105) owns the design:

- **`5V_RADIO`:** 4.75–5.25 V at the switch input, in both host modes and on
  both variants, including Bluetooth mode on radio DC or 12 V (so passing
  USB-C VBUS through is not enough). Load: 150 mA worst case (the current
  limit, for the few milliseconds until the switch latches off), 20 mA or less
  expected with self-powered radio chips. Its converter follows the HF rule
  that ADR-0004 set for the buck.
- **USB-C default current:** ADR-0005's 360 mA worst case plus 150 mA exceeds
  500 mA. ADR-0011 decides whether firmware must hold the radio VBUS off, or a
  lower limit is needed, on a host that offers only the default current.
- **Isolated fitting (ADuM4160):** `5V_RADIO` is unused; the 3.3 V rail
  instead supplies the second SN6505B, up to about 0.37 A at the VBUS current
  limit (about 30 mA at 10 mA of VBUS load), on top of ADR-0004's 0.57 A.
- **Supervisor:** the rail must stay above 2.989 V in every state in which the
  device is meant to run, and reach 3.034 V to start.
- **TPS3710 (variant M):** its open-drain output goes to PTT_EN with no
  pull-up of its own. If its supply collapses with the input, the TLV803EA29
  takes over as the 3.3 V rail falls.

### Firmware impacts

For #44, #109, #16 and a pin-map issue (the dev kit keeps its own map):

- **Pin map** ([`BOARD.md`](../../firmware/platform/esp-idf/BOARD.md),
  `board_pins.h`): pairing button off GPIO0; new signals `RADIO_VBUS_EN`
  (out, active high), `RADIO_VBUS_FAULT` (in), `HUB_SUSP_IND` (in),
  `HUB_RESET_N`, `S1_OE`, `S1_SEL`, `S2_OE`, `S2_SEL`, `PTT_EN_SENSE` (in),
  `PTT_STATUS` (in), `ISO_PWR_EN`, `USB_ISO_PWR_EN`, `RX_ATT_EN`. PTT_REQ stays
  on GPIO4. #66 fixes the numbers under Decision 3's pin rule.
- **Radio VBUS:** off at boot; on only after the host mode and port lock are
  settled; on `RADIO_VBUS_FAULT`, leave it off, report it and retry a limited
  number of times (a large VBUS capacitance in a radio can trip the latch at
  first plug-in). Switch VBUS off and S1 open on every PTT fail-safe event
  where RTS/DTR on the radio's chip can't be cleared over USB, and on a
  host-mode switch (REQ-FW-007). Each path gets a host test (REQ-PTT-010).
- **SUSP_IND:** wired-mode detection moves from "the ESP32-S3 is enumerated"
  to "the hub is configured"; a suspend negates it and drops PTT (REQ-PTT-005).
- **`PTT_EN_SENSE`:** when low, report "PTT inhibited by hardware" in `STATUS`
  and refuse to key (a protocol change if a new flag is needed: version bump
  and vectors).
- **Codec:** TX on HPLOUT/HPLCOM (differential, left DAC), short-circuit
  protection on; RX attenuator as a per-radio setting.
- **Dead-man option:** if fitted, the PTT output becomes a toggled signal
  driven from the PTT task, and the bootloader hook is unchanged (low).

### Bench checks for #115

1. Per radio: enumeration with VBUS off and with the 130 mA switch; current
   drawn; IC-705 latch-off; the largest VBUS inrush.
2. Per radio chip: with RTS/DTR asserted, remove VBUS and open the data lines;
   does the radio unkey, and how fast?
3. SUSP_IND active level and timing with a host, a charger and a suspended host.
4. SN6505B at 576 kHz with the 760390014: level of the 21.312, 28.224, 28.800
   and 29.376 MHz lines at an HF receiver, with and without the centre-tap
   filter.
5. Slow-ramp and brownout test of the PTT drive: LED current stays below
   0.4 mA from 0 V to the supervisor's release, both directions.
6. PTT_REQ RF immunity next to a 100 W transmitter, MCU held in reset.
7. TX: 2.9 Vpp into 600 Ω from HPLOUT/HPLCOM and its distortion; 2.5 Vpp
   single-ended at +2 dB on the 3.0 V supply (variant R bypass).
8. LP5907-3.0 against TPS7A2030: PSRR at 300 mV headroom, 1 kHz to 1 MHz,
   and codec SNR with each during BLE transmit bursts.
9. MAX14778 and TRS3221E charge-pump lines on HF, with the π-filters.
10. Ring 2 on with ±15 V applied from a stiff source and from an RS-232 driver.
11. RX attenuator: −19.7 dB step, response 200 Hz–4 kHz, overload at 6.6 Vrms.

### Schematic issues

| Issue | Change |
|---|---|
| #66 module | Pairing button GPIO; GPIO0 to the header only; pin rule of Decision 3; nRESET from the TLV803EA29 |
| #67 audio | HPLOUT/HPLCOM TX drive; transformer per Decision 9; attenuator switch; input clamp |
| #68 SERIAL and PTT | PTT drive of Decision 2 (TLV803EA29, BSS138, 4.7 kΩ, dead-man footprints); ring-2 clamp and PTC; π-filters |
| #69 USB | TPS2553 VBUS switch replaces "VBUS blocked" and the DNP feeds; S1/S2 OE pull-ups; hub reset pull-down; SUSP_IND; ADuM4160 with its isolated 5 V and VBUS |
| #70 core and clock | One more ÷2 stage for 1.152 MHz; TPS3839 removed |
| #71, #72 power inputs | `5V_RADIO` per ADR-0011; TPS3710 output to PTT_EN |
| #73 jack isolation | SN6505B stages replace the discrete push-pull stage |

The titles of #67, #68, #69 and #73 name parts this ADR replaces and should be
updated when it is accepted.

### Risks and open points

- The four HF lines of the 576 kHz supplies (Decision 6) are the main
  regression against the earlier design rule.
- The device now supplies power on the radio USB port; ADR-0005's "power flows
  in only" gains a second exception.
- The radio-USB RTS/DTR path has no verified hardware fail-safe.
- The ADuM4160 gives no attach detection: "when power is not present on VDD2,
  the upstream side disconnects the pull-up", and with VDD2 present the
  pull-up is applied, so a host sees a device on that port whenever the
  isolated supply is on, with or without a radio. #69 decides how firmware
  handles the failed enumeration.
- **Stock on 2026-12-18 is thin for several TI parts** (Sourcing): the
  schematic can proceed, but an order can't be placed today for the codec,
  the VBUS switch or the commercial SN6505B from stock at both distributors.

### Questions for the maintainer

1. Accept the 576 kHz lines in 15 m and 10 m (by measurement), or keep the
   discrete 2.304 MHz stage with added protection?
2. Fit the AC-coupled PTT dead-man stage, or only reserve its footprints?
3. Supervisor threshold: 2.93 V (TLV803EA29, as the issue asks) or 3.00 V
   (TPS3840DL30, the part the issue names)?
4. Is 150 mA the right VBUS ceiling, given the USB-C default-current budget
   (ADR-0011)?
5. Audio transformers on variant M: soldered after reflow (SM-LP-5001E, as
   proposed), or the larger through-hole TY-145P?
6. The ADuM4160 is not sold by Mouser in this region and Digi-Key stocks only
   the tube part: accept it as a single-distributor option part?
