<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-NC-SA-4.0
-->

# Interface board revision A: BOM notes

## Method

- **Data:** Digi-Key and Mouser listings, retrieved 2026-12-21. Prices are in USD, without tariffs, shipping or reel fees. Each part number was looked up by its exact manufacturer part number at both distributors. The alternate in the BOM's Alt-MPN column was also checked at one or both.
- **Lines:** the BOM has 165 schematic lines; 3 of them are copper only (net ties, test pads). The tables add one purchased line with no schematic symbol, the SH501 shield cover (MS206-10C).² The tables below list every line fitted in a variant, meaning a quantity above 0. Lines fitted in neither variant (DNP options) are in the BOM but not in these tables.
- **Columns:**
  - **Refs, Qty, Value:** as in the schematic BOM. Qty is per board for the variant.
  - **DK / MO stock:** units in stock at Digi-Key (DK) and Mouser (MO) on the retrieval date. 0 means listed with none in stock.
  - **@10 / @100:** unit price when buying 10 or 100 pieces. Digi-Key uses cut tape, or the lowest-minimum packaging. "(MOQ n)" means the distributor sells only n or more, at that price. "—" means not listed or no price.
  - **Lifecycle:** the manufacturer status as each distributor gives it. "Active" at Mouser means listed with no lifecycle flag. "New Product" is Mouser's flag for recently released parts.
  - **RoHS / REACH SVHC:** compliance as Digi-Key gives it (Mouser where Digi-Key gives none). "not given" means neither distributor states it.
  - **Temperature:** operating range from Digi-Key's parameters. Values marked ¹ are the series or dielectric-class rating, not a per-part listing.
  - **Alternate (status):** the documented alternate and where it was found Active. Stock is noted where it is 0 or low.
