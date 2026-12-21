<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Design review, area `power` (reviewer N=2)

Scope: sheets `power_in_R`, `power_in_M`, `core_clock` (LMR43620 buck, clock gating), every capacitor and
semiconductor voltage rating in the design, variant fitting (bom_R.csv / bom_M.csv), USB-C sink (Rd, CC sense, VBUS_C).
Datasheets used: TI TPS2660 SLVSDG2G, TPS2121 SLVSEA3F, LM7480-Q1 SNOSD95C,
LMR436x0-Q1 SNVSBE0H (rev. Mar 2026), TPS7B82-Q1; TDK TFM252012ALMA.
The BSS139 datasheet could not be downloaded (Infineon URL 404, Mouser time-out), so the values in P2-01 that depend on it are marked (verify).

| ID | Severity | Sheet | Refs/nets | Finding | Evidence | Proposed fix |
|---|---|---|---|---|---|---|
| P2-01 | major | power_in_M | U701, Q703, C703, R701/R702, HV_VS | The OV cut-off reads VS, and VS cannot follow a 50 µs pulse 2a, so Q701 stays on for the whole pulse. ADR-0011 M2 assumed it turns off 5.4–7 µs after 40 V | VSNS = VS (HV_VS); VS charges only through Q703 into C703 1 µF, and Q703's gate is fed through 440 kΩ | Re-run the M2 table with no turn-off. My recalculation (below) gives 21–30 V, still under 36 V. Update ADR-0011 M2 and bench test 2 |
| P2-02 | major | power_in_M | U702, C711, C706, C709, VIN_RADIO5V | The USB-C plug-in inrush on variant M is above the 100 mA that ADR-0011 M4 targets | The load is 137 µF, not the 115 µF on the sheet (C709 22 µF is left out). At 0.77 V/ms typical that is 106 mA; at the tolerance limits it is up to ~150 mA, plus the buck's load once VSYS passes 3.6 V | C711 150 nF → 330 nF (0.35 V/ms typical: 48 mA, ≤ 70 mA worst case) |
| P2-03 | major | power_in_R / power_in_M | J905, J906 | There are two DC input connector footprints, each DNP in one variant. ADR-0006 D3/D5 (restated in ADR-0013) asks for one footprint fitted on both variants | parts.txt; bom: J905 R-only, J906 M-only | Use one connector: pin 1 to both fuses (the fuse selects the variant), pin 2 to GND_IN with a 0 Ω GND_IN→GND link fitted on R only, pin 3 to SENSE. Or record the deviation in ADR-0006 |
| P2-04 | major | power_in_M (and R) | J906.2, GND_IN, L701 winding 3-4, GND | A reversed supply lead with the radio cables connected drives battery current through the board ground, where no fuse sits. REQ-PWR-013 and ADR-0011 M3 analyse only the + line | F701 is in DC+ only; GND reaches the radio chassis through the audio, USB and serial cable grounds | Analyse it in ADR-0011 (M3 Risks); keyed project harness and an installation rule; consider a rated fuse or PTC in the return, or show that L701 survives until the harness fuse opens |
| P2-05 | minor | core_clock | U501 pin 1 (MODE/SYNC), U505, R504, CLK_SYNC | MODE/SYNC floats until +3V3 is up. The datasheet says "Do not float this pin" | U505 is powered from +3V3; LVC outputs are high-Z at VCC = 0 (Ioff); there is no pull on CLK_SYNC | Add a 100 kΩ pull-down from CLK_SYNC to GND (auto mode during soft start; 33 µA only while the clock is high, 50 % duty) |
| P2-06 | minor | core_clock | L501 (and L702) | The inductor saturates below the buck's peak current limit | TFM252012ALMA2R2: Isat 2.8 A min / 3.3 A typ (−30 % L). LMR43620 IPEAKMAX 2.8–3.9 A; datasheet §8.2.2.3: "ideally ≥ IPEAKMAX … Do not allow the inductor to saturate" | Accept it for metal composite (soft saturation; full-load peak ≤ 1.1 A) and add an output short-circuit bench test; or pick a 2.2 µH part with Isat ≥ 4 A |
| P2-07 | minor | core_clock / power_in_M | L501, L702 | One MPN sits on two different footprints, and neither matches TDK's land | L501: L_Wuerth_PMCI-252012 (0.8 × 2.2 mm pads, 1.2 mm gap). L702: L_1008_2520Metric (1.25 × 2.2 mm, 0.9 mm gap). TDK recommends 0.7 / 1.5 / 0.7 × 2.0 mm | Draw one `obri` footprint to the TDK/Murata land and use it for both |
| P2-08 | minor | power_in_R | U602 OV2, R609/R610 | The USB OV2 cut-off (5.58–6.08 V) is only 80 mV above the 5.5 V vSafe5V maximum. A VBUS overshoot trips IN2 and VSYS then drops for a full settle and soft-start cycle | 1.06 V × 275.9k / 49.9k; VREF 1.01–1.10 V | R609 226k → 249k: 6.35 V (6.05–6.59 V), the same as variant M's 6.56 V |
| P2-09 | minor | power_in_M | M_PROT | M_PROT is not in CRIT_HV. With an aged or open absorber, a single fault, D705 clamps at up to 58.1 V | Sheet note (verify) 1 | Put M_PROT (short copper: Q702 drain, C706, D705, L701.1) in CRIT_HV. M_SRC can stay as it is |
| P2-10 | note | power_in_M | C709, C706 (50 V hybrids) | Assessment of the known open point: pcb-fabrication §6.3 asks 100 V after the protection; ADR-0011 M2 chose 50 V for both | See P2-10 below | Accept 50 V; record a hybrid/electrolytic exception in §6.3 |
| P2-11 | note | core_clock | C501–C503, U501 | Effective CIN at 36–40 V may fall below the datasheet's 4.7 µF minimum; and between 36 and 40 V the buck runs above its 36 V operating limit (abs max 42 V) | CGA6N3X7R2A225K under DC bias (≈ −40 % at 40 V, verify on TDK SEAT) | Check the TDK curve; if it is under 4.7 µF, fit a fourth 2.2 µF 100 V |
| P2-12 | note | power_in_M | R706–R708, D706, IGN_SENSE, R709, U701 GND | The IGN divider and D706 return to GND while EN, R709 and U701 return to GND_IN, so common-mode noise across L701 lands on EN/UVLO. D706 conducts from about 11 V, so IGN_SENSE is not linear above that; at 101 V D706 can reach about 3.6 V | Netlist | Return R708/D706 to GND_IN, or document it; firmware treats IGN_SENSE as a logic level. On R, R710 is DNP and GPIO5 floats: firmware must enable its pull-down |
| P2-13 | note | power_in_R | U602 PR1/CP2 | Below the 9 V PR1 threshold the TPS2121 runs in VCOMP mode (the higher input wins), not "USB priority". The behaviour is benign; the note is wrong | TPS2121 §9.3.8 | Correct the sheet note |
| P2-14 | note | power_in_M | L702, C708, C501–C503, R705/C709 | The pi corner is ≈ 40–45 kHz, not 78 kHz, because the buck's input capacitors sit on the same node. Z0 ≈ 0.55 Ω, so R705 0.68 Ω with Cd/C ≈ 2.5–3 is still damped | Calculation | Correct the note; confirm the input impedance on the bench |
| P2-15 | note | power_in_R | C603 | Under DC bias C603 is about 2.8 µF, not 4.7 µF. IN1 then peaks at ≈ 18.9 V instead of 18.6 V, still under 24 V | GRM31CR71H475 at 17 V | None (margin holds) |

