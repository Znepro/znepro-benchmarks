# 8-qubit QAOA asset-split: matched-shot mitigation comparison (Engine 0.2.0)

Simulator study on the line-routed p = 2 QAOA circuit (161 CZ) from the asset-split case in
[MaldoAlberto/quantum-application-lifecycle](https://github.com/MaldoAlberto/quantum-application-lifecycle/tree/9d7528e50be8f9a299637873bcc2f3b55a0caa04/cases/optimization/asset-split)
(MIT). Noise: the case's synthetic model, depolarizing 3e-4 (1-qubit), 8e-3 (CZ), 1.5% symmetric readout.

Every method gets the same total shot budget B (3000 or 9000), 10 seeds each.
Raw, Mitiq REM and ZNEPro use all B shots on the original circuit. Mitiq folded ZNE (scales 1, 3, 5, Richardson, as in the upstream Layer 5) uses B/3 shots per scale.

| Method | B = 3000: MAE <C> | B = 3000: per-term MAE | B = 9000: MAE <C> | B = 9000: per-term MAE |
|---|---:|---:|---:|---:|
| Raw | 0.3804 | 0.1566 | 0.3781 | 0.1555 |
| Mitiq REM | 0.3634 | 0.1497 | 0.3609 | 0.1486 |
| Mitiq folded ZNE (1,3,5) | 0.2361 | 0.1074 | 0.2211 | 0.0924 |
| Mitiq folded ZNE + REM | 0.2100 | 0.1009 | 0.1940 | 0.0830 |
| ZNEPro (calibrated) | 0.1369 | 0.0881 | 0.1300 | 0.0776 |

Ideal <C> = 2.826588. On total <C>, ZNEPro is closer to the ideal on 10 of 10 seeds at both budgets against each other method. On per-term MAE, ZNEPro has the lowest mean at both budgets; against Mitiq folded ZNE + REM it is lower on 7 of 10 seeds at B = 3000 and 8 of 10 at B = 9000.

![Matched-shot comparison](figures/matched_shot_comparison.png)

## Reproduce offline (no API key)

```bash
pip install numpy matplotlib
python replay.py
python make_chart.py
```

`replay.py` rebuilds every method from the archived sampled histograms and the archived ZNEPro receipts and checks the tables against `archive/results_matched_shot_znp37_v2.json`.

## Scope

Simulator only; synthetic calibration card built from the case's stated noise parameters; two budgets; upstream Layer 5 ZNE configuration only. See [REPORT.md](REPORT.md) for the full protocol, per-seed tables and caveats.
