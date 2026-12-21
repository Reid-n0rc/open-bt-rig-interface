<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Review area `audio_module` (reviewer 4): audio and module sheets, title blocks

Sources: nets.txt, parts.txt, bom_R/M.csv, sheet_notes.txt, schematic.pdf (pages 1-8 rendered), ADR-0012-final,
ADR-0008, radio-connectors.md, requirements.md, fcc.md §1.6, nets.md, and the revA `.kicad_sch` / `.kicad_jobset`
title-block sources. Datasheets: TI SLAS510G
TLV320AIC3104, TI LP5907, TI TPS7A20, Espressif ESP32-S3 datasheet v2.2, ESP32-S3-MINI-1 datasheet, Diodes BAT54S,
Tensility 54-00177, Panasonic AQY21xEH. Nexperia refused download of PESD24VL1BA (HTTP 403), so its clamp voltage
is not verified here (A4-20).

| ID | Severity | Sheet | Refs/nets | Finding | Evidence | Proposed fix |
|---|---|---|---|---|---|---|
| A4-01 | major | audio | C213, R205, FB201, D201, U201.19 (AUD_TX_HPL…AUD_TX_J) | Ring 1 (TX) has only 47 Ω + 10 µF between the jack and HPLOUT: an external source on ring 1 drives the codec's internal clamps | SLAS510G §8.1 (analog pins −0.3…AVDD+0.3 V), §10.3.8 (pin diodes to AVDD/AVSS); AUDIO and SERIAL are identical TRRS jacks | R205 → 220–330 Ω anti-surge 0603 plus a BAT54S on AUD_TX_HPL to AUD_AVDD_3V0/GND; needs maintainer agreement (changes ADR-0012 D8) |
| A4-02 | major | audio | R207/R213, C216/C218, U201.10/11 | The radio's own source impedance unbalances the ground-sense bridge: about 11–16 dB rejection for the documented 4.7–10 kΩ outputs, not the "1 % matching" level D9 claims | ADR-0012 D9 "Rejection is set by the matching…"; D9 level table (4.7 kΩ, 10 kΩ sources); SLAS510G §10.3.8 Rin ≈ 20 kΩ | Correct D9/D10 and bench item 7 (test with a 10 kΩ source); optionally a 0 Ω sense-leg compensation footprint; consider the −12 dB input setting |
| A4-03 | minor | audio | C215 (AUD_RX_F → GND) | The signal leg's 1 nF returns to GND, not to the sleeve sense point as D9 draws it; this adds a frequency-dependent leg mismatch | ADR-0012 D9 diagram (1 nF and ESD join the sleeve line); nets: C215.2 = GND | Connect C215.2 to AUD_RX_SLV (jack side of JP203) |
| A4-04 | minor | audio | JP203, J901.1, GND | Nothing in the netlist makes the sense leg start at the sleeve pin: J901.1 and JP203.2 are both plain GND | nets: J901.1(SLEEVE) and JP203.2 in GND; ADR-0012 risks ("sense trace must start at the jack's sleeve pin") | Give J901.1 its own net (AUD_JACK_SLV), joined to GND by a net tie at the jack; JP203 stays on that net |
| A4-05 | minor | audio | D203/D204 BAT54S, R208/R214 | During overload the clamp node exceeds the codec's abs max by up to about 60 mV; only 100 Ω separates it from the pin | BAT54 VF ≤ 320 mV at 1 mA (Diodes DS, Elec. Char.); 2.5–3.1 mA at ±15 V; SLAS510G §8.1 AVDD+0.3 V | R208/R214 → 1 kΩ 1 % (matched; 1 kΩ/1 nF = 159 kHz RF corner; gain −0.4 dB in both legs) |
| A4-06 | minor | module | J907.4 (NRESET), U301, D301, R101 | J907 pin 4 sits directly on NRESET. A push-pull adapter RTS can fight the TLV803's open drain and override the PTT_EN hold. The note "a standard USB-UART lead fits" is wrong for the FTDI order | nets: NRESET = J907.4, U301.2, D301.3, R101, R102; TLV803E 5 mA recommended sink | Add 1–4.7 kΩ in series with J907.4; fix the note (name the adapter pinout or adopt one) |
| A4-07 | minor | audio/module | I2S_BCLK, I2S_WCLK, I2S_DIN (GPIO15/16/18) | When the codec is in reset or its LDO is off, it defaults to slave, so BCLK, WCLK and DOUT float with both ends as inputs: floating CMOS inputs in suspend | Notes: "no pull"; AIC3104 resets to slave mode; ADR-0011 R3 suspend margin 0.1 mA | Firmware: enable ESP32 pull-downs while the codec is off (document in BOARD.md), or fit 100 kΩ pull-downs |
| A4-08 | minor | audio | U202 (AUD_AVDD_3V0) | AVDD is 3.0 V ±2 % (2.94 V min), below the 3.0 V minimum for the 1.5 V output common mode, so only 1.35 V CM is in spec. D8's route to 2.5 Vpp (1.5 V CM, +2 dB) is out of recommendation, and REQ-AUD-010's 2.5 Vpp is not reachable | SLAS510G Table 10-5; LP5907 Elec. Char. ±2 %; ADR-0012 D8 | Firmware: CM = 1.35 V; record the REQ-AUD-010 deviation (2.0 Vpp) in the ADR/requirements |
| A4-09 | minor | module | U101.26 (GPIO26 = EFUSE_FLT_N) | Using GPIO26 ties the board to -N8 and removes ADR-0008's "-N4R2 if PSRAM is needed" fallback; no GPIO is spare | MINI-1 DS pin table note b (IO26 = PSRAM on -N4R2); ADR-0008 l.57 | Record the decision (nets.md and ADR-0008 consequence), or plan a pin for an -N4R2 build |
| A4-10 | minor | all (title blocks) | comment 1 "Variant ${VARIANT} (${VARIANT_DESC})" | Every sheet of the review/fab PDF prints "Variant ()": the jobset plots the schematic for `<Default>` only | schematic.pdf pp. 1–8; interface.kicad_jobset "Schematic PDF" without a variant | Add per-variant schematic PDF jobs (R, M), or a text fallback such as "R and M (see BOM)" |
| A4-11 | minor | audio/BOM | JP201; C201–C211 | JP201 is grouped with JP403/JP404 and inherits their note "Fitted: hub configured over SMBus". The audio cap values omit voltage and dielectric ("1u", "100n") | bom_R/M.csv rows | Separate JP201's row and note; give full values ("1u 16V X7R 0603", "100n 16V X7R 0402") |
| A4-12 | note | module | U101.7 GPIO3 = RADIO_VBUS_FAULT_N, R432, U406 | Open point assessed: acceptable (details below) | ESP32-S3 DS §3.4, Table 3-5; fcc.md §1.6 | Production rule: never burn EFUSE_STRAP_JTAG_SEL; consider burning EFUSE_DIS_PAD_JTAG |
| A4-13 | note | module/serial_ptt | U301 TLV803EA29, U101 EN | Supervisor trip 2.871–2.989 V is below the module's 3.0 V minimum, leaving an out-of-spec window of up to 130 mV | TLV803E DS; MINI-1 DS recommended VDD 3.0–3.6 V | Enable and set the ESP32 brown-out detector in firmware; bench item |
| A4-14 | note | audio | J901 sleeve = GND | A speaker output from a bridged (BTL) amplifier has no ground terminal; tying sleeve to ground shorts one side | ADR-0012 D6, D9 (attenuator is for speaker outputs) | User docs: speaker outputs only from ground-referenced (SE) amps; list the radios |
| A4-15 | note | module | I2C_SDA/SCL (GPIO13/14) | Low-level power-up glitches on both lines can look like a START to U307/U315; codec I/O stays on IOVDD while DVDD is off | ESP32-S3 DS Table 2-2; SLAS510G §12 | Firmware: I2C bus clear (9 clocks + STOP) at init; bench: the bus with the codec core unpowered |
| A4-16 | note | audio | HPLOUT, C213 | The HPLOUT common-mode ramp (0 → 1.35 V) steps through C213 into the radio input | SLAS510G §10.3.4 (driver power-up delay and ramp, p0 r42) | Firmware: use the driver ramp and power-up delay; codec init only with PTT off |
| A4-17 | note | audio | D203/D204 | Schottky leakage rises steeply with temperature on a high-impedance audio node (offset, distortion at 85 °C) | BAT54 IR 2 µA at 25 V, 25 °C (no hot spec) | Bench item 7: THD at 85 °C, both legs |
| A4-18 | note | audio | D203/D204, JP203 drawing | Labels overlap the symbols: AUD_RX_ATT and AUD_AVDD_3V0 over D203/D204 ref and value; the GND symbol over JP203's "NetTie" | schematic.pdf p. 3 | Move the labels |
| A4-19 | note | audio | U201 MCLK input | MCLK runs whenever OSC_EN is on, also while the codec is unpowered (IOVDD on: allowed) | SLAS510G §12 | None; documentation only |
| A4-20 | note | audio | D201/D202/D205 PESD24VL1BA | The datasheet couldn't be fetched (Nexperia 403), so clamp voltage and capacitance were not checked | — | Another reviewer, or the serial_ptt review, checks VCL against A4-01 |