## P2-01: the OV cut-off is too slow for pulse 2a; ADR-0011 M2's basis does not hold

- Wiring: U701 VSNS (pin 3) and VS (pin 10) are both on HV_VIN's follower output HV_VS. SW → R701 100k → OV → R702 3.3k.
  The threshold, 1.231 × 103.3/3.3 = 38.5 V (37.4–39.7 V), is correct for slow events (test A rises over 5–10 ms, test B).
- VS can rise only as fast as Q703 charges C703 1 µF. C703 is required: the LM7480 datasheet §10.3.2.3 asks ≥ 1 µF of CVS.
  - A depletion SOT-23 passes I_DSS in the tens of mA (verify on the BSS139 datasheet). At 30–100 mA the slope is
    0.03–0.1 V/µs, so the 25 V step from 13.5 V to 38.5 V takes 250–800 µs.
  - Q703's gate is fed through R703 + R704 = 440 kΩ, which adds a further RC of tens of µs.
  - Pulse 2a is 50 µs wide. The OV comparator therefore never trips during it, and HGATE stays high for the whole pulse.
- Consequence: the M2 table ("turn-off 5.4 µs / 7 µs") and the 1.3 mJ avalanche case do not happen. The absorber takes the whole pulse.
  My time-step check (Ri 2 Ω + 0.57 Ω chain, 112 V decaying with τ = 21.7 µs on 13.5 V, no turn-off) gives these buck V_IN peaks:
  - 80 µF / 30 mΩ: 22.7 V
  - 100 µF / 28 mΩ: 21.1 V
  - 37 µF / 120 mΩ: **29.9 V** (the ADR gave 25.4 V)
