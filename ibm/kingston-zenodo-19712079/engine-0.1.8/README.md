# IBM Kingston, engine 0.1.8

This directory records 360 completed post-processing receipts for real `ibm_kingston` curves archived at `https://doi.org/10.5281/zenodo.19712079`. Calibration was not applied. No new processor task was submitted for this replay.

One hundred eighty receipts use the published three-scale curves. Their mean absolute error is 0.608264 and the median is 0.686500. One hundred eighty receipts use only the recorded single scale at noise factor 1. Their mean absolute error is 0.543191 and the median is 0.485029.

The single-scale path is the production contract: one submitted expectation series, not a folded multi-scale sweep. The three-scale rows are the conventional multi-scale record from the same archive, kept so the two inputs can be compared.

From this directory:

```bash
python3 reproduce.py
```