## A4-01 (major): TX ring 1 has no protection against a driven source

**Finding.** Between J901 ring 1 and the codec pin HPLOUT (U201.19) there are FB201, R205 47 Ω and C213 10 µF. The
only clamp is D201, a PESD24VL1BA at the jack. Its stand-off is 24 V, so it clamps at about 30 V or more.

- **Swapped cable.** AUDIO and SERIAL are identical 3.5 mm TRRS jacks. A SERIAL cable in the AUDIO jack puts the
  radio's TxD on ring 1. That can be 5 V TTL, or RS-232 at up to ±15 V; REQ-RIF-005 assumes such cables exist.
- **Every edge reaches the pin.** Each data edge passes through C213, with a time constant of 47 Ω × 10 µF =
  0.47 ms, and lands on HPLOUT. The codec's own pin diodes, which go to AVDD and AVSS (SLAS510G §10.3.8), then carry
  the radio driver's short-circuit current (roughly 10–60 mA) for milliseconds, on every bit.
- **A DC step does the same.** Plugging into a radio input that carries DC, such as a mic-bias or PTT line, injects
  ΔV/47 Ω into those diodes once per insertion.
- **The datasheet doesn't allow it.** It permits only −0.3 V to AVDD+0.3 V on analog pins and rates ESD at 2 kV HBM.
- **The RX side is better protected.** RX has 4.7 kΩ series resistance and BAT54S clamps. ADR-0012 D8 considered only
  a short from ring 1 to sleeve, which the driver's short-circuit protection covers.

