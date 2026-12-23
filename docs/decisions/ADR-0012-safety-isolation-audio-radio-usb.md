<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# ADR-0012: Safety, isolation, audio and radio USB power: switched radio VBUS, one PTT supervisor, no galvanic isolation, direct-coupled audio

- **Status:** accepted (2026-12-23: the maintainer accepted the revision, including every item under "New in this revision", as written)
- **Date:** 2026-12-18
- **Issue:** #106 (parent: #116)
- **Supersedes (in part):** [ADR-0002](ADR-0002-audio-codec.md) and
  [ADR-0003](ADR-0003-radio-interface-circuits.md); see
  [What is superseded](#what-is-superseded-and-what-stands). It also changes
  statements in ADR-0004, ADR-0005, ADR-0006 and ADR-0008.

## Maintainer decisions (2026-12-18)

Made on the first draft of this ADR (PR #125). The rest of the document is
revised to match.

1. **No galvanic isolation on either variant** (the approach of the common
   small sound-card interfaces). A ground loop in wired USB use is left to an
   external USB isolator. Removed: the audio transformers, the isolated
   supplies, the serial digital isolators, the ADuM4160 and the isolated
   radio-VBUS supply. **PTT stays switched through the PhotoMOS.**
   REQ-ISO-001 is withdrawn for both variants.
2. **Audio is coupled to the radio directly**, AC-coupled, on both variants;
   the design was left to this revision (Decisions 8–10).
3. **Accepted as proposed:** D-1 (TPS2553-1 VBUS switch, AP22653 alternate);
   D-2 (TLV803EA29 supervisor, 2.93 V); D-4 (Schottky clamp and 100 mA PTC on
   ring 2); the series FET in the PTT drive.
4. **Dead-man stage:** footprints reserved, not fitted.
5. **Radio VBUS:** 150 mA cap, enabled only when the power source can supply
   it (a configured host with headroom, a BC 1.2 charger, or variant M's
   vehicle supply); ADR-0011 (#124) budgets it.
6. D-3 (SN6505B) and D-5 (transformer soldering) are moot.

## Maintainer review of the revision (2026-12-22)

- **Audio coupling (Decisions 8 and 9):** accepted as written. REQ-AUD-010
  is lowered to **2.0 Vpp** (covers every documented radio; the largest
  need is 1.0 Vpp).
- **`5V_RADIO`:** on USB-C power it is 3.65–4.5 V, not 4.75 V (ADR-0011
  review); the radio USB port is guaranteed on vehicle or radio DC power.

## New in this revision (accepted 2026-12-23)

Design choices made here that the maintainer has not picked:

1. **TX: single-ended from the codec's headphone driver HPLOUT**, 10 µF X7R
   coupling capacitor, 47 Ω series resistor; **2.0 Vpp guaranteed**, 2.5 Vpp
   only as a bench item (Decision 8). REQ-AUD-010 would drop to 2.0 Vpp.
2. A **DNP pad footprint** on TX for microphone-level-only builds (Decision 8).
3. **RX: single-ended at the jack, ground-sensed differential at the codec**
   (LINE1LM run to the jack's sleeve pin), instead of plain single-ended
   (Decision 9).
4. **RX attenuator values 4.7 kΩ / 560 Ω** (−19.6 dB), switched by a second
   AQY212EHAX; input impedance at least 24 kΩ unattenuated, 5.2 kΩ attenuated;
   ground-sense rejection falls to about 15 dB while attenuated (Decision 9).
5. **RX clamp** (BAT54S to AVDD/AGND on the codec side of 220 nF C0G coupling
   capacitors) and the 6.8 Vrms input limit (Decision 9).
6. With the isolators gone, the **MAX14778, TRS3221E, CI-V parts and TCA9534
   run from the 3.3 V rail**, the TCA9534 directly on the MCU's I²C bus
   (Decision 6).
7. **Ring-2 output falls to roughly 2.4–2.7 V** without the isolated supply's rail;
   the remedy is open (Decision 12).
8. Radio VBUS source states beyond the three the maintainer named: a **Type-C
   source advertising 1.5 A or more** and the **radio's DC input**
   (Decision 1); ADR-0011 has the final say.
9. Requirement wording: new **REQ-ISO-004** (one ground; documentation must
   name the ground loop and the external isolator), REQ-ISO-002 withdrawn,
   REQ-ISO-003, REQ-PTT-004, REQ-AUD-001, REQ-AUD-009 and REQ-EMC-003
   reworded ([Proposed requirement edits](#proposed-requirement-edits)).
10. **#73 (jack isolation) proposed for closing** or repurposing.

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

Maintainer direction for the first draft (2026-12-18): **adopt the fixes
proposed in #106 as the decision**, verify each finding and each fix with
numbers, and mark any point where verification shows a proposed fix to be
wrong, unsafe or not buyable as a **Deviation**, with the evidence and the
replacement, keeping the issue's own proposal visible. The decisions above
then removed isolation altogether, which makes finding 3 and part of finding
4 moot; their verification is kept below as the record.

The power stage that makes a 5 V rail for the radio port belongs to #105
(ADR-0011, PR #124). This ADR states what it needs from that rail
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

### 3. Isolated supply (moot: no isolation)

| Claim | Evidence | Verdict |
|---|---|---|
| The Würth 760390014 is rated 300–620 kHz; at 2.304 MHz it "flux-walks into saturation" | The Würth datasheet lists "Switching Frequency 300–620 kHz" ([760390014](https://www.we-online.com/components/products/datasheet/760390014.pdf)). But a higher frequency lowers the volt-seconds per half cycle (3.3 V / (2 × 2.304 MHz) = 0.72 Vµs against the 11 Vµs the SN6505B needs, [SN6505B](../references/index.md#ti-sn6505b-ds) §9.2.2.5.1), so frequency alone can't saturate it | **Partly holds; the stated mechanism is wrong.** What does hold: the part is uncharacterized at 2.3 MHz (core loss, leakage ringing), and a discrete stage with no current limit turns any duty imbalance into DC primary current limited only by winding and switch resistance. A 1 % imbalance at 3.3 V is 33 mV across about 0.25 Ω: about 0.13 A |
| No current limit, no soft start | ADR-0003 says so itself ("no built-in current limit or soft start") | **Holds** |
| Stopping the stage when SERIAL is unused cuts the ADuM4160's side-2 supply | ADR-0003 Decision 5 stops the stage "when the SERIAL jack is unused"; Decision 6 feeds ADuM4160 side 2 from "a second transformer on the 2.304 MHz push-pull stage" | **Holds.** A radio on USB only is exactly the case with SERIAL unused |

### 4. Audio and ring 2

The transformer rows are moot (no transformers); the line-output limit
still matters, because radios with 600 Ω inputs remain.

| Claim | Evidence | Verdict |
|---|---|---|
| The line outputs can't drive 600 Ω | "Stereo line output load resistance: 10 kΩ minimum"; "headphone output load resistance: 16 Ω minimum" ([TLV320AIC3104](../references/index.md#ti-tlv320aic3104-ds) §8.3). 600 Ω is 16.7 times below the line-output minimum | **Holds.** ADR-0002 hadn't chosen the line outputs; it left "line-out or headphone-driver drive" open |
| The SM-LP-5001E allows 240 °C reflow | Solder profile: 240 °C peak, 30 s above 235 °C ([SM-LP-5001](../references/index.md#bourns-sm-lp-5001-ds)) | **Holds** |
| JLCPCB reflows SAC305 at 245–250 °C | JLCPCB's published guidance gives a 235–250 °C peak window ([reflow soldering](https://jlcpcb.com/blog/reflow-soldering)); no machine profile for the standard service was found | **Partly holds.** The published window reaches 10 °C above the part's limit, and the standard service gives no control over the profile |
| A PTC on ring 2 fixes the −15 V fault (0.42 W in the BC857BS) | (3.9 + 15) V × 22 mA = 0.42 W against 200 mW per transistor at 25 °C, about 104 mW derated to 85 °C ([BC857BS](../references/index.md#nexperia-bc857bs-ds)). **But the limiter holds the fault current at 22 mA, below the hold current of any 50–100 mA PTC, so the PTC never trips** | **The fault holds; the fix alone does not work.** See Deviation D-4 |
| LP5907 PSRR at 300 mV headroom is unverified | PSRR is specified at V<sub>IN</sub> = V<sub>OUT</sub> + 1 V only ([LP5907](../references/index.md#ti-lp5907-ds) §5.5); the TPS7A20 datasheet has PSRR-versus-V<sub>IN</sub> curves ([TPS7A20](../references/index.md#ti-tps7a20-ds) Fig. 5-61) | **Holds.** Not answerable from the LP5907 datasheet; bench item |
| MAX14778 and TRS3221E charge pumps may raise the HF noise floor | Neither datasheet gives a charge-pump frequency ([TRS3221E](../references/index.md#ti-trs3221e-ds); the MAX14778 datasheet couldn't be re-read, ADI blocks download) | **Unverified from datasheets.** Bench item (#115) |

## Options considered

Alternatives are short because the direction was to adopt the issue's fixes.
Rows marked moot were overtaken by the decision to drop isolation.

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
| Isolated supply (moot) | A. SN6505B clocked at 1.152 MHz (switches at 576 kHz) | 1.7 A current clamp, soft start, slew-rate control; transformer inside its rated range | Four harmonics in 15 m and 10 m | [SN6505B](../references/index.md#ti-sn6505b-ds) |
| | B. UCC12040 | No transformer to buy | 4.5–5.5 V input only; its converter runs near 8 MHz (16 MHz clock), inside HF | [UCC12040](https://www.ti.com/lit/ds/symlink/ucc12040.pdf) |
| | C. ISOW7721 | Supply and data isolator in one part | 60 mA maximum at 3.3 V → 3.3 V against a 60 mA design load; 25 MHz converter between the 12 m and 10 m bands; 46 % efficiency | [ISOW7721](https://www.ti.com/lit/ds/symlink/isow7721.pdf) |
| | D. Keep the discrete 2.304 MHz stage and add protection | Adds no HF line | Still unproven magnetics and a custom protection circuit | ADR-0003 |
| Isolation | **A. None; PhotoMOS PTT only** (maintainer decision) | Removes two transformers, two supplies, three isolators, the barrier and every HF line they added; one fitting for both variants | Ground loops and RF common-mode current are possible when a computer is wired on USB-C | Maintainer decisions above |
| | B. Transformers and isolators fitted on M, bypassed on R (ADR-0002, ADR-0003) | Breaks the loop on M | Cost, area, the 240 °C transformer, four HF lines from the supply | ADR-0002, ADR-0003 |
| Audio coupling | **A. Single-ended to the jack; ground-sensed differential input at the codec for RX** | Matches every radio data jack (signal and ground only); the sense leg rejects the voltage between jack ground and codec ground | Rejection depends on matching the two legs | [TLV320AIC3104](../references/index.md#ti-tlv320aic3104-ds) §10.3.8 |
| | B. Plain single-ended RX | Three parts fewer | Ground noise between jack and codec adds straight to the signal | — |
| | C. Balanced to the jack | Best rejection | The TRRS pinout has one contact per direction, and radios offer no balanced data port | [radio-connectors](../requirements/radio-connectors.md) |
| TX driver | **A. Codec headphone driver HPLOUT** | Rated for 16 Ω, so a 600 Ω input is a light load; short-circuit protected; no added part | — | [TLV320AIC3104](../references/index.md#ti-tlv320aic3104-ds) |
| | B. Codec line output | — | 10 kΩ minimum load: fails the K3 and K4 600 Ω inputs | same |
| | C. Op-amp buffer (OPA2322, TLV9062) | Rail-to-rail output | Two more parts for nothing the codec can't do | [OPA2322](https://www.ti.com/lit/ds/symlink/opa2322.pdf), [TLV9062](https://www.ti.com/lit/ds/symlink/tlv9062.pdf) |

## Decision

Deviations from the fixes named in #106 are marked **Deviation D-n** and
collected in [Deviations](#deviations-from-the-fixes-named-in-106).

### 1. Radio USB VBUS: switched, current-limited 5 V (reverses REQ-RIF-011)

- The radio USB-A VBUS pin is fed from a 5 V rail (`5V_RADIO`, from ADR-0011)
  through a **TPS2553DBVR-1** (enable active high, latch-off on fault),
  R<sub>ILIM</sub> = 210 kΩ 1 %: current limit **110 / 130 / 150 mA**
  (minimum / typical / maximum, [TPS2553](../references/index.md#ti-tps2553-ds) §6.5).
  The minimum is above USB's 100 mA unit load; the maximum is the **150 mA
  cap** the maintainer set, and it caps what an IC-705 can take for charging
  before the switch latches off.
- **Enabled only when the source can supply it** (maintainer decision 5):
  firmware turns VBUS on only when the device is powered from a configured
  USB host with headroom for 150 mA, a BC 1.2 charger, or variant M's vehicle
  supply. This revision adds two candidate states for ADR-0011 to confirm: a
  Type-C source advertising 1.5 A or more, and the radio's DC input.
  Otherwise VBUS stays off and the device reports why.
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
- **Deviation D-1 (accepted):** the issue's alternate, AP22811, has a fixed 2.2–3.2 A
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
  - **Deviation D-2 (accepted, 2.93 V):** the issue names "2.93 V (TPS3840DL30 / TPS3808)".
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
- **Two switches in series with the PhotoMOS LED** (accepted; an addition to
  the issue's fix, which by itself leaves the gate's unspecified range open): the AND gate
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
- **Hardware dead-man stage: footprints reserved, not fitted** (maintainer
  decision 4). An AC-coupled drive (PTT_REQ toggled by the PTT task; series
  capacitor and diode pump into input B) would drop PTT within tens of
  milliseconds of a hung task or a stuck-high pin, instead of the watchdog's
  seconds. It does not bound TX time for firmware that runs but misbehaves, so
  it doesn't replace the max-TX timer. Revision A carries the footprints
  (capacitor, dual Schottky, RC) with a 0 Ω link fitted for static drive.
- **The PhotoMOS stays** although nothing else is isolated: it is off unless
  its LED is driven, switches either polarity up to 60 V, and has no path
  from the jack back to its input.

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

### 6. No galvanic isolation; one ground

- The AUDIO and SERIAL jack sleeves, the radio USB shell and ground, and the
  device ground are **one net** on both variants. There is no barrier and no
  separate jack domain.
- **Removed** from ADR-0002, ADR-0003 and ADR-0006: both SM-LP-5001E
  transformers and their 0 Ω bypasses; the isolated jack supply in any form;
  ISO7721 and ISO1540 and their 0 Ω links.
- The MAX14778, TRS3221E, TCA9534 and CI-V parts run from the 3.3 V rail, and
  the TCA9534 sits on the MCU's I²C bus directly.
- **Kept:** the AQY212EHAX PhotoMOS for PTT, and for the ring-2 output and
  the RX attenuator, where a switch that passes both polarities is needed
  anyway.
- R and M now differ **only in the power input chain**; ADR-0006's
  isolation-fitting rows and its open question 1 (variant R isolation in
  wired mode) no longer apply.
- The four HF lines of the 576 kHz supply (D-3) disappear with it.

### 7. Radio USB port: no isolator

- The ADuM4160 option, its footprint and its supply are removed. The radio
  USB ground is the device ground, as with a direct cable.
- Radio VBUS always comes from Decision 1's switch on `5V_RADIO`.

### 8. TX audio: HPLOUT, single-ended, AC-coupled

```text
codec HPLOUT ── 10 µF ── 47 Ω ──┬── ferrite ──┬── AUDIO ring 1
               [DNP pad shunt] ─┤  1 nF C0G ──┤
                                │  ESD diode ─┤
                              ground        sleeve (ground)
```

- **Why single-ended:** every radio data input (6-pin mini-DIN DATA IN, ACC
  sockets, 3.5 mm line or microphone jacks) is one signal against the radio's
  ground, and the TRRS pinout gives TX one contact.
- **Driver: the headphone driver HPLOUT**, not a line output (10 kΩ minimum
  load), with HPLCOM powered down and the drivers' short-circuit protection
  on (§10.3.10), since a wrong cable can short ring 1 to sleeve.
- **Level:** full scale is 0.707 Vrms = **2.0 Vpp** at 0 dB output gain.
  After the 47 Ω: 1.99 Vpp into 10 kΩ, 1.98 Vpp into 4.7 kΩ and **1.85 Vpp
  into 600 Ω** (K3, K4), where the peak current is 1.5 mA from a driver rated
  for 30 mW into 16 Ω (61 mA peak).
- **Against the documented radio inputs**
  ([radio-interfaces](../research/radio-interfaces.md#audio-and-ptt-electrical-levels)):

  | Radio input | Needs | DAC volume |
  |---|---|---|
  | FT-817/818 DATA IN, 9600 bps, 10 kΩ | 1.0 Vpp | −6 dB |
  | IC-7300 ACC pin 11, 10 kΩ | 100 mVrms (0.28 Vpp) | −17 dB |
  | FT-817/818 DATA IN, 1200 bps, 10 kΩ | 40 mVpp | −34 dB |
  | TS-590SG ANI, about 10 kΩ | 10 mVrms (28 mVpp) | −37 dB |

  The largest documented need is 1.0 Vpp, 6 dB below full scale. The DAC
  volume (0 to −63.5 dB) reaches the small levels, at the cost of that much
  signal-to-noise ratio. For builds used only with microphone-level inputs, a
  **DNP shunt footprint** after the series resistor makes a fixed pad (series
  4.7 kΩ in place of 47 Ω, shunt 470 Ω: −20.8 dB).
- **2.5 Vpp** (REQ-AUD-010 today) needs +2 dB of output gain and the 1.5 V
  common-mode setting, leaving 0.24 V to each rail on the 3.0 V supply. The
  datasheet gives no swing limit, so 2.0 Vpp is what this design guarantees
  and 2.5 Vpp is a bench item; no documented radio needs it.
- **Coupling capacitor:** 10 µF X7R, 16 V or more, as
  [pcb-fabrication §6.2](../requirements/pcb-fabrication.md#62-dielectric)
  allows for coupling capacitors too large for C0G. The corner is 25 Hz into
  600 Ω and 1.6 Hz into 10 kΩ, so the audio voltage across it is small. The
  1 nF at the jack is C0G.

### 9. RX audio: direct, ground-sensed, with a switched attenuator

```text
AUDIO tip ─ ferrite ─┬─ R_A 4.7 kΩ ─┬─ 220 nF C0G ─┬─ 100 Ω ─┬─ codec LINE1LP
        1 nF C0G ────┤   R_B 560 Ω ─┤     BAT54S ──┤  1 nF ──┘
        ESD diode ───┤   PhotoMOS ──┤  (to AVDD and AGND)
                     │              │
sleeve pin ──────────┴──────────────┴─ 4.7 kΩ ─ 220 nF C0G ─ 100 Ω ─ codec LINE1LM
```

- **Single-ended at the jack, differential at the codec.** LINE1LM is not
  tied to codec ground; it runs back to the jack's sleeve pin through the
  same network as the signal leg. The codec then measures tip against
  sleeve, and the voltage between the jack's ground and the codec's ground
  (return currents, RF on the cable shield) is common to both legs.
  Rejection is set by the matching of the two legs (1 % resistors, 5 % C0G).
- **Input impedance:** 4.7 kΩ plus the codec's input resistance, which is
  about 20 kΩ at the 0 dB input level setting and up to 80 kΩ at −12 dB
  (§10.3.8): **at least 24 kΩ** without attenuation, 5.2 kΩ with it. That is
  a light load on the 4.7 kΩ and 10 kΩ outputs of the documented radios.
- **Attenuator:** a second AQY212EHAX closes R_B to the sleeve. A PhotoMOS is
  used because the node swings both sides of ground, which the body diode of
  a single MOSFET would clip. **LED on = attenuated:** 560 Ω in parallel with
  20–80 kΩ is 545–556 Ω, giving **−19.7 to −19.5 dB**. **LED off (the
  power-on state):** −1.8 to −0.5 dB.
- **Rejection while attenuated:** the signal leg's source impedance falls to
  about 500 Ω while the sense leg stays at 4.7 kΩ, so the ground-sense
  rejection drops to roughly 15 dB in that state. Accepted, because the
  attenuator is for speaker and headphone outputs, which are 10 dB or more
  hotter than line outputs; a second switched shunt on the sense leg would
  restore it if the bench shows the need.
- **Levels** (codec full scale 0.707 Vrms; target about −12 dBFS):

  | Radio output | At the codec | Setting |
  |---|---|---|
  | FT-817/818 DATA OUT, 300 mVpp, 10 kΩ | 61 mVrms (−21 dBFS) | PGA +9 dB |
  | IC-7300 ACC pin 12, 200 mVrms, 4.7 kΩ | 136 mVrms (−14 dBFS) | PGA 0 to +2 dB |
  | TS-590SG ANO, 0.5 Vpp, 10 kΩ | 102 mVrms (−17 dBFS) | PGA +5 dB |
  | Speaker or headphone output, 3 Vrms | 0.31 Vrms attenuated (−7 dBFS) | PGA 0 dB |

  Full scale at the jack is 0.87 Vrms without the attenuator and **6.8 Vrms**
  with it.
- **Protection:** the BAT54S clamps sit on the codec side of the coupling
  capacitors, where the pin is biased at the codec's common-mode voltage. The
  4.7 kΩ resistors limit the clamp current to 1.3 mA with 6.8 Vrms applied
  unattenuated and 2.5 mA with ±15 V from a wrong cable (48 mW in R_A: 0603).
  DC on the radio's output is blocked by the 220 nF capacitors (50 V).
- **Coupling capacitors are C0G** (220 nF, 1206), keeping class II ceramics
  out of the high-gain input path. The corner is about 30–35 Hz.
- The codec's −12 dB input level setting is not used to take hot signals: the
  pin itself would swing beyond the supply. Hot outputs use the attenuator.

### 10. Ground loops and RF without isolation

- **Bluetooth mode, device powered from the radio:** no loop. The device's
  only ground is the radio's.
- **Wired USB-C to a computer:** the computer's ground joins the radio's
  through the device. Mains hum, alternator whine (variant M) and RF
  common-mode current on the USB cable can then appear in the audio. The
  ground-sensed RX input removes the part that drops between jack and codec,
  not current flowing through the radio's own audio ground.
- **The user's fix is an external USB isolator** on the USB-C cable, or
  Bluetooth mode. The user documentation must say so, and must say which
  isolator speed the wired mode needs. Clip-on ferrites address RF.
- **Radio USB and a jack cable together** (for example FT-891: CAT on USB,
  audio on the AUDIO jack) form a loop between two cables to the same radio.
  Both grounds are the radio's chassis, so the loop area is the only
  concern; route the two cables together.
- **Variant M powered from the vehicle with the radio grounded elsewhere:**
  supply return current can flow through the jack sleeves. ADR-0011 owns the
  input filter; a fault on the 12 V input no longer stops at a barrier, so
  the input protection there is the only protection.
- With the sleeves on device ground, RF arriving on the cable shields goes to
  the ground plane directly. The per-contact ferrite, C0G and ESD parts
  (REQ-EMC-002) and the 4.7 kΩ PTT_REQ impedance (Decision 2) carry the
  REQ-EMC-001 argument; the RF immunity bench test is unchanged.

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

- **Deviation D-4 (accepted):** a 50–100 mA PTC alone doesn't trip, because the limiter
  holds 22 mA (verification table 4). The fix is two parts:
  1. a **Schottky clamp** (B5819W, 1 A, 40 V; already in the BOM) from
     ground to the node between the BAT54 and the PhotoMOS, so a negative
     voltage on ring 2 can't pull that node below about −0.4 V. The pass
     transistor then sees about 3.7 V whatever the fault (3.3 V rail plus the
     clamp): 3.7 V × 22 mA = **81 mW**, inside the 104 mW it has at 85 °C;
  2. a **PTC** between the PhotoMOS and the 10 Ω jack resistor, 30 V or more,
     **Bourns MF-USMF010-2** (1210, 30 V, 0.10 A hold, 0.30 A trip, 0.8–15 Ω,
     0.6 s to trip at 0.5 A), which limits the clamp current when the −15 V
     source is stiff. The 100 mA class is needed: a 50 mA part holds only
     20 mA at 85 °C, below the limiter's 22 mA, and would trip in normal use;
     this one holds 50 mA at 85 °C
     ([MF-USMF](https://www.bourns.com/docs/Product-Datasheets/mfusmf.pdf)).
     Until it trips the current is about 15 V / (2.5 + 10 + 0.8) Ω ≈ 1.1 A,
     inside the PhotoMOS's 1.5 A peak rating but above its 0.55 A continuous
     rating, so the trip time matters (bench item 11); raising the jack
     resistor from 10 Ω to 22 Ω (0.6 A) is the fallback. The PTC adds about
     0.1 V of drop at 20 mA (0.3 V at its highest resistance).
- The clamp sits on the supply side of the PhotoMOS, so with ring 2 off the
  contact still sees only the open PhotoMOS (60 V, either polarity), as the
  KX2 cable requires.
- `RING2_LIMIT` still tells firmware to switch ring 2 off within milliseconds.
- A larger pass transistor (SOT-223) would also survive the fault; the clamp
  was chosen because it also covers a stiff source.
- **Consequence of dropping isolation (new, for review):** the limiter was
  fed from the isolated supply's 3.9 V rail. Fed from the 3.3 V rail, the
  output after the limiter, BAT54, PhotoMOS, PTC and jack resistor is roughly
  **2.4–2.7 V at 10 mA**, not 3.3 V (#68 computes it). Feeding the limiter
  from `5V_RADIO` through a small 3.3 V LDO would restore it, but only while
  that rail is on. Open point.

### 13. SERIAL-jack charge pumps

- Ferrite (600 Ω at 100 MHz class) and 1 µF + 100 nF **π-filters on the
  MAX14778 and TRS3221E supply pins**, with the charge-pump capacitors close
  to the parts and away from the audio input.
- The TRS3221E stays in FORCEOFF outside RS-232 mode (ADR-0003), which stops
  its pump. A **load-switch footprint** (0 Ω link fitted) stays in the
  MAX14778's supply, as the first draft had on variant R; if its pumps are
  audible on HF (#115), the switch is fitted and firmware powers the part
  only while the SERIAL jack is in use (`SERIAL_PWR_EN`).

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
| Firmware lock-up | High | Watchdog reset within seconds, then as "MCU in reset" | **Open** after the watchdog time (unchanged; the unfitted dead-man stage would shorten it) |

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

| # | Issue's fix | Evidence | Replacement | Maintainer (2026-12-18) |
|---|---|---|---|---|
| D-1 | AP22811 as the VBUS switch alternate | Fixed 2.2–3.2 A limit | TPS2553DBVR-1; alternate AP22653AW6-7 | Accepted |
| D-2 | "2.93 V" supervisor TPS3840DL30 or TPS3808 | TPS3840DL30 is 3.00 V; no TPS3808 option is 2.93 V | TLV803EA29DBZR (2.93 V, open drain) | Accepted |
| D-3 | SN6505B, UCC12040 or ISOW7721 | UCC12040 needs 4.5–5.5 V and switches inside HF; ISOW7721 has no load margin and a 25 MHz converter; SN6505B at 576 kHz puts lines at 21.312, 28.224, 28.800 and 29.376 MHz | Was: SN6505B only, with its four HF lines stated | **Moot (no isolation)** |
| D-4 | A PTC on ring 2 | The limiter holds 22 mA, below any such PTC's hold current | Schottky clamp plus a 100 mA PTC | Accepted |
| D-5 | A 260 °C reflow-rated audio transformer | None found that is surface-mount, 600:600 and −40 to +85 °C (SM-LP-5001E: 240 °C peak) | Was: SM-LP-5001E soldered after reflow; TY-145P as the through-hole fallback | **Moot (no isolation)** |

## Sourcing

Digi-Key and Mouser, checked live on 2026-12-18; unit price at 100, USD.
"Active" is the Digi-Key lifecycle status; Mouser showed no lifecycle flag
unless noted.

| Part | Role | Digi-Key | Mouser | Alternate |
|---|---|---|---|---|
| TPS2553DBVR-1 (TI) | Radio VBUS switch | Active; **0**, 26 weeks; $0.72 | 240 (15,000 due 2027-01-06); $0.73 | Diodes **AP22653AW6-7** (latch-off; Active; 177,218 / 13,731; $0.26 / $0.22), the maker's replacement for the AP2553A, which is pin-compatible with the TPS2553 but **NRND**. AP22653 pinout against the TPS2553: **to verify** |
| TLV803EA29DBZR (TI) | Supervisor | Active; **0**, 26 weeks; $0.40 | **1**; $0.40 | Diodes **APX803S-29SA-7**: same pinout (GND / RESET / VCC), 2.89–2.97 V at 25 °C (no limits over temperature), 140–280 ms, −40 to +85 °C; Active; 6,000 at Digi-Key, 0 at Mouser (112 days); $0.15. Microchip MIC803-29D3VM3-TR: same pinout, 2.82–3.00 V; Active; no stock. onsemi's 803 parts are end of life |
| MF-USMF010-2 (Bourns) | Ring-2 PTC | Active; 130,165; $0.24 | 84,281; $0.24 | A second maker's 1210, 30 V, 0.10 A part: **to choose** (Littelfuse 1210L series; the 0.05 A parts from Littelfuse and Bel were checked and are too small) |
| BSS138 | PTT low-side switch | Diodes BSS138-7-F: Active; 949,344; $0.09 | 971,569; $0.09 | onsemi BSS138 (Mouser 595,697), BSS138LT1G (Digi-Key 715,820); Nexperia BSS138BK |
| SN74LVC1G08DBVR (TI) | PTT gate (unchanged) | Active; 177,815; $0.07 | 106,843; $0.08 | Nexperia 74LVC1G08GW: 448,128 / 489,320 |
| AQY212EHAX (Panasonic) | PTT, ring-2 switch, RX attenuator switch (three per board) | As ADR-0003; **not rechecked** | — | As ADR-0003 |
| BAT54S, B5819W, 220 nF C0G 1206, 10 µF X7R | RX clamp, ring-2 clamp, audio coupling | Generic, multi-source; **not checked individually** | — | — |
| LP5907MFX-3.0/NOPB (TI) | Codec LDO (unchanged) | Active; 17,199; $0.41 | 21,770; $0.42 | TPS7A2030PDBVR: Active; 45,064 at Digi-Key, 0 at Mouser; $0.25 |
| TLV320AIC3104IRHBR (TI) | Codec (unchanged) | Active; **0**, 26 weeks; $3.17 | 51; $3.21 | As ADR-0002 |

All checked parts above are listed RoHS-compliant. Two-source status: met for
the PTC (second maker still to choose), FET, gate and LDO; met only through
the listed alternate for the VBUS switch and the supervisor. The codec was
out of stock at Digi-Key on the day (51 at Mouser).

**No longer used** (checked for the first draft): SN6505B, the Würth
760390014 and 760390015 transformers, SM-LP-5001E, ADuM4160, ISO7721,
ISO1540, and the TPS3840DL30 named in #106.

## Consequences

### What is superseded and what stands

| Record | Superseded by this ADR | Stands |
|---|---|---|
| ADR-0002 | The **isolation transformers** (part, alternates, per-variant fitting, bypass links and the open question on variant R); the transformer-based level plan and the differential line-output TX drive (→ Decisions 8, 9); "decide line-out or headphone-driver drive"; the unspecified attenuator switch and the 100 kΩ / 12 kΩ attenuator values | Codec choice and alternates; clocking and PLL settings; supplies (LP5907-3.0, TPS7A2018); RF hardening at the jack; the −12 dBFS RX target |
| ADR-0003 | Decision 2's drive circuit (TPS3839G33, 100 kΩ pull-down, backup clamp) (→ Decision 2); Decision 4 and maintainer decisions 1 and 5 in its Context ("no radio VBUS", DNP test feeds) (→ Decision 1); **Decision 5 entirely** (ISO7721, ISO1540, the isolated jack supply); in Decision 6, the radio-port switch's power-on state and the **ADuM4160 option** (→ Decisions 3, 7); the ring-2 supply source and fault handling in Decision 1 (→ Decision 12); "isolated" in its description of the PTT closure's surroundings | SERIAL-jack switching (MAX14778, TRS3221E, CI-V, TCA9534); the AQY212EHAX closure; Decision 3 (internal watchdogs, no external PTT timer); the hub and switch parts and topology; clocks; USB host drivers; the ring-2 output itself |
| ADR-0004 | Any clock branch or load reserved for the isolated supply | Everything else (subject to ADR-0011) |
| ADR-0005 | Decision 5, last sentence ("no external supervisor"): the TLV803EA29 is on both variants. Decision 1's "Radio USB port: no VBUS". The isolated jack supply's place in the budget | Everything else (subject to ADR-0011) |
| ADR-0006 | The isolation rows of the fitting table (transformers, bypass, isolators, jack supply, 0 Ω links): the variants differ only in the power input chain. Open questions 1 (variant R isolation in wired mode) and 2 (ADuM4160) are closed by "no isolation" | One board, variants R and M, and everything else |
| ADR-0008 | Nothing; its consequence "the VBUS switch to the radio (TPS2553-class) stays", which ADR-0003 had superseded, is **restored** | Everything |

### Proposed requirement edits

For promotion after acceptance; `requirements.md` and `constraints.md` are not
edited by this PR.

| ID | Change | Proposed text or effect |
|---|---|---|
| REQ-ISO-001 | **Withdraw** (both variants) | "*Withdrawn (2026-12-18):* the AUDIO and SERIAL jacks are not galvanically isolated; see REQ-ISO-004." |
| REQ-ISO-002 | Withdraw | No isolation option remains to record. |
| REQ-ISO-003 | Rewrite | The radio USB port shall not be isolated; no isolator fitting option is provided. |
| REQ-ISO-004 (new) | Add | The device shall have one ground shared by both jacks, the radio USB port and the host USB-C port. The user documentation shall state that wired USB use can form a ground loop through the radio, and that an external USB isolator or Bluetooth mode removes it. |
| REQ-PTT-004 | Reword | Replace "isolated closure" with "a closure to sleeve made by an optically driven solid-state relay, either polarity"; the ratings are unchanged. |
| REQ-EMC-003 | Reword | The grounding plan shall document the single ground, the loops it allows (REQ-ISO-004) and the ground-sensed RX input. |
| REQ-RIF-011 | Rewrite | The device shall supply 5 V to the radio USB port's VBUS through a switch that is off at power-on, in reset and with the MCU unpowered, limits current to 150 mA or less, latches off on overcurrent, and blocks current from the radio's VBUS into the device. Firmware shall enable it only when the power source can supply it. |
| REQ-RIF-007 | Keep withdrawn | Its content returns as REQ-RIF-011 |
| REQ-RIF-012 (new) | Add | At power-on, in reset and with the MCU unpowered, the radio USB port's data lines shall be disconnected from the hub and from the MCU, until firmware has applied the port-lock setting. |
| REQ-RIF-003 | Extend | The ring-2 output shall survive ±15 V applied while it is on, without relying on firmware. Its voltage is an open point (Decision 12). |
| REQ-GEN-003 | Rationale | Add "VBUS-sensing radio chips attach because the device supplies VBUS (ADR-0012); verified per radio in #115". |
| REQ-PTT-005 | Extend | Add "At the same events the radio USB port's VBUS shall be off and its data lines disconnected, or RTS/DTR on the radio's USB-serial chip shall be cleared by firmware." |
| REQ-PTT-008 | Tighten | Add "The PTT request input shall be held off by 4.7 kΩ or less, and the PhotoMOS LED shall be in series with a switch controlled only by the supply supervisor." |
| REQ-PTT-012 (new) | Add | A supply supervisor independent of firmware shall force the PTT closure open whenever the 3.3 V rail is below its threshold, with a valid output down to 0.7 V and for at least 130 ms after recovery; on variant M also whenever the protected input is below 7.0 V. |
| REQ-PTT-013 (new) | Add | No user control shall be connected to an MCU strapping pin, and no PTT, USB-switch, hub-reset or VBUS-enable signal to a strapping pin or a pin with a high-level power-up glitch. |
| REQ-EMC-001 | Verification | Add the analysis value: no PTT with 170 µA injected into the PTT request net. |
| REQ-HOST-006 | Method | Add "Host presence shall be detected from the hub's suspend indicator, without stopping Bluetooth or the radio USB host." |
| REQ-AUD-001 | Reword | Where it says the audio path is isolated: "line level, AC-coupled, not isolated". |
| REQ-AUD-009 | Clarify | "About 19 dB of switchable attenuation, selected by firmware, default off; input impedance at least 20 kΩ without and 4.7 kΩ with attenuation; maximum input 6.8 Vrms with attenuation." |
| REQ-AUD-010 | Change | "Up to 2.0 Vpp, single-ended, into 600 Ω or more" (2.5 Vpp only if the bench check passes). |
| REQ-PWR-003, REQ-PWR-004 | Budget | Add the radio VBUS load (150 mA at 5 V worst case, enabled by source); remove the isolated supply's load. Owned by ADR-0011. |

Dropped from the first draft: the REQ-EMC-004/005 waiver (no 576 kHz supply)
and REQ-MFG-010 (no part needs soldering after reflow). The exact wording of
the ISO, PTT-004, AUD-001 and EMC-003 rows must be checked against the
current requirement text when promoted.

Constraints to edit with them:

| Section | Edit |
|---|---|
| §3.1, first bullet | The device supplies switched, limited VBUS to the radio port when its source allows |
| §3.4 | Add the VBUS load; the USB-C budget paragraph (ADR-0011) |
| §6, galvanic isolation | Replace with: "No galvanic isolation. The jacks, the radio USB port and the host port share one ground. PTT is switched by a PhotoMOS that is off unless driven. A ground loop in wired USB use is the user's to break with an external USB isolator." |
| §6, radio USB isolator option | Remove |
| §6, new | The supply supervisor and the two-switch PTT drive |
| §7, USB host | Replace "no VBUS" |
| §5, grounding | "Avoid ground loops" becomes: one ground; the loops this allows are documented, with an external USB isolator as the remedy |
| §7, PTT | "Isolated closure" becomes a PhotoMOS closure |
| §8 | Analog path: "line level, AC-coupled" in place of "isolated per §6" |
| §13 | The variants differ in the power input chain only (no isolation fitting) |

### Interface to ADR-0011 (power)

Assumptions this ADR makes; ADR-0011 (#105, PR #124) owns the design:

- **`5V_RADIO`:** 4.75–5.25 V at the switch input, 150 mA worst case (the
  current limit, for the few milliseconds until the switch latches off),
  20 mA or less expected with self-powered radio chips. Any converter that
  makes it follows the HF rule that ADR-0004 set for the buck.
- **When it may be enabled** (maintainer decision 5): ADR-0011 defines a
  "source can supply radio VBUS" state: a configured USB host with headroom,
  a BC 1.2 charger, variant M's vehicle supply, and, if ADR-0011 agrees, a
  Type-C source at 1.5 A or more and the radio's DC input. Firmware enables
  the switch only in that state.
- **Removed loads:** the isolated jack supply and the ADuM4160 supply.
- **Supervisor:** the rail must stay above 2.989 V in every state in which the
  device is meant to run, and reach 3.034 V to start.
- **TPS3710 (variant M):** its open-drain output goes to PTT_EN with no
  pull-up of its own. If its supply collapses with the input, the TLV803EA29
  takes over as the 3.3 V rail falls.
- **No barrier:** a fault on the 12 V or radio DC input is no longer kept from
  the jacks by isolation; the input protection is the only protection.

### Firmware impacts

For #44, #109, #16 and a pin-map issue (the dev kit keeps its own map):

- **Pin map** ([`BOARD.md`](../../firmware/platform/esp-idf/BOARD.md),
  `board_pins.h`): pairing button off GPIO0; new signals `RADIO_VBUS_EN`
  (out, active high), `RADIO_VBUS_FAULT` (in), `HUB_SUSP_IND` (in),
  `HUB_RESET_N`, `S1_OE`, `S1_SEL`, `S2_OE`, `S2_SEL`, `PTT_EN_SENSE` (in),
  `PTT_STATUS` (in), `RX_ATT_EN`, and `SERIAL_PWR_EN` if the MAX14778 load
  switch is fitted. No isolated-supply enables exist. PTT_REQ stays on GPIO4.
  #66 fixes the numbers under Decision 3's pin rule.
- **Radio VBUS:** off at boot; on only when ADR-0011's source state allows it
  and after the host mode and port lock are settled; off again when that
  state is lost. On `RADIO_VBUS_FAULT`, leave it off, report it and retry a
  limited number of times (a large VBUS capacitance in a radio can trip the
  latch at first plug-in). Switch VBUS off and S1 open on every PTT fail-safe
  event where RTS/DTR on the radio's chip can't be cleared over USB, and on a
  host-mode switch (REQ-FW-007). Report "radio VBUS unavailable" with its
  reason. Each path gets a host test (REQ-PTT-010).
- **SUSP_IND:** wired-mode detection moves from "the ESP32-S3 is enumerated"
  to "the hub is configured"; a suspend negates it and drops PTT (REQ-PTT-005).
- **`PTT_EN_SENSE`:** when low, report "PTT inhibited by hardware" in `STATUS`
  and refuse to key (a protocol change if a new flag is needed: version bump
  and vectors).
- **Codec:** TX on HPLOUT single-ended (left DAC), HPLCOM powered down,
  short-circuit protection on; RX on LINE1L in differential mode; the RX
  attenuator as a per-radio setting, off at boot.
- **I²C:** the TCA9534 is on the MCU's bus directly.
- **Dead-man stage:** not fitted; PTT_REQ stays a static level.

### Bench checks for #115

1. Per radio: enumeration with VBUS off and with the 130 mA switch; current
   drawn; IC-705 latch-off; the largest VBUS inrush.
2. Per radio chip: with RTS/DTR asserted, remove VBUS and open the data lines;
   does the radio unkey, and how fast?
3. SUSP_IND active level and timing with a host, a charger and a suspended host.
4. Slow-ramp and brownout test of the PTT drive: LED current stays below
   0.4 mA from 0 V to the supervisor's release, both directions.
5. PTT_REQ RF immunity next to a 100 W transmitter, MCU held in reset, with
   the jack sleeves on device ground.
6. TX from HPLOUT: 2.0 Vpp into 10 kΩ, 1.85 Vpp into 600 Ω, distortion;
   2.5 Vpp at +2 dB on the 3.0 V supply; noise at −37 dB DAC volume.
7. RX: rejection of the ground-sensed input with the attenuator off and on
   (inject between jack sleeve and codec ground, 50 Hz to 20 kHz and at HF);
   the −19.6 dB step; overload at 6.8 Vrms.
8. **Ground loops:** hum and noise with a computer on USB-C and a radio on the
   jacks, with and without an external USB isolator; variant M on a vehicle
   supply with the engine running.
9. LP5907-3.0 against TPS7A2030: PSRR at 300 mV headroom, 1 kHz to 1 MHz,
   and codec SNR with each during BLE transmit bursts.
10. MAX14778 and TRS3221E charge-pump lines on HF, with the π-filters.
11. Ring 2 on with ±15 V applied from a stiff source and from an RS-232
    driver (PTC trip time); ring-2 voltage under load.

### Schematic issues

| Issue | Change |
|---|---|
| #66 module | Pairing button GPIO; GPIO0 to the header only; pin rule of Decision 3; nRESET from the TLV803EA29 |
| #67 audio | No transformers or bypass links; HPLOUT TX network with the pad footprint; ground-sensed RX input with the PhotoMOS attenuator and clamp |
| #68 SERIAL and PTT | PTT drive of Decision 2 (TLV803EA29, BSS138, 4.7 kΩ, dead-man footprints unfitted); ring-2 clamp, PTC and supply source; π-filters; MAX14778 load-switch footprint; everything on the 3.3 V rail and device ground |
| #69 USB | TPS2553 VBUS switch replaces "VBUS blocked" and the DNP feeds; S1/S2 OE pull-ups; hub reset pull-down; SUSP_IND; no ADuM4160 |
| #70 core and clock | TPS3839 removed; no isolated-supply clock |
| #71, #72 power inputs | `5V_RADIO` and its source state per ADR-0011; TPS3710 output to PTT_EN |
| #73 jack isolation | **No longer needed:** close it, or repurpose it for jack grounding and protection |

The titles of #67, #68, #69 and #73 name parts this ADR removes and should be
updated when it is accepted.

### Risks and open points

- **Ground loops and RF common-mode current in wired use** are accepted and
  handed to the user (Decision 10). How audible they are is unmeasured.
- **Variant M:** the vehicle supply's noise and faults reach the radio-side
  grounds without a barrier.
- The device supplies power on the radio USB port; ADR-0005's "power flows in
  only" gains a second exception.
- The radio-USB RTS/DTR path has no verified hardware fail-safe.
- **Ring-2 output voltage** falls to roughly 2.4–2.7 V (Decision 12).
- **2.5 Vpp TX** is not guaranteed (Decision 8).
- Ground-sense rejection depends on part matching and layout (the sense trace
  must start at the jack's sleeve pin) and is weak while attenuated.
- **Stock on 2026-12-18 was thin for several TI parts** (Sourcing): the codec,
  the VBUS switch and the supervisor could not all be bought from stock at
  both distributors on the day.

### Open after the maintainer's decisions

1. The audio coupling of Decisions 8 and 9, and the other items under
   [New in this revision](#new-in-this-revision-for-maintainer-review).
2. Ring-2 output: accept the lower voltage, or feed the limiter from
   `5V_RADIO`?
3. REQ-AUD-010: lower it to 2.0 Vpp, or keep 2.5 Vpp pending the bench check?
4. The second maker for the 100 mA PTC, and the AP22653 pinout check against
   the TPS2553.
