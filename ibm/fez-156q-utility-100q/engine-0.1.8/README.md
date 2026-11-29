# IBM Fez utility scale, engine 0.1.8

This directory replays the published 50-qubit, 80-qubit, and 100-qubit Fez circuits with engine 0.1.8. The 135,168 processor shots remain the shots archived with engine 0.1.4. No new processor task was submitted.

There are 243 completed receipts, 81 on each of `single_run_zero_telemetry`, `provider_target_card`, and `in_session_card`. Mean absolute error against the registered stabilizer reference is 0.090358, 0.013125, and 0.009013. The in-session arm by width is 0.004296 at 50 qubits, 0.011341 at 80 qubits, and 0.011401 at 100 qubits. The zero-telemetry mean is higher than the engine 0.1.4 zero-telemetry mean of 0.069574. The two card arms are lower than their engine 0.1.4 means.

From this directory:

```bash
python3 reproduce.py
```