- All three are still under the 36 V operating limit. D705 (≥ 37.4 V) does not conduct.
- Fet stress: the same ~43–52 A peak, now without a hard turn-off at 50 A. That is better for Q701, which no longer avalanches.
- Fix: no circuit change needed. Correct ADR-0011 M2: the margin is 6 V, not 10.6 V. In bench test 2, record HGATE and VS and expect HGATE to stay on.
- Optional: sense OV from a faster node. This is limited by VSNS/SW being rated 70 V.

## P2-02: the USB-C plug-in current on variant M is over 100 mA

- Capacitance on VIN_RADIO5V and VSYS: C706 100 µF, C707 2.2 µF, C708 2.2 µF, **C709 22 µF** (behind 0.68 Ω, still charged at ms rates),
  C501–C503 6.6 µF, C414/C415 4.4 µF. Total ≈ 137 µF.
- dV/dt (TPS2660 §7.5) = I_dVdT × GAIN / C711:
  - typical 4.7 µA × 24.6 / 150 nF = 0.77 V/ms → **106 mA**;
  - maximum 5.5 µA × 25.5 / 150 nF = 0.94 V/ms; with the hybrid's +20 % tolerance that is ~150 mA.
- The buck starts at VSYS 3.6 V, before the ramp ends, and adds its staged load (about 80 mA).
- ADR-0011 M4 and bench test 7 expect under 100 mA. Before configuration, the USB limit is 100 mA.
- Fix: C711 = 330 nF.
  - 0.35 V/ms typical → 48 mA; 0.43 V/ms maximum → 59 mA, or 70 mA with +20 % capacitance.
  - The rail reaches 5 V in about 14 ms.
  - UVLO turn-on delay: 250 µs + 14.5 × 330 µs ≈ 5 ms.
  - If needed, firmware can delay the buck load as well.

## P2-03: two DC input connectors where the ADR asks for one

- ADR-0006 Decision 3 and Decision 5 ask for one DC input connector footprint, fitted on both variants, with each chain starting at
  its own fuse. ADR-0013 says that row of the fitting table "stands".
- The design instead has J905 (power_in_R, DNP on M) and J906 (power_in_M, DNP on R), both Micro-Fit 43650-0300.
- The enclosure hole then sits in a different place per variant, and the courtyard area is spent twice.
- Pin 2 is the complication: it is GND on R and GND_IN on M. One footprint can serve both with:
  - pin 2 = GND_IN;
  - a 0 Ω link GND_IN→GND fitted on R only (on M, L701 winding 3-4 makes the join);
  - pin 1 to the pads of both F601 and F701;
  - pin 3 to R706.
