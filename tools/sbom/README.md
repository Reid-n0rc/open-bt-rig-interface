<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# Firmware SBOM generator (`tools/sbom`)

Generates and validates a deterministic **CycloneDX 1.5** JSON Software Bill of
Materials (SBOM) for firmware releases (`REQ-REG-017`). Python 3 standard
library only (MIT-licensed scripts; this README is CC-BY-4.0).

## How it pairs with `tools/notices/notices.py`

Both tools read from the single third-party ledger in
[`THIRD_PARTY.md`](../../THIRD_PARTY.md) and license texts in
[`LICENSES/`](../../LICENSES/):

- [`tools/notices/notices.py`](../notices/notices.py) renders human-readable
  `THIRD_PARTY_NOTICES` (copyright lines, upstream `NOTICE`/`COPYING` files,
  and full license texts) for firmware and hardware releases.
- `tools/sbom/make_sbom.py` renders machine-readable CycloneDX 1.5 JSON for
  `firmware`-scoped components only (excluding hardware-only and host-test-only
  components such as Unity), expands multi-package ESP Component Registry rows
  into individual `pkg:generic/<namespace>/<package>@<version>` PURL entries,
  and cross-checks pinned dependencies against
  [`firmware/platform/esp-idf/main/idf_component.yml`](../../firmware/platform/esp-idf/main/idf_component.yml).

## Usage

Validate the ledger, `idf_component.yml` version pins, SPDX license texts, and
generated CycloneDX 1.5 structure:

```sh
python3 tools/sbom/make_sbom.py --check
```

Generate a deterministic SBOM for a release tag (writes UTF-8 JSON with 2-space
indentation and a trailing newline, omitting `metadata.timestamp` by default so
repeated runs are byte-identical):

```sh
python3 tools/sbom/make_sbom.py --release fw-v1.0.0 --output build/fw-v1.0.0-sbom.cdx.json
```

Omit `--output` and `--check` to print the CycloneDX JSON to stdout. Pass
`--timestamp 2026-12-22T12:00:00Z` if a release workflow wants an explicit
ISO-8601 UTC `metadata.timestamp`.

Verify an ESP-IDF build's `managed_components/` directory against the SBOM (and
record package URLs/repositories from each `*/idf_component.yml` into
`externalReferences`):

```sh
python3 tools/sbom/make_sbom.py \
  --managed-components firmware/platform/esp-idf/managed_components \
  --release fw-v1.0.0 \
  --output build/fw-v1.0.0-sbom.cdx.json
```

## Tests

```sh
python3 -m unittest discover -v -s tools/sbom -p 'test_*.py'
```