**Fix.** This needs maintainer agreement, because it changes ADR-0012 D8:

- Raise R205 to 220–330 Ω (anti-surge 0603, as now).
- Add a BAT54S on AUD_TX_HPL, the codec side of C213, which sits at CM 1.35 V, clamping to AUD_AVDD_3V0 and GND. This
  mirrors the RX side.

The level cost is small. Into 600 Ω with 270 Ω, the output is 2.0 × 600/870 = 1.38 Vpp, still above the largest
documented need (FT-817 9600 bps: 1.0 Vpp). Into 10 kΩ it is 1.95 Vpp. Injection is then limited to about 5 V/270 Ω
= 18 mA, and it goes into the external clamp instead of the codec.

The mic-pad option changes too: with R205 = 4.7 kΩ and R206 = 470 Ω, the pad is unchanged.

## A4-02 (major): ground-sense rejection is set by the radio's source impedance

**Finding.** In differential mode, each leg's gain is set by its total series resistance into the codec's input
resistor (about 20 kΩ at 0 dB; SLAS510G §10.3.8). The two legs see different source impedances:

- **Signal leg:** the radio's source impedance Rs, plus R207 4.7 kΩ, plus 20 kΩ.
- **Sense leg:** R213 4.7 kΩ, plus 20 kΩ, plus the sleeve (about 0 Ω).

The ground voltage Vg between the jack sleeve and codec ground is therefore converted to a differential error
ε ≈ Rs/(24.7 kΩ + Rs):

