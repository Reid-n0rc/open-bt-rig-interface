<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# ADR-0011: Power front-end revision: variant M transient chain and VS supply, variant R eFuse input, one 2.2 µH buck inductor, USB power limits

- **Status:** proposed
- **Date:** 2026-12-18
- **Issue:** #105 (tracking: #116)
- **Supersedes in part:** [ADR-0004](ADR-0004-power-automotive.md) and
  [ADR-0005](ADR-0005-power-radio-usbc.md); see
  [What is superseded](#what-is-superseded-and-what-stands).

## Context

The pre-revision-A review (#116) raised four groups of findings against the
power decisions in ADR-0004 (variant M, vehicle 12 V) and ADR-0005 (variant R,
radio accessory DC or USB-C). Issue #105 lists them with proposed fixes. The
maintainer's direction (2026-12-18, comment on #105) is to adopt those fixes as
the decision, after checking each finding and each fix with numbers. A proposed
fix that the check shows to be wrong, unsafe or unsourceable stays visible and
is marked **Deviation**, with the evidence and its replacement.

Constraints: [`constraints.md`](../requirements/constraints.md) §3.1–§3.4
(power), §5 (RF environment), §6 (PTT fail-safe), §11 (temperature).
Requirements: REQ-PWR-001 to -005, -010 to -018, REQ-ENV-001/-002, REQ-MFG-008
([`requirements.md`](../requirements/requirements.md)). The earlier analysis is
in [`power-automotive.md`](../research/power-automotive.md) and
[`power-radio-usbc.md`](../research/power-radio-usbc.md); section numbers below
(for example "M §4.5", "R §6.2") refer to those two documents.

Method and limits of this check:

- Part values are from the manufacturers' datasheets listed in
  [`docs/references/`](../references/index.md). Documents that are not in the
  reference library yet are named in [New references](#new-references).
- Pulse definitions are from the app notes that reproduce ISO 7637-2:2011 and
  ISO 16750-2:2023 ([onsemi TND6424](../references/index.md#onsemi-tnd6424),
  [Microchip DS00006186A](../references/index.md#mchp-ds00006186)), as in
  ADR-0004. The standards themselves were not read.
- The results are calculations and a lumped-element time-step simulation. None
  of this has been measured. The bench gate (#115) confirms it.
- Values marked **(verify)** rest on a source that could not be opened or on a
  typical figure.

## Findings checked

| # | Finding in #105 | Result | Deciding number |
|---|---|---|---|
| 1 | M: the 10 kΩ VS resistor starves the LM74800-Q1 in cold crank | **Holds** | 3 V needed at VS; at 4.5 V input the resistor can pass 150 µA against a 397 µA typical demand |
| 2a | M: pulse 2a overstresses Q1/Q2 | **Holds** | 38–45 A calculated; pulsed ratings are 6 A (FDN86246) and 7 A (IRLML0100) |
| 2b | M: pulse 2a drives the buck input above 42 V | **Partly holds** | 23 V at 20 °C; 35–45 V at −40 °C, depending on the electrolytic's cold ESR. The issue's 0.5 Ω at 25 °C is not the datasheet value (0.18 Ω) |
| 2c | M: pulse 1 melts the 0466002.NRHF fuse | **Partly holds** | I²t per pulse is 0.025–0.028 A²s, 11–12 % of the melting I²t (not 21–35 %), inside Littelfuse's 38 % allowance for 1,000 pulses. The 63 V rating against 101 V and 126 V events does hold |
| 2d | M: pulse 1 puts 68.5–71.3 V across LM74800-Q1 C to A (70 V limit) | **Holds** | 65.0–68.5 V at 25 °C, 72 V with a hot TVS |
| 3a | M: no USB-C power path, against REQ-PWR-002 | **Holds** | ADR-0004 uses VBUS for wake only |
| 3b | M: USB-C VBUS on EN drains the vehicle battery | **Holds** | About 87 mA at 12.6 V for as long as any 5 V source is plugged in; the limit is 1 mA |
| 3c | TYPE-C-31-M-12 is −30 to +80 °C, against REQ-ENV-002 | **Holds** | Already recorded in ADR-0006 |
| 4a | R: SMBJ15A clamps at 24.4 V, above the TPS2121's 24 V | **Holds** at rated pulse current | 24.4 V at 24.6 A; about 21 V at 12 A |
| 4b | R: SMBJ15A "leaks" at 15.87 V | **Partly holds** | 15.87 V is above the 15 V stand-off but below the 16.1 V minimum breakdown at −20 °C; current stays under 1 mA |
| 4c | R: 0.25 A fuse is too small for 0.193 A | **Holds** | Littelfuse's 25 % continuous rerating alone leaves 0.1875 A |
| 4d | R: 4.7 µH against the shared 2.2 µH | **Holds** | The 4.7 µH is in R §4 and R §9.1; ADR-0005 itself only says "the ADR-0004 core" |
| 4e | R: draw before configuration exceeds 100 mA | **Holds** for a source that advertises Default current | 113 mA average, 231 mA peak (R §6.2) |
| 4f | R: USB2422 OCS pins unconnected | **Wrong as a defect** | OCS1_N and OCS2_N have internal pull-ups to 3.3 V ([USB2422](../references/index.md#microchip-usb2422-ds) pin table); unconnected reads "no overcurrent" |

## Variant M

### M1. VS supply of the LM74800-Q1 (finding 1)

**Check.** In the common-source topology the A, OUT and C pins sit behind Q1,
so until Q1 turns on the whole supply current enters through VS.
[LM7480-Q1](../references/index.md#ti-lm7480-q1-ds) §7.5:

- VS operating range 3–65 V; VS power-on reset falls at 1.9–2.3 V.
- Total quiescent current I(GND): 397 µA typical at 12 V; 413 µA typical and
  495 µA maximum at 24 V. Figure 7-1 shows it rising to several mA at low VS,
  where the charge pump runs continuously. The datasheet does not split the
  current between pins.

Through 10 kΩ, the current available with VS held at its 3 V minimum is
(V_IN − 3 V) / 10 kΩ:

| V_IN | Available at VS = 3 V | Demand (typ / max) | Result |
|---|---|---|---|
| 4.5 V (crank minimum) | 150 µA | 397 / 495 µA | VS collapses below 3 V |
| 6.5 V (crank plateau) | 350 µA | 397 / 495 µA | VS below 3 V at typical current |
| 9.0 V | 600 µA | 397 / 495 µA | VS = 5.0 V typical, 4.05 V worst case |

At 9 V worst case VS is under 5 V, where the gate drive is only guaranteed at
7 V. Charging the 0.1 µF charge-pump capacitor to 13 V also takes about 2.6 µC
from the 1 µF VS capacitor, a further 2.6 V dip that the 10 kΩ refills with a
10 ms time constant. The issue's 0.37 V and 2.37 V figures are the simple
I × R result; the real pin settles near its reset threshold, but the conclusion
is the same. TI's example (§10.3) uses 10 kΩ for a 24 V system; its "6 V cold
crank" line is not supported by its own electrical table.

**Options.**

| Option | Drop at 4.5 V in, −40 °C | Notes |
|---|---|---|
| Smaller resistor (1 kΩ) | 0.5 V at 495 µA, more during charge-pump bursts | 2.0 W in the resistor and 2.5 W in the zener for 400 ms at 101 V |
| NPN emitter follower (MMBT5551, 160 V), 10 kΩ base feed, zener on the base | About 0.75 V V_BE + 0.4 V series Schottky = 1.15 V | VS = 3.35 V: works, 0.35 V margin. Does not meet the issue's 0.7 V target |
| **Depletion N-FET source follower, zener on the gate** | 0.4 V series Schottky + under 0.05 V in the FET = **0.45 V** | No gate current, so the gate feed can be 470 kΩ and the zener dissipates 5 mW at 101 V |

**Decision (issue fix adopted, depletion-FET form).**

```text
after F1 ── D_S (100 V Schottky) ── drain  Q3  source ──┬── VS pin
                                    gate                └── C_VS 1 µF 100 V
after F1 ── R_G 2 × 220 kΩ (series) ──┴── D_Z 51 V ── GND
```

- **Q3: Infineon BSS139** (250 V depletion N-FET, SOT-23, AEC-Q101; R_DS(on)
  30 Ω maximum at V_GS = 0; V_GS(th) −2.1 to −1.0 V **(verify against the
  datasheet)**). Drop at 0.5 mA: 15 mV. Alternate: Microchip DN3135K1-G
  (350 V, 35 Ω at V_GS = 0), same SOT-23 gate-source-drain order **(verify)**.
  The MMBT5551 fits the same footprint as a fallback with R_G changed to 10 kΩ.
- **D_S: 100 V small-signal Schottky** (BAT46 family). It keeps reverse battery
  and pulse 1 off the VS pin (absolute minimum −1 V), which Q3's body diode
  would otherwise pass. It only has to block about 55 V.
- **VS at 4.5 V input:** 4.5 − 0.03 (fuse) − 0.40 (D_S, −40 °C) − 0.02 (Q3) =
  **4.05 V**, 1.05 V above the 3 V minimum. At 9 V: 8.5 V.
- **VS during test A (101 V):** VS = V_Z + |V_GS|. Q3 dissipates
  (101 − 50) V × 0.5 mA = 25 mW.

**Deviation 1: the zener is 51 V, not 56 V.** A source follower with a
depletion FET sits *above* its gate by up to |V_GS(th)|. With a 56 V ±5 %
zener (58.8 V maximum, about +0.09 %/°C) VS reaches 64.1 V at a junction
temperature of 85 °C and 66.2 V at 125 °C, against the 65 V operating limit.
With **51 V (MMSZ5262B, 48.45–53.55 V)** VS is at most 58.5 V at 85 °C and
60.5 V at 125 °C (61.9 V with the DN3135's −3.5 V). The lower bound, 45.6 V at
−40 °C, stays above the 40 V overvoltage cut-off, so the gate drive is never
short of headroom in normal operation. The zener's leakage is 0.1 µA at 39 V,
a 47 mV drop in R_G.

### M2. Pulse 2a: FETs, absorber and backstop (findings 2a, 2b)

**Check.** Pulse 2a is +112 V on 13.5 V (125.5 V peak), 2 Ω, 1 µs rise, 50 µs
wide, 500 pulses. The TVS stack is built not to conduct below 101 V, so it
barely clamps this pulse: Q1 sees it while fully on. The LM74800-Q1 turns
HGATE off 3.98 µs typical, 5.4 µs maximum, after the overvoltage threshold is
crossed. For that time the source drives the capacitors behind Q2 through
2 Ω + fuse + Q1 + Q2 + choke, 2.57 Ω in the ADR-0004 chain.

Time-step simulation (pulse as above; L1 2.2 µH falling to 0.3 µH above its
2.6 A saturation current; ceramics derated for bias; 100 µF −20 %; turn-off
5.4 µs after the input passes 40 V):

| Case | Peak current | Buck V_IN peak |
|---|---|---|
| ADR-0004 chain, electrolytic at 20 °C (0.18 Ω, [datasheet](../references/index.md#huawei-vd-ds)) | 37.8 A | 23.0 V |
| ADR-0004 chain, −40 °C, ESR × 5 | 37.5 A | 35.2 V |
| ADR-0004 chain, −40 °C, ESR × 15 | 37.5 A | **44.9 V** |
| Larger FETs alone (2.11 Ω), −40 °C, ESR × 5 / × 15 | 44.4 A | 38.7 / **49.8 V** |

- **FETs: holds.** [FDN86246](../references/index.md#onsemi-fdn86246-ds):
  6 A pulsed. [IRLML0100](../references/index.md#infineon-irlml0100-ds): 7 A
  pulsed. The calculated 38 A is 5–6 times both ratings, 500 times in a row. A
  261 mΩ SOT-23 part cannot carry 38 A; it leaves the ohmic region and takes
  most of the 112 V itself, which is worse than the linear model shows. M §4.4's
  statement that Q1 "only switches" is wrong for this pulse.
- **Buck input: partly holds.** The
  [LMR436x0-Q1](../references/index.md#ti-lmr436x0-q1-ds) is rated 42 V
  absolute, 36 V operating. The electrolytic's datasheet gives 0.18 Ω at 20 °C
  and 100 kHz and no cold figure at that frequency (its 120 Hz impedance ratio
  at −40 °C is 3). At 20 °C the input stays at 23 V. A wet electrolytic's
  100 kHz ESR typically rises 5–15 times at −40 °C **(verify)**; across that
  range the input reaches 35–45 V. M §4.5's "≈ 2.6 V" treated the electrolytic
  as an ideal capacitor.
- Fitting larger FETs without anything else makes the buck input worse.

**Decision (issue fix adopted, with one deviation).**

1. **Q1 and Q2: Diodes Inc. DMTH15H017SPSWQ**, the AEC-Q101 part ADR-0004
   already lists as its alternate
   ([datasheet](../references/index.md#diodes-dmth15h017spswq-ds)): 150 V,
   19 mΩ at 10 V, **250 A pulsed (10 µs)**, 311 mJ avalanche, ±20 V V_GS,
   PowerDI5060-8, T_J to 175 °C. One part in both positions.
   - Peak 54 A is 22 % of the pulsed rating. Conduction energy per pulse:
     54² × 0.019 Ω × 7 µs = 0.4 mJ.
   - Q1 opens with about 50 A flowing. With 1 µH of source and lead
     inductance that is 1.3 mJ, shared between C_in, the TVS stack and Q1's
     avalanche (311 mJ rating; the repetitive rating is not given
     **(verify on the bench)**).
   - Maximum V_DS is the 125.5 V pulse peak, 84 % of 150 V.
   - C(CAP) ≥ 10 × (2 × 2.34 nF) = 47 nF; the 0.1 µF minimum stays.
   - Cold crank: two FETs drop 18 mV at 0.46 A (was 0.22 V), so the buck
     sees about 4.38 V at 4.5 V input against its 4.10 V synchronization limit.
2. **Absorber: a 100 µF 50 V hybrid polymer-aluminium capacitor directly at
   Q2's drain, before the common-mode choke** (Panasonic EEH-ZA1H101P: 28 mΩ at
   100 kHz, 2 A ripple, −55 to +105 °C, 10,000 h, AEC-Q200). It replaces the
   100 µF wet electrolytic. The charge delivered before Q1 opens is
   0.24–0.31 mC:

   | Absorber (worst-case value) | Peak current | Buck V_IN peak |
   |---|---|---|
   | 80 µF, 30 mΩ, turn-off 5.4 µs | 52.2 A | 19.1 V |
   | 80 µF, 80 mΩ (cold ESR × 3), turn-off 7 µs | 52.7 A | **21.8 V** |
   | 37 µF, 120 mΩ (half the capacitance, four times the ESR), turn-off 7 µs | 51.9 A | 25.4 V |

   The worst row is 10.6 V under the 36 V operating limit. The 7 µs rows allow
   for an inrush capacitor on HGATE (below). The hybrid's ESR at −40 °C is not
   in the distributor data **(verify)**; the last row is the margin for it.
3. **Backstop: SMBJ36A** across the absorber (stand-off 36 V; breakdown
   40.0–44.2 V, 37.4 V minimum at −40 °C; 58.1 V at 10.3 A,
   [Vishay SMBJ](../references/index.md#vishay-smbj-ds)). It does not conduct
   at the 35 V test B level.

**Deviation 2: a "36–40 V clamp after Q2" cannot be the protection.** The
overvoltage cut-off trips at 37–40 V and test B holds 35 V for 400 ms, so a
clamp must not conduct below 40 V. The buck's limit is 42 V. No TVS has a 2 V
window between stand-off and clamp: the SMBJ33A conducts from 34.3 V at −40 °C
(under test B) and reaches about 50 V at 43 A; the SMBJ36A reaches 58.1 V at
10.3 A. A linear surge stopper (LTC4380, LM5060-Q1) does not help either: its
gate loop is no faster than the LM74800-Q1's 5.4 µs, so the output capacitance
still takes the pulse. The low-ESR absorber is therefore the protection, and
the SMBJ36A is only a second line if the capacitor ages or is missing.

Consequences inside the chain:

- **Inrush.** HGATE sources 55 µA; a capacitor of about 10 nF from Q1's gate
  to ground sets 5 V/ms and about 0.5 A into the absorber. HGATE's 260 mA sink
  discharges it in about 0.5 µs.
- **Filter damping.** With the low-ESR bulk ahead of L1, the L1–C2 section
  (Z0 = 0.76 Ω) loses the wet electrolytic's damping. Add a series R–C across
  the buck input, about 0.68 Ω + 22 µF 50 V. The filter corner and the 59 dB
  estimate (ADR-0004 Decision 2) are unchanged.
- **Hold-up** (M §8) is unchanged in value; the capacitor now sits ahead of
  L1.

### M3. Pulse 1: fuse and controller voltage (findings 2c, 2d)

**Check, fuse.** Pulse 1 is −150 V, 10 Ω, 2 ms, 500 pulses at 0.5 s or more.
With D4 clamping, i(t) = (150 e^(−t/τ) − V_C) / R, τ = 2 ms / ln 10 = 0.87 ms:

| D4 (SMBJ33CA) breakdown | Peak current | Clamp | I²t per pulse | Share of 0.2326 A²s |
|---|---|---|---|---|
| 36.7 V (minimum) | 10.1 A | 49.0 V | 0.0282 A²s | 12.1 % |
| 40.6 V (maximum) | 9.7 A | 52.5 V | 0.0250 A²s | 10.8 % |
| No clamp (dead short), bound | 15.0 A | — | 0.0971 A²s | 42 % |

- The [466 series](../references/index.md#littelfuse-0466-ds) 2 A fuse melts
  at 0.2326 A²s. Littelfuse's Fuseology guide allows a pulse I²t of 38 % of
  the nominal melting I²t for 1,000 pulses and 48 % for 100, with 10 s between
  pulses. 11–12 % is inside that by a factor of three. The issue's 0.0488 A²s
  could not be reproduced, and even its 21–35 % is under 38 %. **The
  calculation does not show the fuse melting.** The 0.5 s spacing is shorter
  than the guide's 10 s, and the 466 datasheet gives no pulse data for this
  thin-film part, so the margin is not proven either.
- **What does hold:** the 2 A value is rated **63 V** with 50 A interrupting
  capacity. It sits ahead of the TVS stack in a circuit that sees 101 V for
  400 ms and 125.5 V pulses. A TVS normally fails short; the fuse would then
  have to clear at up to 101 V from a 0.5 Ω source, outside its rating. The
  AEC-Q200 alternate 0437002.WRA is also 63 V, with a lower melting I²t
  (0.144 A²s, [437 series](../references/index.md#littelfuse-437-ds)).

**Check, controller.** With A at or below 0 V, C may be at most 70 V above A
([LM7480-Q1](../references/index.md#ti-lm7480-q1-ds) §7.1). During pulse 1
Q1's body diode pulls A to the clamped input while C holds the output:

| Condition | Clamp | C − A with 16 V on the output |
|---|---|---|
| SMBJ33CA, breakdown minimum to maximum, 25 °C | 49.0–52.5 V | 65.0–68.5 V |
| SMBJ33CA, maximum breakdown, junction hot (+10 %) | 56.2 V | **72.2 V** |

M §4.4 used TI's measured −44 V; the datasheet clamp at this current is higher.
The finding holds: no margin at 25 °C and over the limit when hot. Each pulse
puts 0.2 J into D4 (0.4 W average at 0.5 s), so the junction does run hot.

**Decision.**

1. **F1: Littelfuse 0452002.MRL** (Nano² Slo-Blo, 2 A, **125 V AC/DC**, 50 A
   interrupting, melting I²t **8.2 A²s**, −55 to +125 °C). Issue fix adopted.
   Pulse 1 is 0.035–0.038 A²s per pulse, 0.5 % of melting; pulse 2a is
   0.011–0.014 A²s. It is not AEC-Q200; ADR-0004's reasoning for a commercial
   fuse stands. The harness blade fuse still protects the wire.
2. **TVS stack: D3 TPSMB91A + D4 SMBJ26CA** (AEC-Q101 SMBJ26CAHE3), replacing
   TPSMB82A + SMBJ33CA-HE3. The issue names the 70 V limit but proposes no fix
   for it; this change is the fix, and it is an **addition to the issue's
   list**.

   | | ADR-0004 stack | This ADR |
   |---|---|---|
   | Negative clamp in pulse 1 (maximum breakdown, 25 °C / hot) | 52.5 / 56.2 V | 40.7 / 43.5 V |
   | C − A with 16 V on the output (25 °C / hot) | 68.5 / 72.2 V | **56.7 / 59.5 V** (limit 70 V) |
   | Positive breakdown minimum, −40 °C (must exceed 101 V) | 106.9 V | **107.6 V** |
   | Positive breakdown maximum, 25 °C / 85 °C | 126.7 / 134.5 V | 127.4 / 135.3 V |
   | Reverse battery −14 V, jump start 26 V, test B 35 V | No conduction | No conduction |
   | Energy in test A and B | 0 J | 0 J |

   Sources: [TPSMB](../references/index.md#littelfuse-tpsmb-ds) (TPSMB91A:
   breakdown 86.5–95.5 V, 125 V at 4.9 A, 0.106 %/°C);
   [SMBJ](../references/index.md#vishay-smbj-ds) (SMBJ26CA: 28.9–31.9 V,
   42.1 V at 14.3 A, 0.097 %/°C).

### M4. USB-C on variant M (findings 3a, 3b, 3c)

**Check.**

- **REQ-PWR-002** says every variant runs from USB-C 5 V. ADR-0004 gives M no
  such path (Decision 7 uses VBUS as a wake source only), and ADR-0006 open
  question 4 records it as undecided. Holds.
- **Drain.** ADR-0004 Decision 7 diode-ORs VBUS into EN as a level. Any 5 V
  source on the USB-C port (a charger, a hub, a sleeping laptop) then holds the
  device fully on from the vehicle battery: about 1.1 W, 87 mA at 12.6 V,
  against the 1 mA limit of REQ-PWR-016. Firmware cannot power down while VBUS
  is present. Holds.
- **Receptacle.** TYPE-C-31-M-12 is −30 to +80 °C (ADR-0006, #9 row); M needs
  −40 to +85 °C. Holds.

**Options for REQ-PWR-002.**

| Option | For | Against |
|---|---|---|
| **A. Limit REQ-PWR-002 to variant R** | No parts. M is built for a 12 V supply | A bench session or firmware update on M needs a 12 V supply as well as the USB cable |
| B. OR VBUS into M's protected rail through a ≥ 50 V reverse-blocking path | M runs from USB-C alone | A Schottky leaves 4.05 V from a 4.4 V VBUS, under the buck's 4.10 V synchronization limit; a 60 V Schottky also leaks back into VBUS at 40 V and 85 °C. An ideal-diode controller and FET avoid both for about $1.2. PTT is held off below 7.0 V on the rail either way |

**Decision.**

1. **REQ-PWR-002: option A.** Variant M is powered only from the 12 V input;
   its USB-C port carries data and a wake signal. The issue asks for a choice
   between A and B; A is recommended, and the choice is the maintainer's
   (open question 1).
2. **VBUS wakes on its edge, not its level** (addition to the issue's list).
   VBUS couples into EN/UVLO through a series capacitor and diode (about 1 µF
   into 1 MΩ, a pulse of about 1 s), with a bleed resistor so that the next
   plug-in wakes again. The firmware reads the VBUS level on a GPIO and
   asserts HOLD. It can then release HOLD and power down with VBUS still
   present. The policy for when it does is open question 2.
3. **USB-C receptacle for both variants: GCT USB4105-GF-A** (16-pin USB 2.0,
   −40 to +85 °C, 5 A VBUS, 48 V, 20,000 cycles; GCT product specification
   §4). This closes ADR-0006 Decision 5's preference for one −40 to +85 °C
   part. Alternate: JAE DX07S016JA1R1500 (−40 to +85 °C, different footprint).

## Variant R

### R1. Radio DC input (findings 4a, 4b, 4c)

**Check.**

- [TPS2121](../references/index.md#ti-tps2121-ds) IN1/IN2 absolute maximum:
  24 V. SMBJ15A: 24.4 V at its rated 24.6 A; breakdown 16.7–18.5 V; stand-off
  15 V. At 12 A the clamp is about 21 V. The margin exists only below about
  23 A and ADR-0005 already marked it (verify). Holds.
- An IC-7300 passes its supply (13.8 V + 15 % = 15.87 V) to the pin; after
  the Schottky that is about 15.5 V, above the 15 V stand-off where leakage is
  specified, below the 16.1 V minimum breakdown at −20 °C. The current is
  under the 1 mA test current. A rating violation, not a failure.
- [466 series](../references/index.md#littelfuse-0466-ds), 0.25 A value:
  Littelfuse's standard 25 % rerating for continuous operation leaves 0.1875 A
  before any temperature rerating; the draw is 0.193 A at 9 V. Holds without
  the 60 °C curve (the curve is a graph and was not read). The cached datasheet
  lists a melting I²t of 0.0010 A²s and 0.710 Ω for this value, not the
  0.0022 A²s and 0.691 Ω in R §1.2; an 8/20 µs surge of 12 A is about
  0.002 A²s and opens it.

**Decision (issue fix adopted, with one deviation).** Radio DC input:

```text
radio DC ─┬─ TPS26600 IN ── OUT ─┬─ TPS2121 IN1
          D2 SMBJ18CA            C ≥ 4.7 µF 50 V
```

- **TI TPS26600** ([TPS2660](../references/index.md#ti-tps2660-ds)): 4.2–60 V,
  −60 V reverse polarity, reverse-current blocking, 150 mΩ, adjustable current
  limit and overvoltage cut-off, auto-retry. It replaces the 0.25 A fuse and
  the B5819W.
  - **Current limit:** R(ILIM) = 34.0 kΩ → 12 / 34.0 = **0.35 A**. The
    datasheet's accuracy is ±15 % at 0.1 A and ±5 % at 1 A, so about
    0.31–0.40 A here: above the 0.193 A peak by 60 %, below the K3's 0.5 A
    pin by 20 %. MODE to RTN (current limiting with auto-retry).
  - **Overvoltage cut-off:** 17.5 V nominal (threshold 1.17–1.225 V, so
    17.0–18.2 V with 1 % resistors), 6 µs response.
  - **TPS2121 stress:** the fast-trip comparator (1.87 × 0.35 + 0.015 =
    0.67 A, 250 ns) stops a surge from charging the output capacitor freely.
    At the 0.35 A limit, 4.7 µF rises 0.45 V in the 6 µs cut-off delay, so
    IN1 stays under about **19 V** against 24 V.
  - Dissipation at 0.193 A: 9 mW. Quiescent current 300 µA.
- **D2 at the eFuse input**, 18 V stand-off: 13 % above 15.87 V; breakdown
  20.0–22.1 V (19.2 V at −20 °C, above the 18.2 V cut-off maximum); 29.2 V at
  20.5 A, half the eFuse's 62 V rating.

**Deviation 3: D2 is the bidirectional SMBJ18CA, not the SMBJ18A.** In
ADR-0005 the unidirectional TVS sat behind the Schottky. With the Schottky gone
the TVS is across the radio's pin. A unidirectional part conducts forward on a
reversed lead and loads the radio's accessory output (0.5–4 A, radio-dependent)
until something gives, which defeats the eFuse's −60 V protection. The
bidirectional part stands off −18 V and clamps a negative transient at −29 V.

The TPS2121 mux, its priority threshold and the USB-C side are unchanged.

### R2. Buck inductor (finding 4d)

**Check.** The [LMR436x0-Q1](../references/index.md#ti-lmr436x0-q1-ds)
Table 8-2 gives **2.2 µH** for the fixed 3.3 V part at 2.2 MHz. At 2.304 MHz
the ripple is 0.22 A from 5 V, 0.50 A from 13.8 V and 0.53 A from 17.5 V; the
peak at variant R's 0.40 A load is 0.67 A (0.83 A on M at 0.57 A). The 4.7 µH
part in R §4 and R §9.1 contradicts ADR-0004 Decision 3 and has no advantage.

**Decision (issue fix adopted).** Both variants use **2.2 µH** in the 2520
metal-composite footprint: TDK TFM252012ALMA2R2MTAA (2.6 A rated, 75 mΩ,
−55 to +150 °C, [datasheet](../references/index.md#tdk-tfm252012alma-ds)), with
Murata DFE252012PD-2R2M=P2 (saturation 2.8 A, 84 mΩ, AEC-Q200,
−40 to +125 °C) as the pin-compatible alternate. The TDK part had no stock at
Digi-Key or Mouser on 2026-12-18; see [Parts and sourcing](#parts-and-sourcing).

### R3. USB current before configuration and in suspend (findings 4e, 4f)

**Check.** A source that advertises Default current on CC is a USB 2.0 port:
100 mA until the device is configured, and 2.5 mA average in suspend (USB 2.0
§7.2.1 and the suspend-current ECN; this repo does not cite them yet
**(verify)**). A source that advertises 1.5 A or 3.0 A lifts both limits
([Type-C R2.0](../references/index.md#usb-typec-r20) §4.6.1.1). R §6.2 gives
113 mA average and 231 mA peak when idle, so the finding holds for Default
sources. ADR-0005 had it as a risk to verify.

**Decision (issue fix adopted).** The firmware stages the loads on VBUS power
when CC reads Default; the hardware provides the gates.

| State | Loads on 3.3 V | Input current |
|---|---|---|
| **Before configuration** (hub SUSP_IND negated) | Hub unconfigured 45 mA max; ESP32-S3 at 40 MHz with the radio off 29 mA; clock 5 mA; other 5 mA; codec, isolated supply, isolators, ring-2 output and BLE off: **84 mA** | 0.28 W / 0.80 = 0.35 W: **73 mA at 4.75 V, 79 mA at 4.4 V** (limit 100 mA) |
| **Configured** | As R §6.2 | 292 mA at 4.75 V (limit 500 mA) |
| **Suspended** | Hub 0.43 mA typ (1.2 mA max, industrial); ESP32-S3 light sleep 0.24 mA; D+ pull-up 0.2 mA; LDOs 0.05 mA; oscillator stopped, buck in PFM | About 0.8 mA through the buck + TPS2121 0.3 mA (0.4 max) + divider 0.05 mA: **about 1.1 mA typical, 2.2 mA with maximum values** (limit 2.5 mA) |

Figures: [USB2422](../references/index.md#microchip-usb2422-ds) Table 5-1;
[ESP32-S3-MINI-1](../references/index.md#esp32s3-mini1-ds) Tables 6-6, 6-7;
TPS2121 §7.5.

Hardware this needs:

- An enable on the 18.432 MHz oscillator (or a switch on its supply), so the
  buck drops to PFM in suspend.
- A firmware-controlled switch on the supply of the isolators' logic side and
  on the isolated supply's driver (#73), off at reset.
- The hub's SUSP_IND to an ESP32-S3 GPIO (also in #106).
- A VBUS TVS with at most 10 µA of leakage at 5.5 V. The SMF6.0A's leakage at
  5 V is not specified and can use the suspend margin **(verify the part in
  #69)**.
- The hub's descriptors: bus-powered, bMaxPower 500 mA, both downstream ports
  non-removable (#69).

A source that provides VBUS but never enumerates and never suspends is treated
as a charger after a timeout, and the device then runs normally. That is not
strictly USB 2.0 behavior without BC 1.2 detection; it is a firmware policy
(#44) and is listed as open question 3.

**OCS pins.** OCS1_N and OCS2_N may stay unconnected: the internal pull-ups
hold them inactive. Tie them to 3.3 V through 10 kΩ if #69 prefers a defined
node. REQ-PWR-004's "report overcurrent to the host" is met by the protocol's
status report of an input droop, not by the hub's port-power logic, because no
downstream port is powered. If #106 adds a switched 5 V to the radio's USB
port, that switch's fault output goes to the OCS pin of that port.

## Options considered

| Topic | Option | Result |
|---|---|---|
| M VS supply | 1 kΩ resistor; NPN follower; **depletion-FET follower** | Depletion FET: 0.45 V drop, 5 mW in the zener |
| M pulse 2a | TVS clamp after Q2; linear surge stopper; **250 A FETs + low-ESR absorber + backstop TVS** | A TVS cannot fit the 40–42 V window; a surge stopper is no faster |
| M fuse | 0466002 (63 V, 0.23 A²s); 0437002 (63 V, 0.14 A²s); **0452002 (125 V, 8.2 A²s)** | 125 V rating is the reason; the I²t margin is a bonus |
| M C-to-A margin | Keep SMBJ33CA; **TPSMB91A + SMBJ26CA** | 59.5 V worst case against 70 V |
| M USB-C power | **A: REQ-PWR-002 for R only**; B: reverse-blocked OR into the rail | A recommended; maintainer's choice |
| USB-C receptacle | TYPE-C-31-M-12 on R only; **one −40 to +85 °C part on both** | USB4105-GF-A |
| R input | Fuse + Schottky + SMBJ15A; **TPS26600 + SMBJ18CA** | Electronic limit, 62 V rating, no part to replace after a fault |
| Buck inductor | 4.7 µH; **2.2 µH** | Datasheet value; one part on both variants |
| USB limits | Ignore; USB PD; **staged power-up and suspend gating** | No added controller |

## Decision

The decisions are M1–M4 and R1–R3 above. In short:

1. **Variant M protection chain:** F1 0452002.MRL (125 V) → C_in 100 nF 250 V
   and the TVS stack TPSMB91A + SMBJ26CA → Q1 and Q2 DMTH15H017SPSWQ
   (common source, LM74800-Q1, cut-off 38.5 V) → 100 µF 50 V hybrid capacitor
   with an SMBJ36A across it → common-mode choke → pi filter with an R–C
   damper → buck.
2. **LM74800-Q1 VS:** BSS139 source follower with a 51 V gate zener and a
   series Schottky, in place of 10 kΩ + 56 V.
3. **Variant M and USB-C:** no USB-C power path (REQ-PWR-002 limited to R,
   subject to the maintainer); VBUS wakes on its edge.
4. **USB-C receptacle:** USB4105-GF-A on both variants.
5. **Variant R radio DC input:** TPS26600 (0.35 A limit, 17.5 V cut-off) with
   an SMBJ18CA at its input, ahead of the TPS2121.
6. **Buck inductor:** 2.2 µH on both variants.
7. **USB power limits:** staged power-up under 100 mA before configuration and
   under 2.5 mA in suspend when the source advertises Default current.

Deviations from the fixes proposed in #105, for the maintainer's review:

| # | Proposed in #105 | Decided here | Why |
|---|---|---|---|
| 1 | Pre-regulator "biased by the 56 V zener" | 51 V zener | A depletion follower sits up to 2.1–3.5 V above its gate: 66.2 V at 125 °C with 56 V, over the 65 V limit |
| 2 | "Downstream 36–40 V clamp after Q2" | Low-ESR absorber capacitor as the protection, SMBJ36A as a backstop | No TVS stands off 40 V and clamps under 42 V at 43–54 A |
| 3 | SMBJ18A | SMBJ18CA | A unidirectional TVS at the eFuse input conducts on a reversed lead |

Additions beyond the issue's list: the TPSMB91A + SMBJ26CA stack (M3), the
edge-triggered VBUS wake (M4), and the filter damper and inrush capacitor that
follow from the absorber (M2).

## Parts and sourcing

Checked live at Digi-Key and Mouser on 2026-12-18 (REQ-MFG-008). Digi-Key
reports every part below as **Active**; Mouser returned no obsolescence or
last-time-buy flag for any of them. Prices are USD at quantity 100 unless
marked. LCSC was not rechecked; its figures in the research documents date
from 2026-09-24.

| Ref | Part | Grade | Digi-Key (stock / price) | Mouser (stock / price) | Alternates |
|---|---|---|---|---|---|
| M F1 | Littelfuse 0452002.MRL | Commercial | 9,226 / 1.91 | 26,086 / 1.29 | None verified; a second 125 V, 2 A time-lag source is still to be found |
| M D3 | Littelfuse TPSMB91A | AEC-Q101 | 0 (TPSMB91A-L: 2,800 / 0.43) / 0.30 | 1,425 / 0.36 | SMBJ78A, Littelfuse or Vishay (86.7 V min, 126 V at 4.8 A; 3,000–4,000 at each) |
| M D4 | Vishay SMBJ26CAHE3_B/H | AEC-Q101 | 11,710 / 1.06 (qty 1) | 4,399 / 0.43 | Vishay SMBJ26CA-E3/52 (Mouser 3,520 / 0.27) |
| M Q1, Q2 | Diodes Inc. DMTH15H017SPSWQ-13 | AEC-Q101 | 2,490 / 1.49 | 22,492 / 1.39 | None verified. Infineon BSZ900N15NS3 (150 V, 90 mΩ; Digi-Key 17,947) is stocked, but its pulsed rating was not checked and its footprint differs |
| M Q3 | Infineon BSS139H6327XTSA1 | AEC-Q101 | 41,598 / 0.60 (qty 1) | 0 (54,000 due 2027-01-07) / 0.24 | Microchip DN3135K1-G (Digi-Key 40,796; Mouser 64,057 / 0.58) |
| M D_Z | onsemi MMSZ5262BT1G (51 V) | Commercial | 12,761 / 0.06 | 30,386 / 0.06 | Diodes Inc. BZT52C51-7-F (active, no stock) |
| M D_S | STMicroelectronics BAT46ZFILM | Commercial | 0 / 0.14 | 20,136 / 0.13 | Nexperia BAT46WJ, Diodes Inc. BAT46W-7-F (active, no stock at either) |
| M C_abs | Panasonic EEH-ZA1H101P | AEC-Q200 | 0 / 0.95 | 3,187 / 1.08 | Panasonic EEH-ZC1H101P (125 °C; Mouser 355); Nichicon GYA1H101MCQ1GS (28 mΩ, 125 °C; Digi-Key 1,382, Mouser 378). Same 10.3 mm land |
| M D_bk | Vishay SMBJ36A-E3/52 | Commercial | 26,196 / 0.54 (qty 1) | 8,819 / 0.21 | Littelfuse SMBJ36A (17,183 / 23,796) |
| M U1 | TI LM74800QDRRRQ1 (unchanged) | AEC-Q100 | 25,132 / 1.96 | 0 (26 weeks) / 1.94 | — |
| R U_ef | TI TPS26600RHFR (VQFN-24) | Commercial | 845 / 3.11 | 55 / 2.47 | TPS26600PWPR (HTSSOP-16; no stock at either, 26 weeks; different footprint) |
| R D2 | Littelfuse SMBJ18CA | Commercial | 178,816 / 0.57 (qty 1) | 85,753 / 0.23 | Bourns, Diodes Inc., Vishay SMBJ18CA (all stocked at Digi-Key) |
| L (both) | TDK TFM252012ALMA2R2MTAA | AEC-Q200 | 1 / 0.38 (20 weeks) | 0 / 0.39 | Murata DFE252012PD-2R2M=P2 (Digi-Key 9,320; Mouser 10,065 / 0.28) |
| J (both) | GCT USB4105-GF-A | −40 to +85 °C | 288,530 / 0.57 | 337,302 / 0.58 | JAE DX07S016JA1R1500 (Digi-Key 2,383; Mouser 6,286 / 1.29; different footprint) |

Sourcing notes:

- **Two stocked sources today:** F1, D4, Q1/Q2, D_Z, D_bk, D2, J and the
  Murata inductor. **One stocked source:** D3, Q3, D_S, C_abs, U1 and the
  TPS26600 (55 pieces at Mouser). **None:** the TDK inductor. For the
  prototypes, fit the Murata inductor, or buy the TDK part from LCSC if it
  still has it.
- The TPS26600 and LM74800-Q1 are single-manufacturer parts, as the buck is.
- Cost change against the earlier chains, from the Mouser column: variant M
  about **+$5.3** (FETs +1.9, fuse +1.2, hybrid capacitor +0.9, TVS and VS
  parts +1.3); variant R about **+$2.5** (eFuse and TVS 2.70 against $0.16); USB-C
  receptacle about +$0.4 on both. ADR-0004's $10.95 and ADR-0005's $6.4 used
  LCSC prices, so the totals are not directly comparable.
- Removed: 0466002.NRHF, FDN86246, IRLML0100, TPSMB82A, SMBJ33CA-HE3, the
  10 kΩ VS resistor and 56 V SMA zener, the 100 µF wet electrolytic (M);
  0466.250, B5819W, SMBJ15A, the 4.7 µH inductor (R); TYPE-C-31-M-12 (both).

## What is superseded and what stands

**ADR-0004**

| Part of ADR-0004 | Status |
|---|---|
| Decision 1, architecture: LM74800-Q1 common source, cut-off at 38.5 V, TVS stack that does not conduct in test A or B, 100 nF 250 V at the connector, AEC-Q kept in the protection chain | **Stands** |
| Decision 1, parts: 0466002.NRHF, TPSMB82A + SMBJ33CA-HE3, FDN86246, IRLML0100, VS clamp 10 kΩ + 56 V | **Superseded** (M1, M2, M3) |
| Options table, row D: "the FETs only switch, so small commercial SOT-23 parts do" | **Superseded** (M2) |
| Decision 2, filter: choke, 2.2 µF / 2.2 µH / 2.2 µF, corner, attenuation | **Stands** |
| Decision 2, "100 µF 50 V electrolytic for damping and hold-up" | **Superseded**: hybrid capacitor at Q2's output and an R–C damper at the buck input (M2) |
| Decisions 3–6 (buck, 2.304 MHz clock, codec supply, cold-crank brownout with TPS3710 at 7.0 V) | **Stand**. The 2.2 µH inductor is confirmed for both variants (R2) |
| Decision 7: SENSE, HOLD, 30 s power-down, 0 = never, ≤ 7 µA off | **Stands** |
| Decision 7: USB-C VBUS diode-ORed into EN as a level | **Superseded**: edge-triggered (M4). "Stays awake while a USB host is connected" stands until the maintainer rules on open question 2 |
| Decision 8 (24 V) and Consequences | **Stand**, except "Variant R reuses the SMBJ33CA-HE3, the LM74700-Q1 or LM74800-Q1": R now uses the TPS26600 (R1) |

**ADR-0005**

| Part of ADR-0005 | Status |
|---|---|
| Decision 1 (power flows in only; USB-C sink; ring-2 exception) | **Stands**, except "no current back into the radio's pin (the B5819W and the TPS2121)": now the TPS26600 and the TPS2121 |
| Decision 2 (0.25 A fuse → B5819W → SMBJ15A → TPS2121; "TPS26600 is the upgrade path") | **Superseded** (R1). The TPS2121 on IN1 with priority above 9.0 V stands |
| Options table, "Current limit A" chosen over B | **Superseded**: B (TPS26600) is chosen |
| Decision 3 (USB-C sink, Rd, CC reading, no PD, ESD) | **Stands**, with the staged power-up and suspend budget added (R3), the VBUS TVS leakage limit, and the receptacle changed (M4) |
| Decision 4 (TPS2121), Decision 5 (ADR-0004 core, LDOs, brownout), Decisions 6–8 | **Stand** |
| Consequences: "Risks to verify: USB 2.0 pre-configuration and suspend limits" | **Closed on paper** by R3; the bench confirms |

**ADR-0006:** open question 4 (M from USB-C alone) is answered by M4, and
Decision 5's receptacle preference is settled as USB4105-GF-A. Nothing else in
ADR-0006 changes.

## Consequences

### Proposed requirement edits

For [`requirements.md`](../requirements/requirements.md), to be applied after
this ADR is accepted (not edited here).

| ID | Proposed change |
|---|---|
| REQ-PWR-001 | Add: an electronic current limit of at most 0.45 A; operation up to 15.9 V on the pin; no damage from a reversed lead, and no load on the radio's pin beyond leakage when reversed |
| REQ-PWR-002 | "Every variant" → "Variant R". Add: variant M's USB-C port carries data and wake only and draws no operating power from VBUS (subject to open question 1) |
| REQ-PWR-004 | Add: when the source advertises Default USB current, the device shall draw no more than 100 mA before it is configured and no more than 2.5 mA average in USB suspend |
| REQ-PWR-011 | Add: the protection controller's supply shall stay inside its operating range down to 4.5 V at the connector |
| REQ-PWR-015 | Add: for 500 pulses each, with no part outside its absolute maximum ratings and the regulator input at or below 36 V |
| REQ-PWR-016 | Add: also with a USB-C source connected that has not configured the device or has suspended it (subject to open question 2) |
| REQ-PWR-017 | Add: an input fuse rated for at least 125 V DC |
| REQ-PWR-018 | "while no USB host is connected" → "while no USB host has the device configured and active" (subject to open question 2) |
| REQ-ENV-001, -002 | No text change. Verification note: the USB-C receptacle is one −40 to +85 °C part on both variants |

`constraints.md` §3.1 and §3.3 need the matching REQ-PWR-002 wording. Both
research documents need their part lists and M §4, M §8 and R §1, R §4, R §9
brought into line; #105 lists that work.

### Bench tests for #115

1. **Cold crank on the LM74800-Q1 stage alone:** VS, HGATE − OUT and
   DGATE − A at 4.5 V and 6.5 V input, at −40 °C and 25 °C, with the BSS139
   follower; start-up at 9.0 V.
2. **Pulse 2a, level IV, 500 pulses, at 25 °C and −40 °C:** buck V_IN peak
   (expected ≤ 25 V), Q1 drain current and V_DS at turn-off, and whether Q1
   avalanches; repeat with the absorber removed to confirm the SMBJ36A
   survives as a backstop.
3. **Pulse 1, level IV, 500 pulses:** input clamp voltage and C − A
   (expected ≤ 60 V); fuse cold resistance before and after.
4. **Test A, both corners, and test B:** no conduction in the stack; VS
   (expected ≤ 60 V); Q3 temperature.
5. **Hybrid capacitor:** ESR at 100 kHz at −40 °C.
6. **Variant R input:** current limit value and auto-retry into a short; a
   reversed lead on a current-limited 13.8 V supply (no current beyond
   leakage); TPS2121 IN1 peak during a 0.5 kV surge and a hot plug.
7. **USB:** current before configuration (limit 100 mA), in suspend (limit
   2.5 mA) and configured, on a Default-current port; variant M's battery
   drain with a charger left on the USB-C port.
8. **Two-source check** for the parts marked single-source above.

### Schematic and layout issues

| Issue | Effect |
|---|---|
| #66 (ESP32-S3 module) | GPIOs for: VBUS level (both variants), hub SUSP_IND, oscillator enable, isolator and isolated-supply enable. All low or off at reset |
| #67 (audio) | Codec LDO enables under firmware control for the staged power-up. No part change |
| #68 (SERIAL, PTT) | None from this ADR |
| #69 (USB routing) | USB4105-GF-A footprint; VBUS TVS with ≤ 10 µA at 5.5 V; hub descriptors (bus-powered, 500 mA); OCS pins unconnected or pulled up; SUSP_IND routed; variant M VBUS edge-wake network |
| #70 (3.3 V core, clock) | 2.2 µH in the 2520 footprint on both variants; oscillator enable; MODE/SYNC low selects PFM in suspend |
| #71 (variant R input) | TPS26600 (package chosen by stock: VQFN-24 or HTSSOP-16), R(ILIM) 34.0 kΩ, cut-off divider for 17.5 V, SMBJ18CA at the input, ≥ 4.7 µF 50 V at its output. No fuse, no B5819W. The issue title's "fuse" is out of date |
| #72 (variant M input) | The chain in Decision 1 and the VS follower in M1; 10 nF inrush capacitor on HGATE; R–C damper at the buck input; R_G as two 0805 or 1206 resistors in series for the 126 V pulses; test points on VS, the absorber and Q1's gate |
| #73 (jack isolation) | Enable input on the isolated supply and a switched supply for the isolators' logic side |
| #76 (layout) | Q1/Q2 are 5 × 6 mm with drain pads carrying 54 A pulses: short, wide copper from the connector through F1 to Q1. The absorber (10.3 mm land, 10.5 mm tall) sits at Q2's drain with the SMBJ36A beside it, ahead of the choke; check its height against the enclosure (#85). F1 is 6.1 × 2.7 mm. Keep ≥ 0.5 mm clearance on every net ahead of Q1, including R_G, D_S and Q3's drain. Variant R: thermal pad of the TPS26600 to ground copper |

### Risks

- Everything in M2 depends on the absorber's ESR at −40 °C. The simulation
  allows three to four times the 20 °C value; the bench must confirm it.
- The simulation is a lumped model: no lead inductance on the generator side
  during conduction, linear FETs, and a two-value inductor. It is good for
  margins of 10 V, not 1 V.
- BSS139 and DN3135 threshold and R_DS(on) figures are from distributor data
  and the manufacturer's product page, not the datasheets.
- 150 V FETs at 125.5 V are at 84 % of rating; a 200 V part would add margin
  at higher R_DS(on) and cost if the bench shows ringing above 135 V.
- The eFuse's current-limit tolerance at 0.35 A is interpolated between the
  datasheet's 0.1 A and 1 A points.

### Open questions for the maintainer

1. **REQ-PWR-002:** accept option A (variant R only), or require variant M to
   run from USB-C (option B, about $1.2 and an ideal-diode stage)?
2. **Variant M with USB connected and the ignition off:** keep "stays awake
   while a USB host is connected" as decided on 2026-09-25, or power down when
   the host has not configured the device or has suspended it? The hardware in
   M4 allows either.
3. **Chargers on a Default-current port:** may the device draw up to 500 mA
   from a source that never enumerates, after a timeout, without BC 1.2
   detection?
4. **TPS26600 package** and whether a board-level fuse is wanted on variant R
   in addition to the eFuse (none is specified here).

## New references

Documents used here that are not in [`docs/references/`](../references/index.md)
yet. They are proposed for the manifest in the pull request for #105.

| Document | Used for |
|---|---|
| Littelfuse Fuseology Design Guide | Pulse-cycle allowance (22 / 29 / 38 / 48 %) |
| Littelfuse 452/454 series datasheet | 0452002: 125 V, 8.2 A²s |
| GCT USB4105 product specification | −40 to +85 °C, ratings |
| onsemi MMSZ52xxBT1G datasheet | MMSZ5262B: 48.45–53.55 V, leakage |
| Infineon BSS139 datasheet | Not opened; values (verify) |
| Microchip DN3135 datasheet | Not opened; values (verify) |
| Panasonic EEH-ZA series datasheet | Not opened; ESR and ratings from the manufacturer's product page |
| Murata DFE252012PD datasheet | Not opened; values from distributor data |
| STMicroelectronics BAT46 datasheet | Not opened |
| USB 2.0 specification and the suspend-current ECN | 100 mA and 2.5 mA limits; quoted from memory (verify) |
