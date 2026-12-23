<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# ADR-0016: Revision A schematic-freeze review decisions

- **Status:** proposed
- **Date:** 2026-12-21
- **Issue:** #165 (review #75, PR #163; schematics #158)
- **Supersedes:** the parts of [ADR-0011](ADR-0011-power-revision.md), [ADR-0012](ADR-0012-safety-isolation-audio-radio-usb.md), [ADR-0003](ADR-0003-radio-interface-circuits.md) and [ADR-0004](ADR-0004-power-automotive.md) named in each decision below. Everything else in those ADRs stands.

## Context

Pass 1 of the revision A design review ([`docs/reviews/revA-design-review.md`](../reviews/revA-design-review.md)) produced 66 findings. Thirteen of them would change an accepted ADR or a requirement, so they waited for the maintainer. The maintainer decided them on 2026-12-21. This ADR records each decision with its reason. Accepted ADRs aren't edited ([README](README.md)), so this record supersedes the parts it names. The finding IDs refer to the review's detailed reports in `docs/reviews/revA-pass1/`.

## Options considered

Each finding's options are in its review report. The table gives the option chosen and the main alternative rejected.

| Finding | Chosen | Main alternative rejected |
|---|---|---|
| PTT-01 / PTT-12 | Lower REQ-RIF-003 to the circuit's worst case | Add a ≈ 3.9 V LDO for the ring-2 stage (adds parts; the 3.7 V open-circuit output can exceed a 3.3 V device's absolute maximum) |
| PTT-03 | Remove the dead-man footprints | AC-coupled redesign (new circuit before layout; the doubler variant would key PTT from a static level) |
| PTT-09 | GPIO6 reads back the real PTT drive | Leave it unused |
| PTT-13 | Align fcc.md §1.6 with ADR-0012's accepted GPIO4 choice | Move PTT_REQ to another pin (no free glitch-free pin; GPIO4's glitch is in the safe direction) |
| A4-01 | Keep R205 330 Ω anti-surge + BAT54S clamp | Revert to 47 Ω (no protection against a swapped cable) |
| A4-02 | Correct the wording; keep the 0 Ω compensation link | Leave the claim as written (it's wrong for real radio source impedances) |
| P2-01 | Correct the M2 timing; no circuit change | Sense OV from a faster node (limited by the 70 V VSNS rating) |
| P2-04 | Keyed project harness and installation order | PTC in the return (drop in the ground path); accept unanalysed |
| P2-10 | §6.3 exception for hybrid/electrolytic capacitors | 63–100 V parts (larger case, not needed by the damper) |
| U3-02 | Port 1 removable, port 2 non-removable | Keep ADR-0011 R3 (misdescribes an external receptacle) |
| U3-12 / U3-13 | Mitigate at the source now | Document and measure only |

## Decision

### D1. Ring-2 output voltage (PTT-01, PTT-12; supersedes ADR-0012 "Open after" item 2)

REQ-RIF-003's ring-2 output becomes "**≥ 2.0 V at 10 mA at 25 °C, ≥ 1.9 V over −40…85 °C**, current-limited to about 20 mA, short-circuit protected". The circuit stays: +3V3, limiter, PhotoMOS, PTC. D310 becomes a lower-VF Schottky (Diodes B0530WS, ≤ 0.36 V at 100 mA) to recover margin. With it, the stacked worst case is 2.07–2.2 V at 25 °C and about 1.97 V at −40 °C; the typical value is about 2.6 V.
- **Why:** the worst case is 2.0–2.2 V at 10 mA, set by the limiter, the diode, the PhotoMOS and the PTC. Reaching 3.3 V would need a raised supply, whose open-circuit voltage (about 3.7 V) can exceed a 3.3 V cable device's absolute maximum.
- **Effect:** cable devices that need a full 3.3 V supply aren't supported, and the user guide says so. LVTTL inputs (VIH 2.0 V) work at room temperature, with little margin at the worst case; in the cold they may not.
- **Fault current:** PTT-12 (fault current from a stiff −15 V source) is unchanged by this decision. It stays a bench item: check the PTC trip time against the PhotoMOS 100 ms peak rating.

### D2. Dead-man stage removed (PTT-03; supersedes ADR-0012's reserved dead-man footprints, maintainer decision 4)

The reserved charge-pump footprints are removed. As drawn, they couldn't reach the gate's VIH, and the only fix that could (a doubler referenced to +3V3) would key PTT from a static PTT_REQ, defeating its purpose. The PTT fail-safe rests, as ADR-0012 accepted, on:
- the supervisor holding the AND gate low in reset;
- the gate and PhotoMOS;
- firmware rules (#161, PTT-14).

A real dead-man timer, if wanted, is a revision B item.

### D3. GPIO6 reads back the PTT drive (PTT-09; supersedes ADR-0012's PTT_EN_SENSE use)

GPIO6 (net `PTT_LED_SENSE`, was `PTT_EN_SENSE`) reads the PhotoMOS LED anode through R302 47 kΩ, using the ADC (ADC1_CH5). With the TPS3710 removed (ADR-0011 M4), the old PTT_EN sense always read high. The readback has three levels:

| Level | Meaning |
|---|---|
| ≈ 0 V | gate output low (PTT off) |
| 1.2–1.6 V | LED conducting (PTT on) |
| ≈ 3.3 V | gate high but Q301 off, or LED open (a fault) |

Fail-safe properties:
- The node stays between 0 V and +3V3 in every state. The gate and the ESP32 share +3V3, so nothing back-powers the module.
- If firmware wrongly drives GPIO6 high, at most about 55 µA reaches the LED. That is well under the PhotoMOS's 0.4 mA guaranteed turn-off current, so it can't key the radio.

### D4. fcc.md §1.6 project rule (PTT-13)

The rule becomes: "don't connect PTT, relay or mode-switch drive signals to strapping pins, or to pins whose power-up glitch goes toward the active level (for an active-high drive, a high-level glitch)." GPIO4 has a 60 µs low-level glitch, which is the safe direction for the active-high PTT_REQ. The old wording forbade any glitch, so the two documents disagreed.

### D5. TX audio output protection (A4-01; amends ADR-0012 D8)

R205 is 330 Ω 1 % anti-surge (was 47 Ω), and a BAT54S clamps AUD_TX_HPL to GND and AUD_AVDD_3V0.
- **Why:** a swapped cable or a radio-side fault could otherwise drive current into the codec's output pins.
- **Levels:** full scale is 1.29 Vpp into 600 Ω and 1.94 Vpp into 10 kΩ. That still meets every documented radio input; the largest need is 1.0 Vpp.
- **Residual:** a sustained ±15 V source can push up to about 45 mA through the clamp into the 3.0 V analog rail. That's a bench item. The maintainer chose no rail shunt.

### D6. RX ground-sense wording (A4-02; amends ADR-0012 D9, D10 and bench item 7)

The pseudo-differential input's rejection is limited by the radio's own source impedance, not by the 1 % resistor matching. It is about 11–16 dB for 4.7–10 kΩ sources, not the figure D9 implies.
- The fitted 0 Ω link R215 in the sense leg may be changed to the radio's source impedance to balance the legs.
- Bench item 7 tests with a 10 kΩ source.

### D7. Variant M turn-off timing (P2-01; corrects ADR-0011 M2)

The OV cut-off is too slow to trip during ISO 7637-2 pulse 2a (50 µs): VS is filtered by C703 behind Q703.
- The absorber takes the whole pulse. The worst-case buck input peak is 29.9 V (37 µF / 120 mΩ case), against the 36 V operating limit, not ADR-0011's 25.4 V.
- Q701 no longer avalanches, which helps it.
- No circuit change. Bench test 2 records HGATE and VS and expects HGATE to stay on during pulse 2a.

### D8. Reversed supply lead with radio cables connected (P2-04; adds to ADR-0011 M3 Risks)

A reversed lead with the radio cables connected drives current through the board ground and the cable grounds, where there is no fuse. Revision A handles this by:
- a **keyed, project-supplied DC harness**;
- an **installation instruction to connect power before the radio cables**, in the user guide and on the label near the DC connector if space allows.

There is no circuit change. REQ-PWR-013's bench test is unchanged; the installed case is covered by the harness.

### D9. Hybrid capacitor rating exception (P2-10; amends `pcb-fabrication.md` §6.3)

Electrolytic and hybrid-polymer capacitors after the variant M protection may be rated below the 2× rule if:
- their rating is at least 1.25 × the cut-off maximum;
- their surge rating is at least the backstop clamp voltage at its test current, or the gap is named.

C706 and C709 (50 V, surge 57.5 V) meet it. The 2× rule exists for MLCC DC-bias loss, which these parts don't have.

### D10. USB port removability (U3-02; supersedes ADR-0011 R3's "both downstream ports non-removable")

Hub port 1 (the external USB-A receptacle J904) is declared removable, and port 2 (the ESP32-S3) non-removable. This is USB2422 register 09h (NRD) = 04h (bit 2 = port 2, datasheet §4.4.10), per USB 2.0 §11.23.2.1. Firmware loads it with the hub table (#161, U3-06). The strap fallback (no SMBus configuration) can't mark port 2 alone, so it falls back to both ports removable: NON_REM = 00, with R424 not fitted.

### D11. Clock harmonics in 1.25 m and 70 cm (U3-12, U3-13; adds to the ADR-0003 and ADR-0004 band notes)

The band notes gain these lines:
- 223.488 MHz (97 × 2.304 MHz; 1.25 m, 12 kHz below the 223.500 MHz calling frequency);
- 432.000 MHz (24 MHz × 18 and 12 MHz × 36; the 70 cm weak-signal and EME segment);
- 420.000 and 444.000 MHz (70 cm);
- 1296.000 MHz (23 cm).

A frequency change can't remove them: a comb spaced 2.304 MHz lands in every band wider than 2.304 MHz, and the USB2422 needs 24 MHz. The maintainer chose to **mitigate at the source now**, before layout:

1. **Edge-rate control on the 2.304 MHz branches.** Both RC filters are fitted:
   - CLK_SYNC: R504 330 Ω with C515 33 pF C0G (τ ≈ 12 ns, rise ≈ 26 ns). The LMR43620 SYNC input needs pulses ≥ 100 ns, which this meets.
   - CLK_MCLK: R505 100 Ω with C516 33 pF (rise ≈ 7 ns). It adds under 30 ps of jitter at the codec's MCLK.
   - Calculated extra attenuation of the comb (trapezoid envelope; real levels need the bench):
     - CLK_SYNC: about −24 dB at 223.5 MHz, −21 dB at 145 MHz and −30 dB at 432 MHz;
     - CLK_MCLK: about −10 to −19 dB at the same frequencies.
2. **Shield SH501 over the buck power stage and the clock tree**, fitted.
   - Parts: a solder-down frame with a snap-on cover, Masach MS206-10F + MS206-10C (alternate Würth 3670206 + 3671206 on the same land).
   - Inside height ≤ 2.7 mm.
   - Estimated 15–30 dB on direct radiation. The cover can be removed for the #115 comparison.
3. **CLK_MCLK leaves the can on L3: an exception to ADR-0013 §3.** That rule keeps `CRIT_CLK` on L1, but the frame is a sealed ring on L1. After C516, CLK_MCLK drops to L3 with a GND via beside each transition, passes under the frame, and returns to L1 at the codec. This applies to this net only.
4. **Hub crystal.** R437, a 0 Ω link, sits in the USB2422 XTAL drive (pin 21). The bench may fit 47–100 Ω, but only if a negative-resistance test keeps ≥ 200 Ω margin. Layout puts a guard ring around the crystal.
5. **USB common-mode choke FL401 at J904, fitted:** Würth 744231091 (alternate Murata DLW21SN900SQ2L), rated for USB 2.0 high speed. Common-mode impedance is about 200 Ω at 432 MHz, and the differential loss is under 15 Ω at 240 MHz. It sits between the ESD diode at the connector and the radio VBUS/data switch. A shield can't go over the hub, because the `CRIT_USB` pairs must stay on L1 without vias, so the 12/24 MHz harmonics would otherwise leave on the radio's USB cable. The choke bears on the still unverified HS eye margin (review U3-10), so #115 checks enumeration and the eye with it fitted.
6. **Layout rules for #76** (on the `core_clock` and `usb` sheets):
   - clock nets on L1 over unbroken L2 ground, except item 3;
   - stitching vias ≤ 3 mm apart beside the shield ring;
   - RC parts at the driver;
   - the crystal guard ring.

The emitted level is measured on the bench (#115) at each of these frequencies.

## Consequences

- **Requirement:** REQ-RIF-003 changes (D1).
- **Guides:** `fcc.md` §1.6 (D4) and `pcb-fabrication.md` §6.3 (D9) change in the same PR as this ADR.
- **Schematics:** the changes are in #158: D1's diode, D2, D3, D5, D6's link, D10's note and D11's parts.
- **Firmware:** the items are in #161, including the D3 readback and the D10 NRD value.
- **Pending ADRs:** ADR-0011 and ADR-0012 (#154, #153) are merged as written. This ADR supersedes the parts named above, so a reader of those ADRs must read this one too. Their "Superseded in part by" line is added when this ADR is accepted.
- **Risks to verify on the bench:**
  - PTT-12 fault current (D1);
  - the A4-01 back-powering case (D5);
  - pulse 2a with HGATE on (D7);
  - the emission level at the D11 frequencies.
