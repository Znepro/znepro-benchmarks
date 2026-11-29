#!/usr/bin/env python3
"""Check the Aspen-M3 engine 0.1.8 CHSH replay."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPECTED = {
    "aspen_m3_chsh_diqrng__a0b0": 0.677827,
    "aspen_m3_chsh_diqrng__a0b1": 0.602397,
    "aspen_m3_chsh_diqrng__a1b0": 0.563900,
    "aspen_m3_chsh_diqrng__a1b1": -0.599252,
}


def fail(message: str) -> None:
    raise SystemExit(message)


def guard() -> None:
    if os.environ.get("ZNEPRO_API_KEY") or os.environ.get("ZNEPRO_API_URL"):
        fail("unset API credentials before this offline command")
    blocked = re.compile("|".join(("n" + "t_", "saving" + "_point", "twin" + "_clone", "td" + "f", "/Us" + "ers/", "artifacts" + ".znepro.com")))
    for path in HERE.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".json", ".md"} and blocked.search(path.read_text(encoding="utf-8")):
            fail(f"blocked token in {path.name}")


def main() -> None:
    guard()
    receipts = list((HERE / "receipts").rglob("*.json"))
    if len(receipts) != 4:
        fail("expected 4 receipts")
    for path in receipts:
        document = json.loads(path.read_text(encoding="utf-8"))
        if document.get("engine_version") != "0.1.8" or document.get("calibration_applied") is not False:
            fail(f"unexpected receipt {path.name}")
        expected = EXPECTED[document["local_id"]]
        if round(float(document["mitigated_expectation"]), 6) != expected:
            fail(f"expectation differs for {document['local_id']}")
    print(json.dumps({"receipts": 4}, sort_keys=True))


if __name__ == "__main__":
    main()