- Otherwise the maintainer records the change in ADR-0006.

## P2-04: reverse polarity through the ground path

- With J906 reversed, GND_IN is at +12 V. GND_IN joins board GND through L701 winding 3-4 (DLW5BTM, 2 A).
- Board GND reaches the radio chassis, and from there vehicle ground, through the audio sleeve, USB shield/GND and serial sleeve
  (ADR-0012 D6: one ground).
- The current is then limited only by the vehicle harness fuse. F701 sits in the + lead and is out of this path.
- The same applies to radio-to-board ground-loop currents in normal operation: some of the radio's return current is shared through L701 and the cables.
- On R, J905 reversed puts the radio's +13.8 V on board GND and back through the cables, limited only by the radio's accessory-output protection.
- REQ-PWR-013 is a bench test of the device alone, so it passes. The installed case is unanalysed.
- Fix: add it to ADR-0011 Risks with a decision. Options:
  - a keyed, project-supplied harness plus an installation instruction (connect power before the radio cables);
  - a PTC or fuse in the return;
  - show that L701 and the cable grounds survive until the harness fuse opens.

## P2-10: C709 at 50 V (known open point), assessment

- Node: VSYS on M. 13.5 V nominal, 16 V charging. Jump start 26 V for 60 s (52 % of rating).
  The OV cut-off band reaches up to 40 V at the input (VS threshold 39.7 V + D703), which is 80 % of 50 V, and only during the rising edge of test A or B.
- The §6.3 "2× nominal" rule exists for MLCC DC-bias loss and dielectric stress. A hybrid polymer capacitor has no DC-bias loss.
  Panasonic rates the ZA series surge voltage at 1.15 × 50 V = 57.5 V.
- 50 V is exceeded only in the absorber-aged or absorber-missing case. D705 then clamps M_PROT at up to 58.1 V, and the buck (42 V absolute) fails first in any case.
- The same reasoning covers C706 (100 µF 50 V), which the ADR fixed and the maintainer accepted (Deviation 2).
- A 63 V or 100 V part needs a larger case, and the damper does not need it.
- **Verdict: acceptable.** Record an exception in pcb-fabrication.md §6.3: electrolytic and hybrid capacitors behind the variant M cut-off are rated ≥ 1.25 × the cut-off maximum and have a surge rating ≥ the backstop clamp at its test current, or the gap is named.

## Checked and found correct

- **R chain order and parts:** F601 0466.750NRHF → D601 SMBJ18CA (bidirectional) → U601 TPS26600 → U602 TPS2121 IN1 → JP601 → VSYS, matching ADR-0011 R1.
  - JP602 VSYS→VIN_RADIO5V on R matches ADR-0011 U2.
  - C603 4.7 µF 50 V at the eFuse output (R1).
- **U601 RTN island:**
  - RTN (15), MODE (13), PowerPAD (25), C602 (dVdT), R603 (divider bottom) and R604 (ILIM) are on RTN_R.
  - GND (17) is on board GND. This matches SLVSDG2G §9.3.5.5 and the layout notes; reverse polarity stays enabled.
  - SHDN is left open (internal pull-up = on), as allowed.
  - FLT → EFUSE_FLT_N, with the 10k pull-up R111.
- **U601 settings:**
  - ILIM: 12/30.1k = 0.40 A.
  - OV: 1.19 × 403.7k/27.4k = 17.5 V (17.2–18.0 V).
  - UV: 1.19 × 403.7k/79.7k = 6.0 V rising, 5.6 V falling.
  - dV/dt: 22 nF → 5.3 V/ms, ≥ 10 nF minimum.
  - OVP pin ≤ 2.0 V at the 29.2 V clamp (4 V/5 V limits). R601 0603 is at 23 V across it, under half its rating.
