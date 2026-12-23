<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-NC-SA-4.0
-->

# hardware/boards

KiCad projects, one folder per board and revision: `hardware/boards/<board>/rev<X>/`. Revision A is one board, `interface/revA/`, built as KiCad 10 design variants `R` and `M` (docs/decisions/ADR-0006-variants-and-board-strategy.md); a future variant that needs its own copper gets its own board folder (for example `interface-U/`) with its own design variant. Each holds the `.kicad_pro`, `.kicad_sch`, `.kicad_pcb`, project library tables and any `.kicad_jobset`. Use KiCad >= the version in `KICAD_VERSION` (schematics edited directly/via scripts or in the KiCad GUI; PCB placement and routing with `KiCadRoutingTools` and/or the KiCad GUI; verified with `kicad-cli` ERC/DRC — see `AGENTS.md`). The title-block revision must match the `rev<X>` folder, and the front silkscreen shows `${VARIANT}`, `${REVISION}` and `${ISSUE_DATE}`. Fabrication outputs are exported per variant (`--variant R`, `--variant M`), never from the default variant. Fabrication outputs are CI-generated and never committed. License: CC-BY-NC-SA-4.0 (non-commercial; see COMMERCIAL.md).

## interface/revA design notes (#21)

Created by script in KiCad 10 file format (`KICAD_VERSION`); check every edit with `kicad-cli` ERC/DRC and `tools/kicad_ci/`. Don't save these files from a newer KiCad without bumping `KICAD_VERSION`.

### Sheets, libraries and reference designators

| Sheet | Symbols | References | Issue | Variants |
|---|---|---|---|---|
| `module` | `obri_module` | 100–199 | #66 | R, M |
| `audio` | `obri_audio` | 200–299 | #67 | R, M |
| `serial_ptt` | `obri_serial_ptt` | 300–399 | #68 | R, M |
| `usb` | `obri_usb` | 400–499 | #69 | R, M |
| `core_clock` | `obri_core_clock` | 500–599 | #70 | R, M |
| `power_in_R` | `obri_power_in_R` | 600–699 | #71 | R (DNP on M, sheet level) |
| `power_in_M` | `obri_power_in_M` | 700–799 | #72 | M (DNP on R, sheet level) |
| root (connectors) | `obri_connectors` | 900–999 | — | R, M |

The 800s stay unused (ADR-0013 Decision 6). There is no isolation sheet (ADR-0012). Each sheet and its symbol library has one owner at a time; footprints go in `hardware/lib/footprints/obri.pretty/`, one file each.

### Stack-up (ADR-0013 Decision 1)

JLCPCB `JLC04161H-7628`, 1.6 mm (1.586 mm), lead-free HASL. Order it with the stack-up named and impedance control selected.

| Layer | KiCad name (user name) | Copper | Use |
|---|---|---|---|
| L1 | `F.Cu` | 1 oz | All parts, every critical net |
| — | prepreg 7628, 0.2104 mm, Dk 4.4 | | |
| L2 | `In1.Cu` (`GND`) | 0.5 oz | Ground plane, no tracks; cut only by `KEEPOUT_ANTENNA` |
| — | core, 1.065 mm, Dk 4.6 | | |
| L3 | `In2.Cu` (`Power`) | 0.5 oz | 3.3 V and analog pours, non-critical routing, ground flood |
| — | prepreg 7628, 0.2104 mm, Dk 4.4 | | |
| L4 | `B.Cu` | 1 oz | Non-critical routing, ground flood; no parts |

USB pairs: 90 Ω differential on L1 over L2, set in net class `CRIT_USB` and `interface.kicad_dru` as **0.25 mm width / 0.15 mm gap**, a 2D field-solver estimate. **(verify)** against JLCPCB's impedance calculator for this stack-up before the critical layout phase (#76), and record the calculator values here.

### Net classes and net names

Critical classes are assigned by net-name pattern in `interface.kicad_pro`, so name nets with these prefixes (a sheet path in front, `/usb/…`, also matches):

| Class | Net name pattern | Nets | Rules |
|---|---|---|---|
| `CRIT_SW` | `SW_*` | Buck input loop, switch node, boot | 0.5 mm track, L1 only |
| `CRIT_CLK` | `CLK_*` | 18.432 MHz, 2.304 MHz and branches, hub crystal | L1 only |
| `CRIT_USB` | `USB*_DP*`, `USB*_DN*` | Every USB D+/D− segment | 90 Ω pair, L1, no vias |
| `CRIT_AUDIO` | `AUD_*` | Codec analog in/out to the AUDIO jack, analog rails and references | Routed with its ground return, L1 |
| `CRIT_HV` | `HV_*` | Variant M nets above 50 V | ≥ 0.8 mm clearance and creepage (`.kicad_dru`); 0805 minimum part size |
| `CRIT_PTT` | `PTT_*` | `PTT_REQ`, supervisor reset, PTT gate, PhotoMOS drive | — |
| `Power` | (assigned per net) | Supply rails | 0.5 mm track |
| `Default` | everything else | | 0.2 mm track, 0.15 mm clearance |

Board minimums follow [pcb-fabrication §3](../../docs/requirements/pcb-fabrication.md#3-design-rules): 0.15/0.15 mm track and clearance, 0.3/0.6 mm vias, 0.15 mm annular ring, 0.5 mm hole to hole, 0.3 mm copper to edge, silkscreen text ≥ 1.0 mm high and 0.15 mm thick. KiCad 10.0.6's rule parser supports the `creepage` constraint used for `CRIT_HV`.

### Variants

`R` ("radio DC or USB-C powered") and `M` ("mobile 12 V") are declared in the project (`schematic.variants`) and the board (`variants`). The DNP of each power-input sheet is set on its sheet instance in the root schematic. `<Default>` fits everything and is for ERC, DRC and review only; its title block prints an empty variant.

### Still to do in later issues

- `KEEPOUT_ANTENNA` rule area on all four copper layers, when the module is placed (#66, #76).
- The board outline is a 66 × 66 mm placeholder; layout sets the real size (#76).
- The DC input connector part and pinout (ADR-0006 Decision 5), with the power sheets (#71, #72).
- `interface.kicad_jobset` runs ERC, DRC (parity, zone refill), the schematic PDF, Gerbers and drill into `outputs/` (ignored by git). Release exports add `--variant R` or `--variant M` (#77).
