# IBM Fez 156Q, engine 0.1.8

This directory replays the published IBM Fez Heron r2 histograms with engine 0.1.8. No new processor task was submitted. The engine 0.1.3 counts and receipts stay in the sibling directory.

The replay stores 1,332 completed receipts: 444 on `single_run_zero_telemetry`, 444 on `provider_target_card`, and 444 on `in_session_card`. Each receipt keeps the mitigated expectation, the expectation previously stored for engine 0.1.3, and the fields `raw_hardware_expectation` and `unmitigated_expectation`.

**Correction:** on the two calibrated arms (`provider_target_card` and `in_session_card`), `raw_hardware_expectation` and `unmitigated_expectation` hold readout-corrected values, not raw hardware values. An earlier version of this page described them as unmitigated. On `single_run_zero_telemetry` they match the measured counts. For a raw baseline on any arm, compute the expectation from the counts in [`../engine-0.1.3`](../engine-0.1.3). The mean absolute errors on this page use the mitigated values and are not affected.

On the 25 pre-registered cases, three-round mean absolute error for `qaoa_maxcut` is 0.044447 without a card, 0.050780 with the provider card, and 0.033372 with the in-session card. `parametric_circuits` in-session mean absolute error is 0.010781. The 25-case zero-telemetry mean is 0.054999, compared with 0.061687 on the same cases for engine 0.1.3. The provider and in-session cards are not lower than engine 0.1.3 in every family. The VQE, QAOA, and parametric card means remain higher than those engine 0.1.3 card means. That comparison is part of the result.

From this directory:

```bash
python3 reproduce.py
```

The command reads these receipts and the engine 0.1.3 manifest. It does not use a network or a credential.
