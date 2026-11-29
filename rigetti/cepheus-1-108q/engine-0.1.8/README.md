# Rigetti Cepheus-1-108Q, engine 0.1.8

This directory replays 36 stored Cepheus-1-108Q requests on engine 0.1.8. It does not replace the 30-case engine 0.1.3 study and it does not add processor shots.

The requests are the earlier bell circuits, in OpenQASM 3 and SDK form, with and without a calibration card, and a three-qubit Braket circuit under two bit orders and two card settings. A calibrated bell circuit at angle `3π/4` moves from -0.706394 on engine 0.1.1 to -0.705051. The same circuit without a card moves from -0.688237 to -0.705051. Both card settings of the `π/4` bell move from 0.603266 to 0.570657.

From this directory:

```bash
python3 reproduce.py
```