| Source | Rs | ε | Rejection |
|---|---|---|---|
| IC-7300 ACC (from the D9 table) | 4.7 kΩ | 0.16 | ≈ 16 dB |
| FT-817 DATA, TS-590SG ANO | 10 kΩ | 0.29 | ≈ 11 dB |
| 600 Ω source | 600 Ω | 0.024 | ≈ 32 dB |

The 1 % resistor matching that D9 cites contributes only about 40 dB and is not the limit.

The design is not broken: it is still 11–16 dB better than plain single-ended. But D10 relies on this rejection
against wired-USB ground loops, and the ADR text overstates it.

**Fix.**

- Correct the D9 and D10 wording, and have bench item 7 inject with a 10 kΩ source impedance, not only a low one.
- Optional: with the −12 dB input setting (about 80 kΩ) and the attenuator used for gain, ε at 10 kΩ falls to about
  0.10 (20 dB).
- Optional: a sense-leg series footprint (0 Ω fitted) so a build for one radio can match its Rs.

## A4-03 (minor): C215 should return to the sleeve sense point

D9 draws the 1 nF (and the ESD diode) joining the sleeve line. In the netlist, C215.2 is GND. With Rs = 10 kΩ, C215
adds a mismatch of ωRsC = 0.063 at 1 kHz and 0.19 at 3 kHz, on the signal leg only, on top of A4-02.

**Fix.** Move C215.2 to AUD_RX_SLV. Keep D202's return to the plane at the jack, because ESD current should not run
along the sense trace.

## A4-04 (minor): the sense tie point is not enforced

JP203.2 and J901.1 are both members of the plane net GND. The router can therefore connect R213 and U204.3 to any
GND via, and DRC will pass.

The BOM note ("AUD_RX_SLV must start at J901 pin 1") is the only safeguard, and it is not checked.

**Fix.** Put J901.1 on a local net (e.g. `AUD_JACK_SLV`). Join that net to GND with a second net tie, or a 3-pad net
tie, at the jack, and connect AUD_RX_SLV to it.

## A4-05 (minor): clamp overshoot against the codec's absolute maximum

BAT54S VF is ≤ 320 mV at 1 mA (about 360 mV at 3 mA), while the codec's analog inputs allow AVDD+0.3 V. The 100 Ω of
R208/R214 is too small to share the overshoot with the codec's internal diodes.

**Fix.** Use 1 kΩ 1 % for R208/R214. The legs stay matched; the gain changes by about −0.4 dB in both legs; the RF
pole moves from 1.6 MHz to 159 kHz, which is better, and still far above audio. The noise is negligible.

## A4-06 (minor): J907 EN pin and the adapter claim

J907.4 is NRESET itself: the supervisor's open-drain output, R101, R102 and the BAT54 D301 that pulls PTT_EN low. An
adapter that drives RTS push-pull high while the TLV803 asserts reset fights the supervisor's sink (5 mA recommended).
In a brown-out with an adapter attached, that can release PTT_EN.

The note "a standard USB-UART lead fits" is also wrong:

- **FTDI TTL-232R order:** GND, CTS, VCC, TXD, RXD, RTS.
- **J907 order:** GND, U0TXD, U0RXD, EN, IO0, IO46.

Plugged in as-is, the FTDI lead puts its VCC on U0RXD, which can be 5 V and exceed the 3.6 V maximum.

**Fix.**

- Add a 1–4.7 kΩ resistor in series with J907.4, so the supervisor always wins and EN timing is barely affected.
- Name the intended adapter (e.g. an ESP-Prog-style auto-reset with open-drain transistors) or change the order.

## A4-07 (minor): floating I2S nets while the codec is off

At reset, the AIC3104 is a slave, so BCLK and WCLK are inputs and DOUT is Hi-Z. On the ESP32, GPIO15, GPIO16 and
GPIO18 are inputs with no pull (notes table). The nets float whenever CODEC_RESET_N is low or the LDO is off,
including in suspend, so CMOS shoot-through in two chips eats into ADR-0011 R3's 0.1 mA margin.

**Fix.** Use firmware pull-downs while the codec is off (record this in BOARD.md), or fit 100 kΩ resistors to GND.

## A4-08 (minor): common mode and REQ-AUD-010

