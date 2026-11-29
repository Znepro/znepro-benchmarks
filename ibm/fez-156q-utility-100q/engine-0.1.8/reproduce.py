#!/usr/bin/env python3
"""Rebuild the utility-scale engine 0.1.8 means from local receipts."""

from __future__ import annotations

import json
import os
import re
from collections import defaultdict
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
    grouped = defaultdict(list)
    widths = defaultdict(list)
    receipts = list((HERE / "receipts").rglob("*.json"))
    if len(receipts) != 243:
        fail("expected 243 receipts")
    for path in receipts:
        document = json.loads(path.read_text(encoding="utf-8"))
        if document.get("engine_version") != "0.1.8" or document.get("status") != "COMPLETED":
            fail(f"unexpected receipt {path.name}")
        error = abs(float(document["mitigated_expectation"]) - float(document["reference"]))
        grouped[document["arm"]].append(error)
        if document["arm"] == "in_session_card":
            widths[int(document["width"])].append(error)
    checks = {
        "single_run_zero_telemetry": 0.090358,
        "provider_target_card": 0.013125,
        "in_session_card": 0.009013,
    }
    for arm, expected in checks.items():
        values = grouped[arm]
        if len(values) != 81 or round(sum(values) / len(values), 6) != expected:
            fail(f"arm mean differs for {arm}")
    if round(sum(widths[50]) / len(widths[50]), 6) != 0.004296:
        fail("50-qubit in-session mean differs")
    if round(sum(widths[80]) / len(widths[80]), 6) != 0.011341:
        fail("80-qubit in-session mean differs")
    if round(sum(widths[100]) / len(widths[100]), 6) != 0.011401:
        fail("100-qubit in-session mean differs")
    print(json.dumps({"in_session_mae": 0.009013, "receipts": 243}, sort_keys=True))


if __name__ == "__main__":
    main()
