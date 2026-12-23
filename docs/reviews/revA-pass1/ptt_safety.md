<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Rev A schematic review: area `ptt_safety` (serial_ptt sheet and every path that can key the radio)

Reviewer 1. Sources: `nets.txt`, `parts.txt`, `bom_R/M.csv`, `sheet_notes.txt`, `adr/ADR-0011-final.md`,
`adr/ADR-0012-final.md`, requirements.md, radio-connectors.md, fcc.md §1.6, revA/nets.md. Datasheets (local copies
): TLV803E (SLVSES2J), SN74LVC1G08 (SCES217AA), onsemi BSS138LT1G,
Panasonic AQY21xEH (ASCTB126E), MAX14778, Nexperia PESDxL1BA, TI TRS3221E, TI TCA9534, onsemi BC857BDW1T1G,
Diodes BAT54, Bourns MF-USMF, ESP32-S3 datasheet v2.2.

| ID | Severity | Sheet | Refs/nets | Finding | Evidence | Proposed fix |
|---|---|---|---|---|---|---|
| PTT-01 | **blocking** | serial_ptt | Q302, R328, D310, U314, F301, R327, J902 ring 2 | Ring-2 "3.3 V" output is 2.0–2.2 V worst case at 10 mA (2.5 V typical), lower than the 2.4–2.7 V the ADR quotes. REQ-RIF-003 asks for 3.3 V. The ADR leaves this open, and the fix changes parts. | See §PTT-01 | Get the maintainer's decision (ADR-0012 open point 2) before layout: either change REQ-RIF-003 to the worst-case figure, or feed the stage from a regulated ~3.9 V supply taken from VSYS |
| PTT-02 | **major** | serial_ptt / module | UART_TXD (GPIO11), U308, U309, U306 DIN, U304 ENA (R310 pull-up) | UART_TXD has no pull and floats while the MCU is in reset or booting. The power-on default (ENA and ENB pulled up, SA = 00) connects the TX buffer to the SERIAL tip, so noise or the GPIO11 power-up glitch can send CAT bytes to the radio. A Yaesu 5-byte frame ending in 0x08 is PTT ON. The TRS3221E datasheet also requires a valid level on DIN. Keying through CAT is a PTT path (REQ-PTT-005, REQ-PTT-009). | See §PTT-02 | Add a 10–47 kΩ pull-up from UART_TXD to +3V3. Better still, change R310 to a pull-down so mux A stays open until firmware has driven TXD idle |
| PTT-03 | **major** | serial_ptt | C305, D302, C306, R305, JP301, R303/R304, U302.B | The reserved dead-man footprints (maintainer decision 4) cannot produce a valid high at gate input B. A pump referenced to GND gives at most VOH − 2·VF ≈ 1.8–2.7 V, and the fitted 1k/4.7k divider reduces that to 1.5–2.2 V. VIH is 2.0 V. No choice of values on these footprints fixes this, so they would be reserved for nothing. | See §PTT-03 | Add a 0 Ω option that moves D302 pin 1 from GND to +3V3, making a doubler (≈4.5 V, so B ≈ 3.7 V, within the 5.5 V LVC input limit). Firmware must toggle the pin from the PTT task, not from a hardware PWM |
| PTT-04 | **major** | serial_ptt | U304 ACOM/BCOM, D307/D308, R325/R326 | The jack connects to the mux COM pins, which are rated ±2 kV HBM. Only the A_/B_ pins have the ±6 kV rating. COM abs max is +25 V (VN + 52 V with VN = −27 V), but the PESD24VL1BA breaks down at 25.4–30.3 V and clamps at 40 V @ 1 A and 70 V @ 3 A. A DC surge of 25–30 V passes unclamped, and an ESD residual drives up to (70 − 25)/100 Ω = 450 mA into internal diodes rated 300 mA. | See §PTT-04 | Use PESD15VL1BA on tip and ring 1 (and ring 2): stand-off 15 V, breakdown ≥ 17.1 V, 25 V @ 1 A, 44 V @ 5 A. This still meets REQ-RIF-005 (±15 V). Add the IEC 61000-4-2 test of tip and ring 1, powered and unpowered, to #115 |
| PTT-05 | minor | serial_ptt / module | NRESET, D301, PTT_EN, R102/C103, U301 | The "PTT_EN ≤ 0.4 V in reset" figure (notes; ADR uses VOL 0.05 V) is not guaranteed. The spec gives 0.30 V VOL plus 0.24 V VF = 0.54 V at 25 °C, about 0.67 V at −40 °C. While C103 discharges, U301 sinks about 3.4 mA, above the 2 mA VOL test current. In that 1–2 ms window PTT_EN can sit near the gate's VIL and within ~0.1 V of Q301's minimum VGS(th), while the MCU may still be driving PTT_REQ high. Fail-safe row 3 ("input A low") is also not guaranteed below VCC 2.3 V, where VIL is 0.35·VCC. | See §PTT-05 | Change R102 from 1 kΩ to 3.3 kΩ (discharge ≤ 1 mA, so VOL stays within spec; EN still falls in under 5 ms). Correct the notes and the fail-safe table: below 2.3 V, input B (MCU in reset) and Q301 are what keep PTT open |
| PTT-06 | minor | serial_ptt | R306, U303 LED, U302 Y | The LED current is about 3.8 mA worst case, against 3.0 mA maximum operate current and the 5–30 mA recommended range. The ADR's "≈5 mA" assumes VOH 2.8 V, which is not guaranteed. LED aging takes away the remaining ~25 % margin. | (2.4 V VOH min at VCC 3.0 V, ≤ 16 mA − 1.3 V cold VF − 0.085 V) / 270 Ω = 3.8 mA | Change R306 from 270 Ω to 200 Ω (≈5.1 mA worst case, ≈10 mA nominal; gate load ≈ 11.5 mA, within the 24 mA rating) |
| PTT-07 | minor | serial_ptt | R303/R304, GPIO4 | The guaranteed keyed level at input B has no margin. ESP32-S3 VOH min is 0.8·VDD into a high-impedance load (ds v2.2 Table 5-4, note 2). That gives B = 2.18 V at 3.3 V and 1.98 V at 3.0 V, against VIH 2.0 V. This is a failure toward safe (PTT may not key at a low rail), but it is a functional risk. | 2.64 × 4.7/5.7 = 2.18 V; 2.4 × 4.7/5.7 = 1.98 V | Change R303 from 1 kΩ to 330 Ω (B ≥ 2.5 V at 3.0 V; filter corner 48 kHz, still far below RF; injection immunity unchanged at 170 µA, which R304 sets) |
| PTT-08 | minor | serial_ptt | U307, U315 (TCA9534) | The expanders have no reset pin. They reset only when VCC falls below VPORF (0.75–1.0 V). Their state survives every MCU reset, and a brownout to 1.0–1.65 V (below VCC min, above VPORF) can corrupt their registers. After a watchdog reset the SERIAL jack therefore stays in its previous mode, or a random one, until firmware runs. | TCA9534 ds §8.4.1, VPORF 0.75–1 V | Firmware rule (#15): at every boot, before anything else, rewrite Output, Polarity and Configuration on both expanders (all-off sequence first), and run I²C bus recovery (9 SCL clocks) before the first transfer. Record this in the sheet notes and in REQ-RIF-004 verification |
| PTT-09 | minor | serial_ptt | R302, PTT_EN_SENSE (GPIO6) | PTT_EN_SENSE no longer does anything. With the TPS3710 removed (ADR-0011 M4), PTT_EN is low only while NRESET holds the MCU in reset, so a running MCU always reads high. | ADR-0011 l.46; nets PTT_EN | Repurpose GPIO6 through 10–100 kΩ to PTT_LO (Q301 drain), or use it to read back the real LED drive, which gives REQ-PTT-010 a hardware readback of both switches. Otherwise delete R302 |
| PTT-10 | minor | serial_ptt | R322, R325, D305 (CI-V path) | With CI-V mode selected and an RS-232 cable driving ±15 V on tip, (15 − 3.6)/200 Ω ≈ 57 mA flows from a stiff source. Each 100 Ω ERJ-PA3 then dissipates 0.33 W against its 0.25 W rating, and the current back-feeds +3V3. A real RS-232 driver (IOS ≤ 60 mA, typically ~35 mA) gives ≤ 0.12–0.36 W. | REQ-RIF-005; TRS3221E IOS ±35/60 mA | Change R322 to 220–330 Ω (CI-V low level still fine against a ≥ 4.7 kΩ radio pull-up), or use a 0805 anti-surge part |
| PTT-11 | minor | serial_ptt / audio | U314, U303 (AQY212EH 60 V) vs D309, D205 (PESD24VL1BA) | The ring-2 TVS clamps at 70 V @ 3 A, above the PhotoMOS's 60 V load-voltage rating, which has no avalanche rating. This applies to both the AUDIO PTT closure and the SERIAL ring-2 switch. | PESD ds Table 7; AQY21xEH abs max | Use PESD15VL1BA on SERIAL ring 2. On AUDIO ring 2, confirm the highest radio PTT pull-up (#5); if ≤ 15 V use PESD15VL1BA, otherwise keep PESD24VL1BA and add ESD on PTT to the #115 bench list |
| PTT-12 | minor | serial_ptt | R327, F301, U314, D311 | With ring 2 on and −15 V from a stiff source, the current is (15 − 0.4)/(10 + 0.8 + 0.85) Ω ≈ 1.25 A. AQY212EH allows 1.5 A for 100 ms (one shot) and 0.55 A continuous. Scaling MF-USMF010's 0.6 s max trip at 0.5 A by I² gives about 0.1 s, which is at the limit. | AQY21xEH Ipeak; MF-USMF010 table | Settle this together with PTT-01. If the supply is raised, change R327 to 22 Ω now (≈0.62 A, still well above the 0.3 A trip current). Keep bench item 11 |
| PTT-13 | note | docs | fcc.md §1.6, GPIO4, GPIO11 | The project rule in fcc.md §1.6 forbids putting PTT on any pin with a power-up glitch. GPIO4 has a 60 µs low-level glitch (ds Table 2-2). ADR-0012 and nets.md accept it as a safe-direction glitch, so the documents disagree. | ds v2.2 Table 2-2 | Change the fcc.md rule to "no strapping pins, and no high-level-glitch pins for active-high drives", with ADR-0012 D2 as the reference |
| PTT-14 | note | firmware | GPIO4, dead-man | Two firmware ways to defeat the hardware fail-safe. (1) `gpio_hold_en` / RTC hold on GPIO4 keeps the pad latched through software and watchdog resets, which voids fail-safe row 5. (2) Toggling a fitted dead-man stage from LEDC/RMT keeps running in hardware after the CPU hangs. | ESP-IDF GPIO hold semantics | Add to the #15 firmware rules and to the REQ-PTT-010 tests: GPIO4 is never held, and the dead-man toggle comes from the PTT task in software |
| PTT-15 | note | serial_ptt | Q304, R331/R332/R333, U315 P5 | RING2_LIMIT asserts around 18–19 mA, before the limiter (Q304 needs only ~50 µA collector current, so it turns on at a lower VBE than the limiter, which must sink ~0.5 mA). The flag is polled over I²C (INT not connected). The limit itself is about 16–26 mA over −40…85 °C. | BC857 VBE(on) 0.6–0.75 V; hFE | On the bench, measure the limit and the flag threshold over temperature. Firmware should debounce the flag and not treat it as a hard trip below 20 mA |

## Details

### PTT-01 Ring-2 output voltage (blocking: requirement vs ADR open point)
Path: +3V3 → R328 27 Ω → Q302 pass (E2–C2) → D310 BAT54 → U314 AQY212EH → F301 MF-USMF010 → R327 10 Ω → FB306 → J902.2.
At 10 mA, worst case: rail 3.27 V − R328 0.27 V − VCE(sat) 0.30 V (BC857BDW1 at 10 mA/0.5 mA) − BAT54 0.40 V
(Diodes max @ 10 mA, 25 °C; about +0.1 V at −40 °C) − Ron 2.5 Ω (0.025 V) − PTC 0.8–15 Ω (R1max after one trip:
0.01–0.15 V) − R327 0.10 V = **2.0–2.2 V**. Typical: ≈2.5 V. At 20 mA, worst case is about 1.7 V.
REQ-RIF-003 asks for a "3.3 V output", and "3.3 V logic + power" cables expect it. LVTTL's 2.0 V VIH has no margin at 2.0 V.
ADR-0012 "New in this revision" item 7 and "Open after" item 2 leave the choice to the maintainer. Because the fix
adds an LDO and moves the limiter's supply, it must be decided before layout. Options:
(a) Accept the lower voltage and change REQ-RIF-003 to the worst-case figure (≥ 2.0 V at 10 mA).
(b) Feed R328, Q302 and Q304 from a small wide-input LDO set to about 3.9 V from VSYS, which exists on both variants
(not `5V_RADIO`, which is switched). The open-circuit output then reaches about 3.7 V, so check the cable devices'
abs max. Alternatively, follow the LDO with a 3.3 V clamp.
Either way, also swap D310 for a lower-VF Schottky (≈0.25 V at 10 mA, VR ≥ 30 V) to recover about 0.15 V.

### PTT-02 Floating UART_TXD reaches the radio's CAT input
- Nets: `UART_TXD: U101.15(IO11) U306.11(DIN) U308.2(A) U309.1(A)`. No resistor sits on this net on any sheet.
- ESP32-S3 Table 2-1: GPIO11 has no pull at reset and only IE after reset. Table 2-2: GPIO11 has a 60 µs low-level power-up glitch.
- Power-on mux state (sheet notes, U307 inputs held by pulls): ENA = 1 (R310 PU), SA = 00 → A0 = TX buffer (U308)
  → R317 → tip. JP302 is fitted, so the mux is powered whenever +3V3 is.
- TRS3221E §8: "DIN input must be valid high or low" (also §8.x layout rule). If RS-232 mode was latched in U307
  (PTT-08) when a watchdog reset happens, DOUT drives a floating input onto the tip.
- If CI-V mode was latched, U309/U310 pull the CI-V bus whenever the floating TXD reads low.
- Consequence: random UART frames reach the radio during reset and boot (about 300 ms to seconds). The FT-817/857/897 CAT
  protocol acts on the 5th byte of any 5-byte frame; opcode 0x08 is PTT ON. A single stray byte can also misalign
  the framing of later, legitimate commands. REQ-PTT-005 requires PTT off at power-on and reset, including PTT
  through CAT, a REQ-PTT-001 source.
- Fix: put a pull-up (10–47 kΩ) on UART_TXD next to U308 and U309, so the line idles at mark. To also cover the
  driven 60 µs glitch, change R310 (ENA) to a pull-down and have firmware enable mux A after it drives TXD
  high. The mode is still 3.3 V logic (REQ-RIF-004); only the TX connection is deferred. Record the change in the sheet notes.

### PTT-03 Dead-man footprints cannot work as reserved
The topology is C305 (PTT_REQ_F → PTT_DM_AC); D302 pin 1 (A) to GND, pin 3 to PTT_DM_AC, pin 2 (K) to PTT_REQ_P;
C306 and R305 on PTT_REQ_P; then the fitted R303 1 kΩ / R304 4.7 kΩ to U302.B.
A diode pump referenced to GND delivers at most VOH − 2·VF. With VOH ≥ 0.8·VDD = 2.64 V and VF ≈ 0.3–0.4 V,
that is 1.8–2.1 V (≤ 2.7 V typical, unloaded, at infinite frequency). The divider multiplies by 4.7/5.7, giving
**1.5–2.2 V at B against VIH = 2.0 V**. Under a 5.4 kΩ load the pump needs f·C·R ≈ 9 just to reach 90 % of that
ceiling. The note "close to VIH, must be designed" understates the problem: the footprints as placed cannot meet VIH.
Fix: add a 0603 0 Ω option, as a second footprint, between D302 pin 1 and +3V3 / GND. Referenced to +3V3, the stage
becomes a doubler: VOUT ≈ 2·VOH − 2·VF ≈ 4.5 V, so B ≈ 3.7 V, inside the LVC1G08's 5.5 V input limit. R305 then sets the
decay time. Alternatively, give the dead-man stage its own series switch (a footprint in series with Q301's source).
Firmware must toggle the pin from the PTT task. A hardware PWM keeps running when the task hangs (PTT-14).

### PTT-04 MAX14778 COM pins face the jack
In MAX14778 Table "ESD PROTECTION", A_ and B_ are rated ±6 kV HBM and all other pins ±2 kV. Absolute maximum for
ACOM/BCOM is (VN − 0.3) to min(VP + 0.3, VN + 52 V) = −27.3 to **+25 V**, with continuous switch/diode current
≤ 300 mA. The design connects ACOM to the tip (via R325 100 Ω) and BCOM to ring 1 (via R326 100 Ω), so the
weaker pins face the cable. With 4:1 muxes one jack contact per mux this orientation is unavoidable, so the
external stage must protect the COM pins. PESD24VL1BA has VBR 25.4–30.3 V: a DC surge of 25–30 V is not clamped
and exceeds the +25 V abs max. At its 8/20 µs rating it clamps at 70 V @ 3 A, giving (70 − 25)/100 Ω = 0.45 A into the
internal diodes. PESD15VL1BA (VRWM 15 V, VBR 17.1–20.3 V, 25 V @ 1 A, 44 V @ 5 A) keeps a DC fault below +25 V
and brings the transient current down to about 0.19 A. Same footprint, same series. RS-232 at ±15 V (REQ-RIF-005)
stays at or below VRWM, with ≤ 50 nA leakage.

### PTT-05 PTT_EN low level in reset
TLV803E VOL ≤ 300 mV at 2 mA (VDD 3.3 V) or at 0.5 mA (VDD 1.7 V). BAT54 VF ≤ 240 mV at 0.1 mA (25 °C), and
about +0.13 V at −40 °C. PTT_EN pull-up current ≈ 0.13 mA. While NRESET is low, U301 sinks R101 (0.33 mA), R301
(0.13 mA) and the C103 discharge through R102 (≤ 2.9 mA), about 3.4 mA in total. That is outside the VOL test condition
for the 1–2 ms until C103 has discharged. Compare: SN74LVC1G08 VIL is 0.8 V (VCC 3–3.6 V), 0.7 V (VCC 2.3–2.7 V) and 0.35·VCC
(VCC 1.65–1.95 V, i.e. 0.58–0.68 V). Q301 VGS(th) is 0.85–1.5 V at 1 mA, which is above the PhotoMOS's 0.4 mA
guaranteed-off current. In steady state the margins hold (Q301 has ≥ 0.3 V at 25 °C), and PTT stays open
because input B is low while the MCU is in reset. At brownout entry, however, the MCU keeps running for about 1.4 ms
until EN falls, so B may still be high while A and Q301 are only marginally off. Raising R102 to 3.3 kΩ restores
the VOL specification.

## Checked and found correct
- U301 TLV803EA29DBZR pinout (no letter = pin 1 GND, 2 RESET, 3 VDD) matches U301.1/2/3. The 200 ms (A) delay and VPOR 0.7 V agree with the notes.
- D301 orientation: anode on PTT_EN, cathode on NRESET. Reset pulls PTT_EN low; PTT_EN can't pull NRESET.
- U302 SN74LVC1G08 pins: A = PTT_EN, B = PTT_REQ_B, Y = PTT_GATE, VCC = +3V3. AND gate (high side) and Q301 BSS138 (low side) are in series with the U303 LED (R306 → LED → PTT_LO → Q301 D; S to GND).
- There is no sneak path around Q301: D303 and the PhotoMOS LED are reverse-biased against each other, and R308 only feeds a TCA9534 input.
- PTT_REQ: GPIO4 is not a strapping pin, has no pull and no IE at reset (Table 2-1), and only a low-level glitch. The 4.7 kΩ pull-down holds 170 µA below VIL, and a mistakenly enabled 45 kΩ weak pull-up gives 0.31 V.
- PTT_EN_SENSE through 100 kΩ can't disable or enable PTT_EN (worst case 2.7 V, still above VIH) and can't override reset.
- Fail-safe rows 1, 2, 4, 5, 6, 7, 9, 11 and 12 hold as written. Row 3 holds, but through B and Q301 rather than A below 2.3 V (PTT-05). Row 8 holds; see PTT-13 for the documents. Row 10 is n/a (ADR-0011 M4).
- RING2_EN (GPIO37) and SERIAL_PWR_EN (GPIO38) are glitch-free, not straps, and have pull-downs (R330, R309). GPIO33–37 are free on the -N8 module.
- Q302 BC857BDW1T1G Style 1 pinout matches the symbol (1 E2, 2 B2, 3 C1, 4 E1, 5 B1, 6 C2). The limiter, pass, Q303 enable and Q304 flag are wired as the notes describe.
- Ring-2 short circuit: limit ≈ 0.6 V/27 Ω (16–26 mA over temperature). Pass dissipation ≤ 81 mW with D311, against 250 mW per transistor (onsemi part, better than the ADR's BC857BS figure). +15 V is blocked by D310 (30 V). With ring 2 off, the jack sees only the open PhotoMOS (60 V).
- U314 is driven from RING2_EN via 270 Ω (≈7.8 mA LED). U314 and Q303 share one enable, so they can't disagree.
- TCA9534 addresses: U307 A2..A0 = 000 → 0x20; U315 A0 = 1 → 0x21. No collision with the codec (0x18) or USB2422 (0x2C). INT is open drain, so leaving it unconnected is fine. No internal pull-ups (TCA9534 ≠ TCA9554), so the external pulls set the power-on state, and the U307 power-on state matches the "3.3 V logic" row of the mode table.
- MAX14778 pinout matches the TQFN-20 pin table. VP/VN 100 nF 100 V are on the pins, the VDD π-filter has 1 µF, the logic pull-ups go to SER_VSW (abs max VDD + 0.3 V), and A3, B2, B3 are unconnected. Unpowered dV/dt current is limited by R325/R326 to ≤ 150 mA at ±15 V (< 300 mA).
- TRS3221E: FORCEON = FORCEOFF = RS232_ON (pull-down → driver and pump off at power-on). EN through P6 with a pull-up → ROUT Hi-Z, and R319 holds the line at mark. RIN through mux B1 (±25 V abs max). DOUT is only connected in RS-232 mode, so the ±13.2 V abs max isn't exposed when the driver is off. 4 × 100 nF pump capacitors and 1 µF on VCC (IEC rating).
- RX merge: U313 LVC1G11 is a 3-input AND of the logic, RS-232 and CI-V paths, each pulled to mark when unused (R324, R319, R320). Pinouts of U308–U313 (DBV) match the netlist.
- Logic-mode overvoltage: tip ±15 V → R325 + R317 1.1 kΩ → D304 clamp at ~13 mA; ring 1 → R323 10 kΩ → D306 (1.2 mA); 5 V TTL input clamps at 0.14 mA. All of these meet REQ-RIF-005.
- Every SERIAL contact has a TVS, a 600 Ω ferrite, a C0G capacitor and a pulse-rated series resistor (REQ-EMC-002). Ratings are covered in PTT-04 and PTT-11.
- JP301: with the 0 Ω removed and the dead-man parts not fitted, B is pulled low, so the failure is safe.
- The red PTT LED D303 lights only with both switches on. PTT_STATUS (U315 P4) reads the gate output.
- Other keying paths: the radio-USB RTS/DTR is gated by S1_OE (R425 pull-up = disconnected) and RADIO_VBUS_EN (R430 pull-down). That is outside this sheet and, per ADR-0012, not a hardware fail-safe.
