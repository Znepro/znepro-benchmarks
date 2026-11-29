#!/usr/bin/env python3
"""Rebuild the IBM Fez engine 0.1.8 family table from local receipts.

The engine 0.1.3 manifest is read only. This command does not use the network.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE.parent / "engine-0.1.3" / "manifest.json"
EXAMINED = {
    "diag_asymmetric_3q",
    "h2_sto3g_trial_00",
    "maxcut_cycle8_angles_a",
    "ising_4_end_step3",
    "param_hea_6",
}
FAMILIES = (
    "control_diagnostics",
    "vqe_molecular",
    "qaoa_maxcut",
    "ising_dynamics",
    "parametric_circuits",
)
ARMS = ("single_run_zero_telemetry", "provider_target_card", "in_session_card")


def fail(message: str) -> None:
    raise SystemExit(message)


def guard() -> None:
    if os.environ.get("ZNEPRO_API_KEY") or os.environ.get("ZNEPRO_API_URL"):
        fail("unset API credentials before this offline command")
    blocked = re.compile(
        "|".join(
            (
                "n" + "t_",
                "saving" + "_point",
                "twin" + "_clone",
                "td" + "f",
                "/Us" + "ers/",
                "artifacts" + ".znepro.com",
            )
        )
    )
    for path in HERE.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".json", ".md"}:
            continue
        if blocked.search(path.read_text(encoding="utf-8")):
            fail(f"blocked token in {path.name}")


def combine(case: dict, values: dict[str, float]):
    if case["formula"] == "components":
        return {str(term["pauli"]): float(values[str(term["pauli"])]) for term in case["terms"]}
    total = float(case["constant"])
    for term in case["terms"]:
        total += float(term["coefficient"]) * float(values[str(term["pauli"])])
    return total


def absolute_error(value, reference) -> float:
    if isinstance(value, dict):
        return sum(abs(float(value[key]) - float(reference[key])) for key in value) / len(value)
    return abs(float(value) - float(reference))


def main() -> None:
    guard()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    receipts = list((HERE / "receipts").rglob("*.json"))
    if len(receipts) != 1332:
        fail("expected 1332 receipts")
    stored = {}
    prior = {}
    for path in receipts:
        document = json.loads(path.read_text(encoding="utf-8"))
        if document.get("engine_version") != "0.1.8" or document.get("status") != "COMPLETED":
            fail(f"receipt is not a completed 0.1.8 record: {path.name}")
        if document.get("arm") not in ARMS:
            fail(f"unexpected arm in {path.name}")
        key = (document["case_id"], int(document["round"]), document["arm"], document["observable"])
        stored[key] = float(document["mitigated_expectation"])
        prior[key] = float(document["prior_mitigated_expectation"])
    current = {family: {arm: [] for arm in ARMS} for family in FAMILIES}
    baseline = {family: {arm: [] for arm in ARMS} for family in FAMILIES}
    overall_now = []
    overall_prior = []
    for case in manifest["cases"]:
        if case["case_id"] in EXAMINED:
            continue
        for round_number in (1, 2, 3):
            for arm in ARMS:
                now_values = {}
                prior_values = {}
                for group in case["measurement_groups"]:
                    for label in group["observables"]:
                        label = str(label)
                        key = (case["case_id"], round_number, arm, label)
                        now_values[label] = stored[key]
                        prior_values[label] = prior[key]
                now_error = absolute_error(combine(case, now_values), case["recorded_primary"])
                prior_error = absolute_error(combine(case, prior_values), case["recorded_primary"])
                current[case["family_id"]][arm].append(now_error)
                baseline[case["family_id"]][arm].append(prior_error)
                if arm == "single_run_zero_telemetry":
                    overall_now.append(now_error)
                    overall_prior.append(prior_error)
    qaoa = current["qaoa_maxcut"]
    if round(sum(qaoa["in_session_card"]) / len(qaoa["in_session_card"]), 6) != 0.033372:
        fail("qaoa in-session mean differs")
    if round(sum(qaoa["provider_target_card"]) / len(qaoa["provider_target_card"]), 6) != 0.050780:
        fail("qaoa provider mean differs")
    if round(sum(qaoa["single_run_zero_telemetry"]) / len(qaoa["single_run_zero_telemetry"]), 6) != 0.044447:
        fail("qaoa zero-telemetry mean differs")
    parametric = current["parametric_circuits"]["in_session_card"]
    if round(sum(parametric) / len(parametric), 6) != 0.010781:
        fail("parametric in-session mean differs")
    if round(sum(overall_prior) / len(overall_prior), 6) != 0.061687:
        fail("baseline 25-case mean differs")
    if round(sum(overall_now) / len(overall_now), 6) != 0.054999:
        fail("engine 0.1.8 25-case mean differs")
    print(json.dumps({"receipts": 1332, "zero_telemetry_mae": round(sum(overall_now) / len(overall_now), 6)}, sort_keys=True))


if __name__ == "__main__":
    main()
