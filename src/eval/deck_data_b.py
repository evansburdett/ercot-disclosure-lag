"""Numbers for the Stage B presentation, read from the results files.

    python -m src.eval.deck_data_b

Keeping this separate from the slide generator means the talk cannot drift from the
results: every figure quoted on a slide comes from reports/*.csv and reports/*.json.
"""
from __future__ import annotations

import json
import sys

import pandas as pd
import yaml


def gap_block(gaps: pd.DataFrame, tau: str, h: int) -> dict:
    out = {"reference": {}, "counts": {}}
    for k in ("T2-T0", "T3-T0", "T2-T3", "T2-T1", "T3-T1"):
        sub = gaps[gaps.gap == k]
        out["counts"][k] = {
            "positive": int((sub.verdict == "positive").sum()),
            "negative": int((sub.verdict == "negative").sum()),
            "total": int(len(sub)),
        }
        row = sub[(sub.tau_spec == tau) & (sub.h == h)]
        if len(row):
            out["reference"][k] = {"lo": float(row.lo.iloc[0]), "hi": float(row.hi.iloc[0]),
                                   "verdict": str(row.verdict.iloc[0])}
    return out


def main() -> int:
    cfg = yaml.safe_load(open("configs/stage_b.yaml"))
    tau, h = cfg["target"]["reference_tau"], cfg["target"]["reference_h"]
    res = pd.read_csv("reports/results_stage_b.csv")
    lr = pd.read_csv("reports/results_stage_b_lr.csv")
    gaps_rf = pd.read_csv("reports/gaps_stage_b.csv")
    gaps_lr = pd.read_csv("reports/gaps_stage_b_lr.csv")
    checks = json.load(open("reports/validity_stage_b.json"))
    checks_lr = json.load(open("reports/validity_stage_b_lr.json"))

    ref = res[(res.tau_spec == tau) & (res.h == h)]
    base_rate = float(ref.base_rate.iloc[0])
    n_pos, n_test = int(ref.n_positive.iloc[0]), int(ref.n.iloc[0])

    tiers = {}
    for _, r in ref.iterrows():
        tiers.setdefault(r["tier"], {})[r["model"]] = {
            "ap": float(r["average_precision"]), "lift": float(r["lift_over_base"]),
            "roc_auc": float(r["roc_auc"]),
        }

    # Where does any model actually beat the trivial baseline?
    pers = res[res.tier == "persistence"][["tau_spec", "h", "average_precision"]].rename(
        columns={"average_precision": "pers"})
    best_lr = lr.groupby(["tau_spec", "h"])["average_precision"].max().reset_index().rename(
        columns={"average_precision": "best"})
    merged = best_lr.merge(pers, on=["tau_spec", "h"])
    merged["beats"] = merged.best > merged.pers
    beats_by_h = {int(k): int(v) for k, v in merged.groupby("h")["beats"].sum().items()}

    dt = res[res.model == "decision_tree"]
    imp = checks.get("permutation_importance_T2", {})

    # Every threshold we ran, with the dollar level it works out to on each side of
    # ERCOT's January 2025 rule change and how many spikes it finds in the test year.
    # The talk has to be able to say what a spike IS, in dollars, without anyone
    # typing a number by hand.
    grid = res[res.h == h].drop_duplicates("tau_spec")
    thresholds = [
        {"spec": r["tau_spec"],
         "pre": float(r["tau_pre"]), "post": float(r["tau_post"]),
         "n_positive": int(r["n_positive"])}
        for _, r in grid.iterrows()
    ]

    out = {
        "window": {"start": str(cfg["data"]["start"]), "end": str(cfg["data"]["end"])},
        "splits": {k: [str(x) for x in v] for k, v in cfg["splits"].items()},
        "thresholds": thresholds,
        "grid": {"n_taus": int(res["tau_spec"].nunique()),
                 "n_horizons": int(res["h"].nunique()),
                 "horizons_minutes": sorted(int(x) * 5 for x in res["h"].unique()),
                 "n_cells": int(res["tau_spec"].nunique() * res["h"].nunique())},
        "reference": {"tau_spec": tau, "h": h, "h_minutes": h * 5,
                      "tau_pre": float(ref.tau_pre.iloc[0]), "tau_post": float(ref.tau_post.iloc[0]),
                      "base_rate": base_rate, "n_positive": n_pos, "n_test": n_test,
                      "one_in": round(1 / base_rate)},
        "tiers": tiers,
        "gaps_rf": gap_block(gaps_rf, tau, h),
        "gaps_lr": gap_block(gaps_lr, tau, h),
        "persistence_beaten": {"by_horizon": beats_by_h, "total_cells": int(len(merged)),
                               "total_beaten": int(merged.beats.sum())},
        "decision_tree_degenerate": {"cells": int((dt.lift_over_base.round(3) == 1.0).sum()),
                                     "total": int(len(dt))},
        "validity": {
            "canary_raw": float(checks.get("leak_canary_T2_ap", float("nan"))),
            "canary_scale_free": float(checks_lr["regime_aware_leak_canary"]["scale_free_ratio"]),
            "shuffle_mean": float(checks.get("shuffle_control", {}).get("shuffled_T2_ap_mean", float("nan"))),
            "monotonicity": checks.get("insample_monotonicity", {}),
        },
        "importance": {"baseline_ap": imp.get("baseline_ap"), "top": imp.get("top", [])[:5]},
    }
    with open("reports/deck_data_stage_b.json", "w") as fh:
        json.dump(out, fh, indent=2, default=str)
    print("wrote reports/deck_data_stage_b.json")
    print(f"  reference: tau={tau} h={h}, base rate {base_rate:.5f} ({n_pos}/{n_test})")
    print(f"  LR beats persistence in {out['persistence_beaten']['total_beaten']}"
          f"/{out['persistence_beaten']['total_cells']} cells, by horizon {beats_by_h}")
    print(f"  T2-T0 (LR): {out['gaps_lr']['counts']['T2-T0']}")
    print(f"  T2-T3 (LR): {out['gaps_lr']['counts']['T2-T3']}")
    print(f"  canary raw {out['validity']['canary_raw']:.3f} -> scale-free {out['validity']['canary_scale_free']:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
