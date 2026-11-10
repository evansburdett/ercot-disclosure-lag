"""Numbers for the day-ahead slides, read from the Stage C results files.

    python -m src.eval.deck_data_c

Same reason as the Stage B version: the slide generator reads this JSON and never
hard-codes a figure, so the talk cannot drift from what the pipeline produced.
"""
from __future__ import annotations

import json
import sys

import pandas as pd
import yaml

GAPS = ("T2p-T0", "T3p-T0", "T2p-T3p", "T2p-T1", "T3p-T1")


def gap_block(gaps: pd.DataFrame, model: str, tau: str) -> dict:
    """Intervals at the reference threshold, plus how many thresholds each gap clears."""
    sub_all = gaps[gaps.gap_model == model]
    out: dict = {"reference": {}, "counts": {}}
    for k in GAPS:
        sub = sub_all[sub_all.gap == k]
        out["counts"][k] = {
            "positive": int((sub.verdict == "positive").sum()),
            "negative": int((sub.verdict == "negative").sum()),
            "total": int(len(sub)),
        }
        row = sub[sub.tau_spec == tau]
        if len(row):
            out["reference"][k] = {"lo": float(row.lo.iloc[0]), "hi": float(row.hi.iloc[0]),
                                   "verdict": str(row.verdict.iloc[0])}
    return out


def main() -> int:
    cfg = yaml.safe_load(open("configs/stage_c.yaml"))
    tau = cfg["target"]["reference_tau"]
    res = pd.read_csv("reports/results_stage_c.csv")
    gaps = pd.read_csv("reports/gaps_stage_c.csv")
    checks = json.load(open("reports/validity_stage_c.json"))
    # The follow-up analyses, which carry the day-ahead argument. Missing files are not
    # fatal: the slides that use them simply have nothing to say and should not be built.
    def optional(path, loader):
        try:
            return loader(path)
        except FileNotFoundError:
            print(f"  note: {path} absent, its slide data will be empty")
            return None
    canary = optional("reports/canary_dilution_stage_c.json",
                      lambda p: json.load(open(p)))
    bidding = optional("reports/bidding_structure.json", lambda p: json.load(open(p)))
    bid_rows = optional("reports/bidding_structure.csv", pd.read_csv)
    importance = optional("reports/importance_stage_c.json",
                          lambda p: json.load(open(p)))

    ref = res[res.tau_spec == tau]
    if ref.empty:
        raise SystemExit(f"no Stage C results at the reference threshold {tau!r}")
    base_rate = float(ref.base_rate.iloc[0])
    n_pos, n_test = int(ref.n_positive.iloc[0]), int(ref.n.iloc[0])

    tiers: dict = {}
    for _, r in ref.iterrows():
        tiers.setdefault(str(r["tier"]), {})[str(r["model"])] = {
            "ap": float(r["average_precision"]), "lift": float(r["lift_over_base"]),
            "roc_auc": float(r["roc_auc"]),
        }

    # Does anything beat the trivial day-ahead rule, which is the adder as it stood at
    # the bid deadline? At a day-ahead horizon we expect persistence to be much weaker
    # than it was at thirty minutes, and that expectation should be checked, not assumed.
    pers = res[res.tier == "persistence"][["tau_spec", "average_precision"]].rename(
        columns={"average_precision": "pers"})
    fitted = res[res.tier != "persistence"]
    best = fitted.groupby("tau_spec")["average_precision"].max().reset_index().rename(
        columns={"average_precision": "best"})
    merged = best.merge(pers, on="tau_spec")
    merged["beats"] = merged.best > merged.pers
    by_model = (fitted.groupby("model")["average_precision"].max().to_dict())

    # Feature counts per tier, which is how we show the tiers really are nested.
    nfeat = {str(r["tier"]): int(r["n_features"])
             for _, r in fitted.drop_duplicates("tier").iterrows()}

    out = {
        "window": {"start": str(cfg["data"]["start"]), "end": str(cfg["data"]["end"])},
        "splits": {k: [str(x) for x in v] for k, v in cfg["splits"].items()},
        "deadline_hour": int(cfg["bid_deadline"]["hour"]),
        "reference": {
            "tau_spec": tau,
            "tau_label": checks.get("reference", {}).get("tau_label"),
            "tau_pre": float(ref.tau_pre.iloc[0]), "tau_post": float(ref.tau_post.iloc[0]),
            "base_rate": base_rate, "n_positive": n_pos, "n_test": n_test,
            "one_in": round(1 / base_rate) if base_rate > 0 else None,
        },
        "tiers": tiers,
        "n_features": nfeat,
        "gaps_lr": gap_block(gaps, "logistic_regression", tau),
        "gaps_rf": gap_block(gaps, "random_forest", tau),
        "persistence": {
            "ap_at_reference": float(pers[pers.tau_spec == tau].pers.iloc[0])
            if len(pers[pers.tau_spec == tau]) else None,
            "beaten_in": int(merged.beats.sum()), "of": int(len(merged)),
        },
        "best_ap_by_model": {str(k): float(v) for k, v in by_model.items()},
        "validity": {
            "canary_scale_free": checks.get("leak_canary_scale_free"),
            "shuffle": checks.get("shuffle_control", {}),
            "monotonicity": checks.get("insample_monotonicity", {}),
        },
        "canary_ladder": canary,
        "bidding": bidding,
        "bidding_named": ({
            r["feature"]: {"within": float(r["r2_within_post"]),
                           "across": float(r["r2_across_break"])}
            for _, r in bid_rows.iterrows()
            if r["feature"] in ("dam_sum_hsl", "dam_sum_awarded", "dam_unawarded_mw",
                                "n_offering", "n_resources", "n_qse")
        } if bid_rows is not None else {}),
        "top_confidential_feature": ({
            "name": importance["by_model"]["logistic_regression"]["top"][0]["feature"],
            "drop": importance["by_model"]["logistic_regression"]["top"][0]["drop_in_ap"],
            "baseline": importance["by_model"]["logistic_regression"]["baseline_ap"],
        } if importance else None),
    }
    with open("reports/deck_data_stage_c.json", "w") as fh:
        json.dump(out, fh, indent=2, default=str)
    print("wrote reports/deck_data_stage_c.json")
    print(f"  reference {tau}: base rate {base_rate:.5f} ({n_pos}/{n_test})")
    print(f"  persistence AP {out['persistence']['ap_at_reference']}, "
          f"beaten in {out['persistence']['beaten_in']}/{out['persistence']['of']} thresholds")
    for name, blk in (("LR", out["gaps_lr"]), ("RF", out["gaps_rf"])):
        for k in ("T2p-T0", "T3p-T0", "T2p-T3p"):
            c, r = blk["counts"].get(k, {}), blk["reference"].get(k)
            interval = f"[{r['lo']:+.4f}, {r['hi']:+.4f}]" if r else "n/a"
            print(f"  {name} {k}: {interval}  positive {c.get('positive')}/"
                  f"{c.get('total')}, negative {c.get('negative')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
