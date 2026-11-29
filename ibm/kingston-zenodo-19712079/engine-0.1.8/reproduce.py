#!/usr/bin/env python3
"""Rebuild the Kingston engine 0.1.8 means from local receipts."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPECTED = {"three_scale": (180, 0.608264, 0.686500), "single_scale": (180, 0.543191, 0.485029)}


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
    total = 0
    for protocol, (count, mean, median) in EXPECTED.items():
        errors = []
        for path in (HERE / "receipts" / protocol).glob("*.json"):
            document = json.loads(path.read_text(encoding="utf-8"))
            if document.get("engine_version") != "0.1.8" or document.get("backend") != "ibm_kingston":
                fail(f"unexpected receipt {path.name}")
            if document.get("calibration_applied") is not False or document.get("protocol") != protocol:
                fail(f"protocol flag differs for {path.name}")
            errors.append(abs(float(document["mitigated_expectation"]) - float(document["ideal_expectation"])))
        if len(errors) != count:
            fail(f"receipt count differs for {protocol}")
        errors.sort()
        mid = len(errors) // 2
        got_median = (errors[mid - 1] + errors[mid]) / 2
        if round(sum(errors) / len(errors), 6) != mean or round(got_median, 6) != median:
            fail(f"error summary differs for {protocol}")
        total += len(errors)
    if total != 360:
        fail("expected 360 receipts")
    print(json.dumps({"receipts": 360}, sort_keys=True))


if __name__ == "__main__":
    main()