- **Not covered:** LCSC and JLCPCB assembly availability (basic or extended part). Assembly house and part classes are chosen at fabrication (#78); check this then.
- **Source of the line list:** `kicad-cli sch export bom --variant R` and `--variant M` of the schematics in PR #158, after the design-review fix round (#75 pass 1) and the maintainer's decisions (ADR-0016).

## Single-source and lifecycle risks

Every primary is Active (or "New Product") at the distributors that list it. No fitted primary is Obsolete, NRND or Last Time Buy. The lines below have one source, or no stock, on 2026-12-21.

**Single maker by design (documented exceptions):**
- **LMR43620MC3RPERQ1** (U501, 3.3 V buck): **no stock at either distributor.**
  - Digi-Key sells only full 3,000-piece reels; Mouser has stock on order.
  - Alternate LMR43620MSC3RPERQ1: spread-spectrum version, valid only while sync stays on. Also 0 stock: 2,705 due 2027-03-04 at Mouser.
  - Order early, or buy the reel.
- **TLV320AIC3104IRHBR** (U201, codec): Digi-Key 0, Mouser 51.
  - No second maker (ADR-0002). Alternate TLV320AIC3104IRHBT is the same die on a small reel: 34 at Mouser.
  - The ADR-0002 replacement options TLV320AIC3204IRHBR and TAC5112IRGER are also at 0 at both distributors (see the ADR follow-ups).
- **MAX14778ETP+T** (U304): Digi-Key only (6,442); Mouser doesn't list it. There is no pin-compatible second source. The documented alternative is a different topology (relays on R, TMUX6219 at ±16 V on M; ADR-0003).
- **USB2422T-I/MJ** (U402): Microchip only, but stocked at both (Digi-Key 21,020, Mouser 4,995). The alternate USB2422-I/MJ is the same part in trays (Mouser 6,371); there's no pin-compatible second maker.
- **BQ24392QRSERQ1** (U401): stocked at both (Digi-Key 5,732, Mouser 5,579). The alternate BQ24392RSER is the commercial grade with the same footprint: 0 at Mouser, due 2027-01-22.
- **LM74800QDRRRQ1** (U701, M): Digi-Key only (24,893). Single source per ADR-0011.
- **ESP32-S3-MINI-1-N8** (U101): stocked at both. Single source because the FCC grant is tied to the module.
- **CRCW120649K9FKEAHP** (R706 R707, M, 49.9k 1 % 1206 anti-surge): single maker (Vishay).
  - The primary is stocked at both distributors.
  - The alternate is Vishay RCS120649K9FKEA, also anti-surge: Digi-Key 17,185 in stock, Mouser 0 with nothing on order.
  - No other maker has a stocked pulse-rated 49.9k 1206.
- **Connectors:**
  - **54-00177** (J901 J902, TRRS jack): Digi-Key only (16,874); Mouser doesn't list it. The alternate SJ-43516-SMT-TR is stocked at both but isn't drop-in: it has a different land, is rated −20 °C, and has two internal switches.
  - **61400416021** (J904, USB-A): stocked at both. The alternate Molex 0676433910 (same land, −40…85 °C) is Active at Digi-Key; Mouser lists it but doesn't sell it in this region. The Würth hole pattern was checked against the Molex 67643 footprint and matches.
  - **43650-0300** (J905, Micro-Fit 3.0): stocked at both. Check the land for the alternate Würth 66200311022.
  - **USB4105-GF-A** (J903, USB-C): stocked at both. The alternate JAE DX07S016JA1R1500 needs a different footprint.

**SH501 shield frame and cover (new parts):**
- **MS206-10F** frame (SH501) and **MS206-10C** cover: Masach, Active, stocked at both distributors (frame: Digi-Key 1,248, Mouser 1,735; cover: Digi-Key 1,268, Mouser 1,793). Enough for 100 boards.
- The Würth alternates are low stock: **3670206** frame, Digi-Key 90, Mouser 165; **3671206** cover, Digi-Key 52, Mouser 85. Enough for 10 boards, not for 100 from one distributor. They also cost about 2.3× as much at 10 pieces ($2.93 against $1.23 and $1.27 at Mouser).
- The cover snaps onto the frame: buy frame and cover from the same maker, or check the fit before mixing.
- The other new parts are stocked at both distributors and have stocked alternates:
  - B0530WS-7-F (D310): alternate Toshiba CUS10S30,H3F, Mouser 333,444.
  - 744231091 (FL401): Digi-Key 159,626, Mouser 35,449. Alternate Murata DLW21SN900SQ2L, Mouser 292,756.
  - RC0402FR-07100RL (R505): alternate Panasonic ERJ-2RKF1000X.

**No stock at either distributor:** only **LMR43620MC3RPERQ1**; see above.

**Stocked at one distributor only:**

| Line | Refs | Stocked at | Alternate |
|---|---|---|---|
| BAT54CLT1G | D707 | Digi-Key, 893,378; Mouser 0, due 2027-02-09 | Diodes BAT54C-7-F: Active, 0 at both distributors |
| MMSZ4684-E3-08 | D706 | Digi-Key, 21,383; Mouser 0, 14,900 due 2026-12-28 | MCC MMSZ4684-TP: Mouser 363 |
| BAT54S-7-F | D203 D204 D206 D304 D305 D306; 6 per board | Mouser, 450. Not enough for 100 boards | BAT54SLT1G, 0 at Mouser, due 2027-01-04 |
| CDSOD323-T15C | D201 D202 D205 D307 D308 D309 | Digi-Key | SD15C-01FTG, Mouser 60,220 |
| TPSMB91A | D701 | Mouser, 1,425 | SMBJ78A: Active, not AEC-Q101, verify per ADR-0011 |
| CL21A226MOQNNNE | C101 | Mouser | GRM219R61C226ME15L, 0 at Mouser, due 2026-12-31 |
| GCM188R71E105KA64D | C402 | Digi-Key | CGA3E1X7R1E105K080AC |
| GRM1885C1H103JA01D | C304 | Mouser | CC0603JRNPO9BN103 |
| GRM31CR71H475KA12L | C603 | Digi-Key | CL31B475KBHNNNE |
| EEH-ZA1H101P | C706 | Mouser | GYA1H101MCQ1GS |
| BAT46ZFILM | D703 | Mouser | BAT46W-7-F |
| AS1206KKX7RYBB104 | C701 | Digi-Key | C1206X104KARACAUTO |
| TPS2553DBVR-1 | U406 | Mouser | AP22653AW6-7; pinout to verify |
| TPS7A2018PDBVR | U203 | Digi-Key | LP5907MFX-1.8/NOPB, 250 mA against 300 mA |
| TRS3221EIPWR | U306 | Mouser | SP3221EEY-L/TR, 389 at Mouser; pinout to verify |
| BSS138LT1G | Q301 Q303 | Digi-Key | onsemi BSS138 |

These YAGEO resistors are stocked at one distributor only; each has an Active alternate at the other:
- RC0402FR-0722KL, RC0402FR-0747KL (both lines) and RC0805FR-07100KL: Mouser only.
- RC0402FR-07392KL, RC0402FR-0775KL, RC0603FR-0727K4L and RC0402FR-072R2L: Digi-Key only.

**ADR text update:** ADR-0004 still names the YXC OT322518.432MJBA4SL oscillator. Update it to the KYOCERA AVX KC3225Z18.4320C1KX00 used on the BOM (see ADR follow-ups).

**Other open BOM items:**
- **DFE322520FD-2R2M=P2** (L501 L702, value "2.2u 20% Isat>=3.9A"):
  - The Murata primary has an Isat of 5 A.
  - The Bourns alternate SRP3212A-2R2M is listed at 4 A by the distributor. That leaves little margin over IPEAKMAX of 3.9 A.
- **KC3225Z18.4320C1KX00** (Y501): pin 1 is Standby (power down). Check that pin 1 is handled the same way on the alternate ECS-3225SMV-184.32-FN-TR, which has only 60 at Mouser.
- **AQY212EHAX** (U204 U303 U314): Digi-Key gives a 7.62 mm row pitch; check it against the footprint (named W6.4mm).
- **RL1206FR-7W0R68L** (R705): Digi-Key says 0.5 W, Mouser says 250 mW. The alternate ERJ-8RQFR68V has 125 at Mouser, with 30,000 due 2027-01-12.
- **Alternates that aren't drop-in (documented):**
  - TPD2E2U06DRLR → USBLC6-2SC6 (SOT-23-6)
  - TPS26600RHFR → TPS26600PWPR (HTSSOP-16)
  - MMSZ5262BT1G → BZT52C51-7-F (410 mW, about ±6 %)

## Cost roll-up

Method:
- Per-board quantities are summed per part number within each variant, then multiplied by the board count.
- Each part number uses the cheaper of Digi-Key and Mouser among those with enough stock, at the price break for that order quantity.
- Where neither has enough stock, the cheaper price is used anyway:
  - LMR43620MC3RPERQ1;
  - TLV320AIC3104IRHBR and BAT54S-7-F for 100 boards.
- Every fitted line has a price, and the SH501 shield cover (MS206-10C, qty 1) is included.
- Not included: tariffs, shipping, reel fees, PCB and assembly.

| Variant | 10 boards | Per board | 100 boards | Per board |
|---|---|---|---|---|
| R | $875.78 | $87.58 | $7,154.54 | $71.55 |
| M | $1,002.67 | $100.27 | $8,181.37 | $81.81 |

The largest per-board costs are:
- MAX14778ETP+T: about $13.50 at 10 boards, $11.72 at 100;
- 3 × AQY212EHAX;
- ESP32-S3-MINI-1-N8: about $4.70;
- TLV320AIC3104IRHBR and LMR43620MC3RPERQ1: about $3.70 each.

## ADR follow-ups

**ADR-0002 (audio codec):** the deferred second-distributor item asked for dated Digi-Key and Mouser price and stock for five part numbers.

| Part | Digi-Key | Mouser |
|---|---|---|
| TLV320AIC3104IRHBR | Active, 0 in stock, $3.80 @10 | Active, 51 in stock, $3.88 @10 |
| TLV320AIC3204IRHBR | Active, 0 in stock, $4.73 @10 | 0 in stock, 9,000 due 2027-06-14, $4.26 @10 |
| TAC5112IRGER | Active, 0 in stock, 3,000-piece reel only at $3.34 | New Product, 0 in stock, 2,804 due 2027-03-18, $4.05 @10 |
| SM-LP-5001E | Active, 28,107 in stock, $2.16 @10 / $1.95 @100 | 17,974 in stock, same prices |
| SM-LP-5001 | Active, 5,544 in stock, $2.41 @10 | 3,712 in stock, $2.14 @10 |

- **Closed:** recording the dated price and stock for all five parts.
- **Closed:** the two-source rule for the line transformers. Final ADR-0012 removes the transformers from revision A; their figures are recorded for completeness only.
- **Carried forward:** the two-source rule for the codec. The chosen codec has one maker and stock at only one distributor (51 pieces). Both ADR-listed replacement codecs have no stock at either distributor.
- **Closed:** the LDO alternates, both in stock at one distributor or the other:
  - LP5907MFX-3.0/NOPB is stocked at both. Its alternate TPS7A2030PDBVR is at 0 at Mouser, due 2027-01-18.
  - TPS7A2018PDBVR is Digi-Key only. Its alternate LP5907MFX-1.8/NOPB is stocked at Mouser.

**ADR-0003 (radio interface circuits):** the deferred Digi-Key and Mouser checks are now recorded for every part on the BOM.
- **Closed:** recording second-distributor data.
- **Closed:** REACH SVHC is now recorded per line, which replaces the LCSC gap the ADR noted:
  - 142 of the 158 part lines are "REACH Unaffected" at Digi-Key;
  - 14 have no REACH data at either distributor;
  - on 2 lines Mouser lists Lead as an SVHC while Digi-Key says "Unaffected".
- **Carried forward:** RoHS is stated for every line except ESP32-S3-MINI-1-N8 ("Unknown" at Digi-Key, blank at Mouser). Request a declaration from Espressif.
- **Carried forward:**
  - MAX14778ETP+T is Digi-Key only, with no pin-compatible second source; the fallback stays the alternate topology.
  - USB2422 has one maker, though it is stocked at both distributors.
  - Hub alternative B, CH334F, is listed at neither distributor, so it can't serve as a Digi-Key or Mouser second source.

**ADR-0004 (power, automotive):** the risk item "second-distributor price and stock (Digi-Key/Mouser lookups were blocked)" is closed for recording.
- **Carried forward:**
  - LMR43620MC3RPERQ1 has no stock at either distributor.
  - LM74800QDRRRQ1 is Digi-Key only (single source per ADR-0011).
  - TPSMB91A is Mouser only.
- **ADR text to update:** the ADR still names the YXC OT322518.432MJBA4SL oscillator as the clock source. The BOM now uses KYOCERA AVX KC3225Z18.4320C1KX00, which is stocked at both distributors (Digi-Key 925, Mouser 1,117) and rated −40…85 °C, ±20 ppm. The YXC part is listed at neither distributor.

## Line tables

Every fitted line, in schematic BOM order, plus the SH501 shield cover as the last row (a purchased item with no schematic symbol).²

### Variant R

| Refs | Qty | Value | Manufacturer / MPN | DK stock | DK @10 | DK @100 | MO stock | MO @10 | MO @100 | Lifecycle | RoHS | REACH SVHC | Temperature | Alternate (status) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| U304 | 1 | MAX14778ETP+T | Analog Devices (Maxim) MAX14778ETP+T | 6442 | 13.500 | 11.720 | — | — | — | Active (DK); not listed (MO) | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C (TA) | none (single source) Alternate topology, not drop-in: relays (R) / TMUX6219 with +/-16 V (M), ADR-0003 |
| D201 D202 D205 D307 D308 D309 | 6 | CDSOD323-T15C | Bourns CDSOD323-T15C | 33173 | 0.746 | 0.487 | 0 | 0.624 | 0.460 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 150°C (TJ) | Littelfuse SD15C-01FTG — Active at Mouser |
| F301 | 1 | 100mA hold 30V PTC 1210 | Bourns MF-USMF010-2 | 130165 | 0.319 | 0.244 | 84281 | 0.318 | 0.244 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | Littelfuse 1210L010WR (verify 30 V rating) — Active at Mouser |
| SW901 | 1 | PAIR | C&K PTS810 SJM 250 SMTR LFS | 57961 | 0.501 | 0.417 | 5614 | 0.501 | 0.418 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | C&K PTS810 SJK 250 SMTR LFS (verify second maker) — Active at Mouser |
| D311 | 1 | 1N5819HW 40V 1A SOD-123 | Diodes Incorporated 1N5819HW-7-F | 9163 | 0.198 | 0.123 | 285255 | 0.139 | 0.121 | Active | ROHS3 Compliant | REACH Unaffected | -65°C ~ 125°C (TJ) | Micro Commercial Components B5819W-TP — Active at DK |
| D310 | 1 | B0530WS 30V 0.5A SOD-323 | Diodes Incorporated B0530WS-7-F | 65876 | 0.218 | 0.136 | 9736 | 0.267 | 0.169 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TJ) | Toshiba CUS10S30,H3F — Active at Mouser (333,444 in stock) |
| D301 | 1 | BAT54 | Diodes Incorporated BAT54-7-F | 146 | 0.118 | 0.073 | 24064 | 0.092 | 0.072 | Active | ROHS3 Compliant | REACH Unaffected | -65°C ~ 150°C (TJ) | Nexperia BAT54,215 — Active at Mouser (0 in stock) |
| D203 D204 D206 D304 D305 D306 | 6 | BAT54S | Diodes Incorporated BAT54S-7-F | 0 | 0.142 | 0.088 | 450 | 0.151 | 0.092 | Active | ROHS3 Compliant | REACH Unaffected | -65°C ~ 150°C (TJ) | onsemi BAT54SLT1G — Active at Mouser |
| Y401 | 1 | 24MHz 18pF | ECS Inc. ECS-240-18-33-JGN-TR | 9076 | 0.360 | 0.313 | 15039 | 0.317 | 0.291 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | Abracon ABM8G-24.000MHZ-18-D2Y-T (verify -40..85 C) — Active at Mouser |
| U101 | 1 | ESP32-S3-MINI-1-N8 | Espressif Systems ESP32-S3-MINI-1-N8 | 4737 | 4.703 | 4.099 | 6889 | 4.710 | 4.100 | Active | Unknown (DK); blank at Mouser | REACH Unaffected | -40°C ~ 85°C | none none (single-source module; the FCC grant is tied to it) |
| J903 | 1 | USB4105-GF-A | GCT USB4105-GF-A | 286320 | 0.676 | 0.575 | 335296 | 0.676 | 0.575 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | JAE DX07S016JA1R1500 (different footprint) — Active at Mouser |
| Y501 | 1 | 18.432MHz | KYOCERA AVX KC3225Z18.4320C1KX00 | 925 | 1.013 | 0.880 | 1117 | 1.020 | 0.881 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | ECS ECS-3225SMV-184.32-FN-TR — Active at Mouser |
| D303 | 1 | RED 0603 | Kingbright APT1608SURCK | 2477301 | 0.144 | 0.100 | 161659 | 0.144 | 0.095 | Active | ROHS3 Compliant | REACH Unaffected | not given | Wurth Elektronik 150060RS75000 — Active at Mouser |
| D901 | 1 | green | Lite-On LTST-C191KGKT | 1478433 | 0.104 | 0.071 | 2185946 | 0.104 | 0.072 | Active | ROHS3 Compliant | REACH Unaffected | not given | Kingbright APT1608SGC — Active at Mouser |
| F601 | 1 | 0.75A 63V fast 1206 | Littelfuse 0466.750NRHF | 8434 | 0.952 | 0.729 | 7995 | 0.952 | 0.677 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 90°C | Littelfuse 0437.750WR — Active at Mouser |
| D601 | 1 | SMBJ18CA | Littelfuse SMBJ18CA | 178807 | 0.353 | 0.225 | 86228 | 0.257 | 0.225 | Active | ROHS3 Compliant (Mouser: RoHS Compliant By Exemption) | REACH Unaffected | -65°C ~ 150°C (TJ) | Vishay SMBJ18CA-E3/52 — Active at Mouser |
| SH501 | 1 | Shield frame (cover is the separate MS206-10C line) | Masach Tech Ltd. MS206-10F | 1248 | 1.221 | 1.064 | 1735 | 1.230 | 1.020 | Active | RoHS Compliant (Mouser) | not given | not given | Würth Elektronik 3670206 — Active at Mouser (165 in stock) |
| U402 | 1 | USB2422T-I/MJ | Microchip Technology USB2422T-I/MJ | 21020 | 2.000 | 1.974 | 4995 | 2.000 | 1.980 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | Microchip Technology USB2422-I/MJ (tray packaging of the same part; no pin-compatible second source) — Active at Mouser |
| J905 | 1 | Micro-Fit 3.0 1x3 R/A | Molex 43650-0300 | 24000 | 1.034 | 0.879 | 10464 | 1.040 | 0.824 | Active | ROHS3 Compliant | REACH Unaffected | not given | Wurth Elektronik 66200311022 (WR-MPC3, verify land) — Active at Mouser |
| FB301 FB304 FB305 FB306 | 4 | 600R@100M 0603 | Murata BLM18AG601SN1D | 1958447 | 0.093 | 0.065 | 1237915 | 0.093 | 0.065 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | TDK MPZ1608S601ATA00 — Active at Mouser |
| FB201 FB202 FB203 FB302 FB303 FB402 | 6 | 600R@100M | Murata BLM18KG601SN1D | 1102957 | 0.107 | 0.074 | 1072384 | 0.107 | 0.070 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Taiyo Yuden FBMH1608HM601-T — Active at Mouser |
| FB401 | 1 | 120R | Murata BLM18SG121TN1D | 485461 | 0.154 | 0.106 | 747027 | 0.154 | 0.107 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Bourns MH1608A-121Y (40 mR; verify DCR budget) — Active at Mouser |
| L501 L702 | 1 | 2.2u 20% Isat>=3.9A | Murata DFE322520FD-2R2M=P2 | 6581 | 0.612 | 0.503 | 1732 | 0.612 | 0.504 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C | Bourns SRP3212A-2R2M — Active at Mouser |
| C504 | 1 | 100n 100V X7R | Murata GCJ188R72A104KA01D | 1597423 | 0.106 | 0.065 | 422764 | 0.106 | 0.066 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | KEMET C0603C104K1RACAUTO7411 — Active at DK |
| C507 C508 | 2 | 22u 10V X7R | Murata GCJ31CR71A226KE01K | 2037 | 0.661 | 0.467 | 9867 | 1.350 | 0.990 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Taiyo Yuden MCJCL31LBB7226KTPA01 — Active at Mouser |
| C515 C516 | 2 | 33p | Murata GCM1555C1H330JA16D | 2936 | 0.036 | 0.021 | 0 | 0.036 | 0.021 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (C0G class; DK parameter not fetched) | TDK CGA2B2C0G1H330J050BA — Active at Mouser |
| C403 C505 C509 C510 C511 C512 C513 C514 C605 C710 | 9 | 100n 50V | Murata GCM155R71H104KE02J | 3753598 | 0.035 | 0.020 | 29412 | 0.035 | 0.021 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (X7R class rating)¹ | Samsung CL05B104KB5NNNC — Active at Mouser |
| C328 | 1 | 1n 100V C0G 0603 | Murata GCM1885C2A102JA16D | 330327 | 0.052 | 0.030 | 198259 | 0.067 | 0.038 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (C0G class rating)¹ | TDK C1608C0G2A102J080AA — Active at Mouser |
| C326 C327 | 2 | 220p 100V C0G 0603 | Murata GCM1885C2A221JA16D | 49110 | 0.053 | 0.031 | 6420 | 0.070 | 0.041 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (C0G class rating)¹ | KEMET C0603C221J1GACTU — Active at Mouser |
| C309 C316 C405 C408 C506 | 5 | 1u 16V X7R 0603 | Murata GCM188R71C105KA64D | 500790 | 0.087 | 0.053 | 8548 | 0.119 | 0.073 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (X7R class rating)¹ | TDK C1608X7R1C105K080AC — Active at Mouser |
| C402 | 1 | 1u 25V | Murata GCM188R71E105KA64D | 432021 | 0.110 | 0.068 | 0 | 0.165 | 0.101 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (X7R class rating)¹ | TDK CGA3E1X7R1E105K080AC — Active at Mouser |
| C601 C604 C606 | 3 | 1u 50V | Murata GCM21BR71H105KA03L | 116412 | 0.137 | 0.086 | 4185 | 0.243 | 0.149 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (X7R class rating)¹ | KEMET C0805C105K5RACAUTO — Active at Mouser |
| C212 C214 C215 C217 C219 C220 C302 | 7 | 1n 50V C0G | Murata GRM1555C1H102JA01D | 4246886 | 0.034 | 0.020 | 7483802 | 0.034 | 0.020 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL05C102JB5NNNC — Active at Mouser |
| C409 C410 | 2 | 27p 50V | Murata GRM1555C1H270JA01D | 3920485 | 0.021 | 0.012 | 23608 | 0.029 | 0.016 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL05C270JB5NNNC — Active at Mouser |
| C205 C206 C208 C209 C210 C301 C303 C310 C311 C317 C318 C319 C320 C321 C322 C323 C324 C325 C329 C404 C406 C407 C411 C412 C418 C419 | 26 | 100n 16V X7R | Murata GRM155R71C104KA88D | 11192182 | 0.025 | 0.014 | 50000 | 0.036 | 0.020 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (X7R class rating)¹ | YAGEO CC0402KRX7R7BB104 — Active at Mouser |
| C401 | 1 | 10n 50V | Murata GRM155R71H103KA88D | 1745312 | 0.022 | 0.012 | 46904 | 0.031 | 0.017 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL05B103KB5NNNC — Active at Mouser |
| C304 | 1 | 10n 50V C0G 0603 | Murata GRM1885C1H103JA01D | 0 | 0.071 | 0.043 | 10639 | 0.106 | 0.061 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (C0G class rating)¹ | YAGEO CC0603JRNPO9BN103 — Active at Mouser |
| C307 C308 | 2 | 100n 100V X7R 0603 | Murata GRM188R72A104KA35D | 2502538 | 0.087 | 0.053 | 2709000 | 0.129 | 0.079 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung Electro-Mechanics CL10B104KC8NNNC — Active at Mouser |
| C413 | 1 | 4.7u 16V | Murata GRM21BR71C475KE51L | 76139 | 0.072 | 0.043 | 104604 | 0.099 | 0.057 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL21B475KOFNNNE — Active at Mouser |
| C417 | 1 | 10u 16V | Murata GRM21BZ71C106KE15L | 22413 | 0.209 | 0.135 | 2526 | 0.202 | 0.132 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL21B106KOQNNNE — Active at Mouser |
| C216 C218 | 2 | 220n 50V C0G | Murata GRM31C5C1H224JE02L | 23649 | 0.472 | 0.326 | 321267 | 0.472 | 0.326 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (C0G class rating)¹ | Murata GRM31C5C1H224GE02L — Active at Mouser |
| C213 | 1 | 10u 25V X7R | Murata GRM31CR71E106KA12L | 116803 | 0.193 | 0.125 | 2605 | 0.193 | 0.125 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL31B106KAHNNNE — Active at Mouser |
| C603 | 1 | 4.7u 50V | Murata GRM31CR71H475KA12L | 409205 | 0.203 | 0.132 | 0 | 0.382 | 0.245 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL31B475KBHNNNE — Active at Mouser |
| U204 U303 U314 | 3 | AQY212EHAX | Panasonic AQY212EHAX | 8881 | 4.464 | 3.976 | 39122 | 2.890 | 2.650 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | Panasonic AQY212EHA — Active at Mouser |
| R610 | 1 | 49.9k 1% | Panasonic ERJ-2RKF4992X | 710814 | 0.031 | 0.015 | 1685 | 0.019 | 0.016 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | YAGEO RC0402FR-0749K9L — Active at Mouser |
| R322 R325 | 2 | 100R 1% 0805 anti-surge 0.5W | Panasonic ERJ-P06F1000V | 237629 | 0.095 | 0.054 | 437024 | 0.064 | 0.055 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay CRCW0805100RFKEAHP — Active at Mouser |
| R326 | 1 | 100R 1% 0603 anti-surge | Panasonic ERJ-PA3F1000V | 159283 | 0.073 | 0.041 | 155233 | 0.048 | 0.041 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay CRCW0603100RFKEAHP — Active at Mouser |
| R317 | 1 | 1k 1% 0603 anti-surge | Panasonic ERJ-PA3F1001V | 17043 | 0.073 | 0.041 | 143072 | 0.048 | 0.041 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay CRCW06031K00FKEAHP — Active at Mouser |
| R323 | 1 | 10k 1% 0603 anti-surge | Panasonic ERJ-PA3F1002V | 715008 | 0.073 | 0.041 | 710279 | 0.048 | 0.041 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay CRCW060310K0FKEAHP — Active at Mouser |
| R205 R318 | 2 | 330R 1% | Panasonic ERJ-PA3F3300V | 96885 | 0.073 | 0.041 | 30120 | 0.048 | 0.041 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay Dale CRCW0603330RFKEAHP — Active at Mouser |
| R207 R213 | 2 | 4k7 1% | Panasonic ERJ-PA3F4701V | 56465 | 0.073 | 0.041 | 155122 | 0.048 | 0.041 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay Dale CRCW06034K70FKEAHP — Active at Mouser |
| C602 | 1 | 22n 50V | Samsung CL05B223KB5NNNC | 159671 | 0.050 | 0.029 | 772 | 0.041 | 0.028 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Murata GRM155R71H223KA12D — Active at Mouser |
| C103 | 1 | 1u 25V X5R 0402 | Samsung Electro-Mechanics CL05A105KA5NQNC | 1073705 | 0.109 | 0.068 | 289843 | 0.185 | 0.113 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 85°C | Murata GRM155R61E105KA12D — Active at Mouser |
| C102 C106 C107 C108 C109 C312 C313 C314 C315 | 9 | 100n 50V X7R 0402 | Samsung Electro-Mechanics CL05B104KB5NNNC | 904777 | 0.053 | 0.031 | 217544 | 0.073 | 0.042 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Murata GCM155R71H104KE02J — Active at Mouser |
| C101 | 1 | 22u 16V X5R 0805 | Samsung Electro-Mechanics CL21A226MOQNNNE | 0 | 0.190 | 0.122 | 236399 | 0.367 | 0.235 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 85°C | Murata GRM219R61C226ME15L — Active at Mouser |
| C201 C202 C203 C204 C207 C211 | 6 | 1u 16V X7R | TDK CGA3E1X7R1C105K080AC | 160904 | 0.063 | 0.038 | 629537 | 0.063 | 0.038 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL10B105KO8NNNC — Active at Mouser |
| C416 | 1 | 100n 100V | TDK CGA4J2X7R2A104K125AA | 39784 | 0.102 | 0.063 | 84898 | 0.102 | 0.063 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Murata GCM21BR72A104KA37L — Active at Mouser |
| C414 C415 C501 C502 C503 C707 C708 | 5 | 2.2u 100V | TDK CGA6N3X7R2A225K230AB | 67103 | 0.700 | 0.497 | 113126 | 0.700 | 0.497 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | KEMET C1210C225K1RACAUTO — Active at Mouser |
| J901 J902 | 2 | AUDIO 3.5 mm TRRS | Tensility 54-00177 | 16874 | 0.871 | 0.740 | — | — | — | Active (DK); not listed (MO) | ROHS3 Compliant | REACH Unaffected | -40°C ~ 105°C | Same Sky SJ-43516-SMT-TR (not drop-in: other land, -20 C) — Active at both |
| U401 | 1 | BQ24392QRSERQ1 | Texas Instruments BQ24392QRSERQ1 | 5732 | 1.251 | 1.012 | 5579 | 1.260 | 1.020 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | Texas Instruments BQ24392RSER (commercial, same footprint; 0 stock 2026-12-21, due 2027-01) — Active at Mouser |
| U501 | 1 | LMR43620MC3RPERQ1 | Texas Instruments LMR43620MC3RPERQ1 | 0 | 2.869 (MOQ 3000) | 2.869 (MOQ 3000) | 0 | 3.660 | 3.030 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 150°C (TJ) | Texas Instruments LMR43620MSC3RPERQ1 (spread spectrum on; only if sync stays on, verify) — Active at Mouser (0 stock; on order 2705 on 2027-03-04, 21000 on 2027-03-11) |
| U202 | 1 | LP5907MFX-3.0/NOPB | Texas Instruments LP5907MFX-3.0/NOPB | 14199 | 0.525 | 0.413 | 22284 | 0.531 | 0.416 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C | Texas Instruments TPS7A2030PDBVR — Active at Mouser (0 stock; on order 32922 on 2027-01-18) |
| U310 | 1 | SN74LVC1G07DBVR | Texas Instruments SN74LVC1G07DBVR | 114319 | 0.094 | 0.069 | 447067 | 0.099 | 0.074 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | Nexperia 74LVC1G07GV — Active at Mouser (0 stock; on order 153065 on 2027-03-05) |
| U302 U505 | 2 | SN74LVC1G08DBVR | Texas Instruments SN74LVC1G08DBVR | 173768 | 0.081 | 0.060 | 39840 | 0.103 | 0.076 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | Nexperia 74LVC1G08GV,74LVC1G08GV,125 — Active at Mouser (61901 in stock) |
| U313 | 1 | SN74LVC1G11DBVR | Texas Instruments SN74LVC1G11DBVR | 118073 | 0.248 | 0.191 | 18288 | 0.245 | 0.189 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C | Nexperia 74LVC1G11GV (verify pinout) — Active at Mouser (18733 in stock) |
| U308 U311 U312 | 3 | SN74LVC1G17DBVT | Texas Instruments SN74LVC1G17DBVT | 75167 | 0.823 | 0.657 | 29633 | 0.686 | 0.541 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | Diodes Incorporated 74LVC1G17W5-7 — Active at Mouser |
| U309 | 1 | SN74LVC1G32DBVR | Texas Instruments SN74LVC1G32DBVR | 1378 | 0.094 | 0.069 | 2858 | 0.100 | 0.074 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C | Nexperia 74LVC1G32GV — Active at Mouser (0 stock; on order 16297 on 2027-02-19) |
| U502 U503 U504 | 3 | SN74LVC1G80DBVR | Texas Instruments SN74LVC1G80DBVR | 11131 | 0.209 | 0.160 | 28122 | 0.227 | 0.171 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | Nexperia 74LVC1G80GV,125 — Active at Mouser (19739 in stock) |
| U307 U315 | 2 | TCA9534PWR | Texas Instruments TCA9534PWR | 21704 | 1.613 | 1.314 | 6366 | 1.630 | 1.330 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | NXP PCA9534PW (same TSSOP-16 pinout) — Active at Mouser (44417 in stock; PCA9534PW,118) |
| U201 | 1 | TLV320AIC3104IRHBR | Texas Instruments TLV320AIC3104IRHBR | 0 | 3.797 | 3.171 | 51 | 3.880 | 3.210 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | Texas Instruments TLV320AIC3104IRHBT — Active at Mouser |
| U301 | 1 | TLV803EA29RDBZR | Texas Instruments TLV803EA29RDBZR | 3145 | 0.443 | 0.346 | 2593 | 0.350 | 0.272 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TJ) | Diodes Incorporated APX803S-29SR-7 (SR pinout = R pinout; valid from 1.0 V, not 0.7 V: fail-safe rows 1-2 shift) — Active at both |
| D404 | 1 | TPD1E10B06DYAR | Texas Instruments TPD1E10B06DYAR | 176272 | 0.372 | 0.237 | 20582 | 0.458 | 0.293 | Active | Not Applicable (DK); RoHS Compliant (Mouser) | REACH Unaffected | -40°C ~ 125°C (TA) | (verify) any SOD-523 bidirectional ESD diode, VRWM >= 5.5 V, clamp <= 10 V at 1 A |
| D402 D403 D405 | 3 | TPD2E2U06DRLR | Texas Instruments TPD2E2U06DRLR | 46107 | 0.831 | 0.547 | 94 | 0.852 | 0.558 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | STMicroelectronics USBLC6-2SC6 (SOT-23-6, different footprint) — Active at Mouser (0 stock; on order 187883 on 2027-01-20) |
| U602 | 1 | TPS2121RUXR | Texas Instruments TPS2121RUXR | 10720 | 1.922 | 1.571 | 13117 | 1.820 | 1.490 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TJ) | Texas Instruments TPS2121RUXT (small reel, same die) — Active at Mouser (22267 in stock) |
| U406 | 1 | TPS2553DBVR-1 | Texas Instruments TPS2553DBVR-1 | 0 | 0.905 | 0.724 | 11960 | 0.909 | 0.727 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 150°C (TJ) | Diodes Inc. AP22653AW6-7 (pinout vs TPS2553: verify) — Active at Mouser (10648 in stock) |
| U601 U702 | 1 | TPS26600RHFR | Texas Instruments TPS26600RHFR | 650 | 3.736 | 3.114 | 55 | 2.980 | 2.470 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TJ) | Texas Instruments TPS26600PWPR (HTSSOP-16, other land) — Active at Mouser (0 stock; on order 1783 on 2027-02-01) |
| U203 | 1 | TPS7A2018PDBVR | Texas Instruments TPS7A2018PDBVR | 18228 | 0.329 | 0.254 | 0 | 0.318 | 0.244 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TJ) | Texas Instruments LP5907MFX-1.8/NOPB — Active at Mouser (10521 in stock) |
| U405 | 1 | TPS7B8250QDRVRQ1 | Texas Instruments TPS7B8250QDRVRQ1 | 2998 | 1.689 | 1.378 | 705 | 1.730 | 1.410 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | Texas Instruments TPS7B8250QWDRVRQ1 (wettable flank, same land) — Active at Mouser (lifecycle 'New Product'; 0 stock, nothing on order) |
| U306 | 1 | TRS3221EIPWR | Texas Instruments TRS3221EIPWR | 0 | 1.424 | 1.156 | 5119 | 1.440 | 1.170 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | MaxLinear SP3221EEY-L/TR (verify pinout) — Active at Mouser (389 in stock) |
| U403 U404 | 2 | TS3USB221ARSER | Texas Instruments TS3USB221ARSER | 23134 | 0.650 | 0.515 | 916 | 0.585 | 0.461 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C (TA) | onsemi FSUSB42UMX (different footprint; verify) — Active at Mouser (38697 in stock) |
| D401 | 1 | TVS0701DRBR | Texas Instruments TVS0701DRBR | 5090 | 0.882 | 0.583 | 4700 | 0.882 | 0.583 | Active | ROHS3 Compliant | REACH Unaffected | not given | (verify) no pin-compatible second source; any >=7 V stand-off TVS with <=10 uA at 5.5 V |
| R327 | 1 | 10R 1% 2512 pulse-proof | Vishay CRCW251210R0FKEGHP | 29589 | 0.430 | 0.298 | 28798 | 0.423 | 0.293 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | TE Connectivity CRGP2512F10R — Active at Mouser |
| J904 | 1 | 61400416021 | Wurth Elektronik 61400416021 | 24440 | 0.885 | 0.749 | 10251 | 0.857 | 0.725 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 105°C | Molex 0676433910 (same land, -40..85 C) — Active at DK |
| FL401 | 1 | 744231091 | Würth Elektronik 744231091 | 159626 | 1.070 | 0.950 | 35449 | 1.070 | 0.950 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C | Murata DLW21SN900SQ2L (2.0 x 1.2, same land; pins 1-2/4-3 = pads 1-4/2-3) — Active at Mouser (292,756 in stock) |
| R309 R320 R324 R330 R501 R502 R503 R506 R611 R612 R711 R715 | 9 | 100k 1% 0402 | YAGEO RC0402FR-07100KL | 8317136 | 0.023 | 0.011 | 14340493 | 0.013 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1003X — Active at Mouser |
| R505 | 1 | 100R 1% | YAGEO RC0402FR-07100RL | 899782 | 0.023 | 0.011 | 10198713 | 0.012 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1000X — Active at Mouser |
| R606 R608 R710 | 2 | 10k 1% | YAGEO RC0402FR-0710KL | 11786990 | 0.023 | 0.011 | 14482357 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Stackpole RMCF0402FT10K0 — Active at Mouser |
| R607 | 1 | 154k 1% | YAGEO RC0402FR-07154KL | 5593 | 0.023 | 0.011 | 50895 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1543X — Active at Mouser |
| R208 R214 | 2 | 1k 1% | YAGEO RC0402FR-071KL | 2184768 | 0.023 | 0.011 | 1802116 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1001X — Active at Mouser |
| R306 | 1 | 200R 1% 0402 | YAGEO RC0402FR-07200RL | 2578674 | 0.023 | 0.011 | 2131571 | 0.011 | 0.008 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF2000X — Active at both |
| R301 | 1 | 22k 1% 0402 | YAGEO RC0402FR-0722KL | 0 | 0.023 | 0.011 | 749944 | 0.016 | 0.008 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF2202X — Active at Mouser |
| R609 | 1 | 249k 1% | YAGEO RC0402FR-07249KL | 402947 | 0.023 | 0.011 | 87486 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF2493X — Active at Mouser |
| R334 | 1 | 270R 1% 0402 | YAGEO RC0402FR-07270RL | 168077 | 0.023 | 0.011 | 463517 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF2700X — Active at Mouser |
| R328 | 1 | 27R 1% 0402 | YAGEO RC0402FR-0727RL | 397670 | 0.023 | 0.011 | 338308 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF27R0X — Active at Mouser |
| R211 R303 R504 | 3 | 330R 1% | YAGEO RC0402FR-07330RL | 2197945 | 0.023 | 0.011 | 665305 | 0.012 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF3300X — Active at Mouser |
| R202 R203 R204 | 3 | 33R | YAGEO RC0402FR-0733RL | 1459986 | 0.023 | 0.011 | 1649508 | 0.012 | 0.007 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C | Panasonic ERJ-2RKF33R0X — Active at Mouser |
| R302 R332 | 2 | 47k 1% 0402 | YAGEO RC0402FR-0747KL | 0 | 0.023 | 0.011 | 1580702 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF4702X — Active at Mouser |
| R304 R321 R329 | 2 | 4k7 1% 0402 | YAGEO RC0402FR-074K7L | 10231354 | 0.023 | 0.011 | 3479108 | 0.011 | 0.008 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF4701X — Active at Mouser |
| R210 | 1 | 560R 1% | YAGEO RC0402FR-07560RL | 229766 | 0.023 | 0.011 | 1409241 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF5600X — Active at Mouser |
| R605 | 1 | 75k 1% | YAGEO RC0402FR-0775KL | 563865 | 0.024 | 0.011 | 0 | 0.011 | 0.008 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-2RKF7502X — Active at Mouser |
| JP201 R215 | 2 | 0R MCLK link | YAGEO RC0402JR-070RL | 4695406 | 0.010 | 0.006 | 3284363 | 0.008 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-2GE0R00X — Active at Mouser |
| R603 | 1 | 27.4k 1% | YAGEO RC0603FR-0727K4L | 453317 | 0.030 | 0.014 | 0 | 0.015 | 0.010 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-3EKF2742V — Active at Mouser |
| R604 | 1 | 30.1k 1% | YAGEO RC0603FR-0730K1L | 119147 | 0.028 | 0.014 | 19135 | 0.017 | 0.009 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-3EKF3012V — Active at Mouser |
| R601 | 1 | 324k 1% | YAGEO RC0603FR-07324KL | 11609 | 0.028 | 0.014 | 458458 | 0.012 | 0.008 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Stackpole RMCF0603FT324K — Active at Mouser |
| R602 | 1 | 52.3k 1% | YAGEO RC0603FR-0752K3L | 10466 | 0.028 | 0.014 | 12889 | 0.017 | 0.009 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-3EKF5232V — Active at Mouser |
| JP302 | 1 | 0R 0603 | YAGEO RC0603JR-070RL | 5532673 | 0.014 | 0.009 | 6289844 | 0.010 | 0.007 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C | Panasonic ERJ-3GEY0R00V — Active at Mouser |
| JP601 JP602 JP603 JP701 | 3 | 0R | YAGEO RC1206JR-070RL | 875006 | 0.035 | 0.022 | 1296380 | 0.026 | 0.017 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (RC series rating)¹ | Stackpole RMCF1206ZT0R00 — Active at Mouser |
| R201 R209 R212 R402 R416 R417 R426 R428 R429 R435 R436 | 11 | 100k | YAGEO,Yageo RC0402FR-07100KL | 8317136 | 0.023 | 0.011 | 14340493 | 0.013 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1003X — Active at Mouser |
| R101 R103 R109 R111 R308 R310 R311 R312 R313 R314 R315 R316 R319 R333 R335 R336 | 16 | 10k 1% 0402 | YAGEO,Yageo RC0402FR-0710KL | 11786990 | 0.023 | 0.011 | 14482357 | 0.011 | 0.007 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Uniroyal (UniOhm),Vishay 0402WGF1002TCE,CRCW040210K0FKED — Active at Mouser |
| R112 R307 R331 | 3 | 1k 1% 0402 | YAGEO,Yageo RC0402FR-071KL | 2184768 | 0.023 | 0.011 | 1802116 | 0.011 | 0.007 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Panasonic,Vishay CRCW04021K00FKED,ERJ-2RKF1001X — Active at Mouser |
| R409 R414 R415 R418 R421 R422 R423 R425 R427 R430 R432 | 10 | 10k | Yageo RC0402FR-0710KL | 11786990 | 0.023 | 0.011 | 14482357 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1002X — 0402WAF1002TCE not found; 0402WGF1002TCE Active at Mouser; ERJ-2RKF1002X Active at Mouser |
| R403 | 1 | 120k | Yageo RC0402FR-07120KL | 192058 | 0.023 | 0.011 | 153617 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1203X — Active at Mouser |
| R419 | 1 | 12k | Yageo RC0402FR-0712KL | 767640 | 0.023 | 0.011 | 660753 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1202X — Active at Mouser |
| R406 R407 R420 | 3 | 1k | Yageo RC0402FR-071KL | 2185848 | 0.023 | 0.011 | 1812116 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1001X — Active at Mouser |
| R431 | 1 | 210k | Yageo RC0402FR-07210KL | 57972 | 0.023 | 0.011 | 53167 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF2103X — Active at Mouser |
| R105 R106 | 2 | 22R 1% 0402 | Yageo RC0402FR-0722RL | 5615921 | 0.023 | 0.011 | 1785718 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (series, same as other RC0402) | Uniroyal (UniOhm) 0402WGF220JTCE — Active at Mouser |
| R107 R108 | 2 | 2k2 1% 0402 | Yageo RC0402FR-072K2L | 848630 | 0.023 | 0.011 | 2824165 | 0.013 | 0.009 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (series, same as other RC0402) | Uniroyal (UniOhm) 0402WGF2201TCE — Active at Mouser |
| R408 R410 R411 | 3 | 2.2 | Yageo RC0402FR-072R2L | 79085 | 0.029 | 0.014 | 0 | 0.018 | 0.010 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Vishay CRCW04022R20FKED — Active at Mouser |
| R102 | 1 | 3k3 1% 0402 | Yageo RC0402FR-073K3L | 375275 | 0.023 | 0.011 | 307276 | 0.012 | 0.007 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Uniroyal (UniOhm) 0402WGF3301TCE — Active at Mouser |
| R110 | 1 | 470R 1% 0402 | Yageo RC0402FR-07470RL | 1423373 | 0.023 | 0.011 | 1563619 | 0.011 | 0.007 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C | Uniroyal (UniOhm) 0402WGF4700TCE — Active at Mouser (both) |
| R401 R412 | 2 | 47k | Yageo RC0402FR-0747KL | 0 | 0.023 | 0.011 | 1580702 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF4702X — Active at Mouser |
| R104 | 1 | 499R 1% 0402 | Yageo RC0402FR-07499RL | 833846 | 0.023 | 0.011 | 207853 | 0.013 | 0.008 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (series, same as other RC0402) | Uniroyal (UniOhm) 0402WGF4990TCE — Active at Mouser |
| R413 R433 R434 | 3 | 56k | Yageo RC0402FR-0756KL | 668606 | 0.023 | 0.011 | 294169 | 0.011 | 0.006 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (series, same as other RC0402) | Panasonic ERJ-2RKF5602X — Active at Mouser |
| R404 R405 | 2 | 5.1k | Yageo RC0402FR-075K1L | 1448525 | 0.023 | 0.011 | 1551551 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (series, same as other RC0402) | Panasonic ERJ-2RKF5101X — Active at Mouser |
| JP401 JP402 JP403 JP404 R437 | 3 | 0R | Yageo RC0402JR-070RL | 4712541 | 0.010 | 0.006 | 3284363 | 0.008 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2GE0R00X — Active at Mouser |
| Q302 | 1 | BC857BDW1T1G | onsemi BC857BDW1T1G | 27437 | 0.127 | 0.079 | 505 | 0.155 | 0.095 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 150°C (TJ) | Nexperia BC857BS,115 (ADR-0003 part; same physical pinout, verify) — Active at Mouser |
| Q304 | 1 | BC857BLT1G | onsemi BC857BLT1G | 68916 | 0.075 | 0.046 | 631526 | 0.075 | 0.046 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 150°C (TJ) | Nexperia BC857B,215 — Active at DK |
| Q301 Q303 | 2 | BSS138LT1G | onsemi BSS138LT1G | 715231 | 0.213 | 0.133 | 0 | 0.300 | 0.190 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 150°C (TJ) | onsemi BSS138 (Fairchild),BSS138 (Fairchild; VGS(th) 0.8 V min) — Active at Mouser |
| SH501 (cover) | 1 | Snap-on shield cover for SH501² | Masach Tech Ltd. MS206-10C | 1268 | 1.266 | 1.103 | 1793 | 1.270 | 0.651 | Active | RoHS Compliant (Mouser) | not given | not given | Würth Elektronik 3671206 — Active at Mouser (85 in stock) |

