<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# docs/decisions

Architecture Decision Records (ADRs). Copy [`ADR-0000-template.md`](ADR-0000-template.md) to `ADR-NNNN-<slug>.md`, one decision per file. Once accepted, an ADR is never edited; a later ADR supersedes it.

## Index

Accepted ADRs: **ADR-0008**, **ADR-0011**, **ADR-0012**, **ADR-0013**, **ADR-0014**, **ADR-0017**, and **ADR-0018**.

| ADR | Title | Status | Supersedes / Superseded by |
|---|---|---|---|
| ADR-0002 | [Audio codec TLV320AIC3104 and Bourns SM-LP-5001 isolation transformers](ADR-0002-audio-codec.md) | proposed | Superseded in part by [ADR-0012](ADR-0012-safety-isolation-audio-radio-usb.md) (transformers, bypass links, differential line-out TX drive, attenuator circuit removed/replaced; codec, clocking, LDOs, RF hardening stand) |
| ADR-0003 | [Radio interface circuits: SERIAL-jack switching, fail-safe PTT, no radio VBUS, and USB routing](ADR-0003-radio-interface-circuits.md) | proposed | Superseded in part by [ADR-0012](ADR-0012-safety-isolation-audio-radio-usb.md) (PTT supervisor/drive, no radio VBUS, Decision 5 jack isolation, S1/S2 default disconnected, ADuM4160, ring-2 fault handling) |
| ADR-0004 | [Variant M 12 V power front end: LM74800-Q1 load-dump cut-off, single-stage 3.3 V buck synchronized at 2.304 MHz, brownout with PTT forced off](ADR-0004-power-automotive.md) | proposed | Superseded in part by [ADR-0011](ADR-0011-power-revision.md) (transient parts, VS clamp, hybrid capacitor/damper, TPS3710 removed, USB-C power on M) and [ADR-0012](ADR-0012-safety-isolation-audio-radio-usb.md) (isolated-supply clock/load removed) |
| ADR-0005 | [Variant R power from the radio's accessory DC pin or USB-C, input only, one synchronized 3.3 V buck](ADR-0005-power-radio-usbc.md) | proposed | Superseded in part by [ADR-0011](ADR-0011-power-revision.md) (TPS26600 eFuse input, 0.75 A fuse, SMBJ18CA, BC 1.2, staged USB-C power, radio VBUS budget) and [ADR-0012](ADR-0012-safety-isolation-audio-radio-usb.md) (TLV803EA29 supervisor on both variants, switched radio VBUS) |
| ADR-0006 | [One board with KiCad 10 design variants R and M; folder layout, tags and silkscreen variant marking](ADR-0006-variants-and-board-strategy.md) | proposed | Superseded in part by [ADR-0013](ADR-0013-pcb-stackup-and-tooling.md) (4-layer `JLC04161H-7628`, no isolation barrier/fitting, DNP paste stripping, QA gates, per-block libraries), [ADR-0011](ADR-0011-power-revision.md) (M on USB-C, USB4105-GF-A), and [ADR-0012](ADR-0012-safety-isolation-audio-radio-usb.md) (no isolation, no ADuM4160) |
| ADR-0007 | [One framed message stream over BLE GATT, L2CAP CoC and wired USB (network and serial)](ADR-0007-protocol.md) | proposed | — |
| ADR-0008 | [Bluetooth LE and wired USB-C host links on the ESP32-S3-MINI-1, with a common radio side](ADR-0008-host-links-esp32-s3.md) | **accepted** (2026-09-24) | Radio VBUS switch consequence (superseded by ADR-0003) restored by [ADR-0012](ADR-0012-safety-isolation-audio-radio-usb.md) |
| ADR-0009 | [EU conformity is a design requirement for every variant](ADR-0009-eu-compliance.md) | proposed | Superseded in part by [ADR-0014](ADR-0014-rev-a-regulatory-scope.md) (non-commercial reference-design scope; EU conformity, CE/WEEE artwork, CRA Art. 14 and support period sit with whoever places units on a market) |
| ADR-0010 | [Enclosure CAD in plain OpenSCAD, driven by one board parameter file](ADR-0010-enclosure-cad.md) | proposed | — |
| ADR-0011 | [Power front-end revision: variant M transient chain and VS supply, variant R eFuse input, one 2.2 µH buck inductor, USB-C power on both variants, USB power limits](ADR-0011-power-revision.md) | **accepted** (2026-12-23) | Supersedes in part [ADR-0004](ADR-0004-power-automotive.md), [ADR-0005](ADR-0005-power-radio-usbc.md), and [ADR-0006](ADR-0006-variants-and-board-strategy.md) (open question 4, USB-C receptacle) |
| ADR-0012 | [Safety, isolation, audio and radio USB power: switched radio VBUS, one PTT supervisor, no galvanic isolation, direct-coupled audio](ADR-0012-safety-isolation-audio-radio-usb.md) | **accepted** (2026-12-23) | Supersedes in part [ADR-0002](ADR-0002-audio-codec.md), [ADR-0003](ADR-0003-radio-interface-circuits.md), [ADR-0004](ADR-0004-power-automotive.md), [ADR-0005](ADR-0005-power-radio-usbc.md), and [ADR-0006](ADR-0006-variants-and-board-strategy.md); restores [ADR-0008](ADR-0008-host-links-esp32-s3.md) radio VBUS switch |
| ADR-0013 | [4-layer JLC04161H-7628 stack-up, no isolation barrier, and the layout and pin-map QA gates](ADR-0013-pcb-stackup-and-tooling.md) | **accepted** (2026-12-23) | Supersedes in part [ADR-0006](ADR-0006-variants-and-board-strategy.md) (4-layer stack-up, no isolation barrier/fitting, DNP paste stripping, QA gates, per-block libraries) |
| ADR-0014 | [Revision A regulatory scope: a non-commercial reference design; market obligations sit with whoever places units on a market](ADR-0014-rev-a-regulatory-scope.md) | **accepted** (2026-12-18) | Supersedes in part [ADR-0009](ADR-0009-eu-compliance.md) (§7); superseded in part by [ADR-0017](ADR-0017-update-signing-deferred.md) (§5 update signing and production servicing) |
| ADR-0017 | [Update signing designed in but not enabled until EU sales; no production-locked units before signed OTA](ADR-0017-update-signing-deferred.md) | **accepted** (2026-12-24) | Supersedes in part [ADR-0014](ADR-0014-rev-a-regulatory-scope.md) (§5); superseded in part by [ADR-0018](ADR-0018-firmware-update-policy.md) (signing before EU sales) |
| ADR-0018 | [Firmware update policy: open USB flashing for owner firmware, authorized Bluetooth updates, no signing or locked units for now](ADR-0018-firmware-update-policy.md) | **accepted** (2026-12-24) | Supersedes in part [ADR-0017](ADR-0017-update-signing-deferred.md) and [ADR-0014](ADR-0014-rev-a-regulatory-scope.md) §5 |
