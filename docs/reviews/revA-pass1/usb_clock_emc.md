<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Review area `usb_clock_emc` (reviewer 3): usb sheet, core_clock sheet (clock part), every clock and switching frequency

Sources: `nets.txt`, `parts.txt`, `bom_R.csv` / `bom_M.csv`, `sheet_notes.txt`, ADR-0011-final, ADR-0012-final, repo ADR-0002/0003/0004,
`pcb-fabrication.md` §6.3, `nets.md`. Datasheets: Microchip USB2422 DS00001726B, TI TS3USB221A SCDS277C,
BQ24392 SLIS146G, TPS2553 SLVS841G, TPS7B82-Q1, TPD1E10B06, TPD2E2U06, TVS0701 SLVSEQ1A, SN74LVC1G80 SCES221T, SN74LVC1G08,
LMR436x0-Q1, TCA9534, ECS ECX-32 (the `-33` package code of ECS-240-18-33-JGN-TR). The YXC OT322518 datasheet could not be
downloaded (LCSC returned an empty PDF), so its OE claims are taken from the sheet notes and marked (verify).

No blocking finding. The wiring of every part in this area matches its datasheet pinout, and every power-up default is the
safe state.

| ID | Severity | Sheet | Refs/nets | Finding | Evidence | Proposed fix |
|---|---|---|---|---|---|---|
| U3-01 | major | usb | U402 CFG1 (SMBus), J904, radio | With bus-powered hub descriptors, hosts budget 100 mA per downstream port and refuse to configure a radio whose bMaxPower is above 100 mA (the IC-705 probably is), so wired mode fails for it | USB2422 §4.4.7 CFG1 bit 7; USB 2.0 §11.13 (100 mA per port of a bus-powered hub); Linux `usb_choose_configuration` "rejected … insufficient available bus power" | Firmware chooses SELF_BUS_PWR for each source when it loads the hub. Self-powered on vehicle, radio DC or charger power (the device then draws no upstream current beyond the hub's own); bus-powered only on USB-host power. Reload the hub on a source change. Add the per-radio bMaxPower check to #115 |
| U3-02 | minor | usb | U402 NRD register, J904 | Port 1 is declared non-removable, yet it is an external USB-A receptacle | USB 2.0 §11.23.2.1 DeviceRemovable; ADR-0011 R3 "both downstream ports non-removable"; sheet note §3 | Declare port 1 removable and port 2 (the ESP32-S3) non-removable. ADR-0011 R3 decided this, so it needs the maintainer's agreement |
| U3-03 | minor | core_clock / serial_ptt | OSC_EN (U315 P2), BUCK_MODE (IO47), Y501, U504, U505, U501 | The TCA9534 has no reset pin and keeps OSC_EN low through an MCU reset. After a reset in suspend, R503 lifts BUCK_MODE, U504 ~Q can be frozen high, and the buck then runs FPWM free at 2.1–2.3 MHz with no sync. That puts lines in 17/15/12/10 m and draws FPWM current from a suspended host until firmware restores OSC_EN | TCA9534 pin table (POR only); LMR436x0 Table 7-1 and tMODE 12.5 µs; harmonics below | Firmware: make "U315 P2 = output high" the first I²C write at boot, and use `gpio_hold_en` on BUCK_MODE and HUB_RESET_N in light sleep. Hardware alternative: move OSC_EN to a free glitch-free GPIO, which resets to Hi-Z = enabled |
| U3-04 | minor | usb | U406 OUT (RADIO_VBUS_SW), FB402 | No capacitor on the TPS2553-1 OUT pin. With the switch off, OUT is only parasitic capacitance behind the ferrite, and that is the node the 7 V abs-max applies to | TPS2553 §9.4 layout: "a high-value electrolytic capacitor and a 100 nF bypass capacitor on the output pin"; abs-max OUT 7 V | Add 100 nF 16 V X7R 0402 from U406.6 to GND at the pin, on the switch side of FB402. ADR-0012 D1's connector rules are unaffected |
| U3-05 | note | usb | D404, C413, FB402, U406 | Assessment of the open point (TPD1E10B06 against the TPS2553 7 V abs-max): acceptable with U3-04 and the layout rules; still a bench item | TPD1E10B06: VBR ≥ 6 V, 8.5 V at 1 A / 14 V at 5 A (strike on pin 2, which is the VBUS pin here); TPS2553 IEC ±8 kV contact on its EVM output; GRM21BR71C475 holds about 2.8 µF at 5 V | Keep D404 and C413 at J904.1 with direct GND vias. Fit U3-04. Run IEC 61000-4-2 ±8 kV on the radio port with U406 OUT monitored, switch on and off |
| U3-06 | note | usb (firmware) | U402, I2C_SCL/SDA, HUB_RESET_N | SMBus-mode details the firmware must follow. In SMBus mode every register defaults to 00h, VID/PID included. The slave is SMBus 1.0 (100 kHz class). Pin 17 is SUSP_IND only while DYNAMIC = 0 | USB2422 Table 4-1, Table 4-3 (SMBus default 00h), §4.3, §6.3, STCD §4.4.31, pin 17 note | Load the full register table, then STCD.USB_ATTACH = 1. Run the bus at ≤ 100 kHz while the hub is out of reset. Retry on NACK after the RESET_N release. Keep CFG2.DYNAMIC = 0 |
| U3-07 | note | usb (layout) | C404, C405, C407, C408 | USB2422 decoupling placement is set by the datasheet | USB2422 Table 2-2: 1.0 µF at pin 9, 0.1 µF at pin 1; CRFILT 1.0 µF; PLLFILT ≤ 0.1 µF | Layout: C405 (1 µF) at pin 9, C404 at pin 1, C406 at pin 18, C408 at pin 10, C407 at pin 23 |
| U3-08 | note | usb (layout) | D401 EP | The TVS0701 thermal pad must float | TVS0701 pin table: "Exposed Thermal Pad Must Be Floating" | No net, no vias and no zone connection on the D401 EP (the footprint has an EP) |
| U3-09 | note | usb | R416/R417 → U402.16; R412/R413 → IO2 | VBUS-derived inputs are live while 3.3 V is below 3.0 V (start-up; variant M crank reset with USB attached, ADR-0011 M4) | USB2422 §5.1: any I/O ≤ VDD33 + 0.5 V when VDD33 < 3.0 V. Thevenin 50 kΩ from 2.5 V gives ≤ about 50 µA of clamp current | Accept (current-limited) and record it. No change |
| U3-10 | note | usb | U401, D402, U402 upstream | The upstream HS path holds TPD2E2U06, 2 × 2.2 Ω, BQ24392 (RON ≤ 6.9 Ω, 11 pF on each side) and the hub. HS eye margin is unverified | BQ24392 §6.5; USB2422 BOOSTUP (F6h) | Bench HS eye/enumeration test. Use BOOSTUP if it is marginal. The HS_DISABLE fallback exists (ADR-0003) |
| U3-11 | note | usb (firmware) | RADIO_5V_EN, RADIO_VBUS_EN, U405, U406 | If the LDO goes off first while the radio's VBUS capacitance holds OUT up, the TPS2553-1 reverse-voltage comparator latches it and asserts FAULT. Also, removing VBUS on host suspend (ADR-0011 U2) makes a VBUS-sensing radio detach, so it re-enumerates on resume | TPS2553 §8.3.2 (135 mV, 4 ms, -1 latches) | Order: RADIO_VBUS_EN off, then RADIO_5V_EN off; on, in the reverse order. Document the resume re-enumeration in the user-facing behavior |
| U3-12 | note | core_clock | Y501, U502–U504 (2.304 MHz comb) | The comb line 97 × 2.304 = **223.488 MHz is in 1.25 m** (US 222–225), 12 kHz below the 223.500 MHz national simplex frequency. No ADR names it: the ADR-0003 audit covers 6 m, 2 m and 70 cm only | Calculation below; ADR-0003 Context 3 and Consequences | Add 1.25 m to the ADR-0003/0004 band notes and the #115 bench list. See also U3-15 |
| U3-13 | note | usb | Y401 (24 MHz), USB FS 12 MHz | **432.000 MHz** (24 × 18, 12 × 36) is in the 70 cm weak-signal/EME segment, and 420.000 / 444.000 (12 × 35 / 37) are also in 70 cm. 1296.000 (24 × 54) is in 23 cm. The ADR text names only 144.000 (24 × 6) and 440.000 (ESP32-S3, 40 × 11) | Calculation below; ADR-0003 Consequences "2 m and 70 cm" | Add these lines to the ADR band notes and #115. Accept them as measurement items, as ADR-0003 does for 144.000. The hub is in reset with no USB-C VBUS, so Bluetooth use on radio or vehicle power does not radiate them |
| U3-14 | note | audio / core_clock | I2S BCLK 3.072 MHz, WCLK 48 kHz | ADR-0004's "≥ 88 kHz from every HF band" covers the 2.304 MHz comb only. BCLK's 7th harmonic, 21.504 MHz, is **54 kHz** above the 15 m edge (outside the band), and its comb has lines at 52.224 (6 m), 144.384 and 147.456 (2 m), 224.256 (1.25 m) and ten in 70 cm. WCLK 48 kHz puts weak lines every 48 kHz in every band | Calculation below; ADR-0003 Decision 7 (BCLK chosen to avoid 29.184 MHz) | Record the BCLK comb in the ADR band notes. Short I2S traces with series termination at the codec, which is the I2S master |
| U3-15 | minor | core_clock | R504, R505, CLK_SYNC, CLK_MCLK | Edges of about 1–2 ns from LVC parts behind 33 Ω make the VHF/UHF comb lines that ADR-0003 says "need measurement and layout care". There is no part on the board to slow them if the bench finds a problem | SN74LVC1G80 / 1G08 output edges; ADR-0003 Consequences | Add DNP 0402 shunt capacitor footprints (e.g. 22–47 pF C0G) after R504 and R505, so the bench can trade edge rate for VHF/UHF lines without a respin. Sync and MCLK inputs only need 2.304 MHz |
| U3-16 | note | core_clock | U501 | Unsynchronized modes put lines in the HF bands. Free-run at 2.1–2.3 MHz hits 17 m (8×), 15 m (10×), 12 m (11×) and 10 m (13×–14×). Fold-back at 1.3–1.95 MHz (variant M above 19.1 V) hits every HF band. Auto/PFM in suspend is broadband. ADR-0004 D3 accepts the first two as transients, and ADR-0011 R3 accepts PFM in suspend. Auto mode also switches at the internal 2.2 MHz whenever the load is above the PFM threshold | LMR436x0 §7.3.2, FSW(2p2MHz) 2.1–2.3 MHz, fSYNC 0.2–2.5 MHz, tON-MIN 75 ns | Firmware rule: BUCK_MODE low only in the suspend state (light load). U3-03 covers the indefinite free-run case |

---

## U3-01 (major): bus-powered descriptors cap the radio at 100 mA in the host's power accounting

**Finding.** The hub is configured bus-powered (sheet note §3; ADR-0011 R3 "bus-powered, bMaxPower 500 mA"). USB 2.0 §11.13
gives each downstream port of a bus-powered hub one unit load (100 mA). Hosts enforce this when they choose a configuration:
Linux sets `mA_per_port = 100` for a bus-powered hub and rejects any configuration whose bMaxPower is above it ("rejected 1
configuration due to insufficient available bus power"), and Windows reports "USB device exceeds power limits of its hub port"
and does not configure the device. A radio that declares more than 100 mA therefore never configures in wired mode, even
though this board feeds its VBUS from its own 5 V regulator. The IC-705 charges from USB and probably declares more; a radio
with an internal hub or a CP210x/FTDI chip left at its defaults (90–100 mA) is fine.

**Evidence.** USB2422 §4.4.7 CFG1 bit 7 SELF_BUS_PWR ("100 mA per externally available downstream port"); USB 2.0 §11.13;
ADR-0011 R3 hub descriptor decision; ADR-0011 U2 budget (the radio's VBUS current is supplied by U405/U406, not the hub).

**Fix (firmware only, no hardware change).** The firmware configures the hub over SMBus before it attaches (U3-06), so it can
pick CFG1.SELF_BUS_PWR from the source class it already determines (ADR-0011 U1):

- vehicle (M, ignition on; the USB stage is reverse-blocked), radio DC (R, TPS2121 on IN1) or charger: **self-powered**
  (500 mA per port in the host's view; the device draws nothing from a host there);
- USB host only: **bus-powered**, as now.

When the source changes, reload the hub (RESET_N pulse, reload, attach). Add "radio bMaxPower and configuration behind the
hub" to the #115 per-radio bench list. If the maintainer prefers to keep bus-powered always, record in ADR-0011 R3 that radios
declaring more than 100 mA can't be used in wired mode.

## U3-02 (minor): DeviceRemovable for port 1

Port 1 leads to J904, a user-accessible USB-A receptacle. Declaring it non-removable misdescribes the topology: hosts use
DeviceRemovable for container grouping (on Windows the radio becomes part of this device's container) and for the
"safely remove" UI, and USB-IF hub compliance checks it. Port 2 (the ESP32-S3, permanently attached) is correctly non-removable.
NRD register 09h: set only bit 2. ADR-0011 R3 says "both downstream ports non-removable (#69)", so this needs the maintainer's
agreement and an ADR edit. Power budgeting is unaffected because the budget already counts the radio's 150 mA.

## U3-03 (minor): OSC_EN on the I²C expander survives an MCU reset

- U315 (TCA9534) has only a power-on reset (datasheet pin table: "At power on, P2 is configured as an input"); an ESP32-S3
  reset (watchdog, TLV803 nRESET, brownout) leaves its output register and direction unchanged.
- Suspend sequence (sheet note): BUCK_MODE low, then OSC_EN low. If the MCU resets in that state, GPIO47 goes Hi-Z, R503 pulls
  BUCK_MODE high, Y501 stays disabled, and U504 ~Q is frozen at its last level. If that level is high, CLK_SYNC is a DC high
  and the LMR43620 enters FPWM after tMODE (12.5 µs) at its internal 2.1–2.3 MHz, unsynchronized.
- Consequences until firmware re-initializes U315:
  - lines at 8×, 10×, 11× and 13–14× in 17/15/12/10 m;
  - FPWM quiescent current against the 2.5 mA suspended-host budget (ADR-0011 R3);
  - no codec MCLK.
- The same happens in light sleep if GPIO47 is not held, since the pin could float and R503 would win.
- Fix:
  - firmware boot rule: the first I²C transaction sets U315 P2 as an output, high (then waits ≥ 3 ms before relying on the clock);
  - `gpio_hold_en` on BUCK_MODE (IO47) and HUB_RESET_N (IO21) across light sleep;
  - hardware alternative: put OSC_EN on a glitch-free ESP32-S3 GPIO, which resets to Hi-Z and lets Y501's internal OE pull-up
    enable it ("high or floating = enabled", YXC, verify).

## U3-04 (minor) and U3-05 (note): radio VBUS ESD and the TPS2553 7 V abs-max (open point)

**Topology.** U406 OUT (pin 6) → `RADIO_VBUS_SW` (only FB402.1 and U406.6) → FB402 (BLM18KG601) → `USBRAD_VBUS` (C413 4.7 µF,
D404 TPD1E10B06 pin 2, J904.1). D404 pin 1 is GND, so a positive strike on VBUS is the "strike on pin 2, pin 1 grounded" case.

**Clamp.** 8.5 V at 1 A and 14 V at 5 A (8/20 µs), VBR ≥ 6 V. No part with a ≥ 5.5 V stand-off clamps under 7 V at amps, so the
sheet note is correct.

**Charge budget.** 8 kV × 150 pF = 1.2 µC. With GRM21BR71C475KE51L at about 2.8 µF effective at 5 V bias (0805, 16 V),
C413 rises about 0.43 V (0.26 V at nominal 4.7 µF). The connector node therefore settles far below 7 V. The fast (ns) part of the
discharge is shared by D404 and C413's ESL and is limited by FB402 (hundreds of Ω above 100 MHz) toward OUT.

**Remaining exposure.**

- The OUT node itself has no capacitor (U3-04).
- With U406 on, OUT is tied through 85 mΩ to C417/C418 and is well bypassed.
- With U406 off (the default, and most of the time), OUT is only pin and trace capacitance, and the residual current through
  FB402 charges it. A rough estimate is a few volts, below 7 V but without margin to quantify.
- A 100 nF at the pin turns that into millivolts. It also absorbs the ferrite's inductive kick when the current limit acts in
  2 µs on a hard short.
- TI's own layout guidance (§9.4) asks for it.
- The TPS2553 is rated ±8 kV IEC contact at its EVM output (§6.2 note 3), which supports the conclusion.

**Verdict.** The open point can be closed as "acceptable" once U3-04 is fitted and the bench test (U3-05 fix) passes.

**ADR compliance.** ADR-0012 D1 ("at the connector: 4.7 µF, a TVS with at least 5.5 V stand-off, and a ferrite") is met
exactly. `USBRAD_VBUS` holds only C413, D404, FB402 and J904. The 100 nF goes on the switch side and does not touch the
connector-side rule.

**Hot plug.** USB 2.0 §7.2.4.1 asks 120 µF per hub port to protect adjacent ports from hot-plug droop. Here there is one port
and no adjacent port, so 4.7 µF is a deliberate ADR-0012 choice. A radio with up to 10 µF droops the port briefly, and the
130 mA limit recharges it in about 0.5 ms, well inside the 7.5 ms latch deglitch.

## U3-06 (note): hub SMBus configuration sequence (answers "can firmware configure it before it enumerates?")

**Yes.** CFG_SEL (pin 14) is latched on the RESET_N rising edge. SCL idles high through R108 (2.2 kΩ), so the hub comes up as an
SMBus slave at 0x2C and "waits indefinitely for the SMBus code load", attaching only after STCD.USB_ATTACH (USB2422 §4.3,
§4.4.31). RESET_N is held low by R418 while the MCU is in reset and has no glitch (IO21, ADR-0012 D3). The hub cannot attach
before firmware runs. The address does not collide on the bus: codec 0x18, U307 0x20, U315 0x21, hub 0x2C.

Firmware must:

1. Release RESET_N only with the I²C bus idle, and only when VBUS_C_SENSE shows VBUS.
2. Retry on NACK until the hub answers.
3. Write the whole table with SMBus block writes. **Every register's SMBus default is 00h** (Table 4-3), including VID/PID/DID,
   CFG1–CFG3, NRD, MAXPB/HCMCB and PWRT; the internal-default values in the ROM column do not apply. MAXPB is in 2 mA units
   (500 mA = FAh).
4. Set STCD bit 0.
5. Keep CFG2.DYNAMIC = 0, so pin 17 stays SUSP_IND (the LOCAL_PWR meaning applies only with DYNAMIC = 1, pin 17 note).
6. Run the shared bus at ≤ 100 kHz whenever the hub is out of reset (SMBus 1.0 slave, §6.3), or prove on the bench that
   400 kHz traffic to the codec/TCA9534 does not upset it.

Table 4-1 confirms the sheet note that strap mode (CFG_SEL = 0) always reports self-powered. The fallback with R423/R424 is
wired correctly: NON_REM1 = 1 through 100 kΩ (inside 47–100 kΩ, Table 2-4), and NON_REM0 = 0 from the internal pull-down.

## U3-12 to U3-14, U3-16: frequency plan against the amateur bands

Band edges used: the US allocations (47 CFR 97.301), the same as or wider than IARU R1/R3 on HF. Lines computed exactly.

| Source | In-band lines | Named in ADR text? |
|---|---|---|
| 2.304 MHz comb (Y501 ÷ 8, buck SW, MCLK, CLK_SYNC; also contains 18.432, 9.216 and 4.608 MHz) | HF: none. Nearest per band: 40 m 6.912 (88 kHz), 20 m 13.824 (176 kHz), 10 m 29.952 (252 kHz), 17 m 18.432 and 15 m 20.736 (264 kHz), 160 m 2.304 (304 kHz), 12 m 25.344 (354 kHz), 80 m 4.608 (608 kHz), 60 m 723 kHz. **6 m** 50.688, 52.992; **2 m** 145.152, 147.456; **1.25 m 223.488**; **70 cm** 13 lines 421.632–449.280; 33 cm 11 lines; 23 cm 26 lines | HF claim verified (ADR-0004 "≥ 88 kHz"). 6 m (22–23×), 2 m (147.456 named) and 70 cm accepted as measurement items (ADR-0003/0004). **1.25 m not named (U3-12)**. 33 cm / 23 cm outside the audit scope |
| 18.432 MHz (Y501 output, < 5 mm net) | 147.456 (2 m), 423.936 and 442.368 (70 cm) | 147.456 named (ADR-0004 D4) |
| 24 MHz hub crystal (Y401) | **144.000** (6×), **432.000** (18×), 912.000, 1248/1272/**1296.000** | 144.000 named; **432.000 and 1296.000 not (U3-13)** |
| USB FS 12 MHz (MCU, radio, hub TT) | 144.000, **420.000, 432.000, 444.000**, 33/23 cm | 144.000 named; 70 cm lines not (U3-13) |
| USB HS 480 MHz (hub upstream / port 1) | None in 6 m–23 cm (480, 960 and 1440 fall between bands); 5 × 480 = 2400 is in 13 cm, where Wi-Fi/BT already sit | n/a |
| ESP32-S3 40 MHz crystal | 440.000 (70 cm), 920.000 (33 cm), 1240.000 and 1280.000 (23 cm) | 440.000 named |
| ESP32-S3 RC_SLOW about 136 kHz (on-die) | Nominally inside 2200 m (135.7–137.8 kHz); on-die only, not routed | No; negligible |
| I2S BCLK 3.072 MHz (codec master) | HF: none; 15 m 21.504 is **54 kHz** above the band. 6 m 52.224; 2 m 144.384, 147.456; 1.25 m 224.256; 70 cm 10 lines | Only 29.184 (32 fs) discussed in ADR-0003 D7 (U3-14) |
| Codec PLL 98.304 MHz (internal) | 23 cm 13× = 1277.952 | No; internal |
| Buck free-run 2.1–2.3 MHz (before sync; sync lost) | 17 m (8×), 15 m (10×), 12 m (11×), 10 m (13×, 14×) | Accepted for "a few ms" (ADR-0004 D3); the indefinite case is U3-03 |
| Buck fold-back 1.3–1.95 MHz (M, VIN > 19.1 V) | Every HF band 160 m–10 m | Accepted as transient (ADR-0004 D3) |
| Buck auto/PFM (BUCK_MODE low) | Broadband bursts | Accepted in suspend (ADR-0011 R3) |
| TRS3221E / MAX14778 charge pumps | Free-running, unsynchronized | Accepted with FORCEOFF and a load-switch option (ADR-0012 D13; bench #115) |

## What I checked and found correct

- USB2422 pinout against the netlist: every one of the 24 pins plus the EP. Upstream D+/D− polarity through U401 matches; DN1→U403 1D, DN2→U404 1D.
- RBIAS R419 12.0 kΩ 1 %, CRFILT C408 1.0 µF, PLLFILT C407 100 nF (≤ 0.1 µF allowed). NC pin 6 is unconnected (IPD).
- PRTPWR1/BC_EN1 is open, and its IPD gives BC_EN1 = 0. PRTPWR2 is an open output. OCS1_N and OCS2_N have 10 kΩ pull-ups (internal IPU as well).
- VBUS_DET = VBUS_C / 2 through 100 k / 100 k, as the datasheet recommends. It gives 2.2 V at 4.4 V VBUS against VIH 2.0 V.
- RESET_N: 10 kΩ pull-down on IO21, glitch-free and not a strap (ADR-0012 D3). Reset current is ≤ 500 µA upstream (§4.2.1).
- SMBus address 0x2C, with no conflict on I2C_SCL/SDA. CFG_SEL = 1 at release through R108.
- Strap fallback: R423, R424, JP403 and JP404 have the right values and DNP states in both BOMs.
- Y401: ECS-240-18-33-JGN is the ECX-32 package, ±20 ppm tolerance, ±30 ppm stability, −40 to +85 °C, CL 18 pF, ESR ≤ 40 Ω, pads 1/3 crystal and 2/4 GND.
- C409 and C410 are 27 pF C0G. Microchip's formula C = 2·CL − CS with CS = CB + CXTAL (≤ 6 pF) gives 27–30 pF. Total error is well inside the hub's ±350 ppm and USB's ±500 ppm.
- TS3USB221A pinout (RSE): 1 1D+, 2 1D−, 3 2D+, 4 2D−, 5 GND, 6 OE, 7 D−, 8 D+, 9 S, 10 VCC. It matches U403 and U404.
- TS3USB221A truth table: OE = H disconnects; S = L selects 1D (hub); S = H selects 2D (link). OE has 10 kΩ pull-ups, so both switches are disconnected at power-on, in reset and with the MCU unpowered. SEL has 100 kΩ pull-downs (TI §8.2.1).
- S1_OE (IO39) and S2_OE (IO35) are glitch-free pins with no strap function. VIH is 0.46·VCC.
- Switch modes: wired is S1 = S2 = 1D; Bluetooth is S1 = S2 = 2D. The mixed states only leave the LINK net as a stub.
- BQ24392 pinout (RSE): matches the netlist.
- GOOD_BAT is tied to BQ_VBUS through 10 kΩ, so the switches close for SDP and CDP (Table 1). The DBP timer never runs.
- BQ24392 ballast and decoupling: 2.2 Ω on VBUS, DP_CON and DM_CON, plus 1 µF and 100 nF on VBUS (§8.2.1).
- BQ24392 outputs: CHG_AL_N and SW_OPEN have 10 kΩ pull-ups to 3.3 V, and CHG_AL_N is rated to 28 V. CHG_DET × 56/103 gives 2.99 V at 5.5 V; it is read by ADC on IO2 (nets.md), so the ESP32-S3 VIH does not apply.
- BQ24392 isolation: while detection runs, the switch keeps the hub's D+ pull-up off the connector.
- TPS2553DBVR-1 pinout (1 IN, 2 GND, 3 EN, 4 FAULT, 5 ILIM, 6 OUT). R431 = 210 kΩ 1 % gives 110/130/150 mA (§6.5) inside the 15–232 kΩ range, and the latch-off -1 part is used (ADR-0012 D1).
- TPS2553 control: EN has a 10 kΩ pull-down on IO33 (glitch-free). FAULT has a 10 kΩ pull-up to IO3. IO3 is a strapping pin, but this is an input with a static pull-up, which REQ-PTT-013 permits because it bans only enable and PTT signals.
- TPS2553 reverse blocking is 1 µA (§6.5).
- TPS7B8250-Q1 DRV pinout (1 IN, 2 EN, 3/4 GND, 5 DNC open, 6 OUT, PAD to GND). EN has a 100 kΩ pull-down and VIH is 2 V. COUT is 10 µF + 100 nF, inside the 1–200 µF and 0.001–5 Ω ESR window.
- TPS7B8250 input capacitors are 2 × 2.2 µF 100 V + 100 nF 100 V, meeting pcb-fabrication §6.3 for the M rail.
- USB-C (J903): CC1 and CC2 each have Rd 5.1 kΩ 1 %, and the A/B D+ and D− pins are paired.
- USB-C VBUS protection: TVS0701 on VBUS ahead of FB401, 7 V stand-off, 200 nA at 85 °C, under the ≤ 10 µA requirement of ADR-0011 R3.
- USB-C data and CC protection: TPD2E2U06 on D+/D− (D402) and on CC1/CC2 (D403). DRL pinout is IO1 = 3, IO2 = 5, GND = 4.
- Radio port protection: TPD2E2U06 on the radio D+/D− (D405). J904 pinout is 1 VBUS, 2 D−, 3 D+, 4 GND. The shell is on GND (ADR-0012 D6).
- Clock divider: SN74LVC1G80 (1 D, 2 CLK, 3 GND, 4 ~Q, 5 VCC). Every stage has D = ~Q and clocks from the previous ~Q: 18.432 → 9.216 → 4.608 → 2.304 MHz. That is **÷8 confirmed** at 50 % duty, far below fmax 160 MHz.
- Clock distribution: a star from U504 pin 4. R505 (33 Ω) → CLK_MCLK → JP201 → codec MCLK. U505 (LVC1G08, pinout correct) → R504 (33 Ω) → CLK_SYNC / TP502 → MODE/SYNC.
- Oscillator stop handling: R501 holds CLK_18M432 low when Y501 is disabled.
- BUCK_MODE has a 100 kΩ pull-up (33 µA when held low). The MCU-in-reset default is synchronized FPWM.
- LMR43620MC3RPERQ1 is the MODE/SYNC variant with no spread spectrum and 2.2 MHz. fSYNC 0.2–2.5 MHz covers 2.304 MHz, and VMODE_H 1.6 V is met by a 3.3 V AND output.
- LMR43620 limits: tON-MIN 75 ns gives the 19.1 V synchronization limit quoted in the notes (3.3 / (2.304 MHz × 75 ns)). EN is tied to VSYS (allowed), and PGOOD is open (allowed).
- LMR43620 pinout (RPE0009A): 1 MODE/SYNC, 2 PGOOD, 3 EN, 4 VIN, 5 SW, 6 BOOT, 7 VCC, 8 VOUT/FB, 9 GND. It matches the netlist.
- Capacitor voltage ratings in both sheets meet pcb-fabrication §6.3: 5 V nodes ≥ 16 V, 3.3 V ≥ 10 V, M rail 100 V. The crystal load caps are C0G.
- ADR-0012 D3 (switches and hub default to disconnected) and D5 (SUSP_IND through 1 kΩ to a plain input) are implemented as written.