² Not a schematic symbol: the snap-on cover for the SH501 frame (MS206-10F) is bought separately, qty 1 per board.

### Variant M

| Refs | Qty | Value | Manufacturer / MPN | DK stock | DK @10 | DK @100 | MO stock | MO @10 | MO @100 | Lifecycle | RoHS | REACH SVHC | Temperature | Alternate (status) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| U304 | 1 | MAX14778ETP+T | Analog Devices (Maxim) MAX14778ETP+T | 6442 | 13.500 | 11.720 | — | — | — | Active (DK); not listed (MO) | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C (TA) | none (single source) Alternate topology, not drop-in: relays (R) / TMUX6219 with +/-16 V (M), ADR-0003 |
| D201 D202 D205 D307 D308 D309 | 6 | CDSOD323-T15C | Bourns CDSOD323-T15C | 33173 | 0.746 | 0.487 | 0 | 0.624 | 0.460 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 150°C (TJ) | Littelfuse SD15C-01FTG — Active at Mouser |
| F301 | 1 | 100mA hold 30V PTC 1210 | Bourns MF-USMF010-2 | 130165 | 0.319 | 0.244 | 84281 | 0.318 | 0.244 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | Littelfuse 1210L010WR (verify 30 V rating) — Active at Mouser |
| SW901 | 1 | PAIR | C&K PTS810 SJM 250 SMTR LFS | 57961 | 0.501 | 0.417 | 5614 | 0.501 | 0.418 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | C&K PTS810 SJK 250 SMTR LFS (verify second maker) — Active at Mouser |
| Q701 Q702 | 2 | DMTH15H017SPSWQ | Diodes Inc. DMTH15H017SPSWQ-13 | 2490 | 2.166 | 1.491 | 22492 | 1.590 | 1.390 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 175°C (TJ) | - none verified (ADR-0011 sourcing) |
| D311 | 1 | 1N5819HW 40V 1A SOD-123 | Diodes Incorporated 1N5819HW-7-F | 9163 | 0.198 | 0.123 | 285255 | 0.139 | 0.121 | Active | ROHS3 Compliant | REACH Unaffected | -65°C ~ 125°C (TJ) | Micro Commercial Components B5819W-TP — Active at DK |
| D310 | 1 | B0530WS 30V 0.5A SOD-323 | Diodes Incorporated B0530WS-7-F | 65876 | 0.218 | 0.136 | 9736 | 0.267 | 0.169 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TJ) | Toshiba CUS10S30,H3F — Active at Mouser (333,444 in stock) |
| D301 | 1 | BAT54 | Diodes Incorporated BAT54-7-F | 146 | 0.118 | 0.073 | 24064 | 0.092 | 0.072 | Active | ROHS3 Compliant | REACH Unaffected | -65°C ~ 150°C (TJ) | Nexperia BAT54,215 — Active at Mouser (0 in stock) |
| D203 D204 D206 D304 D305 D306 | 6 | BAT54S | Diodes Incorporated BAT54S-7-F | 0 | 0.142 | 0.088 | 450 | 0.151 | 0.092 | Active | ROHS3 Compliant | REACH Unaffected | -65°C ~ 150°C (TJ) | onsemi BAT54SLT1G — Active at Mouser |
| Y401 | 1 | 24MHz 18pF | ECS Inc. ECS-240-18-33-JGN-TR | 9076 | 0.360 | 0.313 | 15039 | 0.317 | 0.291 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | Abracon ABM8G-24.000MHZ-18-D2Y-T (verify -40..85 C) — Active at Mouser |
| U101 | 1 | ESP32-S3-MINI-1-N8 | Espressif Systems ESP32-S3-MINI-1-N8 | 4737 | 4.703 | 4.099 | 6889 | 4.710 | 4.100 | Active | Unknown (DK); blank at Mouser | REACH Unaffected | -40°C ~ 85°C | none none (single-source module; the FCC grant is tied to it) |
| J903 | 1 | USB4105-GF-A | GCT USB4105-GF-A | 286320 | 0.676 | 0.575 | 335296 | 0.676 | 0.575 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | JAE DX07S016JA1R1500 (different footprint) — Active at Mouser |
| Q703 | 1 | BSS139 | Infineon BSS139H6327XTSA1 | 41573 | 0.370 | 0.235 | 669 | 0.274 | 0.236 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 150°C (TJ) | Microchip DN3135K1-G (verify pin order) — Active at Mouser |
| Y501 | 1 | 18.432MHz | KYOCERA AVX KC3225Z18.4320C1KX00 | 925 | 1.013 | 0.880 | 1117 | 1.020 | 0.881 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | ECS ECS-3225SMV-184.32-FN-TR — Active at Mouser |
| C711 | 1 | 330n 50V | KYOCERA AVX KGM15BR71H334KT | 26538 | 0.304 | 0.200 | 7409 | 0.286 | 0.189 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Walsin 0603B334K500CT — Active at Mouser |
| D303 | 1 | RED 0603 | Kingbright APT1608SURCK | 2477301 | 0.144 | 0.100 | 161659 | 0.144 | 0.095 | Active | ROHS3 Compliant | REACH Unaffected | not given | Wurth Elektronik 150060RS75000 — Active at Mouser |
| D901 | 1 | green | Lite-On LTST-C191KGKT | 1478433 | 0.104 | 0.071 | 2185946 | 0.104 | 0.072 | Active | ROHS3 Compliant | REACH Unaffected | not given | Kingbright APT1608SGC — Active at Mouser |
| F701 | 1 | 2A 125V slow Nano2 | Littelfuse 0452002.MRL | 9201 | 2.496 | 1.910 | 25051 | 1.720 | 1.290 | Active | ROHS3 Compliant (Mouser: RoHS Compliant By Exemption) | REACH Unaffected | -55°C ~ 125°C | Littelfuse 0452002.NRL (same part, other reel; no second 125 V source found, ADR-0011 open item 4) — Active at Mouser |
| D701 | 1 | TPSMB91A | Littelfuse TPSMB91A | 0 | 0.458 | 0.296 | 1425 | 0.403 | 0.356 | Active | ROHS3 Compliant (Mouser: RoHS Compliant By Exemption) | REACH Unaffected | -65°C ~ 175°C (TJ) | Littelfuse SMBJ78A (verify, ADR-0011 sourcing) — Active at Mouser |
| SH501 | 1 | Shield frame (cover is the separate MS206-10C line) | Masach Tech Ltd. MS206-10F | 1248 | 1.221 | 1.064 | 1735 | 1.230 | 1.020 | Active | RoHS Compliant (Mouser) | not given | not given | Würth Elektronik 3670206 — Active at Mouser (165 in stock) |
| U402 | 1 | USB2422T-I/MJ | Microchip Technology USB2422T-I/MJ | 21020 | 2.000 | 1.974 | 4995 | 2.000 | 1.980 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | Microchip Technology USB2422-I/MJ (tray packaging of the same part; no pin-compatible second source) — Active at Mouser |
| J905 | 1 | Micro-Fit 3.0 1x3 R/A | Molex 43650-0300 | 24000 | 1.034 | 0.879 | 10464 | 1.040 | 0.824 | Active | ROHS3 Compliant | REACH Unaffected | not given | Wurth Elektronik 66200311022 (WR-MPC3, verify land) — Active at Mouser |
| FB301 FB304 FB305 FB306 | 4 | 600R@100M 0603 | Murata BLM18AG601SN1D | 1958447 | 0.093 | 0.065 | 1237915 | 0.093 | 0.065 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | TDK MPZ1608S601ATA00 — Active at Mouser |
| FB201 FB202 FB203 FB302 FB303 FB402 | 6 | 600R@100M | Murata BLM18KG601SN1D | 1102957 | 0.107 | 0.074 | 1072384 | 0.107 | 0.070 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Taiyo Yuden FBMH1608HM601-T — Active at Mouser |
| FB401 | 1 | 120R | Murata BLM18SG121TN1D | 485461 | 0.154 | 0.106 | 747027 | 0.154 | 0.107 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Bourns MH1608A-121Y (40 mR; verify DCR budget) — Active at Mouser |
| L501 L702 | 2 | 2.2u 20% Isat>=3.9A | Murata DFE322520FD-2R2M=P2 | 6581 | 0.612 | 0.503 | 1732 | 0.612 | 0.504 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C | Bourns SRP3212A-2R2M — Active at Mouser |
| L701 | 1 | DLW5BTM142TQ2L | Murata DLW5BTM142TQ2L | 17058 | 0.843 | 0.694 | 5097 | 0.843 | 0.691 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 105°C | Murata DLW5BTM102TQ2L (1000 ohm, 2.5 A, same land) — Active at Mouser |
| C504 | 1 | 100n 100V X7R | Murata GCJ188R72A104KA01D | 1597423 | 0.106 | 0.065 | 422764 | 0.106 | 0.066 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | KEMET C0603C104K1RACAUTO7411 — Active at DK |
| C507 C508 | 2 | 22u 10V X7R | Murata GCJ31CR71A226KE01K | 2037 | 0.661 | 0.467 | 9867 | 1.350 | 0.990 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Taiyo Yuden MCJCL31LBB7226KTPA01 — Active at Mouser |
| C515 C516 | 2 | 33p | Murata GCM1555C1H330JA16D | 2936 | 0.036 | 0.021 | 0 | 0.036 | 0.021 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (C0G class; DK parameter not fetched) | TDK CGA2B2C0G1H330J050BA — Active at Mouser |
| C403 C505 C509 C510 C511 C512 C513 C514 C605 C710 | 9 | 100n 50V | Murata GCM155R71H104KE02J | 3753598 | 0.035 | 0.020 | 29412 | 0.035 | 0.021 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (X7R class rating)¹ | Samsung CL05B104KB5NNNC — Active at Mouser |
| C328 | 1 | 1n 100V C0G 0603 | Murata GCM1885C2A102JA16D | 330327 | 0.052 | 0.030 | 198259 | 0.067 | 0.038 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (C0G class rating)¹ | TDK C1608C0G2A102J080AA — Active at Mouser |
| C326 C327 | 2 | 220p 100V C0G 0603 | Murata GCM1885C2A221JA16D | 49110 | 0.053 | 0.031 | 6420 | 0.070 | 0.041 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (C0G class rating)¹ | KEMET C0603C221J1GACTU — Active at Mouser |
| C309 C316 C405 C408 C506 | 5 | 1u 16V X7R 0603 | Murata GCM188R71C105KA64D | 500790 | 0.087 | 0.053 | 8548 | 0.119 | 0.073 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (X7R class rating)¹ | TDK C1608X7R1C105K080AC — Active at Mouser |
| C402 | 1 | 1u 25V | Murata GCM188R71E105KA64D | 432021 | 0.110 | 0.068 | 0 | 0.165 | 0.101 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (X7R class rating)¹ | TDK CGA3E1X7R1E105K080AC — Active at Mouser |
| C212 C214 C215 C217 C219 C220 C302 | 7 | 1n 50V C0G | Murata GRM1555C1H102JA01D | 4246886 | 0.034 | 0.020 | 7483802 | 0.034 | 0.020 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL05C102JB5NNNC — Active at Mouser |
| C409 C410 | 2 | 27p 50V | Murata GRM1555C1H270JA01D | 3920485 | 0.021 | 0.012 | 23608 | 0.029 | 0.016 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL05C270JB5NNNC — Active at Mouser |
| C205 C206 C208 C209 C210 C301 C303 C310 C311 C317 C318 C319 C320 C321 C322 C323 C324 C325 C329 C404 C406 C407 C411 C412 C418 C419 | 26 | 100n 16V X7R | Murata GRM155R71C104KA88D | 11192182 | 0.025 | 0.014 | 50000 | 0.036 | 0.020 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (X7R class rating)¹ | YAGEO CC0402KRX7R7BB104 — Active at Mouser |
| C401 | 1 | 10n 50V | Murata GRM155R71H103KA88D | 1745312 | 0.022 | 0.012 | 46904 | 0.031 | 0.017 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL05B103KB5NNNC — Active at Mouser |
| C304 | 1 | 10n 50V C0G 0603 | Murata GRM1885C1H103JA01D | 0 | 0.071 | 0.043 | 10639 | 0.106 | 0.061 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (C0G class rating)¹ | YAGEO CC0603JRNPO9BN103 — Active at Mouser |
| C307 C308 | 2 | 100n 100V X7R 0603 | Murata GRM188R72A104KA35D | 2502538 | 0.087 | 0.053 | 2709000 | 0.129 | 0.079 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung Electro-Mechanics CL10B104KC8NNNC — Active at Mouser |
| C413 | 1 | 4.7u 16V | Murata GRM21BR71C475KE51L | 76139 | 0.072 | 0.043 | 104604 | 0.099 | 0.057 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL21B475KOFNNNE — Active at Mouser |
| C417 | 1 | 10u 16V | Murata GRM21BZ71C106KE15L | 22413 | 0.209 | 0.135 | 2526 | 0.202 | 0.132 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL21B106KOQNNNE — Active at Mouser |
| C216 C218 | 2 | 220n 50V C0G | Murata GRM31C5C1H224JE02L | 23649 | 0.472 | 0.326 | 321267 | 0.472 | 0.326 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (C0G class rating)¹ | Murata GRM31C5C1H224GE02L — Active at Mouser |
| C213 | 1 | 10u 25V X7R | Murata GRM31CR71E106KA12L | 116803 | 0.193 | 0.125 | 2605 | 0.193 | 0.125 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL31B106KAHNNNE — Active at Mouser |
| C703 C704 | 2 | 1u 100V | Murata GRM31CR72A105KA01L | 246924 | 0.425 | 0.291 | 24535 | 0.837 | 0.560 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL31B105KCHNNNE — Active at Mouser |
| U204 U303 U314 | 3 | AQY212EHAX | Panasonic AQY212EHAX | 8881 | 4.464 | 3.976 | 39122 | 2.890 | 2.650 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | Panasonic AQY212EHA — Active at Mouser |
| C706 | 1 | 100u 50V hybrid | Panasonic EEH-ZA1H101P | 0 | 1.340 | 0.951 | 2944 | 1.440 | 1.080 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 105°C | Nichicon GYA1H101MCQ1GS — Active at Mouser |
| C709 | 1 | 22u 50V hybrid | Panasonic EEH-ZA1H220P | 18782 | 1.135 | 0.798 | 26827 | 0.879 | 0.718 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 105°C | Panasonic EEH-ZC1H220P (verify case) — Active at Mouser |
| R322 R325 | 2 | 100R 1% 0805 anti-surge 0.5W | Panasonic ERJ-P06F1000V | 237629 | 0.095 | 0.054 | 437024 | 0.064 | 0.055 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay CRCW0805100RFKEAHP — Active at Mouser |
| R703 R704 | 2 | 220k 1% surge | Panasonic ERJ-P08F2203V | 36494 | 0.117 | 0.069 | 14208 | 0.080 | 0.069 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay CRCW1206220KFKEAHP — Active at Mouser |
| R326 | 1 | 100R 1% 0603 anti-surge | Panasonic ERJ-PA3F1000V | 159283 | 0.073 | 0.041 | 155233 | 0.048 | 0.041 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay CRCW0603100RFKEAHP — Active at Mouser |
| R317 | 1 | 1k 1% 0603 anti-surge | Panasonic ERJ-PA3F1001V | 17043 | 0.073 | 0.041 | 143072 | 0.048 | 0.041 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay CRCW06031K00FKEAHP — Active at Mouser |
| R323 | 1 | 10k 1% 0603 anti-surge | Panasonic ERJ-PA3F1002V | 715008 | 0.073 | 0.041 | 710279 | 0.048 | 0.041 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay CRCW060310K0FKEAHP — Active at Mouser |
| R205 R318 | 2 | 330R 1% | Panasonic ERJ-PA3F3300V | 96885 | 0.073 | 0.041 | 30120 | 0.048 | 0.041 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay Dale CRCW0603330RFKEAHP — Active at Mouser |
| R207 R213 | 2 | 4k7 1% | Panasonic ERJ-PA3F4701V | 56465 | 0.073 | 0.041 | 155122 | 0.048 | 0.041 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay Dale CRCW06034K70FKEAHP — Active at Mouser |
| D703 | 1 | BAT46 100V Schottky | STMicroelectronics BAT46ZFILM | 0 | 0.237 | 0.149 | 20082 | 0.157 | 0.129 | Active | ROHS3 Compliant | REACH Unaffected | 150°C (Max) junction | Diodes Inc. BAT46W-7-F — Active at Mouser |
| C705 | 1 | 10n 100V | Samsung CL21B103KCANNNC | 13820 | 0.040 | 0.023 | 177204 | 0.056 | 0.032 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | KEMET C0805C103K1RACTU — Active at Mouser |
| C702 | 1 | 100n 50V 0805 | Samsung CL21B104KBCNNNC | 3218587 | 0.045 | 0.026 | 19131 | 0.045 | 0.027 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | KEMET C0805C104K5RACTU — Active at Mouser |
| C103 | 1 | 1u 25V X5R 0402 | Samsung Electro-Mechanics CL05A105KA5NQNC | 1073705 | 0.109 | 0.068 | 289843 | 0.185 | 0.113 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 85°C | Murata GRM155R61E105KA12D — Active at Mouser |
| C102 C106 C107 C108 C109 C312 C313 C314 C315 | 9 | 100n 50V X7R 0402 | Samsung Electro-Mechanics CL05B104KB5NNNC | 904777 | 0.053 | 0.031 | 217544 | 0.073 | 0.042 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Murata GCM155R71H104KE02J — Active at Mouser |
| C101 | 1 | 22u 16V X5R 0805 | Samsung Electro-Mechanics CL21A226MOQNNNE | 0 | 0.190 | 0.122 | 236399 | 0.367 | 0.235 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 85°C | Murata GRM219R61C226ME15L — Active at Mouser |
| C201 C202 C203 C204 C207 C211 | 6 | 1u 16V X7R | TDK CGA3E1X7R1C105K080AC | 160904 | 0.063 | 0.038 | 629537 | 0.063 | 0.038 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Samsung CL10B105KO8NNNC — Active at Mouser |
| C416 | 1 | 100n 100V | TDK CGA4J2X7R2A104K125AA | 39784 | 0.102 | 0.063 | 84898 | 0.102 | 0.063 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Murata GCM21BR72A104KA37L — Active at Mouser |
| C414 C415 C501 C502 C503 C707 C708 | 7 | 2.2u 100V | TDK CGA6N3X7R2A225K230AB | 67103 | 0.700 | 0.497 | 113126 | 0.700 | 0.497 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | KEMET C1210C225K1RACAUTO — Active at Mouser |
| J901 J902 | 2 | AUDIO 3.5 mm TRRS | Tensility 54-00177 | 16874 | 0.871 | 0.740 | — | — | — | Active (DK); not listed (MO) | ROHS3 Compliant | REACH Unaffected | -40°C ~ 105°C | Same Sky SJ-43516-SMT-TR (not drop-in: other land, -20 C) — Active at both |
| U401 | 1 | BQ24392QRSERQ1 | Texas Instruments BQ24392QRSERQ1 | 5732 | 1.251 | 1.012 | 5579 | 1.260 | 1.020 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | Texas Instruments BQ24392RSER (commercial, same footprint; 0 stock 2026-12-21, due 2027-01) — Active at Mouser |
| U701 | 1 | LM74800QDRRRQ1 | Texas Instruments LM74800QDRRRQ1 | 24893 | 2.379 | 1.957 | 0 | 2.350 | 1.940 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TJ) | - single source (ADR-0011) |
| U501 | 1 | LMR43620MC3RPERQ1 | Texas Instruments LMR43620MC3RPERQ1 | 0 | 2.869 (MOQ 3000) | 2.869 (MOQ 3000) | 0 | 3.660 | 3.030 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 150°C (TJ) | Texas Instruments LMR43620MSC3RPERQ1 (spread spectrum on; only if sync stays on, verify) — Active at Mouser (0 stock; on order 2705 on 2027-03-04, 21000 on 2027-03-11) |
| U202 | 1 | LP5907MFX-3.0/NOPB | Texas Instruments LP5907MFX-3.0/NOPB | 14199 | 0.525 | 0.413 | 22284 | 0.531 | 0.416 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C | Texas Instruments TPS7A2030PDBVR — Active at Mouser (0 stock; on order 32922 on 2027-01-18) |
| U310 | 1 | SN74LVC1G07DBVR | Texas Instruments SN74LVC1G07DBVR | 114319 | 0.094 | 0.069 | 447067 | 0.099 | 0.074 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | Nexperia 74LVC1G07GV — Active at Mouser (0 stock; on order 153065 on 2027-03-05) |
| U302 U505 | 2 | SN74LVC1G08DBVR | Texas Instruments SN74LVC1G08DBVR | 173768 | 0.081 | 0.060 | 39840 | 0.103 | 0.076 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | Nexperia 74LVC1G08GV,74LVC1G08GV,125 — Active at Mouser (61901 in stock) |
| U313 | 1 | SN74LVC1G11DBVR | Texas Instruments SN74LVC1G11DBVR | 118073 | 0.248 | 0.191 | 18288 | 0.245 | 0.189 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C | Nexperia 74LVC1G11GV (verify pinout) — Active at Mouser (18733 in stock) |
| U308 U311 U312 | 3 | SN74LVC1G17DBVT | Texas Instruments SN74LVC1G17DBVT | 75167 | 0.823 | 0.657 | 29633 | 0.686 | 0.541 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | Diodes Incorporated 74LVC1G17W5-7 — Active at Mouser |
| U309 | 1 | SN74LVC1G32DBVR | Texas Instruments SN74LVC1G32DBVR | 1378 | 0.094 | 0.069 | 2858 | 0.100 | 0.074 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C | Nexperia 74LVC1G32GV — Active at Mouser (0 stock; on order 16297 on 2027-02-19) |
| U502 U503 U504 | 3 | SN74LVC1G80DBVR | Texas Instruments SN74LVC1G80DBVR | 11131 | 0.209 | 0.160 | 28122 | 0.227 | 0.171 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | Nexperia 74LVC1G80GV,125 — Active at Mouser (19739 in stock) |
| U307 U315 | 2 | TCA9534PWR | Texas Instruments TCA9534PWR | 21704 | 1.613 | 1.314 | 6366 | 1.630 | 1.330 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | NXP PCA9534PW (same TSSOP-16 pinout) — Active at Mouser (44417 in stock; PCA9534PW,118) |
| U201 | 1 | TLV320AIC3104IRHBR | Texas Instruments TLV320AIC3104IRHBR | 0 | 3.797 | 3.171 | 51 | 3.880 | 3.210 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | Texas Instruments TLV320AIC3104IRHBT — Active at Mouser |
| U301 | 1 | TLV803EA29RDBZR | Texas Instruments TLV803EA29RDBZR | 3145 | 0.443 | 0.346 | 2593 | 0.350 | 0.272 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TJ) | Diodes Incorporated APX803S-29SR-7 (SR pinout = R pinout; valid from 1.0 V, not 0.7 V: fail-safe rows 1-2 shift) — Active at both |
| D404 | 1 | TPD1E10B06DYAR | Texas Instruments TPD1E10B06DYAR | 176272 | 0.372 | 0.237 | 20582 | 0.458 | 0.293 | Active | Not Applicable (DK); RoHS Compliant (Mouser) | REACH Unaffected | -40°C ~ 125°C (TA) | (verify) any SOD-523 bidirectional ESD diode, VRWM >= 5.5 V, clamp <= 10 V at 1 A |
| D402 D403 D405 | 3 | TPD2E2U06DRLR | Texas Instruments TPD2E2U06DRLR | 46107 | 0.831 | 0.547 | 94 | 0.852 | 0.558 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | STMicroelectronics USBLC6-2SC6 (SOT-23-6, different footprint) — Active at Mouser (0 stock; on order 187883 on 2027-01-20) |
| U406 | 1 | TPS2553DBVR-1 | Texas Instruments TPS2553DBVR-1 | 0 | 0.905 | 0.724 | 11960 | 0.909 | 0.727 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 150°C (TJ) | Diodes Inc. AP22653AW6-7 (pinout vs TPS2553: verify) — Active at Mouser (10648 in stock) |
| U601 U702 | 1 | TPS26600RHFR | Texas Instruments TPS26600RHFR | 650 | 3.736 | 3.114 | 55 | 2.980 | 2.470 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TJ) | Texas Instruments TPS26600PWPR (HTSSOP-16, other land) — Active at Mouser (0 stock; on order 1783 on 2027-02-01) |
| U203 | 1 | TPS7A2018PDBVR | Texas Instruments TPS7A2018PDBVR | 18228 | 0.329 | 0.254 | 0 | 0.318 | 0.244 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TJ) | Texas Instruments LP5907MFX-1.8/NOPB — Active at Mouser (10521 in stock) |
| U405 | 1 | TPS7B8250QDRVRQ1 | Texas Instruments TPS7B8250QDRVRQ1 | 2998 | 1.689 | 1.378 | 705 | 1.730 | 1.410 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C (TA) | Texas Instruments TPS7B8250QWDRVRQ1 (wettable flank, same land) — Active at Mouser (lifecycle 'New Product'; 0 stock, nothing on order) |
| U306 | 1 | TRS3221EIPWR | Texas Instruments TRS3221EIPWR | 0 | 1.424 | 1.156 | 5119 | 1.440 | 1.170 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C | MaxLinear SP3221EEY-L/TR (verify pinout) — Active at Mouser (389 in stock) |
| U403 U404 | 2 | TS3USB221ARSER | Texas Instruments TS3USB221ARSER | 23134 | 0.650 | 0.515 | 916 | 0.585 | 0.461 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 85°C (TA) | onsemi FSUSB42UMX (different footprint; verify) — Active at Mouser (38697 in stock) |
| D401 | 1 | TVS0701DRBR | Texas Instruments TVS0701DRBR | 5090 | 0.882 | 0.583 | 4700 | 0.882 | 0.583 | Active | ROHS3 Compliant | REACH Unaffected | not given | (verify) no pin-compatible second source; any >=7 V stand-off TVS with <=10 uA at 5.5 V |
| R706 R707 | 2 | 49.9k 1% surge | Vishay CRCW120649K9FKEAHP | 11568 | 0.156 | 0.094 | 45656 | 0.108 | 0.095 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Vishay RCS120649K9FKEA (anti-surge; single maker of a stocked pulse-rated 49.9k 1206) — Active at DK (17,185 in stock; Mouser 0, nothing on order) |
| R327 | 1 | 10R 1% 2512 pulse-proof | Vishay CRCW251210R0FKEGHP | 29589 | 0.430 | 0.298 | 28798 | 0.423 | 0.293 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | TE Connectivity CRGP2512F10R — Active at Mouser |
| D706 | 1 | 3.3V low-current zener | Vishay MMSZ4684-E3-08 | 21383 | 0.279 | 0.176 | 0 | 0.201 | 0.176 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 150°C | Micro Commercial Components MMSZ4684-TP — Active at Mouser (363 in stock) |
| D702 | 1 | SMBJ26CA AEC-Q101 | Vishay SMBJ26CAHE3_B/H | 11710 | 0.663 | 0.432 | 4399 | 0.489 | 0.433 | Active | ROHS3 Compliant | DK: REACH Unaffected; Mouser REACH-SVHC: Lead (7439-92-1) | -55°C ~ 150°C (TJ) | Diodes Inc. SMBJ26CAQ-13-F (AEC-Q101) — Active at Mouser |
| D705 | 1 | SMBJ36A | Vishay SMBJ36A-E3/52 | 26196 | 0.332 | 0.210 | 8692 | 0.241 | 0.208 | Active | ROHS3 Compliant (DK); RoHS Compliant By Exemption (Mouser) | REACH Unaffected (DK); Mouser reach_svhc: Lead (7439-92-1) | -55°C ~ 150°C (TJ) | Littelfuse SMBJ36A — Active at Mouser (Littelfuse SMBJ36A, 23788 in stock) |
| J904 | 1 | 61400416021 | Wurth Elektronik 61400416021 | 24440 | 0.885 | 0.749 | 10251 | 0.857 | 0.725 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 105°C | Molex 0676433910 (same land, -40..85 C) — Active at DK |
| FL401 | 1 | 744231091 | Würth Elektronik 744231091 | 159626 | 1.070 | 0.950 | 35449 | 1.070 | 0.950 | Active | ROHS3 Compliant | REACH Unaffected | -40°C ~ 125°C | Murata DLW21SN900SQ2L (2.0 x 1.2, same land; pins 1-2/4-3 = pads 1-4/2-3) — Active at Mouser (292,756 in stock) |
| C701 | 1 | 100n 250V | YAGEO AS1206KKX7RYBB104 | 2805 | 0.492 | 0.334 | 0 | 0.731 | 0.482 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | KEMET C1206X104KARACAUTO — Active at Mouser |
| R309 R320 R324 R330 R501 R502 R503 R506 R611 R612 R711 R715 | 9 | 100k 1% 0402 | YAGEO RC0402FR-07100KL | 8317136 | 0.023 | 0.011 | 14340493 | 0.013 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1003X — Active at Mouser |
| R505 | 1 | 100R 1% | YAGEO RC0402FR-07100RL | 899782 | 0.023 | 0.011 | 10198713 | 0.012 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1000X — Active at Mouser |
| R606 R608 R710 | 1 | 10k 1% | YAGEO RC0402FR-0710KL | 11786990 | 0.023 | 0.011 | 14482357 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Stackpole RMCF0402FT10K0 — Active at Mouser |
| R208 R214 | 2 | 1k 1% | YAGEO RC0402FR-071KL | 2184768 | 0.023 | 0.011 | 1802116 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1001X — Active at Mouser |
| R306 | 1 | 200R 1% 0402 | YAGEO RC0402FR-07200RL | 2578674 | 0.023 | 0.011 | 2131571 | 0.011 | 0.008 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF2000X — Active at both |
| R712 | 1 | 21.5k 1% | YAGEO RC0402FR-0721K5L | 1947769 | 0.024 | 0.011 | 20301 | 0.011 | 0.008 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-2RKF2152X — Active at Mouser |
| R301 | 1 | 22k 1% 0402 | YAGEO RC0402FR-0722KL | 0 | 0.023 | 0.011 | 749944 | 0.016 | 0.008 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF2202X — Active at Mouser |
| R334 | 1 | 270R 1% 0402 | YAGEO RC0402FR-07270RL | 168077 | 0.023 | 0.011 | 463517 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF2700X — Active at Mouser |
| R328 | 1 | 27R 1% 0402 | YAGEO RC0402FR-0727RL | 397670 | 0.023 | 0.011 | 338308 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF27R0X — Active at Mouser |
| R211 R303 R504 | 3 | 330R 1% | YAGEO RC0402FR-07330RL | 2197945 | 0.023 | 0.011 | 665305 | 0.012 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF3300X — Active at Mouser |
| R202 R203 R204 | 3 | 33R | YAGEO RC0402FR-0733RL | 1459986 | 0.023 | 0.011 | 1649508 | 0.012 | 0.007 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C | Panasonic ERJ-2RKF33R0X — Active at Mouser |
| R713 | 1 | 392k 1% | YAGEO RC0402FR-07392KL | 15065 | 0.024 | 0.011 | 0 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-2RKF3923X — Active at Mouser |
| R709 | 1 | 470k 1% | YAGEO RC0402FR-07470KL | 443772 | 0.023 | 0.011 | 38689 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-2RKF4703X — Active at Mouser |
| R302 R332 | 2 | 47k 1% 0402 | YAGEO RC0402FR-0747KL | 0 | 0.023 | 0.011 | 1580702 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF4702X — Active at Mouser |
| R304 R321 R329 | 2 | 4k7 1% 0402 | YAGEO RC0402FR-074K7L | 10231354 | 0.023 | 0.011 | 3479108 | 0.011 | 0.008 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF4701X — Active at Mouser |
| R210 | 1 | 560R 1% | YAGEO RC0402FR-07560RL | 229766 | 0.023 | 0.011 | 1409241 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF5600X — Active at Mouser |
| R714 | 1 | 59k 1% | YAGEO RC0402FR-0759KL | 691120 | 0.024 | 0.011 | 3843 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-2RKF5902X — Active at Mouser |
| JP201 R215 | 2 | 0R MCLK link | YAGEO RC0402JR-070RL | 4695406 | 0.010 | 0.006 | 3284363 | 0.008 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-2GE0R00X — Active at Mouser |
| R708 | 1 | 33k 1% | YAGEO RC0603FR-0733KL | 267533 | 0.028 | 0.014 | 167809 | 0.017 | 0.009 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-3EKF3302V — Active at Mouser |
| R702 | 1 | 3.3k 1% | YAGEO RC0603FR-073K3L | 579783 | 0.028 | 0.014 | 1225947 | 0.014 | 0.008 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-3EKF3301V — Active at Mouser |
| JP302 | 1 | 0R 0603 | YAGEO RC0603JR-070RL | 5532673 | 0.014 | 0.009 | 6289844 | 0.010 | 0.007 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C | Panasonic ERJ-3GEY0R00V — Active at Mouser |
| R701 | 1 | 100k 1% | YAGEO RC0805FR-07100KL | 0 | 0.038 | 0.019 | 1159145 | 0.018 | 0.013 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Panasonic ERJ-6ENF1003V — Active at Mouser |
| JP601 JP602 JP603 JP701 | 1 | 0R | YAGEO RC1206JR-070RL | 875006 | 0.035 | 0.022 | 1296380 | 0.026 | 0.017 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (RC series rating)¹ | Stackpole RMCF1206ZT0R00 — Active at Mouser |
| R705 | 1 | 0.68 1% | YAGEO RL1206FR-7W0R68L | 19207 | 0.241 | 0.161 | 50121 | 0.231 | 0.149 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C | Panasonic ERJ-8RQFR68V — Active at Mouser |
| R201 R209 R212 R402 R416 R417 R426 R428 R429 R435 R436 | 11 | 100k | YAGEO,Yageo RC0402FR-07100KL | 8317136 | 0.023 | 0.011 | 14340493 | 0.013 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1003X — Active at Mouser |
| R101 R103 R109 R111 R308 R310 R311 R312 R313 R314 R315 R316 R319 R333 R335 R336 | 16 | 10k 1% 0402 | YAGEO,Yageo RC0402FR-0710KL | 11786990 | 0.023 | 0.011 | 14482357 | 0.011 | 0.007 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Uniroyal (UniOhm),Vishay 0402WGF1002TCE,CRCW040210K0FKED — Active at Mouser |
| R112 R307 R331 | 3 | 1k 1% 0402 | YAGEO,Yageo RC0402FR-071KL | 2184768 | 0.023 | 0.011 | 1802116 | 0.011 | 0.007 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Panasonic,Vishay CRCW04021K00FKED,ERJ-2RKF1001X — Active at Mouser |
| R409 R414 R415 R418 R421 R422 R423 R425 R427 R430 R432 | 10 | 10k | Yageo RC0402FR-0710KL | 11786990 | 0.023 | 0.011 | 14482357 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1002X — 0402WAF1002TCE not found; 0402WGF1002TCE Active at Mouser; ERJ-2RKF1002X Active at Mouser |
| R403 | 1 | 120k | Yageo RC0402FR-07120KL | 192058 | 0.023 | 0.011 | 153617 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1203X — Active at Mouser |
| R419 | 1 | 12k | Yageo RC0402FR-0712KL | 767640 | 0.023 | 0.011 | 660753 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1202X — Active at Mouser |
| R406 R407 R420 | 3 | 1k | Yageo RC0402FR-071KL | 2185848 | 0.023 | 0.011 | 1812116 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF1001X — Active at Mouser |
| R431 | 1 | 210k | Yageo RC0402FR-07210KL | 57972 | 0.023 | 0.011 | 53167 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF2103X — Active at Mouser |
| R105 R106 | 2 | 22R 1% 0402 | Yageo RC0402FR-0722RL | 5615921 | 0.023 | 0.011 | 1785718 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (series, same as other RC0402) | Uniroyal (UniOhm) 0402WGF220JTCE — Active at Mouser |
| R107 R108 | 2 | 2k2 1% 0402 | Yageo RC0402FR-072K2L | 848630 | 0.023 | 0.011 | 2824165 | 0.013 | 0.009 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (series, same as other RC0402) | Uniroyal (UniOhm) 0402WGF2201TCE — Active at Mouser |
| R408 R410 R411 | 3 | 2.2 | Yageo RC0402FR-072R2L | 79085 | 0.029 | 0.014 | 0 | 0.018 | 0.010 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Vishay CRCW04022R20FKED — Active at Mouser |
| R102 | 1 | 3k3 1% 0402 | Yageo RC0402FR-073K3L | 375275 | 0.023 | 0.011 | 307276 | 0.012 | 0.007 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C (RC series rating)¹ | Uniroyal (UniOhm) 0402WGF3301TCE — Active at Mouser |
| R110 | 1 | 470R 1% 0402 | Yageo RC0402FR-07470RL | 1423373 | 0.023 | 0.011 | 1563619 | 0.011 | 0.007 | Active | RoHS Compliant By Exemption (Mouser) | not given | -55°C ~ 155°C | Uniroyal (UniOhm) 0402WGF4700TCE — Active at Mouser (both) |
| R401 R412 | 2 | 47k | Yageo RC0402FR-0747KL | 0 | 0.023 | 0.011 | 1580702 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2RKF4702X — Active at Mouser |
| R104 | 1 | 499R 1% 0402 | Yageo RC0402FR-07499RL | 833846 | 0.023 | 0.011 | 207853 | 0.013 | 0.008 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (series, same as other RC0402) | Uniroyal (UniOhm) 0402WGF4990TCE — Active at Mouser |
| R413 R433 R434 | 3 | 56k | Yageo RC0402FR-0756KL | 668606 | 0.023 | 0.011 | 294169 | 0.011 | 0.006 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (series, same as other RC0402) | Panasonic ERJ-2RKF5602X — Active at Mouser |
| R404 R405 | 2 | 5.1k | Yageo RC0402FR-075K1L | 1448525 | 0.023 | 0.011 | 1551551 | 0.011 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C (series, same as other RC0402) | Panasonic ERJ-2RKF5101X — Active at Mouser |
| JP401 JP402 JP403 JP404 R437 | 3 | 0R | Yageo RC0402JR-070RL | 4712541 | 0.010 | 0.006 | 3284363 | 0.008 | 0.007 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 155°C | Panasonic ERJ-2GE0R00X — Active at Mouser |
| D707 | 1 | BAT54C | onsemi BAT54CLT1G | 893378 | 0.088 | 0.054 | 0 | 0.063 | 0.054 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 125°C (TJ) | Diodes Incorporated BAT54C-7-F — Active at both (0 in stock at both; Mouser due 2027-04-21) |
| Q302 | 1 | BC857BDW1T1G | onsemi BC857BDW1T1G | 27437 | 0.127 | 0.079 | 505 | 0.155 | 0.095 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 150°C (TJ) | Nexperia BC857BS,115 (ADR-0003 part; same physical pinout, verify) — Active at Mouser |
| Q304 | 1 | BC857BLT1G | onsemi BC857BLT1G | 68916 | 0.075 | 0.046 | 631526 | 0.075 | 0.046 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 150°C (TJ) | Nexperia BC857B,215 — Active at DK |
| Q301 Q303 | 2 | BSS138LT1G | onsemi BSS138LT1G | 715231 | 0.213 | 0.133 | 0 | 0.300 | 0.190 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 150°C (TJ) | onsemi BSS138 (Fairchild),BSS138 (Fairchild; VGS(th) 0.8 V min) — Active at Mouser |
| D704 | 1 | 51V 5% 500mW | onsemi MMSZ5262BT1G | 12671 | 0.102 | 0.063 | 30386 | 0.073 | 0.063 | Active | ROHS3 Compliant | REACH Unaffected | -55°C ~ 150°C | Diodes Inc. BZT52C51-7-F — Active at Mouser |
| SH501 (cover) | 1 | Snap-on shield cover for SH501² | Masach Tech Ltd. MS206-10C | 1268 | 1.266 | 1.103 | 1793 | 1.270 | 0.651 | Active | RoHS Compliant (Mouser) | not given | not given | Würth Elektronik 3671206 — Active at Mouser (85 in stock) |

² Not a schematic symbol: the snap-on cover for the SH501 frame (MS206-10F) is bought separately, qty 1 per board.