Table 10-5 of SLAS510G recommends:

| Output CM | AVDD/DRVDD |
|---|---|
| 1.35 V | 2.7–3.6 V |
| 1.5 V | 3.0–3.6 V |

The LP5907-3.0 is ±2 %, so AVDD can be as low as 2.94 V. DVDD at 1.8 V meets both CM settings.

**Fix.** Firmware must use CM = 1.35 V. The D8 route to 2.5 Vpp (1.5 V CM, +2 dB) is outside the recommendation.
Record that REQ-AUD-010's "about 2.5 Vpp" is met as 2.0 Vpp, so the bench item is not read as a pass/fail.

## A4-09 (minor): -N8 lock-in

GPIO26 is free only on -N8 (MINI-1 DS pin-table note b). ADR-0008 keeps -N4R2 "if PSRAM is needed". BLE audio, LC3
and the USB host and device stacks on 512 KB SRAM is a plausible reason to need PSRAM later.

**Fix.** Record that revision A commits to -N8, and that an -N4R2 build needs EFUSE_FLT_N moved (U315 is full; U307
has no spare either).

## A4-10 (minor): title block variant field

The title blocks are identical on all 8 sheets and on the PCB:

- **title:** open-bt-rig-interface
- **date:** 2026-12-21
- **rev:** A
- **company (credit):** Reid Crowe, N0RC
- **comment 2:** License: CC BY-NC-SA 4.0, which matches README and nets.md for `hardware/`
- **comment 3:** the repo URL
- **comment 4:** the sheet name

But comment 1, `Variant ${VARIANT} (${VARIANT_DESC})`, renders as "Variant ()" on every page, because the schematic
PDF job in `interface.kicad_jobset` plots `<Default>`.

The rev is the literal "A" in nine files. That is consistent, and `${REVISION}` on the PCB silkscreen resolves from
the PCB title block, but a revision bump needs nine edits.

**Fix.**

- Add per-variant schematic PDF outputs (`--variant R`, `--variant M`), or change the comment so the default plot
  reads sensibly.
- Optionally drive rev from one project text variable.

## A4-12 (note): GPIO3 (RADIO_VBUS_FAULT_N) assessed

**The pin is defined at reset.**

- GPIO3 has no internal pull (DS §3.4), and fcc.md §1.6 asks for a defined level if the pin is used.
- R432 pulls it up to +3V3.
- The TPS2553 FAULT output is open drain, and the switch is held disabled during reset (RADIO_VBUS_EN on GPIO33 with
  the R430 pull-down). FAULT is released, so GPIO3 reads 1 at every strap sample.

**It matters only if eFuses are burnt.** GPIO3 has a strapping effect only with EFUSE_STRAP_JTAG_SEL = 1 (Table 3-5,
default 0). In that case:

- GPIO3 = 1 selects USB-JTAG, the same as the default.
- GPIO3 = 0 selects pad JTAG on GPIO39–42. Those pins carry S1_OE, CODEC_RESET_N, PWR_HOLD and USB_PWR_OFF, which
  would be harmful.

A low level at sampling would need a latched fault that survived the reset, which is unlikely with EN pulled low. The
only other effect is GPIO3's low-level power-up glitch (Table 2-2), which is harmless on an input with a pull-up.

**Rule for production.** Never burn EFUSE_STRAP_JTAG_SEL. Preferably burn EFUSE_DIS_PAD_JTAG, which also makes MTCK
float at reset (S1_OE keeps its external 10 kΩ pull-up). Put this in the production and firmware docs. No schematic
change.

## Checked and found correct

- **TLV320AIC3104 pin map** matches SLAS510G Pin Functions for all 33 pins (RHB, EP to GND per §13, single ground per
  ADR-0012 D6).
- **Supplies:**
  - IOVDD = +3V3 (1.1–3.6 V).
  - AVDD = DRVDD = AUD_AVDD_3V0 from one LDO, so the AVDD–DRVDD ±0.1 V absolute maximum holds.
  - DVDD from a TPS7A2018 (1.525–1.95 V; 1.8 V also meets Table 10-5 for the 1.35 V and 1.5 V CM settings).
