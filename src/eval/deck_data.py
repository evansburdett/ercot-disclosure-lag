"""Turn the results table into the exact numbers and sentences the slide deck needs.

Keeping this separate from the deck generator means the talk cannot drift from the
results: every number on a slide is read from reports/results_*.csv, and the verdict
wording is chosen by the bootstrap intervals rather than written by hand.
"""
from __future__ import annotations

import json
import sys

import pandas as pd
import yaml

PRIMARY = "stage_a_pilot"
SECONDARY = "stage_a_tau1"
HEADLINE_GAPS = ["T2-T0", "T3-T0", "T2-T3"]


def verdict(lo: float, hi: float) -> str:
    """One word for whether an interval clears zero."""
    if pd.isna(lo) or pd.isna(hi):
        return "undetermined"
    if lo > 0:
        return "positive"
    if hi < 0:
        return "negative"
    return "includes zero"


def summarise(run: str) -> dict:
    res = pd.read_csv(f"reports/results_{run}.csv")
    checks = json.load(open(f"reports/validity_{run}.json"))
    cfg = yaml.safe_load(open("configs/stage_a.yaml" if run == PRIMARY else "configs/stage_a_tau1.yaml"))

    test = res[res.split == "test"]
    base_rate = float(test["base_rate"].iloc[0])
    n_pos = int(test["n_positive"].iloc[0])
    n_test = int(test["n"].iloc[0])

    tiers = {}
    for _, r in test.iterrows():
        tiers.setdefault(r["tier"], {})[r["model"]] = {
            "ap": float(r["average_precision"]),
            "lift": float(r["lift_over_base"]),
            "roc_auc": float(r["roc_auc"]) if pd.notna(r["roc_auc"]) else None,
            "recall_at_budget": float(r["recall_at_budget"]) if pd.notna(r["recall_at_budget"]) else None,
        }

    gaps = checks.get("gap_ci_95", {})
    gap_rows = []
    for k in HEADLINE_GAPS + ["T2-T1", "T3-T1"]:
        if k in gaps:
            lo, hi = gaps[k]
            gap_rows.append({"gap": k, "lo": lo, "hi": hi, "verdict": verdict(lo, hi),
                             "headline": k in HEADLINE_GAPS})

    return {
        "run": run,
        "tau": float(cfg["target"]["tau"]),
        "h_intervals": int(cfg["target"]["h"]),
        "h_minutes": int(cfg["target"]["h"]) * int(cfg["target"]["interval_minutes"]),
        "train_window": [str(x) for x in cfg["splits"]["train"]],
        "test_window": [str(x) for x in cfg["splits"]["test"]],
        "base_rate": base_rate,
        "n_positive": n_pos,
        "n_test": n_test,
        "one_in": round(1.0 / base_rate) if base_rate else None,
        "tiers": tiers,
        "gaps": gap_rows,
        "checks": checks,
    }


def main() -> int:
    out = {}
    for run in (PRIMARY, SECONDARY):
        try:
            out[run] = summarise(run)
        except FileNotFoundError as exc:
            print(f"skipping {run}: {exc}", file=sys.stderr)
    if not out:
        print("no results found - run run.py first", file=sys.stderr)
        return 2

    with open("reports/deck_data.json", "w") as fh:
        json.dump(out, fh, indent=2)
    print("wrote reports/deck_data.json")
    for run, d in out.items():
        print(f"\n== {run}: tau=${d['tau']:g}, h={d['h_minutes']}min, "
              f"base rate {d['base_rate']:.5f} ({d['n_positive']}/{d['n_test']}, 1 in {d['one_in']})")
        for t, m in d["tiers"].items():
            for model, v in m.items():
                print(f"   {t:<12} {model:<20} AP={v['ap']:.4f}  lift={v['lift']:.0f}x")
        for g in d["gaps"]:
            print(f"   gap {g['gap']}: [{g['lo']:+.4f}, {g['hi']:+.4f}]  {g['verdict']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