- **U602:**
  - PR1: 1.06 × 85k/10k = 9.0 V. OV1: 17.4 V. ILM: 65.2/100^0.861 = 1.24 A.
  - SS 100 nF → 780 V/s. CP2 = GND (100 µs switch-over, acceptable for the VSYS dip: ≈ 1.8 V on ≈ 11 µF at 0.2 A).
  - ST pull-up R335 10k is inside 6–20 kΩ. All control pins are < 6 V absolute.
- **D601 / F601:** 29.2 V clamp is under half of U601's 62 V. F601 63 V is adequate behind a 29.2 V clamp.
- **M chain topology:**
  - Common source: Q701 (HGATE) drain to HV_VIN, source to M_SRC; Q702 (DGATE) source to M_SRC, drain to M_PROT.
  - A and OUT on M_SRC, C on M_PROT, matching ADR-0011 M1/M2 and LM7480 Figure 10-25.
  - The U701 thermal pad is left floating, as the datasheet requires.
- **Pulse 1 limits:** C−A = 59.5 V worst case (< 70 V). A = −43 V (> −65 V). OUT−VS = −57 V (> −65 V). CAP−A ≈ 70 V (< 85 V). EN/OV/SW stay within V(A)…70 + V(A).
- **Reverse battery −14 V (device alone):** the stack does not conduct; Q702 blocks; D703 protects VS; ignition is clamped by D706 forward through 99.8 kΩ.
- **TVS stack:** D701 TPSMB91A + D702 SMBJ26CA. Positive breakdown ≥ 107.6 V, negative clamp 40.7/43.5 V, per M3.
- **VS follower:**
  - D703 BAT46: 60 V reverse in pulse 1, under its 100 V rating.
  - Q703 BSS139: V_DS ≤ 70 V on its 250 V rating; V_GS ≈ −17 V in pulse 1 against ±20 V (thin, as the sheet notes).
  - R703/R704 ERJ-P08 at ≤ 37 V each.
  - D704 51 V. VS ≤ 60.5 V.
- **OV divider dissipation:** R701 0805 at 31 mW and 57 V during test A, within the §5 limits.
- **CAP:** C702 100 nF ≥ 47 nF and ≥ 0.1 µF, rated 50 V against 15 V CAP–VS. C703 1 µF 100 V, C704 1 µF 100 V.
- **C705 10 nF on HGATE:** 5.5 V/ms. HGATE turn-off ≈ 0.9 µs at the 168 mA minimum sink.
- **EN network:**
  - ON at (1.231 + 0.25) × 132.8/33 = 6.0 V of ignition.
  - D707 ORs IGN and PWR_HOLD; R709 470k and R711 100k pull-downs.
  - Ignition-off drain ≤ 5 µA (LM7480 I_SHDN maximum) plus leakage, inside 7 µA.
  - VBUS is not on EN (M4).
- **Absorber, backstop and filter:**
  - C706 100 µF hybrid at Q702's drain, ahead of L701; D705 SMBJ36A across it; L701 return winding carries GND_IN.
  - Pi filter C707/L702/C708 with damper R705 + C709 at the buck side; JP701 to VSYS.
  - Test points TP701–TP703, as #72 lists.
- **U702 (USB-C on M):**
  - ILIM: 12/21.5k = 0.56 A. UV: 1.19 × 551/159 = 4.12 V (4.07–4.24 V rising, 3.74–3.90 V falling). OV: 6.56 V.
  - SHDN = USB_PWR_OFF (on at reset). FLT shared on EFUSE_FLT_N.
  - RTN, MODE and the pad on GND (VBUS cannot reverse).
  - OUT on the join node between L701 and the pi filter (M4). Q702's body diode blocks USB power from back-feeding the vehicle side.
