#!/usr/bin/env python3
"""Offline replay of the matched-shot QAOA benchmark (asset-split Layer 5).

Recomputes every table value in REPORT.md from the archived inputs and archived
ZNEPro receipts in ./archive, with no network access and no API key.

  python3 replay.py            # print tables and check them against the archived results
  python3 replay.py --write    # also write replay_tables.json

Only NumPy is required.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(HERE, "archive")

METHODS = ["raw", "mitiq_rem", "mitiq_folded_zne", "mitiq_folded_zne_plus_readout", "znepro_calibrated_qreg_q"]
LABELS = {
    "raw": "Raw",
    "mitiq_rem": "Mitiq REM",
    "mitiq_folded_zne": "Mitiq folded ZNE (1,3,5)",
    "mitiq_folded_zne_plus_readout": "Mitiq folded ZNE + REM",
    "znepro_calibrated_qreg_q": "ZNEPro (calibrated, 1x depth)",
}
SEEDS = [str(s) for s in range(1, 11)]
BUDGETS = [3000, 9000]
Q_RO = 1.5e-2  # symmetric readout flip probability stated by the upstream case
GAMMA = np.array([15 / 8, -5 / 4, 3 / 8])  # Richardson coefficients for scales (1, 3, 5)


def load(path):
    with open(path) as fh:
        return json.load(fh)


def main():
    ref = load(os.path.join(A, "results_matched_shot_znp37_v2.json"))
    inst = load(os.path.join(A, "instance.json"))
    terms = ref["ideal_terms"]
    ideal_C, C_max = ref["ideal_C"], ref["C_max"]
    w = np.array([t["w"] for t in terms])
    wsum = float(inst["wsum"])
    to_C = lambda v: (wsum - v) / 2

    # tensored inverse confusion matrix for symmetric readout (index 0 = qubit 0, MSB)
    from itertools import product
    A1 = np.array([[1 - Q_RO, Q_RO], [Q_RO, 1 - Q_RO]])
    Ainv1 = np.linalg.inv(A1)
    Ainv = Ainv1
    for _ in range(7):
        Ainv = np.kron(Ainv, Ainv1)
    idx = np.arange(256)
    bits = (idx[:, None] >> (7 - np.arange(8))) & 1

    def zz_from_hist(hist, rem=False):
        h = np.array([hist.get(format(i, "08b"), 0) for i in range(256)], float)
        p = h / h.sum()
        if rem:
            p = Ainv @ p
        out = []
        for t in terms:
            a, b = [int(x) for x in t["term"].replace("Z", "").split()]
            out.append(float(p @ np.where(bits[:, a] == bits[:, b], 1.0, -1.0)))
        return np.array(out)

    per_seed = {B: {} for B in BUDGETS}
    for B in BUDGETS:
        samples = load(os.path.join(A, f"samples_B{B}.json"))
        for s in SEEDS:
            payload = load(os.path.join(A, "payloads", f"B{B}_seed{s}_input.json"))
            assert payload["shots"] == {format(i, "08b"): int(c) for i, c in enumerate(samples[s]["lam1"]) if c} or \
                [payload["shots"].get(format(i, "08b"), 0) for i in range(256)] == list(samples[s]["lam1"]), "payload counts differ from sampled lambda=1 counts"
            row = {}
            raw_zz = zz_from_hist(payload["shots"])
            row["raw"] = raw_zz
            row["mitiq_rem"] = zz_from_hist(payload["shots"], rem=True)
            z = samples[s]["zne"]
            per_scale = [zz_from_hist({format(i, "08b"): int(c) for i, c in enumerate(z[f"s{k}"])}) for k in (1, 3, 5)]
            zne_zz = GAMMA @ np.array(per_scale)
            row["mitiq_folded_zne"] = zne_zz
            row["mitiq_folded_zne_plus_readout"] = zne_zz / (1 - 2 * Q_RO) ** 2
            rec = load(os.path.join(A, "receipts", f"B{B}_seed{s}_znepro.json"))["receipt"]
            jt = {t["pauli"]: t for t in rec["metrics"]["joint_terms"]}
            row["znepro_calibrated_qreg_q"] = np.array([jt[t["term"]]["mitigated_expectation"] for t in terms])
            per_seed[B][s] = row

    tables = {}
    max_dev = 0.0
    for B in BUDGETS:
        tables[B] = {}
        for m in METHODS:
            C = np.array([to_C(float(w @ per_seed[B][s][m])) for s in SEEDS])
            pt = np.array([np.mean([abs(per_seed[B][s][m][i] - terms[i]["ideal"]) for i in range(14)]) for s in SEEDS])
            tables[B][m] = {
                "mean_C": float(C.mean()),
                "std_C": float(C.std(ddof=1)),
                "mean_ratio": float((C / C_max).mean()),
                "mae_C": float(np.abs(C - ideal_C).mean()),
                "mean_per_term_abs_err": float(pt.mean()),
                "per_seed_C": [float(x) for x in C],
                "per_seed_per_term_abs_err": [float(x) for x in pt],
            }
            stored = ref["budgets"][str(B)]["summary"][m]
            for k in ("mean_C", "std_C", "mean_ratio", "mae_C", "mean_per_term_abs_err"):
                max_dev = max(max_dev, abs(tables[B][m][k] - stored[k]))
        z = tables[B]["znepro_calibrated_qreg_q"]
        tables[B]["head_to_head_total_C"] = {}
        tables[B]["head_to_head_per_term"] = {}
        for m in METHODS[:-1]:
            o = tables[B][m]
            wins = sum(abs(a - ideal_C) < abs(b - ideal_C) for a, b in zip(z["per_seed_C"], o["per_seed_C"]))
            tables[B]["head_to_head_total_C"][m] = f"{wins}W/{len(SEEDS) - wins}L"
            wins = sum(a < b for a, b in zip(z["per_seed_per_term_abs_err"], o["per_seed_per_term_abs_err"]))
            tables[B]["head_to_head_per_term"][m] = f"{wins}W/{len(SEEDS) - wins}L"

    for B in BUDGETS:
        print(f"\nB = {B} shots (10 seeds), ideal <C> = {ideal_C:.6f}, ideal ratio = {ideal_C / C_max:.6f}")
        print(f"{'method':32s} {'mean <C>':>9s} {'std':>8s} {'ratio':>8s} {'MAE <C>':>9s} {'per-term MAE':>12s}")
        for m in METHODS:
            t = tables[B][m]
            print(f"{LABELS[m]:32s} {t['mean_C']:9.4f} {t['std_C']:8.4f} {t['mean_ratio']:8.4f} {t['mae_C']:9.4f} {t['mean_per_term_abs_err']:12.4f}")
        print("  ZNEPro vs others, total <C>:", tables[B]["head_to_head_total_C"])
        print("  ZNEPro vs others, per-term :", tables[B]["head_to_head_per_term"])

    ok = max_dev < 1e-9
    print(f"\nMax deviation from archived results_matched_shot_znp37_v2.json: {max_dev:.3e} -> {'PASS' if ok else 'FAIL'}")
    if "--write" in sys.argv:
        with open(os.path.join(HERE, "replay_tables.json"), "w") as fh:
            json.dump({"ideal_C": ideal_C, "C_max": C_max, "tables": {str(k): v for k, v in tables.items()},
                       "max_deviation_vs_archived": max_dev}, fh, indent=1)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
