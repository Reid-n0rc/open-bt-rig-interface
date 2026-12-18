#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Build the fuzz seed corpus from the golden vectors in protocol/vectors/.

    python3 firmware/test/fuzz/gen_corpus.py --out build/fw-fuzz/seeds

Writes one directory per fuzz target (rx_stream, decode_payload, codec,
cfg), one file per seed, named by its SHA-1 as libFuzzer does. Each seed
starts with the control byte(s) its target documents. The host build runs
this at build time, so the seeds always follow the current JSON; nothing
binary is committed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
VECTORS = ROOT / "protocol" / "vectors"

# fuzz_codec.c selectors.
SEL_COBS, SEL_CONFIG, SEL_INFO, SEL_FRAME, SEL_TLV, SEL_TRUST = range(6)

# fuzz_rx_stream.c control bytes: whole stream, two chunk patterns, and a
# peer that accepts only max_payload 256.
RX_CTLS = (0x00, 0x05, 0x2A, 0x80)

# fuzz_cfg.c mode bytes (bit 0 = 1: header and CRC added): a few boards.
CFG_MODES = (0x01, 0x03, 0x0D, 0xFF)


def load(name: str) -> dict:
    return json.loads((VECTORS / f"{name}.json").read_text())


def seeds() -> dict[str, list[bytes]]:
    messages = load("messages")["messages"]
    framing = load("framing")
    gatt = load("gatt")
    out: dict[str, list[bytes]] = {"rx_stream": [], "decode_payload": [], "codec": [], "cfg": []}

    wires = [bytes.fromhex(m["wire_hex"]) for m in messages]
    wires += [bytes.fromhex(v["wire_hex"]) for v in framing["invalid"]]
    wires.append(bytes.fromhex(framing["stream"]["wire_hex"]))
    wires.append(bytes.fromhex(gatt["chunking"]["wire_hex"]))
    for ctl in RX_CTLS:
        out["rx_stream"] += [bytes([ctl]) + w for w in wires]
        out["rx_stream"].append(bytes([ctl]) + b"".join(wires))

    records: list[bytes] = []
    for m in messages:
        t = int(m["type"], 16)
        payload = bytes.fromhex(m["payload_hex"])
        out["decode_payload"].append(bytes([t, m["token"]]) + payload)
        out["codec"].append(bytes([SEL_FRAME]) + bytes.fromhex(m["frame_hex"]))
        if m["message"] == "CAPS":
            out["codec"].append(bytes([SEL_TLV]) + payload)
        elif m["message"] == "TRUST_LIST":
            out["codec"].append(bytes([SEL_TRUST]) + payload)
        elif m["message"] in ("CONFIG", "CONFIG_SET"):
            record = payload if m["message"] == "CONFIG" else payload[1:]
            records.append(record)
            out["codec"].append(bytes([SEL_CONFIG]) + record)

    # COBS: a room byte (fuzz_codec.c), then the data.
    for v in framing["cobs"]:
        for data in (bytes.fromhex(v["encoded_hex"]), bytes.fromhex(v["decoded_hex"])):
            for room in (0xFF, max(len(data) - 2, 0)):
                out["codec"].append(bytes([SEL_COBS, room]) + data)
    for key in ("info", "info_pairing_open"):
        out["codec"].append(bytes([SEL_INFO]) + bytes.fromhex(gatt[key]["value_hex"]))

    for mode in CFG_MODES:
        out["cfg"] += [bytes([mode, 1]) + r for r in records]
        out["cfg"].append(bytes([mode, len(records)]) + b"".join(records))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    for target, items in seeds().items():
        d = args.out / target
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        for data in items:
            (d / hashlib.sha1(data).hexdigest()).write_bytes(data)
    (args.out / "stamp").write_text("ok\n")


if __name__ == "__main__":
    main()