- **Buck:**
  - LMR43620**MC3** is the fixed 3.3 V MODE/SYNC part without spread spectrum. VOUT/FB is tied to +3V3; PGOOD is left open (allowed).
  - EN/UVLO is tied to VIN (allowed, 42 V). CBOOT 100 nF 50 V; CVCC 1 µF 16 V; COUT 2 × 22 µF 10 V X7R per Table 8-2.
  - CIN 3 × 2.2 µF 100 V + 100 nF 100 V (see P2-11).
- **Inductor ripple** at 2.304 MHz: 0.22 A at 5 V input, 0.53 A at 17.5 V input. At the 35 V foldback (1.3 MHz): ≈ 1.05 A p-p, ≈ 1.1 A peak at 0.57 A load, under the 2.8 A Isat.
- **Clock and sync:**
  - Synchronizes up to 19.1 V input (t_ON,min 75 ns at 434 ns period). 2.304 MHz is inside f_SYNC 0.2–2.5 MHz.
  - U505 output (3.3 V) meets VMODE_H 1.6 V.
  - BUCK_MODE low → CLK_SYNC low for > 12.5 µs → auto/PFM. R503 makes the default FPWM. R501 holds CLK_18M432 when Y501 is disabled.
- **VIN_RADIO5V / U405:**
  - TPS7B8250 VIN is 45 V absolute / 40 V operating against ≤ 40 V on M (cut-off) and ≤ 18 V on R.
  - Input capacitors C414/C415 2.2 µF 100 V, C416 100 nF 100 V. C417 10 µF 16 V on 5V_RADIO.
- **Capacitor voltage ratings (every capacitor in parts.txt) against §6.3 on their nets:**
  - +3V3: all ≥ 10 V (16, 25, 50 V).
  - 5 V nets (VBUS_C, BQ_VBUS, 5V_RADIO, USBRAD_VBUS): ≥ 16 V.
  - Radio DC (R_EF_IN, R_EF_OUT, R_MUX_OUT): 50 V.
  - Automotive after protection (M_SRC, HV_VS, VIN_RADIO5V, VSYS ceramics): 100 V.
  - Before the protection: C701 250 V.
  - Analog-switch and RS-232 pumps: 50–100 V. Jack filters: 100 V C0G.
  - **Only exceptions:** C706 and C709 at 50 V (P2-10).
- **Semiconductor ratings:**
  - Q701/Q702 150 V (125.5 V peak); U701 within its absolute limits; U601/U702 62 V; U602 24 V (IN1 ≤ 19 V).
  - U501 42 V (≤ 40 V); U405 45 V; D703 100 V; D707 BAT54C 30 V (≤ 3.6 V).
  - D401 TVS0701 (7 V stand-off on VBUS); D404/D402/D403/D405 on 5 V and signal nets.
  - Jack ESD PESD24VL1BA; D311 1N5819HW 40 V.
  - **No under-rated part found.**
- **Variant fitting** (bom_R.csv / bom_M.csv, every reference):
  - Every power_in_R part (600s, J905, JP601, JP602) is fitted on R and DNP on M.
  - Every power_in_M part (700s, J906, JP701, TP701–TP703) is DNP on R and fitted on M.
  - Every core_clock part is fitted on both except R502, which is DNP on both, as intended.
  - No shared part is marked DNP; no part of one variant is fitted in the other. VIN_RADIO5V, VBUS_C, EFUSE_FLT_N and PWR_MUX_ST have one driver per variant.
- **USB-C sink:**
  - R404/R405 5.1k to GND on CC1/CC2, no Rp, no VCONN path.
  - Each CC is loaded by 1k + 56k + 100k = 157k, so Rd seen by the source is 4.89–4.99 kΩ, inside 5.1 kΩ ± 10 %.
  - CCx_SENSE ≤ 1.31 V. The divider back-feeds an unpowered ESP32 by only µA.
  - VBUS: TVS0701 → FB401 → VBUS_C, 47k bleed, VBUS_C_SENSE 120/220.
  - The shorted-eFuse-FET fault on M (vehicle rail onto VBUS) is the accepted ADR-0011 risk.
