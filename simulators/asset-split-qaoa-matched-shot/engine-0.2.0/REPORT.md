# Matched-shot error mitigation on the 8-qubit QAOA asset-split circuit (Layer 5)

**Study:** finite-shot, matched-total-shot-budget comparison of Raw, Mitiq readout mitigation (REM), Mitiq folded zero-noise extrapolation (ZNE), Mitiq folded ZNE + REM, and calibrated ZNEPro.
**Upstream case:** [MaldoAlberto/quantum-application-lifecycle](https://github.com/MaldoAlberto/quantum-application-lifecycle), `cases/optimization/asset-split/`, commit `9d7528e50be8f9a299637873bcc2f3b55a0caa04`.
**Prepared by:** ZNEPro / QRefinery Labs. **Date:** 2026-12-19 (California time).
**Status:** published study (Engine 0.2.0, verified offline replay).

> Disclosure: this study was run by the team that builds ZNEPro. Every number below is recomputed offline from archived inputs and archived ZNEPro receipts by `replay.py` (NumPy only, no API key, no network).

## 1. Executive summary

Layer 5 of the upstream asset-split case reports Mitiq ZNE on the line-routed p = 2 QAOA circuit as **exact expectation values with no shot noise** (ratio 0.769 noisy to 0.829 with ZNE + readout; ideal 0.887). This study keeps the same circuit, the same noise model and the same Mitiq ZNE configuration, and adds finite sampling at two fixed total shot budgets, **B = 3000** and **B = 9000**, with 10 seeds each. Every method gets the same total number of shots B per seed.

Headline results (means over 10 seeds; ideal <C> = 2.826588, ideal ratio 0.887220):

- **Total cost <C>.** ZNEPro has the lowest mean absolute error at both budgets: **0.136873** at B = 3000 and **0.130003** at B = 9000, against **0.210007** and **0.194026** for Mitiq folded ZNE + REM (the best Mitiq variant). ZNEPro is closer to the ideal on **10 of 10 seeds at both budgets** (10W/0L) against Mitiq folded ZNE + REM, and also 10W/0L against Mitiq folded ZNE, Mitiq REM and Raw.
- **Per-term ZZ values.** ZNEPro also has the lowest mean per-term absolute error at both budgets: **0.088139** at B = 3000 and **0.077609** at B = 9000, against **0.100948** and **0.082998** for Mitiq folded ZNE + REM. On a per-seed basis this margin is narrower: ZNEPro has the lower per-term error on 7 of 10 seeds at B = 3000 and 8 of 10 seeds at B = 9000 against Mitiq folded ZNE + REM (10 of 10 against every other method).
- **Seed-to-seed spread.** At B = 9000 the standard deviation of ZNEPro's <C> is **0.008658**, 3.9 times smaller than at B = 3000 (0.033874) and about 2.1 times smaller than Mitiq folded ZNE + REM at B = 9000 (0.017925).
- **Overhead.** ZNEPro uses the original circuit once, at 1x depth, with all B shots. Mitiq folded ZNE (scales 1, 3, 5) runs three circuits and splits B into B/3 shots per scale; across the three scales that is 1x + 3x + 5x = 9x the gate executions of one run of the original circuit at the same total shots.
- **No method reaches the ideal.** All mitigated values stay below the ideal <C> = 2.826588 on every seed. ZNEPro's mean ratio is 0.8443 (B = 3000) and 0.8464 (B = 9000), against the ideal 0.8872.

![Matched-shot comparison](figures/matched_shot_comparison.png)

## 2. Methodology

### 2.1 Upstream instance

- 8 assets, weighted MaxCut on a correlation graph (14 edges with rho > 0.15), QAOA p = 2 with the optimized parameters stored by the upstream case.
- pytket `FullPeepholeOptimise` + `DefaultMappingPass` routing on a line: **161 CZ**, 2q depth 98, native gate set RZ / SX / CZ (1153 gates in total).
- Cost C = sum of w_e (1 - <Z_a Z_b>) / 2 over the 14 edges; C_max = 3.185894; approximation ratio = <C> / C_max.
- Noise model stated by the upstream case: depolarizing **3e-4** after 1-qubit gates, depolarizing **8e-3** on both wires after each CZ, and symmetric readout error **1.5%** per qubit. Everything is simulated (PennyLane `default.mixed`); nothing ran on a QPU.

### 2.2 Gate 1: analytic reproduction of the upstream Layer 5

Before adding shot noise, the upstream Layer 5 calculation (exact expectation values, no shot noise) was reproduced with the upstream code at commit `9d7528e`:

| Quantity | Ratio | <C> |
|---|---:|---:|
| Ideal (routed circuit) | 0.887220 | 2.826588 |
| Noisy | 0.768949 | 2.449790 |
| Mitiq folded ZNE (1,3,5), Richardson | 0.820143 | 2.612889 |
| Mitiq folded ZNE + readout correction | 0.828779 | 2.640401 |

These match the upstream Layer 5 values (0.769 noisy, 0.829 ZNE + readout, ideal 0.887) to the precision the upstream README reports. The Mitiq and `qml.mitigate_with_zne` paths agree with each other to about 1e-15, as the upstream case states.

### 2.3 Gate 2: matched-total-shot-budget protocol

| Item | Setting |
|---|---|
| Total shot budgets | B = 3000 and B = 9000 per seed |
| Seeds | 1 to 10, `numpy.random.default_rng(seed)` |
| Sampling | Multinomial draws from the exact noisy `default.mixed` probability vectors at scales 1, 3 and 5 (global folding, `mitiq.scaling.fold_global`) |
| Raw, Mitiq REM, ZNEPro | All B shots on the original (scale 1) circuit, **the same histogram** for all three |
| Mitiq folded ZNE (1,3,5) | B/3 shots at each scale (1000 per scale at B = 3000; 3000 per scale at B = 9000), Richardson extrapolation with weights (15/8, -5/4, 3/8) |
| Mitiq folded ZNE + REM | Folded ZNE result divided by (1 - 2 x 0.015)^2, the same readout correction as upstream Layer 5 |
| Mitiq REM | Tensored inverse confusion matrix (`mitiq.rem.generate_tensored_inverse_confusion_matrix`) for symmetric 1.5% readout, applied to the scale-1 histogram |
| ZNEPro | `znepro` 1.4.5 client, Engine 0.2.0 receipts, calibrated mode, with a synthetic calibration card in IBM backend-properties format built from the upstream noise parameters (1-qubit average infidelity (2/3) x 3e-4, 2-qubit infidelity of the stated 2-qubit depolarizing channel with p = 8e-3, symmetric readout 0.015) |
| Bit order | `q0_left` (leftmost bit = qubit 0) |

ZNEPro receives the 14 ZZ observables and returns one mitigated value per term. <C> is rebuilt from those 14 mitigated ZZ values with the upstream edge weights, C = (sum_e w_e - sum_e w_e <Z_a Z_b>) / 2. The same formula is used for every method.

Metrics, per budget and method, over the 10 seeds:

- **Mean <C>** and **std**: sample standard deviation across seeds (ddof = 1).
- **Approx. ratio**: mean of <C> / C_max.
- **Total <C> MAE**: mean over seeds of |<C> - 2.826588|.
- **Mean per-term ZZ MAE**: for each seed, the mean over the 14 ZZ terms of |mitigated - ideal|, then averaged over seeds.
- **Head-to-head**: number of seeds on which ZNEPro's absolute error is strictly smaller.

## 3. Results

### 3.1 B = 3000 shots (10 seeds)

| Method | Mean <C> | Std | Approx. ratio | Total <C> MAE | Mean per-term ZZ MAE | ZNEPro vs method, total <C> (W/L) | ZNEPro vs method, per-term (W/L) | Circuit depth | Circuits x shots |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| Raw | 2.446195 | 0.011502 | 0.767821 | 0.380393 | 0.156561 | 10W/0L | 10W/0L | 1x | 1 x 3000 |
| Mitiq REM | 2.463237 | 0.012225 | 0.773170 | 0.363351 | 0.149738 | 10W/0L | 10W/0L | 1x | 1 x 3000 |
| Mitiq folded ZNE (1,3,5) | 2.590476 | 0.037206 | 0.813108 | 0.236112 | 0.107387 | 10W/0L | 10W/0L | 1x, 3x, 5x | 3 x 1000 |
| Mitiq folded ZNE + REM | 2.616581 | 0.039543 | 0.821302 | 0.210007 | 0.100948 | 10W/0L | 7W/3L | 1x, 3x, 5x | 3 x 1000 |
| **ZNEPro (calibrated)** | **2.689715** | 0.033874 | **0.844257** | **0.136873** | **0.088139** | - | - | 1x | 1 x 3000 |

### 3.2 B = 9000 shots (10 seeds)

| Method | Mean <C> | Std | Approx. ratio | Total <C> MAE | Mean per-term ZZ MAE | ZNEPro vs method, total <C> (W/L) | ZNEPro vs method, per-term (W/L) | Circuit depth | Circuits x shots |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| Raw | 2.448505 | 0.004853 | 0.768546 | 0.378083 | 0.155509 | 10W/0L | 10W/0L | 1x | 1 x 9000 |
| Mitiq REM | 2.465692 | 0.005158 | 0.773940 | 0.360896 | 0.148563 | 10W/0L | 10W/0L | 1x | 1 x 9000 |
| Mitiq folded ZNE (1,3,5) | 2.605513 | 0.016866 | 0.817828 | 0.221075 | 0.092352 | 10W/0L | 10W/0L | 1x, 3x, 5x | 3 x 3000 |
| Mitiq folded ZNE + REM | 2.632562 | 0.017925 | 0.826318 | 0.194026 | 0.082998 | 10W/0L | 8W/2L | 1x, 3x, 5x | 3 x 3000 |
| **ZNEPro (calibrated)** | **2.696585** | **0.008658** | **0.846414** | **0.130003** | **0.077609** | - | - | 1x | 1 x 9000 |

Ideal reference: <C> = 2.826588, ratio 0.887220. Upstream analytic (infinite-shot) Layer 5 reference: noisy 2.449790, ZNE + readout 2.640401.

### 3.3 Reading the results

- At both budgets the ordering on total <C> MAE is the same: Raw > Mitiq REM > Mitiq folded ZNE > Mitiq folded ZNE + REM > ZNEPro.
- Readout-only mitigation (Mitiq REM) removes little of the error here, which is expected: the dominant error is the 2-qubit depolarizing noise on 161 CZ gates, not the 1.5% readout.
- Folded ZNE pays for its improvement with a larger seed-to-seed spread than the scale-1 methods at the same total shots (for example std 0.039543 for ZNE + REM vs 0.012225 for REM at B = 3000), because the budget is split across three scales and the Richardson weights amplify sampling noise.
- On per-term error the comparison with Mitiq folded ZNE + REM is closer than on total <C>: ZNEPro is better on average at both budgets, but not on every seed (7/10 and 8/10). Total <C> is a weighted sum, so per-term errors of opposite sign can partly cancel; per-term MAE is therefore the stricter check, and both are reported.

### 3.4 Receipt-level summary (ZNEPro, public receipt fields)

- 20 calibrated receipts (10 seeds x 2 budgets), all `COMPLETED`, all `engine_version` `0.2.0`, client `znepro` 1.4.5, `calibration_applied = true`, `calibrated_qubit_count = 8`.
- `channel_survival_tau` = 0.1093014952711879 on all 20 receipts.
- Of 280 term results (20 receipts x 14 ZZ terms), 141 received a gate-noise gain (70 of 140 at B = 3000, 71 of 140 at B = 9000); the other 139 kept the readout-only value.
- Metered usage recorded on the receipts: 750 EMS per B = 3000 call and 1000 EMS per B = 9000 call, 17,500 EMS in total for the 20 calls.

## 4. Reproducibility

All files are in this directory. `replay.py` needs only NumPy and no network:

```bash
python3 replay.py          # prints both tables and checks them against the archived results
python3 make_chart.py      # regenerates figures/matched_shot_comparison.png
```

On the archived data, `replay.py` rebuilds Raw, Mitiq REM, Mitiq folded ZNE and Mitiq folded ZNE + REM from the sampled histograms, rebuilds ZNEPro from the per-term mitigated values in the archived receipts, and matches every summary value in `archive/results_matched_shot_znp37_v2.json` to within 5.6e-16 (PASS).

| Path | Content |
|---|---|
| `archive/results_matched_shot_znp37_v2.json` | Verified per-seed and summary results for all methods |
| `archive/samples_B3000.json`, `archive/samples_B9000.json` | Seeded sampled histograms at scales 1, 3, 5 |
| `archive/payloads/` | The 20 inputs sent to ZNEPro (OpenQASM 2 circuit, counts, calibration card, 14 observables) |
| `archive/receipts/` | The 20 archived ZNEPro receipts (per-term raw, readout-mitigated and mitigated values and receipt metadata; account meter fields removed) |
| `archive/instance.json` | Upstream instance: edges, weights, optimized parameters, routed circuit statistics |
| `archive/gate1_analytic.json` | Gate 1 analytic reproduction values |
| `archive/synthetic_calibration_ibm_format.json` | Synthetic calibration card built from the upstream noise parameters |
| `replay.py`, `make_chart.py` | Offline replay and chart generator |

To regenerate the ZNEPro receipts live instead of replaying them, a `ZNEPRO_API_KEY` is needed (free tier at https://znepro.com). Replaying the archive needs no key.

## 5. Scope and caveats

- **Simulator only.** The noise is the upstream synthetic depolarizing model with symmetric readout, not a hardware run. Results describe this instance (8 assets, p = 2, 161 CZ) and this noise model only.
- **Calibration card.** The ZNEPro calibration card is synthetic and derived from the same stated noise parameters that generated the noisy samples. A hardware calibration card can differ from the true device noise.
- **Shot budgets.** Only B = 3000 and B = 9000 were tested, with 10 seeds each. Other budgets, fold sets, extrapolators or readout methods were not tested.
- **Baselines.** The Mitiq baselines are the upstream Layer 5 configuration (global folding, scales 1, 3, 5, Richardson) plus REM. Other ZNE variants (different scales, extrapolation fits, probabilistic error cancellation, etc.) were not compared.
- **Per-term vs total.** ZNEPro's per-term advantage over Mitiq folded ZNE + REM is smaller than its total-<C> advantage and does not hold on every seed (see Section 3.3).
- **Real hardware.** For archived real-QPU data with offline replay, see [Znepro/open-qem-bench](https://github.com/Znepro/open-qem-bench) and [Znepro/znepro-benchmarks](https://github.com/Znepro/znepro-benchmarks).
- **Upstream verdict.** Nothing here changes the upstream case's NO-GO verdict for today: even the best mitigated ratio in this study (0.8464) is below the ideal QAOA ratio (0.8872), and far below the classical local-search ratio (1.000) on this instance.
