<!-- Use docs/style-guide.md for issue and PR writing conventions. -->
Closes #

## Summary

## Checklist
- [ ] Linked issue above; the branch is named `<type>/<issue#>-<slug>` and targets `dev`
- [ ] Commits signed (SSH or GPG): preferred, not required
- [ ] Tests/checks added or run (unit tests, ERC/DRC, `uvx reuse lint`)
- [ ] KiCad changes follow `CONTRIBUTING.md` and `docs/developer-guide.md` (KiCadRoutingTools for PCB layout/routing, `kicad-cli` ERC/DRC clean); `KICAD_VERSION` unchanged, or bumped to match the files
- [ ] Silkscreen revision uses `${REVISION}` (hardware PRs)
- [ ] New files have SPDX headers or a `REUSE.toml` entry (hardware: CC-BY-NC-SA-4.0, firmware: PolyForm-Noncommercial-1.0.0, protocol/tools/CI: MIT, docs: CC-BY-4.0)
- [ ] I agree to the contributor terms in `CONTRIBUTING.md`
- [ ] Third-party material (if any) recorded in `THIRD_PARTY.md` with its notices
- [ ] Docs, ADRs and constraints updated if a decision or a verified value changed
