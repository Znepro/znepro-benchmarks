#!/usr/bin/env python3
"""Generate figures/matched_shot_comparison.png from the verified results JSON.

Usage: python3 make_chart.py [results_json] [output_png]
Defaults: archive/results_matched_shot_znp37_v2.json -> figures/matched_shot_comparison.png
"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "archive", "results_matched_shot_znp37_v2.json")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "figures", "matched_shot_comparison.png")

METHODS = [
    ("raw", "Raw"),
    ("mitiq_rem", "Mitiq\nREM"),
    ("mitiq_folded_zne", "Mitiq folded\nZNE (1,3,5)"),
    ("mitiq_folded_zne_plus_readout", "Mitiq folded\nZNE + REM"),
    ("znepro_calibrated_qreg_q", "ZNEPro\n(calibrated,\n1x depth)"),
]
BUDGETS = ["3000", "9000"]
COLORS = {"3000": "#9DB7D5", "9000": "#2F5D8C"}
HL = "#C8553D"

with open(SRC) as fh:
    data = json.load(fh)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#555555",
    "axes.labelcolor": "#222222",
    "xtick.color": "#222222",
    "ytick.color": "#222222",
})

fig, axes = plt.subplots(1, 2, figsize=(15.5, 7.6), dpi=300)
x = np.arange(len(METHODS))
width = 0.38

panels = [
    (axes[0], "mae_C", "std_C", "Total QAOA $\\langle C \\rangle$ MAE  (lower is better)",
     "(a)  Total cost $\\langle C \\rangle$: mean absolute error vs ideal"),
    (axes[1], "mean_per_term_abs_err", None, "Mean per-term ZZ MAE  (lower is better)",
     "(b)  Mean absolute error over the 14 ZZ terms"),
]

for ax, key, std_key, ylabel, title in panels:
    ymax = 0.0
    for j, B in enumerate(BUDGETS):
        vals = [data["budgets"][B]["summary"][m][key] for m, _ in METHODS]
        offs = (j - 0.5) * width
        bars = ax.bar(x + offs, vals, width, color=COLORS[B], label=f"B = {B} shots",
                      edgecolor="white", linewidth=0.6, zorder=3)
        # highlight the ZNEPro bar with an outline
        bars[-1].set_edgecolor(HL)
        bars[-1].set_linewidth(2.0)
        for i, (bar, v) in enumerate(zip(bars, vals)):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 0.005, f"{v:.4f}", ha="center", va="bottom",
                    fontsize=9.6, color="#222222",
                    fontweight="bold" if i == len(METHODS) - 1 else "normal")
            ymax = max(ymax, v)
    ax.set_ylim(0, ymax * 1.20)
    ax.set_xticks(x)
    if std_key:
        tick = []
        for m, lab in METHODS:
            s3 = data["budgets"]["3000"]["summary"][m][std_key]
            s9 = data["budgets"]["9000"]["summary"][m][std_key]
            tick.append(f"{lab}\nstd 3k: {s3:.4f}\nstd 9k: {s9:.4f}")
        ax.set_xticklabels(tick, fontsize=9.2)
    else:
        ax.set_xticklabels([lab for _, lab in METHODS], fontsize=10.5)
    ax.set_ylabel(ylabel)
    ax.set_title(title, loc="left", fontsize=12.5, fontweight="bold", pad=12)
    ax.yaxis.grid(True, color="#DDDDDD", linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper right", fontsize=10.5)

# annotate per-term seed record vs best Mitiq baseline on panel (b)
ax = axes[1]
rec = []
for B in BUDGETS:
    ps = data["budgets"][B]["per_seed"]
    wins = sum(ps[s]["znepro_calibrated_qreg_q"]["mean_abs_term_err"] < ps[s]["mitiq_folded_zne_plus_readout"]["mean_abs_term_err"] for s in ps)
    rec.append(f"{wins}/10 seeds at B={B}")
ax.text(0.985, 0.80, "ZNEPro lowest mean at both budgets;\nper-seed per-term record vs Mitiq folded ZNE + REM:\n" + ", ".join(rec),
        transform=ax.transAxes, ha="right", va="top", fontsize=9.2, color="#444444",
        bbox=dict(boxstyle="round,pad=0.4", fc="#F6F6F6", ec="#CCCCCC"))

ideal = data["ideal_C"]
fig.suptitle("8-qubit QAOA asset-split, matched total shot budget: error mitigation comparison",
             fontsize=15, fontweight="bold", x=0.012, ha="left", y=0.985)
fig.text(0.012, 0.935,
         f"Synthetic simulator noise (depolarizing 1q 3e-4, 2q 8e-3, symmetric readout 1.5%), 161 CZ after line routing, "
         f"10 seeds per budget. Ideal $\\langle C \\rangle$ = {ideal:.4f}.",
         fontsize=10.5, color="#444444", ha="left")
fig.text(0.012, 0.018,
         "Matched budget B: Raw, Mitiq REM and ZNEPro use all B shots on the original circuit (1x depth). "
         "Mitiq folded ZNE uses B/3 shots at each of scales 1, 3, 5 (3 circuits, 1x + 3x + 5x = 9x gate executions).\n"
         "Panel (a) tick labels: std of $\\langle C \\rangle$ across the 10 seeds at B = 3000 (3k) and B = 9000 (9k). "
         "Source: MaldoAlberto/quantum-application-lifecycle @ 9d7528e, cases/optimization/asset-split. "
         "ZNEPro receipts: Engine 0.2.0, znepro 1.4.5.",
         fontsize=9, color="#555555", ha="left", va="bottom", linespacing=1.4)

fig.tight_layout(rect=(0, 0.075, 1, 0.915))
fig.savefig(OUT, dpi=300, facecolor="white")
print("wrote", OUT)
