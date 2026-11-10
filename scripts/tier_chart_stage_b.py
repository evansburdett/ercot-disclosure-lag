"""Rebuild the Stage B tier bar chart at the reference cell.

The grid runner writes one row per (tier, model, threshold, horizon) and no figure. The
talk only ever shows the reference cell, so that one chart is built here rather than
inside the runner, and it can be rebuilt from the saved results without refitting
anything.

    PYTHONPATH=. ./.venv/bin/python scripts/tier_chart_stage_b.py
"""
from __future__ import annotations

import json
import sys

import pandas as pd

from src.eval.figures import tier_comparison

REF_TAU, REF_H = "regime_q90", 6


def main() -> int:
    res = pd.read_csv("reports/results_stage_b.csv")
    cell = res[(res.tau_spec == REF_TAU) & (res.h == REF_H)].copy()
    if cell.empty:
        print(f"no rows at the reference cell {REF_TAU}, h={REF_H}", file=sys.stderr)
        return 1

    # tier_comparison was written for the Stage A runner, whose frame carries a split
    # column. The grid writes test-window rows only, so the column is added here.
    cell["split"] = "test"

    # The persistence baseline is kept outside the results grid, in the deck data.
    deck = json.load(open("reports/deck_data_stage_b.json"))
    pers = deck["tiers"]["persistence"]["current_adder"]
    base = float(cell["base_rate"].iloc[0])
    cell = pd.concat([cell, pd.DataFrame([{
        "split": "test", "tier": "persistence", "model": "persistence",
        "average_precision": pers["ap"], "base_rate": base,
        "tau_spec": REF_TAU, "h": REF_H,
    }])], ignore_index=True)

    for model in ("logistic_regression", "random_forest"):
        out = f"reports/figures/tiers_stage_b_{model}.png"
        print("wrote", tier_comparison(cell, model, out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
