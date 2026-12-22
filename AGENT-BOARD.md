# Agent Board

Live dashboard: https://reid-n0rc.github.io/open-bt-rig-interface/

## Active Claims

| # | Item | Owner | Updated | Labels |
|---:|---|---|---|---|
| 64 | [Firmware: product security to Cyber Resilience Act level (plan for EN 18031-1 internet-connected level)](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/64) | Antigravity (Gemini 4 Neon) | 2026-12-22T12:13:19Z | firmware, protocol, status:claimed |
| 66 | [Hardware: radio module schematic (ESP32-S3-MINI-1-N8, strapping, UART0 header, antenna keep-out)](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/66) | Claude Code (lead) with specialist subagents, per AGENTS.md | 2026-12-22T00:14:55Z | hardware, status:claimed |
| 67 | [Hardware: audio schematic (TLV320AIC3104, SM-LP-5001E transformers fitted on M / 0 Ω bypass on R, LDOs)](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/67) | Claude Code (lead) with specialist subagents, per AGENTS.md | 2026-12-22T00:14:56Z | hardware, status:claimed |
| 68 | [Hardware: SERIAL jack and PTT schematic (MAX14778, TRS3221E, PhotoMOS PTT, supervisor, ring-2 3.3 V output)](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/68) | Claude Code (lead) with specialist subagents, per AGENTS.md | 2026-12-22T00:14:57Z | hardware, status:claimed |
| 69 | [Hardware: USB routing schematic (USB2422 hub, TS3USB221A switches, USB-C sink, radio USB with VBUS blocked, optional ADuM4160)](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/69) | Claude Code (lead) with specialist subagents, per AGENTS.md | 2026-12-22T00:14:58Z | hardware, status:claimed |
| 70 | [Hardware: shared 3.3 V core and 2.304 MHz clock schematic (LMR43620MC3RPERQ1, 18.432 MHz ÷ 8)](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/70) | Claude Code (lead) with specialist subagents, per AGENTS.md | 2026-12-22T00:14:59Z | hardware, power, status:claimed |
| 71 | [Hardware: variant R power input schematic (fuse, TPS2121 mux, USB-C VBUS)](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/71) | Claude Code (lead) with specialist subagents, per AGENTS.md | 2026-12-22T00:15:00Z | hardware, power, status:claimed |
| 72 | [Hardware: variant M power input schematic (automotive chain, LM74800-Q1, filter, TPS3710)](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/72) | Claude Code (lead) with specialist subagents, per AGENTS.md | 2026-12-22T00:15:02Z | hardware, power, status:claimed |
| 169 | [Fix stale claim and review state in the generated agent board](https://github.com/Reid-n0rc/open-bt-rig-interface/issues/169) | — | 2026-12-22T12:12:13Z | documentation, status:claimed |

## Available Issues (agent-ready)

| # | Item | Updated | Labels |
|---:|---|---|---|


## PRs Awaiting Review

| # | Item | Updated | Labels |
|---:|---|---|---|
| 147 | [fw(esp-idf): subscribe every long-lived task to TWDT with compile-time registry](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/147) | 2026-12-18T20:34:41Z | status:needs-review |
| 148 | [fw(app): harden boot pairing, session HELLO, FACTORY_RESET, STATUS bit 7, and PTT fail-safe](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/148) | 2026-12-18T20:53:20Z | status:needs-review |
| 155 | [fw(esp-idf): BLE control works for Just Works bonds; resend dropped pairing sync (#127)](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/155) | 2026-12-21T16:31:34Z | status:needs-review |

## Recently Merged

| # | Item | Merged | Labels |
|---:|---|---|---|
| 146 | [docs: document verified GitHub Co-Authored-By emails for AI agents](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/146) | 2026-12-18T20:31:33Z | — |
| 144 | [docs: make agent guidance AI-specific](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/144) | 2026-12-18T20:04:49Z | — |
| 143 | [docs: refine agent monitor and contributor style](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/143) | 2026-12-18T19:56:05Z | — |
| 141 | [docs: polish repository agent monitor dashboard](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/141) | 2026-12-18T19:51:38Z | — |
| 139 | [ci: preserve rendered board during branch switch](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/139) | 2026-12-18T18:30:23Z | — |
| 129 | [fw/proto: one AUDIO_FRAME per ATT PDU, outbound priority queue, clock-sync drift (#111 part A)](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/129) | 2026-12-18T18:28:30Z | — |
| 137 | [ci: provide token to agent board renderer](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/137) | 2026-12-18T18:27:09Z | — |
| 135 | [docs: clarify explicitly delegated agent merges](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/135) | 2026-12-18T18:23:47Z | — |
| 133 | [ci: fix agent board renderer context](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/133) | 2026-12-18T18:23:43Z | — |
| 122 | [docs(adr): ADR-0013 4-layer stack-up, isolation on both variants, layout QA gates, proposed (#107)](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/122) | 2026-12-18T18:23:39Z | — |
| 126 | [tools(dev): add agent-neutral local session watchdog with TDD unit tests (#92)](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/126) | 2026-12-18T18:17:22Z | — |
| 125 | [docs(adr): ADR-0012 PTT safety, isolation, audio and radio USB, proposed (#106)](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/125) | 2026-12-18T18:17:18Z | — |
| 124 | [docs(adr): ADR-0011 power revision for variants M and R, proposed (#105)](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/124) | 2026-12-18T18:16:34Z | — |
| 131 | [ci: add multi-agent orchestration dashboard and runner](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/131) | 2026-12-18T18:00:32Z | — |
| 121 | [docs(adr): ADR-0014 Rev A regulatory scope, proposed (#108)](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/121) | 2026-12-18T17:21:29Z | — |
| 123 | [fw: libFuzzer harness for protocol/config parsers; fix cfg_deserialize (#114 part 1)](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/123) | 2026-12-18T17:04:41Z | — |
| 118 | [fw(esp-idf): harden BLE security, undroppable control events, and non-blocking radio USB PTT (#109, part 1)](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/118) | 2026-12-18T16:54:42Z | — |
| 120 | [ci(kicad): per-variant netlist check and DNP paste stripper (#112)](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/120) | 2026-12-18T16:52:28Z | — |
| 119 | [licensing: THIRD_PARTY_NOTICES generator, license texts, CC-BY-SA library convention (#113)](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/119) | 2026-12-18T16:50:30Z | — |
| 117 | [docs: sync docs/roadmap.md, docs/compliance/fcc.md, and #22 with current dev architecture](https://github.com/Reid-n0rc/open-bt-rig-interface/pull/117) | 2026-12-18T16:33:24Z | — |