- **Sequencing** against SLAS510G §12 / Table 12-1:
  - IOVDD is always first.
  - AVDD comes up when CODEC_LDO_EN rises.
  - DVDD follows: the TPS7A20 is fed from AVDD with EN = IN (VEN(HI) 0.9 V), tSTR 0.75–1.15 ms, inside t2 ≤ 5 ms.
  - DVDD can't exceed AVDD while rising (it is fed from AVDD).
  - On power-down: LP5907 discharge 230 Ω × 3.3 µF ≈ 0.8 ms; TPS7A2018**P** discharge 150 Ω × 1.1 µF ≈ 0.17 ms.
- **LP5907:** EN driven by GPIO48 with R201 100 kΩ plus the internal 1 MΩ, so it is off in reset. COUT is 3.3 µF
  (allowed 0.7–10 µF, ESR ≥ 5 mΩ satisfied by X7R). Dropout at about 20 mA is a few mV, against 270 mV headroom.
- **TPS7A2030** as alternate: same DBV pinout (1 IN, 2 GND, 3 EN, 4 NC, 5 OUT).
- **TPS7A2018 output cap:** 1.1 µF (≥ 0.47 µF effective).
- **Reset:**
  - R209 100 kΩ holds RESET low until firmware raises GPIO40 after the supplies settle; this meets §10.3.1 (≥ 10 ns
    low after the supplies are valid).
  - C212 1 nF to DVSS per §10.3.1.
  - GPIO40 has no glitch or strap.
- **I2C:**
  - The codec's 7-bit address 001 1000 = 0x18 (SLAS510G §10.3.13) does not collide with U307 0x20, U315 0x21 or the
    USB2422 at 0x2C.
  - Pull-ups 2.2 kΩ to 3.3 V, within IOVDD+0.3.
- **MCLK and PLL:**
  - CLK_MCLK (R505 33 Ω at U504) → JP201 → MCLK = 2.304 MHz, within 512 kHz–50 MHz.
  - PLL P=3, R=8, J=16, D=0: MCLK/P = 768 kHz (512 kHz–20 MHz), 98.304 MHz (80–110 MHz), J ≤ 55, fs = 48.000 kHz
    (REQ-AUD-007). Y501 ±20 ppm meets REQ-AUD-011.
- **TX network against D8:**
  - Topology as drawn: HPLOUT – C213 10 µF X7R 25 V (D8 asks ≥ 16 V) – R205 47 Ω – [R206 470 Ω DNP pad] – FB201 –
    C214 1 nF C0G – D201 – ring 1.
  - HPLCOM, HPROUT and HPRCOM are no-connect.
  - Levels: 2.0 Vpp at 0 dB; 1.85 Vpp into 600 Ω; −6 to −37 dB of DAC volume reaches every documented radio input.
  - DC blocking against radio mic bias: C213 25 V, ample for ≤ 8 V bias.
- **RX network against D9:**
  - Topology matches: R207/R213 4.7 kΩ 1 % anti-surge 0603; C216/C218 220 nF C0G 50 V 1206; R208/R214 100 Ω;
    C217/C219 1 nF to codec ground.
  - Attenuator: U204 OUT3 on the sleeve sense net, OUT4 → R210 560 Ω → AUD_RX_ATT, giving −19.5 dB.
  - LED drive: R211 330 Ω from GPIO36, R212 100 kΩ pull-down, so it is off at reset; 3.9 mA worst case against 3.0 mA
    maximum operate.
  - Input range: 0.87 Vrms with the attenuator off, 6.8 Vrms on; the 300 mVpp to 3 Vrms radio table fits.
  - DC on tip is blocked by the 50 V C0G.
  - R207 dissipation: 48 mW at ±15 V, within 0603 anti-surge.
- **BAT54S orientation:** pin 1 (anode D1) to GND, pin 2 (cathode D2) to AVDD, pin 3 common on the node, which is
  correct. With AVDD off, back-injection is ≤ 2.5 mA × 230 Ω ≈ 0.6 V, below the TPS7A20 EN threshold, so the codec is
  not back-powered.
