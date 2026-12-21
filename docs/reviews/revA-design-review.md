<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Revision A design review

Issue #75. Two passes: pass 1 (schematic freeze, before layout) and pass 2 (pre-fabrication, after #76).

## Pass 1: schematic freeze (2026-12-21)

**Reviewed:** the revision A schematics of PR #158 (#66–#72), both variants.
- The material was the KiCad netlist, the per-variant BOMs (`kicad-cli sch export bom --variant R|M`), the sheet notes and the plotted sheets.
- They were checked against `docs/requirements/requirements.md`, `pcb-fabrication.md`, `radio-connectors.md`, `docs/compliance/fcc.md`, ADR-0002 to ADR-0014, and the final revisions of ADR-0011 and ADR-0012 (#154, #153).

**Method:** four reviewer agents, each covering one area, reviewed independently of the agents that drew the sheets. Every finding cites the datasheet, ADR or requirement it rests on and proposes a fix.
- Block fixer agents applied the fixes inside the accepted ADRs.
- The lead re-ran the netlist checks, ERC and the pin-map gate.
- Findings that change an accepted decision or requirement wait for the maintainer.

**Who:** Claude Code (Claude Opus 5.5), lead and reviewer agents. Maintainer sign-off pending.

**Result:**
- No blocking finding remains open except PTT-01 (ring-2 output voltage), which needs a decision on REQ-RIF-003.
- ERC after the fix round: 0 errors, 0 warnings.

Detailed reports with evidence and the coverage lists (what each reviewer checked and found correct):
[PTT and safety](revA-pass1/ptt_safety.md), [power](revA-pass1/power.md),
[USB, clocks and EMC](revA-pass1/usb_clock_emc.md), [audio and module](revA-pass1/audio_module.md).
Finding IDs are stable; sheet notes cite them as "(review ID)".

### Decisions needed from the maintainer

- **PTT-01**: Ring-2 output voltage: change REQ-RIF-003 or add a ~3.9 V LDO feed
- **PTT-03**: Dead-man stage needs a redesign; the proposed doubler would key PTT on a static PTT_REQ (refused)
- **PTT-09**: Keep or repurpose PTT_EN_SENSE (GPIO6)
- **PTT-12**: Follows PTT-01
- **PTT-13**: fcc.md §1.6 forbids PTT on a pin with a power-up glitch; ADR-0012 accepts GPIO4: reconcile
- **A4-01**: Fixed (R205 330R anti-surge + BAT54S clamp); amends ADR-0012 D8: confirm. Residual: back-powering AVDD from a sustained ±15 V source
- **A4-02**: Fitted 0R R215 lets the sense leg match the radio source impedance; correct ADR-0012 D9/D10 wording and bench item 7
- **P2-01**: Correct ADR-0011 M2 turn-off timing and bench test 2 (no circuit change)
- **P2-04**: Reversed supply lead with radio cables connected: ground-path fault current
- **P2-10**: Record a hybrid/electrolytic exception in pcb-fabrication §6.3 for C706/C709 (50 V)
- **U3-02**: USB-A port declared non-removable (ADR-0011 R3)
- **U3-12**: Accept or mitigate 223.488 MHz (1.25 m) comb line
- **U3-13**: Accept or mitigate 432.000/420/444 MHz and 1296 MHz lines

### All findings

| ID | Severity | Sheet | Finding | Status |
|---|---|---|---|---|
| [PTT-01](revA-pass1/ptt_safety.md) | blocking | serial_ptt | Ring-2 "3.3 V" output is 2.0–2.2 V worst case at 10 mA (2.5 V typical), lower than the 2.4–2.7 V the ADR quotes. REQ-RIF-003 asks for 3.3 V. The ADR leaves this open, and the fi… | **Open: maintainer.** Ring-2 output voltage: change REQ-RIF-003 or add a ~3.9 V LDO feed |
| [PTT-02](revA-pass1/ptt_safety.md) | major | serial_ptt / module | UART_TXD has no pull and floats while the MCU is in reset or booting. The power-on default (ENA and ENB pulled up, SA = 00) connects the TX buffer to the SERIAL tip, so noise or… | Fixed |
| [PTT-03](revA-pass1/ptt_safety.md) | major | serial_ptt | The reserved dead-man footprints (maintainer decision 4) cannot produce a valid high at gate input B. A pump referenced to GND gives at most VOH − 2·VF ≈ 1.8–2.7 V, and the fitt… | **Open: maintainer.** Dead-man stage needs a redesign; the proposed doubler would key PTT on a static PTT_REQ (refused) |
| [PTT-04](revA-pass1/ptt_safety.md) | major | serial_ptt | The jack connects to the mux COM pins, which are rated ±2 kV HBM. Only the A_/B_ pins have the ±6 kV rating. COM abs max is +25 V (VN + 52 V with VN = −27 V), but the PESD24VL1B… | Fixed |
| [PTT-05](revA-pass1/ptt_safety.md) | minor | serial_ptt / module | The "PTT_EN ≤ 0.4 V in reset" figure (notes; ADR uses VOL 0.05 V) is not guaranteed. The spec gives 0.30 V VOL plus 0.24 V VF = 0.54 V at 25 °C, about 0.67 V at −40 °C. While C1… | Fixed |
| [PTT-06](revA-pass1/ptt_safety.md) | minor | serial_ptt | The LED current is about 3.8 mA worst case, against 3.0 mA maximum operate current and the 5–30 mA recommended range. The ADR's "≈5 mA" assumes VOH 2.8 V, which is not guarantee… | Fixed |
| [PTT-07](revA-pass1/ptt_safety.md) | minor | serial_ptt | The guaranteed keyed level at input B has no margin. ESP32-S3 VOH min is 0.8·VDD into a high-impedance load (ds v2.2 Table 5-4, note 2). That gives B = 2.18 V at 3.3 V and 1.98 … | Fixed |
| [PTT-08](revA-pass1/ptt_safety.md) | minor | serial_ptt | The expanders have no reset pin. They reset only when VCC falls below VPORF (0.75–1.0 V). Their state survives every MCU reset, and a brownout to 1.0–1.65 V (below VCC min, abov… | Firmware: #161 |
| [PTT-09](revA-pass1/ptt_safety.md) | minor | serial_ptt | PTT_EN_SENSE no longer does anything. With the TPS3710 removed (ADR-0011 M4), PTT_EN is low only while NRESET holds the MCU in reset, so a running MCU always reads high. | **Open: maintainer.** Keep or repurpose PTT_EN_SENSE (GPIO6) |
| [PTT-10](revA-pass1/ptt_safety.md) | minor | serial_ptt | With CI-V mode selected and an RS-232 cable driving ±15 V on tip, (15 − 3.6)/200 Ω ≈ 57 mA flows from a stiff source. Each 100 Ω ERJ-PA3 then dissipates 0.33 W against its 0.25 … | Fixed |
| [PTT-11](revA-pass1/ptt_safety.md) | minor | serial_ptt / audio | The ring-2 TVS clamps at 70 V @ 3 A, above the PhotoMOS's 60 V load-voltage rating, which has no avalanche rating. This applies to both the AUDIO PTT closure and the SERIAL ring… | Fixed |
| [PTT-12](revA-pass1/ptt_safety.md) | minor | serial_ptt | With ring 2 on and −15 V from a stiff source, the current is (15 − 0.4)/(10 + 0.8 + 0.85) Ω ≈ 1.25 A. AQY212EH allows 1.5 A for 100 ms (one shot) and 0.55 A continuous. Scaling … | **Open: maintainer.** Follows PTT-01 |
| [PTT-13](revA-pass1/ptt_safety.md) | note | docs | The project rule in fcc.md §1.6 forbids putting PTT on any pin with a power-up glitch. GPIO4 has a 60 µs low-level glitch (ds Table 2-2). ADR-0012 and nets.md accept it as a saf… | **Open: maintainer.** fcc.md §1.6 forbids PTT on a pin with a power-up glitch; ADR-0012 accepts GPIO4: reconcile |
| [PTT-14](revA-pass1/ptt_safety.md) | note | firmware | Two firmware ways to defeat the hardware fail-safe. (1) `gpio_hold_en` / RTC hold on GPIO4 keeps the pad latched through software and watchdog resets, which voids fail-safe row … | Firmware: #161 |
| [PTT-15](revA-pass1/ptt_safety.md) | note | serial_ptt | RING2_LIMIT asserts around 18–19 mA, before the limiter (Q304 needs only ~50 µA collector current, so it turns on at a lower VBE than the limiter, which must sink ~0.5 mA). The … | Bench, layout or documentation note |
| [P2-01](revA-pass1/power.md) | major | power_in_M | The OV cut-off reads VS, and VS cannot follow a 50 µs pulse 2a, so Q701 stays on for the whole pulse. ADR-0011 M2 assumed it turns off 5.4–7 µs after 40 V | **Open: maintainer.** Correct ADR-0011 M2 turn-off timing and bench test 2 (no circuit change) |
| [P2-02](revA-pass1/power.md) | major | power_in_M | The USB-C plug-in inrush on variant M is above the 100 mA that ADR-0011 M4 targets | Fixed |
| [P2-03](revA-pass1/power.md) | major | power_in_R / power_in_M | There are two DC input connector footprints, each DNP in one variant. ADR-0006 D3/D5 (restated in ADR-0013) asks for one footprint fitted on both variants | Fixed |
| [P2-04](revA-pass1/power.md) | major | power_in_M (and R) | A reversed supply lead with the radio cables connected drives battery current through the board ground, where no fuse sits. REQ-PWR-013 and ADR-0011 M3 analyse only the + line | **Open: maintainer.** Reversed supply lead with radio cables connected: ground-path fault current |
| [P2-05](revA-pass1/power.md) | minor | core_clock | MODE/SYNC floats until +3V3 is up. The datasheet says "Do not float this pin" | Fixed |
| [P2-06](revA-pass1/power.md) | minor | core_clock | The inductor saturates below the buck's peak current limit | Fixed |
| [P2-07](revA-pass1/power.md) | minor | core_clock / power_in_M | One MPN sits on two different footprints, and neither matches TDK's land | Fixed |
| [P2-08](revA-pass1/power.md) | minor | power_in_R | The USB OV2 cut-off (5.58–6.08 V) is only 80 mV above the 5.5 V vSafe5V maximum. A VBUS overshoot trips IN2 and VSYS then drops for a full settle and soft-start cycle | Fixed |
| [P2-09](revA-pass1/power.md) | minor | power_in_M | M_PROT is not in CRIT_HV. With an aged or open absorber, a single fault, D705 clamps at up to 58.1 V | Fixed |
| [P2-10](revA-pass1/power.md) | note | power_in_M | Assessment of the known open point: pcb-fabrication §6.3 asks 100 V after the protection; ADR-0011 M2 chose 50 V for both | **Open: maintainer.** Record a hybrid/electrolytic exception in pcb-fabrication §6.3 for C706/C709 (50 V) |
| [P2-11](revA-pass1/power.md) | note | core_clock | Effective CIN at 36–40 V may fall below the datasheet's 4.7 µF minimum; and between 36 and 40 V the buck runs above its 36 V operating limit (abs max 42 V) | Bench, layout or documentation note |
| [P2-12](revA-pass1/power.md) | note | power_in_M | The IGN divider and D706 return to GND while EN, R709 and U701 return to GND_IN, so common-mode noise across L701 lands on EN/UVLO. D706 conducts from about 11 V, so IGN_SENSE i… | Fixed |
| [P2-13](revA-pass1/power.md) | note | power_in_R | Below the 9 V PR1 threshold the TPS2121 runs in VCOMP mode (the higher input wins), not "USB priority". The behaviour is benign; the note is wrong | Fixed |
| [P2-14](revA-pass1/power.md) | note | power_in_M | The pi corner is ≈ 40–45 kHz, not 78 kHz, because the buck's input capacitors sit on the same node. Z0 ≈ 0.55 Ω, so R705 0.68 Ω with Cd/C ≈ 2.5–3 is still damped | Fixed |
| [P2-15](revA-pass1/power.md) | note | power_in_R | Under DC bias C603 is about 2.8 µF, not 4.7 µF. IN1 then peaks at ≈ 18.9 V instead of 18.6 V, still under 24 V | Bench, layout or documentation note |
| [U3-01](revA-pass1/usb_clock_emc.md) | major | usb | With bus-powered hub descriptors, hosts budget 100 mA per downstream port and refuse to configure a radio whose bMaxPower is above 100 mA (the IC-705 probably is), so wired mode… | Firmware: #161 |
| [U3-02](revA-pass1/usb_clock_emc.md) | minor | usb | Port 1 is declared non-removable, yet it is an external USB-A receptacle | **Open: maintainer.** USB-A port declared non-removable (ADR-0011 R3) |
| [U3-03](revA-pass1/usb_clock_emc.md) | minor | core_clock / serial_ptt | The TCA9534 has no reset pin and keeps OSC_EN low through an MCU reset. After a reset in suspend, R503 lifts BUCK_MODE, U504 ~Q can be frozen high, and the buck then runs FPWM f… | Firmware: #161 |
| [U3-04](revA-pass1/usb_clock_emc.md) | minor | usb | No capacitor on the TPS2553-1 OUT pin. With the switch off, OUT is only parasitic capacitance behind the ferrite, and that is the node the 7 V abs-max applies to | Fixed |
| [U3-05](revA-pass1/usb_clock_emc.md) | note | usb | Assessment of the open point (TPD1E10B06 against the TPS2553 7 V abs-max): acceptable with U3-04 and the layout rules; still a bench item | Bench, layout or documentation note |
| [U3-06](revA-pass1/usb_clock_emc.md) | note | usb (firmware) | SMBus-mode details the firmware must follow. In SMBus mode every register defaults to 00h, VID/PID included. The slave is SMBus 1.0 (100 kHz class). Pin 17 is SUSP_IND only whil… | Firmware: #161 |
| [U3-07](revA-pass1/usb_clock_emc.md) | note | usb (layout) | USB2422 decoupling placement is set by the datasheet | Bench, layout or documentation note |
| [U3-08](revA-pass1/usb_clock_emc.md) | note | usb (layout) | The TVS0701 thermal pad must float | Bench, layout or documentation note |
| [U3-09](revA-pass1/usb_clock_emc.md) | note | usb | VBUS-derived inputs are live while 3.3 V is below 3.0 V (start-up; variant M crank reset with USB attached, ADR-0011 M4) | Firmware: #161 |
| [U3-10](revA-pass1/usb_clock_emc.md) | note | usb | The upstream HS path holds TPD2E2U06, 2 × 2.2 Ω, BQ24392 (RON ≤ 6.9 Ω, 11 pF on each side) and the hub. HS eye margin is unverified | Bench, layout or documentation note |
| [U3-11](revA-pass1/usb_clock_emc.md) | note | usb (firmware) | If the LDO goes off first while the radio's VBUS capacitance holds OUT up, the TPS2553-1 reverse-voltage comparator latches it and asserts FAULT. Also, removing VBUS on host sus… | Firmware: #161 |
| [U3-12](revA-pass1/usb_clock_emc.md) | note | core_clock | The comb line 97 × 2.304 = **223.488 MHz is in 1.25 m** (US 222–225), 12 kHz below the 223.500 MHz national simplex frequency. No ADR names it: the ADR-0003 audit covers 6 m, 2 … | **Open: maintainer.** Accept or mitigate 223.488 MHz (1.25 m) comb line |
| [U3-13](revA-pass1/usb_clock_emc.md) | note | usb | **432.000 MHz** (24 × 18, 12 × 36) is in the 70 cm weak-signal/EME segment, and 420.000 / 444.000 (12 × 35 / 37) are also in 70 cm. 1296.000 (24 × 54) is in 23 cm. The ADR text … | **Open: maintainer.** Accept or mitigate 432.000/420/444 MHz and 1296 MHz lines |
| [U3-14](revA-pass1/usb_clock_emc.md) | note | audio / core_clock | ADR-0004's "≥ 88 kHz from every HF band" covers the 2.304 MHz comb only. BCLK's 7th harmonic, 21.504 MHz, is **54 kHz** above the 15 m edge (outside the band), and its comb has … | Bench, layout or documentation note |
| [U3-15](revA-pass1/usb_clock_emc.md) | minor | core_clock | Edges of about 1–2 ns from LVC parts behind 33 Ω make the VHF/UHF comb lines that ADR-0003 says "need measurement and layout care". There is no part on the board to slow them if… | Fixed |
| [U3-16](revA-pass1/usb_clock_emc.md) | note | core_clock | Unsynchronized modes put lines in the HF bands. Free-run at 2.1–2.3 MHz hits 17 m (8×), 15 m (10×), 12 m (11×) and 10 m (13×–14×). Fold-back at 1.3–1.95 MHz (variant M above 19.… | Firmware: #161 |
| [A4-01](revA-pass1/audio_module.md) | major | audio | Ring 1 (TX) has only 47 Ω + 10 µF between the jack and HPLOUT: an external source on ring 1 drives the codec's internal clamps | **Open: maintainer.** Fixed (R205 330R anti-surge + BAT54S clamp); amends ADR-0012 D8: confirm. Residual: back-powering AVDD from a sustained ±15 V source |
| [A4-02](revA-pass1/audio_module.md) | major | audio | The radio's own source impedance unbalances the ground-sense bridge: about 11–16 dB rejection for the documented 4.7–10 kΩ outputs, not the "1 % matching" level D9 claims | **Open: maintainer.** Fitted 0R R215 lets the sense leg match the radio source impedance; correct ADR-0012 D9/D10 wording and bench item 7 |
| [A4-03](revA-pass1/audio_module.md) | minor | audio | The signal leg's 1 nF returns to GND, not to the sleeve sense point as D9 draws it; this adds a frequency-dependent leg mismatch | Fixed |
| [A4-04](revA-pass1/audio_module.md) | minor | audio | Nothing in the netlist makes the sense leg start at the sleeve pin: J901.1 and JP203.2 are both plain GND | Fixed |
| [A4-05](revA-pass1/audio_module.md) | minor | audio | During overload the clamp node exceeds the codec's abs max by up to about 60 mV; only 100 Ω separates it from the pin | Fixed |
| [A4-06](revA-pass1/audio_module.md) | minor | module | J907 pin 4 sits directly on NRESET. A push-pull adapter RTS can fight the TLV803's open drain and override the PTT_EN hold. The note "a standard USB-UART lead fits" is wrong for… | Fixed |
| [A4-07](revA-pass1/audio_module.md) | minor | audio/module | When the codec is in reset or its LDO is off, it defaults to slave, so BCLK, WCLK and DOUT float with both ends as inputs: floating CMOS inputs in suspend | Firmware: #161 |
| [A4-08](revA-pass1/audio_module.md) | minor | audio | AVDD is 3.0 V ±2 % (2.94 V min), below the 3.0 V minimum for the 1.5 V output common mode, so only 1.35 V CM is in spec. D8's route to 2.5 Vpp (1.5 V CM, +2 dB) is out of recomm… | Bench, layout or documentation note |
| [A4-09](revA-pass1/audio_module.md) | minor | module | Using GPIO26 ties the board to -N8 and removes ADR-0008's "-N4R2 if PSRAM is needed" fallback; no GPIO is spare | Bench, layout or documentation note |
| [A4-10](revA-pass1/audio_module.md) | minor | all (title blocks) | Every sheet of the review/fab PDF prints "Variant ()": the jobset plots the schematic for `<Default>` only | Open: #162 (per-variant schematic PDFs) |
| [A4-11](revA-pass1/audio_module.md) | minor | audio/BOM | JP201 is grouped with JP403/JP404 and inherits their note "Fitted: hub configured over SMBus". The audio cap values omit voltage and dielectric ("1u", "100n") | Fixed |
| [A4-12](revA-pass1/audio_module.md) | note | module | Open point assessed: acceptable (details below) | Firmware: #161 |
| [A4-13](revA-pass1/audio_module.md) | note | module/serial_ptt | Supervisor trip 2.871–2.989 V is below the module's 3.0 V minimum, leaving an out-of-spec window of up to 130 mV | Firmware: #161 |
| [A4-14](revA-pass1/audio_module.md) | note | audio | A speaker output from a bridged (BTL) amplifier has no ground terminal; tying sleeve to ground shorts one side | Bench, layout or documentation note |
| [A4-15](revA-pass1/audio_module.md) | note | module | Low-level power-up glitches on both lines can look like a START to U307/U315; codec I/O stays on IOVDD while DVDD is off | Firmware: #161 |
| [A4-16](revA-pass1/audio_module.md) | note | audio | The HPLOUT common-mode ramp (0 → 1.35 V) steps through C213 into the radio input | Firmware: #161 |
| [A4-17](revA-pass1/audio_module.md) | note | audio | Schottky leakage rises steeply with temperature on a high-impedance audio node (offset, distortion at 85 °C) | Bench, layout or documentation note |
| [A4-18](revA-pass1/audio_module.md) | note | audio | Labels overlap the symbols: AUD_RX_ATT and AUD_AVDD_3V0 over D203/D204 ref and value; the GND symbol over JP203's "NetTie" | Fixed |
| [A4-19](revA-pass1/audio_module.md) | note | audio | MCLK runs whenever OSC_EN is on, also while the codec is unpowered (IOVDD on: allowed) | Bench, layout or documentation note |
| [A4-20](revA-pass1/audio_module.md) | note | audio | The datasheet couldn't be fetched (Nexperia 403), so clamp voltage and capacitance were not checked | Fixed |

### Part changes from the BOM check (#74)

The fix round also replaced parts that the distributor check (2026-12-21) flagged:
- **Invalid or not orderable:** an MPN that doesn't exist (R705); an epoxy-mount MLCC used for reflow; obsolete and NRND MLCCs; parts with no stock at Digi-Key or Mouser.
- **Unbuyable parts:** the PESD24VL1BA ESD diodes became Bourns CDSOD323-T15C, and the YXC oscillator became the KYOCERA AVX KC3225Z.
- **Wrong pinout:** the TLV803 changed to the stocked R-pinout part.
- **Wrong orientation:** the USB-A receptacle was a vertical (flag) part on a horizontal land.
- **Alternates:** wherever an alternate didn't exist or didn't match, a valid second source replaced it.

The BOM notes for #74 record each line's sourcing.

### Pin-map check of the fix round

An independent checker compared every new or changed pin map with its datasheet, and all of them match, with three exceptions:
- **Three maps the checker could not verify:** `0452002.MRL`, `Molex_43650-0300` and `PTS810`. The makers' sites refuse automated downloads, so these need a datasheet downloaded in a browser.
- **Two land patterns, for the layout reviewer:**
  - The shared 2.2 µH land (`obri:L_Murata_DFE322520F_Bourns_SRP3212A_3.2x2.5mm`) is inside Bourns' recommended land. It is 0.05 mm per pad inside Murata's 1.8 mm minimum gap: no single land meets both makers' ranges, so 1.7 mm is the chosen compromise.
  - The 18.432 MHz oscillator uses the Abracon ASE land. It is larger than KYOCERA's recommended land, and still usable.

## Pass 2: pre-fabrication

Not started (blocked by #76).
