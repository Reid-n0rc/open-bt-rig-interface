<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# ADR-0011: Power front-end revision: variant M transient chain and VS supply, variant R eFuse input, one 2.2 µH buck inductor, USB-C power on both variants, USB power limits

- **Status:** accepted (2026-12-23: the maintainer accepted the revision, including every item under "New in this revision", as written)
- **Date:** 2026-12-18
- **Issue:** #105 (tracking: #116)
- **Supersedes in part:** [ADR-0004](ADR-0004-power-automotive.md) and
  [ADR-0005](ADR-0005-power-radio-usbc.md); see
  [What is superseded](#what-is-superseded-and-what-stands).

## Maintainer decisions (2026-12-18)

The maintainer ruled on the first draft of this ADR in comments on PR #124 and
PR #125. The sections below are revised to match. The ADR stays **proposed**
until the maintainer has reviewed the design choices that follow from these
decisions ([next section](#new-in-this-revision-for-maintainer-review)).

| # | Decision | Section |
|---|---|---|
| 1 | Deviations 1 (51 V zener), 2 (hybrid absorber capacitor with an SMBJ36A backstop) and 3 (SMBJ18CA) are **accepted** | M1, M2, R1 |
| 2 | **Variant M runs from USB-C too.** REQ-PWR-002 applies to both variants | M4 |
| 3 | **Variant M, ignition off, USB host connected:** awake only while the host has configured the device and is using it; powered down when the host has not configured it or has suspended it. This replaces the 2026-09-25 decision "stays awake while a USB host is connected" | M4 |
| 4 | **BC 1.2 charger detection** is added. The device draws more than the unconfigured current only from a host that has configured it or from a detected charger | U1 |
| 5 | **Variant R gets a board-level fuse** ahead of the TPS26600 | R1 |
| 6 | **Radio USB VBUS** (ADR-0012, PR #125): capped at 150 mA by a TPS2553-1 and enabled only when the source can supply it | U2 |
| 7 | **No galvanic isolation on either variant.** The isolated supplies, isolators and transformers are gone; PTT stays through the PhotoMOS | Budgets in R3, U1, U2 |

## Maintainer review of the revision (2026-12-22)

- **PTT inhibit:** remove the TPS3710 7.0 V PTT inhibit (item 3 below).
  Brownout is covered by ADR-0012's 2.93 V supervisor and the watchdog.
- **`5V_RADIO` on USB-C power:** accept the 3.65–4.5 V range and document
  it. The radio USB port is guaranteed on vehicle or radio DC power only;
  bench-test on USB-C power in #115 (item 7).
- **M USB-C stage and BC 1.2:** accept the second TPS26600 eFuse and the
  BQ24392 detector, including 100 mA on chargers with open data pins
  (items 1 and 5). TPS26600 stock is a watch item.

## New in this revision (accepted 2026-12-23)

Design choices made here to carry out the decisions above. The maintainer did
not pick these; each needs a yes or a change before the ADR is accepted.

1. **Variant M's USB-C power stage is a second TPS26600 eFuse,** not an
   ideal-diode controller with a FET (M4). It joins the rail between the
   common-mode choke and the pi filter, with a 0.56 A limit, a 4.1 V
   undervoltage threshold and a soft start that keeps the plug-in current
   under 100 mA.
2. **With the ignition off, variant M runs from the USB source and takes
   nothing from the vehicle battery.** USB-C VBUS no longer wakes the vehicle
   path at all; the edge-triggered wake network of the first draft is deleted
   (M4).
3. **The TPS3710 7.0 V PTT inhibit of ADR-0004 Decision 6 is removed.** With
   it, variant M could not key PTT on USB power (4.3 V on the rail). The
   3.3 V supervisor of ADR-0012 covers brownout (M4).
4. **REQ-PWR-018's condition "configured and active" is proposed for both
   variants,** not only variant M (requirement table).
5. **BC 1.2 detector: TI BQ24392** in the D+/D− pair on both variants, read
   together with the CC advertisement and the hub's SUSP_IND. A source that is
   none of "configured host", "detected charger" or "CC at 1.5 A or 3.0 A"
   stays at 100 mA with no time-out, so the device does not start Bluetooth on
   it (U1).
6. **Variant R fuse: Littelfuse 0466.750NRHF** (0.75 A, 63 V). The eFuse
   limit rises from 0.35 A to **0.40 A** to carry the radio VBUS load (R1).
7. **`5V_RADIO` is a 5 V linear regulator fed from the input rail,** not a
   switching converter. On vehicle or radio DC it gives 5.0 V. On USB-C power
   it gives VBUS less 0.1–0.65 V, which is below the 4.75 V that ADR-0012
   assumed (U2).
8. **Radio VBUS enable rule** (U2), and the firmware rule that holds variant
   M's USB power stage off while the vehicle supplies the device and the USB
   host has not configured it (M4).

## Context

The pre-revision-A review (#116) raised four groups of findings against the
power decisions in ADR-0004 (variant M, vehicle 12 V) and ADR-0005 (variant R,
radio accessory DC or USB-C). Issue #105 lists them with proposed fixes. The
maintainer's direction (2026-12-18, comment on #105) is to adopt those fixes as
the decision, after checking each finding and each fix with numbers. A proposed
fix that the check shows to be wrong, unsafe or unsourceable stays visible and
is marked **Deviation**, with the evidence and its replacement. The maintainer
has since accepted the three deviations and added the decisions listed above.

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

**Maintainer decisions 2 and 3:** variant M runs from USB-C, and with the
ignition off it is awake only for a host that has configured it and is using
it.

**What the USB-C stage must do.**

| Need | Number |
|---|---|
| Block the vehicle rail from VBUS | The rail is 9–16 V in use, up to 38.5 V at the overvoltage cut-off, and the SMBJ36A backstop clamps at 58.1 V in a fault |
| Leave the buck synchronized from a low VBUS | 4.10 V at the buck input from 4.40 V at the receptacle: at most 0.30 V of drop at the full load |
| Limit the plug-in current | The rail carries the 100 µF absorber and about 10 µF more. USB allows the equivalent of 10 µF charged directly |
| Disconnect under firmware control | Needed for the rule below on unconfigured hosts |
| Small quiescent current from VBUS | It counts against the 2.5 mA suspend limit |

**Options.**

| Option | Result |
|---|---|
| Schottky diode (60 V) | 4.05 V from a 4.40 V VBUS, under 4.10 V; leaks into VBUS at 40 V and 85 °C. No |
| TPS2121 as on variant R | Its pins are rated 24 V absolute. No |
| [LM74700-Q1](../references/index.md#ti-lm74700-q1-ds) + 60 V N-FET | 20 mV drop, 80 µA. But the FET's body diode conducts whenever VBUS is above the rail: no soft start (the 100 µF charges through it at plug-in) and no way to switch it off. It needs a second switch in series. No |
| A second LM74800-Q1 with two FETs | Does everything; 413 µA typical, three parts, about $2.3 |
| **TPS26600** ([TPS2660](../references/index.md#ti-tps2660-ds)) | Back-to-back FETs with reverse-current blocking, soft start, current limit, shutdown input, 62 V rating, one part already on variant R. 150 mΩ, 300 µA. **Chosen** |

**Decision: USB-C power stage.**

```text
vehicle 12 V ─ F1 ─ TVS stack ─ Q1/Q2 ─┬─ choke ─┬─ pi filter ─ buck ─ 3.3 V
            (LM74800-Q1)       C_abs, D_bk        │
                                                  ├─ 5 V regulator ─ TPS2553-1 ─ radio USB VBUS (U2)
USB-C VBUS ─ ferrite ─ TPS26600 IN ── OUT ────────┘
             (TVS, BQ24392 on the VBUS side)
```

- **TPS26600, the same part as variant R's input** (R1). Settings:
  - R(ILIM) = 21.5 kΩ → 12 / 21.5 = **0.56 A** (about 0.50–0.61 A). The
    worst load is 0.42 A (U2), so the limit never acts in normal use; it
    bounds a fault.
  - Undervoltage threshold by divider: **4.1 V rising** (4.05–4.22 V),
    3.8 V falling. The pin must not be tied to RTN: that selects the internal
    14.9 V threshold.
  - Overvoltage cut-off by the same divider string: **6.5 V**.
  - C(dVdT) = 150 nF. The datasheet gives 23.9 V in 10 ms with 47 nF, so
    about 0.75 V/ms here: 115 µF × 0.75 V/ms = **86 mA** at plug-in, and the
    rail is up in about 6 ms.
  - SHDN to an open-drain GPIO (`USB_PWR_OFF`). The pin has an internal
    pull-up, so the stage is on when the MCU is unpowered or in reset.
  - MODE to RTN (current limiting with auto-retry). FLT to a GPIO.
- **Join point: between the common-mode choke and the pi filter.** The pi
  filter then also filters the USB-C cable. USB current does not flow through
  one winding of the choke, which would saturate it.
- **Voltage at the buck from USB.** 4.40 V at the receptacle, less 0.42 A ×
  (0.02 Ω ferrite and copper + 0.21 Ω eFuse at 85 °C + 0.06 Ω filter
  inductor) = 0.12 V: **4.28 V** against 4.10 V. With the eFuse at its 125 °C
  limit of 0.25 Ω: 4.26 V. The TPS26600 is specified from 4.2 V.
- **Both sources present.** The vehicle rail is higher, so the eFuse's
  reverse comparator (−10 mV, 1.5 µs at 100 mV overdrive) holds its FETs off
  and the vehicle supplies everything. The eFuse turns on again when VBUS is
  96 mV above the rail. VBUS then carries only the eFuse (0.30 mA), the
  detector (about 0.1 mA) and the dividers.
- **No back-feed into the USB host.** Off or reverse-blocked, the stage has
  two FETs back to back; OUT may sit at up to 60 V with IN at 0 V. The
  datasheet gives 11 µA into the OUT pin in that state and no current out of
  IN. A 47 kΩ bleed resistor on VBUS keeps any leakage from raising an
  unpowered VBUS (0.1 mA at 5 V in normal use). When the vehicle rail rises
  past VBUS, up to 15 mV / 0.15 Ω = 0.1 A can flow back for the 1.5 µs before
  the comparator acts; the VBUS capacitor takes it.
- **A shorted pass FET** in the eFuse would put the vehicle rail on VBUS.
  Nothing here covers that single fault; the VBUS TVS would fail short and
  the host port would then see a short. Accepted for revision A and listed
  under Risks.

**Decision: when variant M is awake, and from which source.**

The LM74800-Q1 enable is now ignition SENSE or firmware HOLD only. **VBUS is
removed from it,** as a level and as an edge: the USB source powers the device
directly, so nothing has to wake the vehicle path. This is how the 2026-12-18
decision and the wake are reconciled. An edge-triggered wake could not follow
a host that configures or resumes later, because that makes no new edge; a
device powered from VBUS sees the hub's state at all times.

| Vehicle input | USB-C source | Device state | Powered from |
|---|---|---|---|
| Ignition on | Any or none | Awake | Vehicle. The USB stage is reverse-blocked |
| Ignition off, or no vehicle supply | Host, configured and active (hub SUSP_IND asserted) | **Awake** | USB host, up to 500 mA |
| Ignition off | Host, not configured | **Powered down:** the staged state of R3, at most 79 mA, with Bluetooth, codec and radio VBUS off. After `POWER_DOWN_DELAY_S` the MCU goes to light sleep and wakes on SUSP_IND | USB host, within 100 mA |
| Ignition off | Host, suspended | **Powered down:** the suspend state of R3 | USB host, within 2.5 mA |
| Ignition off | Charger (U1) | Awake until REQ-PWR-018's delay ends, then asleep. With the delay set to 0 it stays awake | Charger |
| Ignition off | None | Off | Nothing. Vehicle drain ≤ 7 µA, as ADR-0004 |

- **The vehicle battery supplies nothing in any ignition-off row.** At
  ignition off the firmware ends the HOLD period as soon as the session
  allows; the rail falls from the vehicle voltage to VBUS and the eFuse takes
  over without a reset. Before releasing HOLD the firmware sheds the loads
  that the USB source does not allow (U1, U2).
- **Cold crank with an unconfigured host attached.** With the stage on, a
  crank dip below VBUS would pull the full load from a host that has granted
  100 mA. Rule: while the vehicle supplies the device and the USB source is a
  host that has not configured it or has suspended it, the firmware holds
  `USB_PWR_OFF` low. In that state a deep crank resets the device exactly as
  it would with nothing on the USB-C port. The hub and the detector do not
  depend on the stage, so configuration is still seen.
- **PTT on USB power: the TPS3710 is removed.** ADR-0004 Decision 6 holds PTT
  off below 7.0 V on the protected rail. On USB power the rail is 4.3 V, so
  PTT could never be keyed. ADR-0012 Decision 2 puts a 2.93 V supervisor
  (TLV803EA29) and a series FET in the PTT drive on both variants; that opens
  PTT in a brownout at any rail voltage, which is what the TPS3710's early
  warning was for. Variant M then behaves as variant R, which never had the
  TPS3710. The buck still holds 3.27 V down to 4.2 V of input, so the 6.5 V
  crank plateau does not reach the supervisor.

**Decision: USB-C receptacle for both variants: GCT USB4105-GF-A** (16-pin
USB 2.0, −40 to +85 °C, 5 A VBUS, 48 V, 20,000 cycles; GCT product
specification §4). This closes ADR-0006 Decision 5's preference for one
−40 to +85 °C part. Alternate: JAE DX07S016JA1R1500 (−40 to +85 °C, different
footprint).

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

**Decision (issue fix adopted, with one deviation; fuse added by maintainer
decision 5).** Radio DC input:

```text
radio DC ─ F2 0.75 A ─┬─ TPS26600 IN ── OUT ─┬─ TPS2121 IN1
                      D2 SMBJ18CA            C ≥ 4.7 µF 50 V
```

- **TI TPS26600** ([TPS2660](../references/index.md#ti-tps2660-ds)): 4.2–60 V,
  −60 V reverse polarity, reverse-current blocking, 150 mΩ, adjustable current
  limit and overvoltage cut-off, auto-retry. It replaces the B5819W and takes
  over current limiting from the 0.25 A fuse.
  - **Current limit:** R(ILIM) = 30.1 kΩ → 12 / 30.1 = **0.40 A**. The
    datasheet's accuracy is ±15 % at 0.1 A and ±5 % at 1 A, so about
    0.355–0.445 A here. The first draft had 0.35 A for a 0.193 A load; the
    load is now 0.143 A at 9 V without the isolated supply, plus up to
    0.150 A of radio VBUS (U2): 0.293 A, 17 % under the minimum limit. The
    maximum is 11 % under the K3's 0.5 A pin. MODE to RTN (current limiting
    with auto-retry).
  - **Overvoltage cut-off:** 17.5 V nominal (threshold 1.17–1.225 V, so
    17.0–18.2 V with 1 % resistors), 6 µs response.
  - **TPS2121 stress:** the fast-trip comparator (1.87 × 0.40 + 0.015 =
    0.76 A, 250 ns) stops a surge from charging the output capacitor freely.
    At the 0.40 A limit, 4.7 µF rises 0.51 V in the 6 µs cut-off delay, so
    IN1 stays under about **19 V** against 24 V.
  - Dissipation at 0.29 A: 13 mW. Quiescent current 300 µA.
- **D2 at the eFuse input**, 18 V stand-off: 13 % above 15.87 V; breakdown
  20.0–22.1 V (19.2 V at −20 °C, above the 18.2 V cut-off maximum); 29.2 V at
  20.5 A, half the eFuse's 62 V rating.

**Deviation 3: D2 is the bidirectional SMBJ18CA, not the SMBJ18A.** In
ADR-0005 the unidirectional TVS sat behind the Schottky. With the Schottky gone
the TVS is across the radio's pin. A unidirectional part conducts forward on a
reversed lead and loads the radio's accessory output (0.5–4 A, radio-dependent)
until something gives, which defeats the eFuse's −60 V protection. The
bidirectional part stands off −18 V and clamps a negative transient at −29 V.

**F2: Littelfuse 0466.750NRHF** (maintainer decision 5;
[466 series](../references/index.md#littelfuse-0466-ds)): 0.75 A, 63 V, 50 A
interrupting rating, fast-acting, 1206, 0.111 Ω, melting I²t 0.0276 A²s. It
sits ahead of D2 and the eFuse.

- **Purpose:** the backstop if the eFuse's pass FET or D2 fails short. The
  radios' pins can source 0.5–4 A.
- **Carries the load:** the eFuse limit is at most 0.445 A, 59 % of the
  rating. Littelfuse's 75 % rule leaves 0.56 A, and about 0.5 A after
  rerating for 60 °C (the curve is a graph and was not read **(verify)**).
  Drop at 0.29 A: 32 mV.
- **Does not open in normal events:** a hot plug into 1 µF ahead of the
  eFuse is ½CV²/R = 0.5 × 1 µF × (15.9 V)² / 0.3 Ω = 0.0004 A²s, 1.5 % of the
  melting I²t. An 8/20 µs surge of 12 A is about 0.002 A²s, 7 %. Littelfuse
  allows 22 % for 100,000 pulses.
- **Opens when it should:** within 5 s at 1.5 A (200 %).
- **Known behavior:** a supply held above D2's breakdown (20.0–22.1 V), for
  example 24 V, drives D2 into conduction and opens F2. The eFuse has already
  cut the load off at 18.2 V. F2 is soldered; replacing it is a repair.
- **Alternates on the same 1206 land:** Littelfuse 0437.750WR (63 V,
  0.064 A²s), Schurter 3413.0114.22 (63 V, 0.05 A²s). Both are slower, which
  is acceptable for a backstop.

The TPS2121 mux, its priority threshold and the USB-C power path are
unchanged. The BC 1.2 detector (U1) and the radio VBUS supply (U2) are added.

### R2. Buck inductor (finding 4d)

**Check.** The [LMR436x0-Q1](../references/index.md#ti-lmr436x0-q1-ds)
Table 8-2 gives **2.2 µH** for the fixed 3.3 V part at 2.2 MHz. At 2.304 MHz
the ripple is 0.22 A from 5 V, 0.50 A from 13.8 V and 0.53 A from 17.5 V; the
peak at a 0.40 A load is 0.67 A (0.83 A at 0.57 A; both loads include the
0.11 A isolated supply that maintainer decision 7 removes, so the real peaks
are lower). The 4.7 µH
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

**Decision (issue fix adopted; budget revised for maintainer decisions 4, 6
and 7).** The firmware stages the loads on VBUS power according to the source
class of [U1](#u1-usb-source-detection-and-current-levels). The table applies
to both variants; variant M reaches VBUS through the TPS26600 of M4, variant R
through the TPS2121.

| State | Loads on 3.3 V | Input current |
|---|---|---|
| **Before configuration** (hub SUSP_IND negated, no charger detected) | Hub unconfigured 45 mA max; ESP32-S3 at 40 MHz with the radio off 29 mA; clock 5 mA; other 5 mA; codec, ring-2 output, Bluetooth and radio VBUS off: **84 mA** | 0.28 W / 0.80 = 0.35 W: **73 mA at 4.75 V, 79 mA at 4.4 V** (limit 100 mA) |
| **Configured, wired mode, PTT keyed** | Module 110, hub 89, codec 17, other 15, ring 2 20, PTT 10: **261 mA** (R §6.2 less the 109 mA isolated supply) | 0.86 W / 0.88 = 0.98 W: **206 mA at 4.75 V, 222 mA at 4.4 V**; with radio VBUS at its 150 mA limit **356 mA and 372 mA** (limit 500 mA) |
| **Charger, worst Bluetooth case** (audio, radio USB host, PTT) | 258 mA average, 313 mA peak | 204 mA average, 247 mA peak at 4.75 V; 267 mA peak at 4.4 V; with radio VBUS at its limit **397 mA and 417 mA** peak |
| **Suspended** | Hub 0.43 mA typ (1.2 mA max, industrial); ESP32-S3 light sleep 0.24 mA; D+ pull-up 0.2 mA; LDOs 0.05 mA; oscillator stopped, buck in PFM | About 0.8 mA through the buck + TPS2121 or TPS26600 0.3 mA (0.4 max) + detector 0.1 mA + dividers and bleed 0.15 mA: **about 1.3 mA typical, 2.4 mA with maximum values** (limit 2.5 mA) |

Figures: [USB2422](../references/index.md#microchip-usb2422-ds) Table 5-1;
[ESP32-S3-MINI-1](../references/index.md#esp32s3-mini1-ds) Tables 6-6, 6-7;
TPS2121 §7.5; TPS2660 §7.5; BQ24392 §6.5.

Every configured or charger state fits 500 mA with at least 83 mA to spare, so
the device needs nothing above the Default USB current once it is configured.
The suspend figure has 0.1 mA of margin at maximum values; the bench decides
whether the hub must be held in a lower-power state.

Hardware this needs:

- An enable on the 18.432 MHz oscillator (or a switch on its supply), so the
  buck drops to PFM in suspend.
- The hub's SUSP_IND to an ESP32-S3 GPIO (also in ADR-0012).
- The 5 V regulator of U2 disabled in suspend and whenever radio VBUS is off.
- A VBUS TVS with at most 10 µA of leakage at 5.5 V. The SMF6.0A's leakage at
  5 V is not specified and can use the suspend margin **(verify the part in
  #69)**.
- The hub's descriptors: bus-powered, bMaxPower 500 mA, both downstream ports
  non-removable (#69).

**OCS pins.** OCS1_N and OCS2_N may stay unconnected: the internal pull-ups
hold them inactive. Tie them to 3.3 V through 10 kΩ if #69 prefers a defined
node. REQ-PWR-004's "report overcurrent to the host" is met by the protocol's
status report of an input droop and of a radio VBUS fault (the TPS2553-1's
fault output goes to a GPIO, ADR-0012), not by the hub's port-power logic.

## Both variants: USB source and radio VBUS

### U1. USB source detection and current levels

**Maintainer decision 4:** more than the unconfigured current only from a
configured host or a detected charger. The first draft's time-out ("treat a
source that never enumerates as a charger") is withdrawn.

**How to detect.**

| Option | Result |
|---|---|
| USB2422 hub | Its battery-charging support is for downstream ports: it makes a port look like a charger. It does not detect a charger upstream ([USB2422](../references/index.md#microchip-usb2422-ds) §3). No |
| ESP32-S3 USB PHY | No BC 1.2 detection circuit, and D+/D− go to the hub, not to the module. No |
| Discrete: analog switch, 0.6 V source, comparator on an ADC pin | Four or more parts in the Hi-Speed pair and firmware timing for BC 1.2. No |
| **Dedicated detector: TI BQ24392** | BC 1.2 data-contact, primary and secondary detection without firmware, in 130–600 ms; also recognizes Apple and TomTom divider chargers; Hi-Speed switch (920 MHz) that isolates the hub during detection; powered from VBUS; ±8 kV contact on the connector pins. **Chosen** |
| Diodes Inc. PI3USB9201, Analog Devices MAX14578E | Same function over I²C; they need a driver and the 3.3 V rail before they can report. Alternates only, on a different footprint |

**Decision.**

- **BQ24392** (AEC-Q100 version BQ24392QRSERQ1, −40 to +85 °C) between the
  receptacle's D+/D− and the hub's upstream port, on both variants.
  - GOOD_BAT to VBUS through 10 kΩ, so the data switches close by themselves
    after a host (SDP or CDP) is detected. Enumeration does not depend on
    firmware.
  - CHG_DET is a push-pull output at VBUS level: divide it to 3.3 V for the
    GPIO. CHG_AL_N and SW_OPEN are open-drain: pull up to 3.3 V.
  - Supply current 80 µA typical with GOOD_BAT high; it counts in the suspend
    budget (R3).
  - Its recommended VBUS range is 4.75–5.25 V and its tables are given for
    4.5–5.5 V; the detection threshold is 3.5 V. Operation at 4.40 V is a
    bench item.
  - Two 0 Ω positions (not fitted) can bridge the part, so a board without it
    still enumerates and falls back to the CC and SUSP_IND rows below.
- **The firmware reads three things:** the CC advertisement (ADR-0005
  Decision 3), CHG_DET, and the hub's SUSP_IND (asserted = configured and not
  suspended).

| Source class | How it is recognized | Current the device may draw | Device state |
|---|---|---|---|
| Type-C source at 1.5 A or 3.0 A | CC voltage | Up to 1.5 A; the device uses at most 0.42 A | Full operation |
| BC 1.2 charger: DCP, CDP, Apple or TomTom divider | CHG_DET high | Up to 1.5 A (BC 1.2); the device uses at most 0.42 A | Full operation |
| Host, configured and active | CHG_DET low, SUSP_IND asserted | **500 mA**; the device uses at most 0.37 A in wired mode | Full operation |
| Host, not yet configured | CHG_DET low, SUSP_IND negated, never configured since attach | **100 mA** | Staged state of R3 (79 mA) |
| Host, suspended | SUSP_IND negated after configuration | **2.5 mA** average | Suspend state of R3 |
| Anything else: no data contact, a non-compliant charger, a PS/2-style pull-up | CC Default, CHG_DET low, never configured | **100 mA**, with no time-out | Staged state. Bluetooth does not start; the status LED shows "source not recognized" |

A CDP is also a host. It counts as a charger from detection onward, so the
device does not wait for configuration on it.

Consequence: a power bank or charger that gives neither a BC 1.2 signature
nor a 1.5 A CC advertisement will not run the device. The likely case is an
old USB-A charger with open data pins.

### U2. Radio USB VBUS: supply and enable rule

**Maintainer decision 6** and ADR-0012 Decision 1: the radio USB-A port gets
VBUS through a TPS2553-1 limited to 110 / 130 / 150 mA, off at power-on.
ADR-0012 leaves the 5 V source and the budget to this ADR.

**Supply (`5V_RADIO`).**

| Option | Result |
|---|---|
| Pass USB-C VBUS through | Nothing on vehicle or radio DC power. No |
| Boost converter from 3.3 V | The small fixed-frequency 5 V parts considered switch at 3.5–3.8 MHz, inside the 80 m band; variable-frequency parts move through MF and HF. Against ADR-0004's rule for converters. Not searched further **(verify if this option is reopened)** |
| Second 2.304 MHz synchronized buck from the rail | Cannot make 5 V from a 4.4 V VBUS either; about $3 and an inductor for a 20 mA load |
| **5 V linear regulator from the input rail** | No switching. 5.0 V on vehicle or radio DC; on USB-C it passes VBUS less its dropout. Dissipation is the cost. **Chosen** |

- **TI TPS7B8250QDRVRQ1** (TPS7B82-Q1: 3–40 V input, 45 V transient,
  300 mA, 2.7 µA quiescent, enable pin, ±1.5 %, AEC-Q100; WSON-6,
  72.8 °C/W). Its input is the rail ahead of the pi filter: the join node on
  variant M, the TPS2121 output on variant R. Its enable is `RADIO_5V_EN`,
  pulled down.
- **Output.** On vehicle or radio DC: 4.93–5.08 V. On USB-C power the
  regulator is in dropout:

  | Load | Dropout (typ / max) | At the radio connector, from 4.40 V at the USB-C receptacle | From 4.75 V |
  |---|---|---|---|
  | 20 mA (a self-powered radio chip that senses VBUS) | 0.04 / 0.08 V | 4.2 V | 4.5 V |
  | 150 mA (the switch's limit) | 0.32 / 0.59 V | 3.9 / 3.65 V | 4.25 / 4.0 V |

  (Dropout interpolated from the datasheet's 100 mA and 200 mA rows; 0.1 V
  allowed for the path to the regulator and the TPS2553-1.) The CP2105 behind
  its divider needs 3.78 V at the connector (ADR-0012), met with 0.4 V to
  spare at sense-only loads. **ADR-0012 assumed 4.75–5.25 V in every mode; on
  USB-C power this design does not give that.** A radio chip that draws its
  supply from VBUS gets 3.65–4.5 V there.
- **Dissipation.** (V<sub>rail</sub> − 5 V) × I. At the expected 20 mA:
  0.18 W at 13.8 V, 13 °C of rise. The package allows (150 − 85) / 72.8 =
  0.89 W at 85 °C ambient: **101 mA at 13.8 V, 81 mA at 16 V** sustained on
  variant M; at variant R's 60 °C, 1.24 W, or 141 mA at 13.8 V. A radio that
  draws more than that for long trips the regulator's thermal shutdown
  (175 °C), which is safe but drops radio VBUS. The TO-252 version
  (TPS7B8250QKVURQ1, 31.1 °C/W) carries the full 150 mA to 19 V at 85 °C; it
  had no stock on 2026-12-19 and uses a different footprint. The rail never
  exceeds the 40 V rating in use (cut-off 38.5 V on M, 18.2 V on R).

**Budget per source,** with radio VBUS at its 150 mA limit (the regulator
passes that current one for one from the rail):

| Source | Device alone, worst case | With radio VBUS | Limit | Margin |
|---|---|---|---|---|
| USB host, configured | 222 mA wired, at 4.4 V | **372 mA** | 500 mA | 128 mA |
| BC 1.2 charger or CC at 1.5 A | 267 mA peak (Bluetooth), at 4.4 V | **417 mA** | 1.5 A from the source; 0.50 A minimum eFuse limit on variant M | 83 mA |
| USB host, not configured or suspended | 79 mA / 2.4 mA | **Not allowed** | 100 mA / 2.5 mA | — |
| Radio DC (variant R), 9 V | 143 mA peak | **293 mA** | 0.355 A (eFuse minimum, R1) | 62 mA |
| Radio DC, 13.8 V | 94 mA peak | **244 mA** | 0.355 A | 111 mA |
| Vehicle (variant M), 9 V | 0.21 A | **0.36 A** | 2 A fuse | — |
| Vehicle, 6.5 V crank plateau | 0.29 A | **0.44 A** | 2 A fuse | — |

The vehicle rows use ADR-0004's 0.57 A allocation at 3.3 V less the 0.11 A
isolated supply, at 80 % efficiency.

**Enable rule (firmware, #44 and ADR-0012).** `RADIO_5V_EN` and
`RADIO_VBUS_EN` are high only while **all** of these hold:

1. The PTT fail-safe conditions of ADR-0012 allow it (not in reset, no
   fail-safe event pending).
2. The device has a use for the radio USB port (radio USB host mode
   selected).
3. The present source is one of: the vehicle supply (variant M, ignition on);
   radio DC (variant R, TPS2121 status shows IN1); a Type-C source at 1.5 A or
   3.0 A; a BC 1.2 charger (CHG_DET high); a USB host that has the device
   configured and active (SUSP_IND asserted).

When condition 3 lapses (the host suspends or resets the bus, or the vehicle
or radio DC goes away and only an unconfigured host is left) the firmware
turns both off within 10 ms, before it sheds anything else. On a TPS2553-1
fault it turns them off and reports the fault; it retries at most once
without a command from the host.

## Options considered

| Topic | Option | Result |
|---|---|---|
| M VS supply | 1 kΩ resistor; NPN follower; **depletion-FET follower** | Depletion FET: 0.45 V drop, 5 mW in the zener |
| M pulse 2a | TVS clamp after Q2; linear surge stopper; **250 A FETs + low-ESR absorber + backstop TVS** | A TVS cannot fit the 40–42 V window; a surge stopper is no faster |
| M fuse | 0466002 (63 V, 0.23 A²s); 0437002 (63 V, 0.14 A²s); **0452002 (125 V, 8.2 A²s)** | 125 V rating is the reason; the I²t margin is a bonus |
| M C-to-A margin | Keep SMBJ33CA; **TPSMB91A + SMBJ26CA** | 59.5 V worst case against 70 V |
| M USB-C power | REQ-PWR-002 for R only; Schottky; LM74700-Q1 + FET; second LM74800-Q1; **TPS26600** | Maintainer: M runs from USB-C. The eFuse blocks, soft-starts, limits and can be shut off (M4) |
| M wake from USB | VBUS level on EN; VBUS edge on EN; **VBUS powers the device, EN is ignition or HOLD only** | No vehicle drain for any USB source (M4) |
| USB-C receptacle | TYPE-C-31-M-12 on R only; **one −40 to +85 °C part on both** | USB4105-GF-A |
| R input | Fuse + Schottky + SMBJ15A; TPS26600 + SMBJ18CA; **0.75 A fuse + TPS26600 + SMBJ18CA** | Electronic limit, 62 V rating; the fuse is a backstop only (R1) |
| Buck inductor | 4.7 µH; **2.2 µH** | Datasheet value; one part on both variants |
| USB limits | Ignore; USB PD; **staged power-up and suspend gating** | No added controller |
| Charger detection | Time-out; hub; discrete; I²C detector; **BQ24392** | Works before firmware runs (U1) |
| Radio 5 V | VBUS pass-through; boost; second buck; **linear regulator** | No new switching frequency (U2) |

## Decision

The decisions are M1–M4, R1–R3 and U1–U2 above. In short:

1. **Variant M protection chain:** F1 0452002.MRL (125 V) → C_in 100 nF 250 V
   and the TVS stack TPSMB91A + SMBJ26CA → Q1 and Q2 DMTH15H017SPSWQ
   (common source, LM74800-Q1, cut-off 38.5 V) → 100 µF 50 V hybrid capacitor
   with an SMBJ36A across it → common-mode choke → pi filter with an R–C
   damper → buck.
2. **LM74800-Q1 VS:** BSS139 source follower with a 51 V gate zener and a
   series Schottky, in place of 10 kΩ + 56 V.
3. **Variant M and USB-C:** a TPS26600 (0.56 A, 4.1 V undervoltage, soft
   start) feeds VBUS into the rail between the choke and the pi filter and
   blocks the vehicle rail from the host. The LM74800-Q1 enable is ignition
   or HOLD only. With the ignition off the device takes nothing from the
   vehicle; it is awake from USB power only for a configured, active host (or
   a charger, within REQ-PWR-018). The TPS3710 is removed.
4. **USB-C receptacle:** USB4105-GF-A on both variants.
5. **Variant R radio DC input:** 0466.750NRHF fuse → SMBJ18CA → TPS26600
   (0.40 A limit, 17.5 V cut-off) → TPS2121.
6. **Buck inductor:** 2.2 µH on both variants.
7. **USB power limits:** at most 100 mA before configuration and 2.5 mA in
   suspend; more only from a configured host, a BC 1.2 charger (BQ24392) or a
   Type-C source at 1.5 A or 3.0 A.
8. **Radio USB VBUS:** `5V_RADIO` from a TPS7B8250-Q1 linear regulator on the
   input rail, switched by ADR-0012's TPS2553-1; enabled by the rule in U2.
9. **No isolated-supply load** in any budget (maintainer decision 7).

Deviations from the fixes proposed in #105. **The maintainer accepted all
three on 2026-12-18.**

| # | Proposed in #105 | Decided here | Why |
|---|---|---|---|
| 1 | Pre-regulator "biased by the 56 V zener" | 51 V zener | A depletion follower sits up to 2.1–3.5 V above its gate: 66.2 V at 125 °C with 56 V, over the 65 V limit |
| 2 | "Downstream 36–40 V clamp after Q2" | Low-ESR absorber capacitor as the protection, SMBJ36A as a backstop | No TVS stands off 40 V and clamps under 42 V at 43–54 A |
| 3 | SMBJ18A | SMBJ18CA | A unidirectional TVS at the eFuse input conducts on a reversed lead |

Additions beyond the issue's list: the TPSMB91A + SMBJ26CA stack (M3), the
filter damper and inrush capacitor that follow from the absorber (M2), and
everything in [New in this revision](#new-in-this-revision-for-maintainer-review).

## Parts and sourcing

Checked live at Digi-Key and Mouser on 2026-12-18, and on 2026-12-19 for the
parts added in this revision (REQ-MFG-008). Digi-Key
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
| R U_ef, M U_usb | TI TPS26600RHFR (VQFN-24) | Commercial | 845 / 3.11 | 55 / 2.47 | TPS26600PWPR (HTSSOP-16; no stock at either, 26 weeks; different footprint) |
| R F2 | Littelfuse 0466.750NRHF | Commercial | 8,434 / 1.25 (qty 1) | 8,001 / 0.68 | Littelfuse 0437.750WR (2,611 / 2,880, 1.06); Schurter 3413.0114.22 (5,223 / 2,775, 0.59). Same 1206 land |
| U_bc (both) | TI BQ24392QRSERQ1 | AEC-Q100 | 5,732 / 1.57 (qty 1) | 5,579 / 1.02 | BQ24392RSER (commercial, same footprint: no stock at either, 5,389 due at Mouser 2027-01-14; 0.47 / 0.54). Different footprint, I²C: Diodes Inc. PI3USB9201ZTAEX (20,917 / 10,407; 0.81 / 0.70); Analog Devices MAX14578EETE+T (Digi-Key 1,225 / 2.89; not sold by Mouser in this region) |
| U_5v (both) | TI TPS7B8250QDRVRQ1 (WSON-6) | AEC-Q100 | 2,998 / 2.28 (qty 1) | 577 / 1.41 | TPS7B8250QWDRVRQ1 (wettable flank, same land; Digi-Key 2,879 / 1.85 qty 1). TPS7B8250QKVURQ1 (TO-252): no stock at either, 1,950 due at Mouser 2027-01-05 |
| U_vb (both) | TI TPS2553DBVR-1 (chosen in ADR-0012) | Commercial | 0 (26 weeks) / 0.61 | 240 / 0.73 | See ADR-0012 |
| R D2 | Littelfuse SMBJ18CA | Commercial | 178,816 / 0.57 (qty 1) | 85,753 / 0.23 | Bourns, Diodes Inc., Vishay SMBJ18CA (all stocked at Digi-Key) |
| L (both) | TDK TFM252012ALMA2R2MTAA | AEC-Q200 | 1 / 0.38 (20 weeks) | 0 / 0.39 | Murata DFE252012PD-2R2M=P2 (Digi-Key 9,320; Mouser 10,065 / 0.28) |
| J (both) | GCT USB4105-GF-A | −40 to +85 °C | 288,530 / 0.57 | 337,302 / 0.58 | JAE DX07S016JA1R1500 (Digi-Key 2,383; Mouser 6,286 / 1.29; different footprint) |

Sourcing notes:

- **Two stocked sources today:** F1, D4, Q1/Q2, D_Z, D_bk, D2, J, F2, U_bc,
  U_5v (577 at Mouser) and the Murata inductor. **One stocked source:** D3, Q3, D_S, C_abs, U1 and the
  TPS26600 (55 pieces at Mouser). **None:** the TDK inductor. For the
  prototypes, fit the Murata inductor, or buy the TDK part from LCSC if it
  still has it.
- The TPS26600 and LM74800-Q1 are single-manufacturer parts, as the buck is.
  So are the BQ24392 and the TPS7B82-Q1. The TPS26600 is now on both
  variants, one per board, with 845 and 55 pieces in stock: **buy it early.**
- An ideal-diode controller was checked as the alternative for M4:
  LM74700QDBVRQ1, Digi-Key 0 (26 weeks), Mouser 1,654 / 1.69.
- Cost change against the earlier chains, from the Mouser column: variant M
  about **+$5.3** (FETs +1.9, fuse +1.2, hybrid capacitor +0.9, TVS and VS
  parts +1.3); variant R about **+$2.5** (eFuse and TVS 2.70 against $0.16); USB-C
  receptacle about +$0.4 on both. **This revision adds** about **$4.9 to
  variant M** (second TPS26600 2.47, BQ24392 1.02, 5 V regulator 1.41, less
  the TPS3710) and about **$3.1 to variant R** (fuse 0.68, BQ24392 1.02,
  regulator 1.41). The TPS2553-1 (0.73) is counted in ADR-0012. Totals
  against the earlier chains: variant M about +$10.2, variant R about +$5.6. ADR-0004's $10.95 and ADR-0005's $6.4 used
  LCSC prices, so the totals are not directly comparable.
- Removed: 0466002.NRHF, FDN86246, IRLML0100, TPSMB82A, SMBJ33CA-HE3, the
  10 kΩ VS resistor and 56 V SMA zener, the 100 µF wet electrolytic, the TPS3710 and the
  VBUS-to-EN diode (M); 0466.250, B5819W, SMBJ15A, the 4.7 µH inductor (R); TYPE-C-31-M-12 (both).

## What is superseded and what stands

**ADR-0004**

| Part of ADR-0004 | Status |
|---|---|
| Decision 1, architecture: LM74800-Q1 common source, cut-off at 38.5 V, TVS stack that does not conduct in test A or B, 100 nF 250 V at the connector, AEC-Q kept in the protection chain | **Stands** |
| Decision 1, parts: 0466002.NRHF, TPSMB82A + SMBJ33CA-HE3, FDN86246, IRLML0100, VS clamp 10 kΩ + 56 V | **Superseded** (M1, M2, M3) |
| Options table, row D: "the FETs only switch, so small commercial SOT-23 parts do" | **Superseded** (M2) |
| Decision 2, filter: choke, 2.2 µF / 2.2 µH / 2.2 µF, corner, attenuation | **Stands** |
| Decision 2, "100 µF 50 V electrolytic for damping and hold-up" | **Superseded**: hybrid capacitor at Q2's output and an R–C damper at the buck input (M2) |
| Decisions 3–5 (buck, 2.304 MHz clock, codec supply) | **Stand**. The 2.2 µH inductor is confirmed for both variants (R2) |
| Decision 6: no buck-boost; brown out safely; ride-through figures | **Stands** |
| Decision 6: TPS3710 holds PTT off below 7.0 V on the protected rail | **Superseded** (M4): removed, so that variant M can key PTT on USB power. ADR-0012's 3.3 V supervisor covers brownout. For maintainer review |
| Decision 7: SENSE, HOLD, 30 s power-down, 0 = never, ≤ 7 µA off | **Stands** |
| Decision 7: USB-C VBUS diode-ORed into EN | **Superseded** (M4): VBUS is not connected to EN at all; it powers the device through the TPS26600 |
| Decision 7: "stays awake while a USB host is connected" | **Superseded** by maintainer decision 3 (M4): awake only for a configured, active host; never from the vehicle battery with the ignition off |
| The 0.57 A load allocation, where it includes 0.11 A for the isolated supply | **Superseded** by maintainer decision 7: 0.46 A, plus up to 0.15 A of radio VBUS at 5 V (U2) |
| Decision 8 (24 V) and Consequences | **Stand**, except "Variant R reuses the SMBJ33CA-HE3, the LM74700-Q1 or LM74800-Q1": R now uses the TPS26600 (R1) |

**ADR-0005**

| Part of ADR-0005 | Status |
|---|---|
| Decision 1 (power flows in only; USB-C sink; ring-2 exception) | **Stands**, except "no current back into the radio's pin (the B5819W and the TPS2121)": now the TPS26600 and the TPS2121; and except "Radio USB port: no VBUS", superseded by ADR-0012 Decision 1 and supplied as in U2 |
| Decision 2 (0.25 A fuse → B5819W → SMBJ15A → TPS2121; "TPS26600 is the upgrade path") | **Superseded** (R1): 0.75 A fuse → SMBJ18CA → TPS26600. The TPS2121 on IN1 with priority above 9.0 V stands |
| Options table, "Current limit A" chosen over B | **Superseded**: B (TPS26600) is chosen |
| Decision 3 (USB-C sink, Rd, CC reading, no PD, ESD) | **Stands**, with the staged power-up and suspend budget added (R3), BC 1.2 detection added (U1), the VBUS TVS leakage limit, and the receptacle changed (M4) |
| Decision 4 (TPS2121), Decision 5 (ADR-0004 core, LDOs, brownout), Decisions 6–8 | **Stand**, with the 5 V regulator for radio VBUS added (U2). Budget figures that include the 109 mA isolated supply are replaced by R3 and U2. For variant R, "stays awake while a USB host is connected" stands unless the maintainer accepts the REQ-PWR-018 wording below for both variants |
| Consequences: "Risks to verify: USB 2.0 pre-configuration and suspend limits" | **Closed on paper** by R3; the bench confirms |

**ADR-0006:** open question 4 (M from USB-C alone) is answered by maintainer
decision 2 and M4: it does, through its own TPS26600. Also,
Decision 5's receptacle preference is settled as USB4105-GF-A. Nothing else in
ADR-0006 changes.

## Consequences

### Proposed requirement edits

For [`requirements.md`](../requirements/requirements.md), to be applied after
this ADR is accepted (not edited here).

| ID | Proposed change |
|---|---|
| REQ-PWR-001 | Add: an electronic current limit of at most 0.45 A, with a board-level fuse ahead of it; operation up to 15.9 V on the pin; no damage from a reversed lead, and no load on the radio's pin beyond leakage when reversed |
| REQ-PWR-002 | **No change to "Every variant"** (maintainer decision 2). Add: on variant M the vehicle supply shall never feed current into the USB-C port, and the two sources may be present together |
| REQ-PWR-003 | Budget: remove the isolated-supply load; add the radio VBUS load (at most 150 mA at 5 V) |
| REQ-PWR-004 | Add: the device shall draw no more than 100 mA before it is configured and no more than 2.5 mA average in USB suspend. It shall draw more than 100 mA only from a host that has configured it, from a charging port detected per BC 1.2, or from a source that advertises 1.5 A or 3.0 A on CC. Overcurrent on the radio USB port shall be reported to the host |
| REQ-PWR-011 | Add: the protection controller's supply shall stay inside its operating range down to 4.5 V at the connector |
| REQ-PWR-015 | Add: for 500 pulses each, with no part outside its absolute maximum ratings and the regulator input at or below 36 V |
| REQ-PWR-016 | Reword: "Variant M shall draw less than 1 mA from the vehicle supply when off, and power down automatically when the ignition is off. With the ignition off it shall draw no operating current from the vehicle supply, whether or not a USB source is connected." (maintainer decision 3) |
| REQ-PWR-017 | Add: an input fuse rated for at least 125 V DC |
| REQ-PWR-018 | "The delay shall run only while no USB host is connected on USB-C; the device stays awake in wired mode" → "The delay shall run only while no USB host has the device configured and active. A host that has not configured the device, or has suspended it, does not keep it awake." Add: "On variant M with the ignition off, the device runs from the USB source only." Maintainer decision 3 names variant M; the wording is proposed for both variants |
| REQ-RIF-011 (ADR-0012's rewrite) | Add: firmware shall enable radio VBUS only on vehicle or radio DC power, on a charger, or on a USB host that has configured the device |
| REQ-ENV-001, -002 | No text change. Verification note: the USB-C receptacle is one −40 to +85 °C part on both variants |

`constraints.md` §3.2 and §3.4 need the matching wording for REQ-PWR-016 and
the budget. Both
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
6. **Variant R input:** F2 cold resistance before and after 100 hot plugs;
   current limit value and auto-retry into a short; a
   reversed lead on a current-limited 13.8 V supply (no current beyond
   leakage); TPS2121 IN1 peak during a 0.5 kV surge and a hot plug.
7. **USB limits, both variants:** current before configuration (limit
   100 mA), in suspend (limit 2.5 mA) and configured, on a Default-current
   port; plug-in current peak (expected under 100 mA on variant M).
8. **Charger detection:** CHG_DET and the device state on an SDP, a CDP, a
   DCP, an Apple-divider charger, a charger with open data pins, and a
   Type-C charger at 1.5 A and 3.0 A; detection with VBUS at 4.40 V;
   Hi-Speed eye or enumeration through the BQ24392.
9. **Variant M source hand-over:** ignition off with a configured host (no
   reset, rail and 3.3 V dip recorded); ignition on with USB power present;
   reverse current into VBUS during both; VBUS pin voltage with 16 V and
   37 V on the rail and nothing on the USB-C port; vehicle current with the
   ignition off and each kind of USB source attached (limit 1 mA, expected
   under 10 µA).
10. **Variant M on USB alone:** buck input voltage and clock lock at 4.40 V
    with the full load; PTT keying; cold crank to 4.5 V with an unconfigured
    host attached (no current from the host above 100 mA).
11. **Radio VBUS:** voltage at the radio connector at 20 mA and at the limit,
    on each source; regulator temperature at 100 mA from 16 V; behavior of
    the radios in #115's list at 4.2 V.
12. **Two-source check** for the parts marked single-source above.

### Schematic and layout issues

| Issue | Effect |
|---|---|
| #66 (ESP32-S3 module) | GPIOs for: VBUS level, hub SUSP_IND, CHG_DET (divided), CHG_AL_N, oscillator enable, `RADIO_5V_EN`, `RADIO_VBUS_EN` and its fault (ADR-0012), TPS2121 status (R), `USB_PWR_OFF` (open-drain) and the eFuse FLT (M). All outputs low or off at reset; none on a strapping pin |
| #67 (audio) | Codec LDO enables under firmware control for the staged power-up. No part change |
| #68 (SERIAL, PTT) | None from this ADR |
| #69 (USB routing) | USB4105-GF-A footprint; VBUS TVS with ≤ 10 µA at 5.5 V; hub descriptors (bus-powered, 500 mA); OCS pins unconnected or pulled up; SUSP_IND routed; BQ24392 in the D+/D− pair next to the receptacle, with two unfitted 0 Ω bridge positions; 47 kΩ VBUS bleed; TPS7B8250 and TPS2553-1 for the radio port. No VBUS wake network |
| #70 (3.3 V core, clock) | 2.2 µH in the 2520 footprint on both variants; oscillator enable; MODE/SYNC low selects PFM in suspend |
| #71 (variant R input) | TPS26600 (package chosen by stock: VQFN-24 or HTSSOP-16), R(ILIM) 30.1 kΩ, cut-off divider for 17.5 V, F2 0466.750NRHF then SMBJ18CA at the input, ≥ 4.7 µF 50 V at its output. No B5819W |
| #72 (variant M input) | The chain in Decision 1 and the VS follower in M1; 10 nF inrush capacitor on HGATE; R–C damper at the buck input; R_G as two 0805 or 1206 resistors in series for the 126 V pulses; test points on VS, the absorber and Q1's gate. USB-C stage: TPS26600 with R(ILIM) 21.5 kΩ, a three-resistor string for 4.1 V undervoltage and 6.5 V cut-off, C(dVdT) 150 nF, output to the node between the choke and the pi filter. EN is ignition or HOLD only. No TPS3710 |
| #73 (jack isolation) | Nothing from this ADR: no isolation (maintainer decision 7; ADR-0012 follows) |
| #76 (layout) | Q1/Q2 are 5 × 6 mm with drain pads carrying 54 A pulses: short, wide copper from the connector through F1 to Q1. The absorber (10.3 mm land, 10.5 mm tall) sits at Q2's drain with the SMBJ36A beside it, ahead of the choke; check its height against the enclosure (#85). F1 is 6.1 × 2.7 mm. Keep ≥ 0.5 mm clearance on every net ahead of Q1, including R_G, D_S and Q3's drain. Thermal pad of each TPS26600 to ground copper (RTN). The TPS7B8250's pad needs copper: it can dissipate 0.9 W. Keep the BQ24392 within a few millimetres of the receptacle and the D+/D− pair at 90 Ω through it |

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
- The eFuse's current-limit tolerance at 0.40 A and 0.56 A is interpolated
  between the datasheet's 0.1 A and 1 A points.
- **Single fault on variant M:** a shorted pass FET in the USB-C eFuse puts
  the vehicle rail on the host's VBUS. A second blocking stage would cover
  it; none is fitted.
- The TPS26600 on VBUS works 0.2 V above its 4.2 V minimum at the lowest
  legal VBUS. The buck input margin to the 4.10 V synchronization limit is
  0.16–0.18 V on paper.
- The suspend current has 0.1 mA of margin at maximum values.
- The BQ24392 is used 0.1–0.35 V below its recommended VBUS range at the
  lowest legal VBUS, and sits in the Hi-Speed pair.
- Radio VBUS on USB-C power is 3.65–4.5 V, not 5 V. Radios that power a chip
  from VBUS may not attach in that mode.
- The 5 V regulator in the WSON package cannot dissipate a sustained
  110–150 mA load from 13.8 V and above at 85 °C; it shuts down thermally.
- The dV/dt capacitor value is scaled from one datasheet point (47 nF).

### Open items

1. **The eight items in
   [New in this revision](#new-in-this-revision-for-maintainer-review)** need
   the maintainer's review before this ADR is accepted.
2. **ADR-0012 (PR #125) and `5V_RADIO`:** that ADR assumes 4.75–5.25 V in
   every mode and names an isolated fitting. Its interface section needs to
   take U2's figures (5.0 V on vehicle or radio DC; VBUS less dropout on
   USB-C), or ask for a different supply.
3. **TPS26600 stock** (845 and 55) for two variants, and which package.
4. **A second source for F1** (125 V, 2 A, time-lag) is still to be found.
5. **USB figures quoted from memory:** the 100 mA and 2.5 mA limits (USB 2.0)
   and the 1.5 A charging-port current (BC 1.2). The specifications are not
   in the reference library **(verify)**.
6. **REQ-PWR-018 on variant R:** apply "configured and active" there too, or
   keep "stays awake while a USB host is connected"?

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
| USB Battery Charging Specification 1.2 | Port types and the 1.5 A level; quoted from memory (verify) |
| TI BQ24392 datasheet (SLIS146G) | Detection table, timing, supply range and current |
| TI TPS7B82-Q1 datasheet | Dropout, quiescent current, thermal resistance, 40 V input |
| Littelfuse 437 series and Schurter USF 1206 datasheets | Not opened; alternates for F2, values from distributor data |
| onsemi NCV4274C datasheet | Opened to compare a TO-252 regulator without an enable pin (125–250 µA quiescent at 1 mA load); not used |
