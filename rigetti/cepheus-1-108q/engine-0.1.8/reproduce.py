#!/usr/bin/env python3
"""Check the Cepheus engine 0.1.8 replay receipts."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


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
    if len(receipts) != 36:
        fail("expected 36 receipts")
    by_id = {}
    for path in receipts:
        document = json.loads(path.read_text(encoding="utf-8"))
        if document.get("engine_version") != "0.1.8" or document.get("status") != "COMPLETED":
            fail(f"unexpected receipt {path.name}")
        if document.get("device") != "Cepheus-1-108Q":
            fail("device label differs")
        by_id[document["local_id"]] = document
    bell = by_id["bell_zz_ry_3pi4_1000__openqasm3_syntax__calibrated"]
    if round(float(bell["mitigated_expectation"]), 6) != -0.705051:
        fail("calibrated bell expectation differs")
    if bell.get("calibration_applied") is not True:
        fail("calibrated bell card flag differs")
    plain = by_id["bell_zz_ry_pi4_1000__sdk__uncalibrated"]
    if round(float(plain["mitigated_expectation"]), 6) != 0.570657:
        fail("pi/4 bell expectation differs")
    if plain.get("calibration_applied") is not False:
        fail("uncalibrated bell card flag differs")
    print(json.dumps({"receipts": 36}, sort_keys=True))


if __name__ == "__main__":
    main()