- **J901 pinout:** Tensility 54-00177 plugged drawing gives 1 = sleeve, 2 = ring 2, 3 = ring 1, 4 = tip, 5 = tip
  switch, 6 = ring-1 switch. The netlist (4 RX in, 3 TX out, 2 PTT, 1 GND, 5/6 NC) matches radio-connectors.md's
  AUDIO table. Contacts are rated 48 V / 0.5 A.
- **PTT ring 2:** FB203, C220 1 nF C0G and D205 at the jack. PTT_OUT_A goes to the AQY212EHAX output; its other
  output pin is GND = sleeve, as D6 requires.
- **ESD placement:** D201, D202 and D205 (PESD24VL1BA, bidirectional, K1 to GND) are on the jack side of each ferrite
  on all three contacts. That meets REQ-EMC-002 topologically (VCL not verified, A4-20).
- **ESP32-S3-MINI-1 footprint pin map:** all 65 pads match the MINI-1 datasheet pin table, EPAD 61 to GND.
- **GPIO0:** R103 10 kΩ pull-up, no capacitor, routed only to J907.5 (fcc.md §1.6, ADR-0012 D4).
- **GPIO45:** NC with internal WPD, giving VDD_SPI 3.3 V as the FN8 requires (DS Table 1-1, Table 3-4).
- **GPIO46:** routed only to J907.6, internal WPD, leaving the default boot and ROM print.
- **EN RC and reset:**
  - Rising τ = (R101 10 kΩ + R102 1 kΩ) × C103 1 µF = 11 ms, the hardware-guideline value.
  - The strap hold of 3 ms (DS Table 3-2) is met.
  - The release follows the TLV803's 130–270 ms delay.
  - Discharge into the supervisor is limited to 2.9 mA.
  - esptool's 50 ms reset delay is longer than about 15 ms to reach VIH plus the 3 ms hold.
- **UART0:** R104 499 Ω at TXD0; J907 is DNP 2.54 mm without 3V3, so there is no back-feed of the rail.
- **Pair button:** GPIO9 (RTC GPIO, not a strap; low-level glitch only, harmless for an input), R109 10 kΩ pull-up,
  C109 100 nF, SW901 to GND (ADR-0012 D4).
- **Status LED:** +3V3 → R110 470 Ω → D901 (LTST-C191KGKT) → LED_STATUS → U315 P3 (TCA9534 sink, 0x21), about 2.7 mA.
  It is off while P3 is an input; the node floats at about 1.5–2 V at expander power-on only.
- **GPIO47/48 (the "verify" on the sheet):** valid on -N8. Pads 27 and 30 exist on MINI-1; reset state IE with no
  pull (DS pin table); not in Table 2-2's glitch list (glitches end at GPIO20); not straps. Their I/O voltage is
  VDD_SPI, which is 3.3 V on FN8; DS note 4 makes them 1.8 V only on R8V/R16V. They are suitable for BUCK_MODE
  (R503 pull-up) and CODEC_LDO_EN (R201 pull-down).
- **GPIO33–37:** free on -N8 (quad flash; octal parts only). GPIO26 is free on -N8 (WPU at reset agrees with R111).
- **GPIO map against ADR-0012 D3, D4, D5 and REQ-PTT-013:**
  - Held signals sit on glitch-free, non-strap pins: HUB_RESET_N on GPIO21 (R418 pull-down), S1_OE on GPIO39 and
    S2_OE on GPIO35 (10 kΩ pull-ups; GPIO39's WPU agrees), RADIO_VBUS_EN on GPIO33 (R430 pull-down), RADIO_5V_EN on
    GPIO34.
  - PTT_REQ stays on GPIO4 (low glitch only).
  - SUSP_IND on GPIO8 through R420 1 kΩ, no pull.
  - The high-glitch GPIO18 is input-only (I2S_DIN); GPIO19/20 are USB.
  - No user control or PTT, USB-switch, hub or VBUS signal is on a strap.
- **GPIO map against ADR-0008:** UART0 kept for programming and logs; native USB on GPIO19/20 through 22 Ω (C104/C105
  DNP); I2S to the codec.
- **The netlist agrees with nets.md:** USB_MCU_DP/DN, PTT_REQ GPIO4, CC1/CC2 on GPIO10/GPIO7, and the expander signal
  list.
