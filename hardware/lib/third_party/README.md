<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-SA-4.0
-->

# hardware/lib/third_party

Symbols, footprints and 3D models **copied or adapted from the KiCad libraries**
go here, in `symbols/`, `footprints/` (`<lib>.pretty/`) and `3dmodels/`, never
in the project's own `hardware/lib/{symbols,footprints,3dmodels}/`.

They stay under **CC-BY-SA-4.0**, and so do your changes to them: ShareAlike
doesn't allow adding the project's NonCommercial terms. `REUSE.toml` gives
everything below this folder `CC-BY-SA-4.0`, ahead of the `hardware/**`
default (`CC-BY-NC-SA-4.0`). They are third-party components, outside the
project's non-commercial and commercial terms.

For each item, in the same PR:

- add a row to "Currently included" in [`THIRD_PARTY.md`](../../../THIRD_PARTY.md)
  (source library and pinned commit, modifications) and a `hardware` row to its
  "Release notices" table;
- keep the item's attribution; reference it from the board library tables with
  a `${KIPRJMOD}`-relative path.

Material under other terms (for example a vendor's 3D model) needs its own
`REUSE.toml` block or file header and its own `THIRD_PARTY.md` rows; check
that its terms allow redistribution first. This README is CC-BY-SA-4.0 like
the folder.
