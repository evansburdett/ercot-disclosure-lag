"""Two follow-ups to the Stage C grid, kept separate from the preregistered results.

    python scripts/stage_c_followups.py

1. THE CANARY DILUTION LADDER. The scale-free leak canary injects ratio = adder/tau as a
   feature when the label is exactly ratio > 1, so a sound pipeline must score near 1.0.
   Stage C's reads 0.857, against Stage B's 0.997. This measures the same canary at four
   dimensionalities to separate a wiring fault from an estimation limit. It matters for
   interpretation: if the pipeline cannot fully recover a PERFECT feature once it sits
   among 113 others, then a null tier gap at this sample size cannot be read as evidence
   that the tier holds no information.

2. THE T1' MINUS T0' GAP, WHICH WAS NOT PREREGISTERED. The preregistration lists five
   gaps and this is not one of them, because we did not anticipate that the public
   operational block would be the interesting one. It is reported separately and labelled
   exploratory rather than folded in with the preregistered results, since choosing a
   comparison after seeing the point estimates is exactly what preregistration exists to
   prevent.
"""
from __future__ import annotations

import json
import logging

import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import average_precision_score
from sklearn.tree import DecisionTreeClassifier

from run import ensure_adder_archives
from run_grid import mask_between
from run_stage_c import TIERS, load_parquet_dir, paired_gaps
from src.data.adders import build_interval_table
from src.data.regimes import resolve_tau
from src.features.dayahead_tiers import build_dayahead_tiers
from src.models.train import fit_and_score

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("followups")


def build():
    cfg = yaml.safe_load(open("configs/stage_c.yaml"))
    table = build_interval_table(ensure_adder_archives(cfg["data"]["adder_years"]),
                                 tuple(cfg["data"]["prc_valid_range"]))
    table = table.loc[str(cfg["data"]["start"]):str(cfg["data"]["end"])]
    fc = load_parquet_dir("data/processed/dayahead", "day-ahead forecasts")
    dam = load_parquet_dir("data/processed/dam_disclosure", "DAM disclosure")
    tiers = build_dayahead_tiers(table, fc, dam, lag_days=cfg["disclosure"]["lag_days"])
    for t in TIERS:
        tiers[t] = tiers[t].replace([np.inf, -np.inf], np.nan).astype(np.float32)
    ok = (tiers["T2p"].filter(like="t2p_dam_").notna().any(axis=1)
          & tiers["T3p"].filter(like="t3p_dam_").notna().any(axis=1)
          & tiers["T0"].filter(like="t0_fc_").notna().any(axis=1))
    return cfg, table, tiers, ok


def masks(cfg, idx):
    sp = cfg["splits"]
    tr = mask_between(idx, *[str(x) for x in sp["train"]])
    va = mask_between(idx, *[str(x) for x in sp["validation"]])
    te = mask_between(idx, *[str(x) for x in sp["test"]])
    fit_rows = tr | va
    return fit_rows, te, mask_between(idx[fit_rows], *[str(x) for x in sp["validation"]])


def main() -> int:
    cfg, table, tiers, ok = build()
    seed, col = cfg["run"]["seed"], cfg["target"]["column"].lower()
    ev = cfg["evaluation"]
    block = int(ev["bootstrap"]["block_hours"] * 60 / cfg["target"]["interval_minutes"])

    # ---- 1. canary dilution ladder, at the reference threshold -------------------
    tau_spec = cfg["target"]["reference_tau"]
    tau_series, _, tau_label = resolve_tau(table[col], tau_spec)
    y_all = (table[col] > tau_series).astype(float)
    y_all[table[col].isna()] = np.nan
    usable = y_all.notna() & ok & table[col].notna()
    idx, y = table.index[usable], y_all[usable].to_numpy()
    fit_rows, te, val_in_fit = masks(cfg, idx)
    ratio = (table.loc[usable, col] / tau_series[usable]).replace(
        [np.inf, -np.inf], np.nan).to_numpy()

    implied = (np.nan_to_num(ratio) > 1).astype(float)
    ladder = {
        "tau_spec": tau_spec, "tau_label": tau_label,
        "label_mismatches": int((implied != y).sum()),
        "ratio_nans": int(np.isnan(ratio).sum()),
        "n_test": int(te.sum()), "n_pos_test": int(y[te].sum()),
        "rungs": [],
    }
    X1 = pd.DataFrame({"canary": ratio})
    stump = DecisionTreeClassifier(max_depth=1, random_state=seed)
    stump.fit(X1[fit_rows], y[fit_rows])
    ladder["rungs"].append({"what": "depth-1 stump, canary alone", "n_features": 1,
                            "ap": float(average_precision_score(
                                y[te], stump.predict_proba(X1[te])[:, 1]))})
    for model in ev["gap_models"]:
        s, _ = fit_and_score(X1[fit_rows], y[fit_rows], X1[te], model,
                             cfg["models"], seed, val_mask=val_in_fit)
        ladder["rungs"].append({"what": f"{model}, canary alone", "n_features": 1,
                                "ap": float(average_precision_score(y[te], s))})
    X2 = tiers["T2p"].loc[usable].copy()
    X2["__leak_canary__"] = ratio
    for model in ev["gap_models"]:
        s, info = fit_and_score(X2[fit_rows], y[fit_rows], X2[te], model,
                                cfg["models"], seed, val_mask=val_in_fit)
        ladder["rungs"].append({
            "what": f"{model}, canary among T2' features", "n_features": X2.shape[1],
            "ap": float(average_precision_score(y[te], s)),
            "best_params": info["best_params"]})
    with open("reports/canary_dilution_stage_c.json", "w") as fh:
        json.dump(ladder, fh, indent=2, default=str)

    # ---- 2. the exploratory T1' minus T0' gap, every threshold -------------------
    rows = []
    for tau_spec in cfg["grid"]["tau"]:
        tau_series, _, _ = resolve_tau(table[col], tau_spec)
        y_all = (table[col] > tau_series).astype(float)
        y_all[table[col].isna()] = np.nan
        usable = y_all.notna() & ok & table[col].notna()
        idx, y = table.index[usable], y_all[usable].to_numpy()
        fit_rows, te, val_in_fit = masks(cfg, idx)
        if y[te].sum() < 2:
            continue
        for model in ev["gap_models"]:
            scores = {}
            for tier in ("T0", "T1"):
                X = tiers[tier].loc[usable]
                scores[tier], _ = fit_and_score(X[fit_rows], y[fit_rows], X[te], model,
                                                cfg["models"], seed, val_mask=val_in_fit)
            # paired_gaps is keyed on the preregistered gap names, so bootstrap here.
            rng = np.random.default_rng(seed)
            n_blocks = max(int(np.ceil(len(y[te]) / block)), 1)
            yb_all, draws = y[te], []
            for _ in range(ev["bootstrap"]["n_boot"]):
                pick = rng.integers(0, n_blocks, n_blocks)
                sel = np.concatenate([np.arange(b * block, min((b + 1) * block, len(yb_all)))
                                      for b in pick])
                if yb_all[sel].sum() < 2:
                    continue
                draws.append(average_precision_score(yb_all[sel], scores["T1"][sel])
                             - average_precision_score(yb_all[sel], scores["T0"][sel]))
            lo, hi = (float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))) \
                if len(draws) >= 20 else (float("nan"), float("nan"))
            rows.append({"tau_spec": tau_spec, "gap_model": model, "gap": "T1-T0",
                         "ap_T0": float(average_precision_score(y[te], scores["T0"])),
                         "ap_T1": float(average_precision_score(y[te], scores["T1"])),
                         "lo": lo, "hi": hi,
                         "verdict": "positive" if lo > 0 else
                                    ("negative" if hi < 0 else "includes zero"),
                         "preregistered": False})
            logger.info("T1-T0 %s %s: [%+.4f, %+.4f]", tau_spec, model, lo, hi)
    pd.DataFrame(rows).to_csv("reports/gaps_stage_c_exploratory.csv", index=False)

    print("\n=== canary dilution ladder (reference threshold) ===")
    print(f"label mismatches {ladder['label_mismatches']}, ratio NaNs {ladder['ratio_nans']}")
    for r in ladder["rungs"]:
        print(f"  {r['what']:<48} {r['n_features']:>4} features   AP={r['ap']:.4f}")
    print("\n=== T1' minus T0' (EXPLORATORY, not preregistered) ===")
    for r in rows:
        print(f"  {r['tau_spec']:<12} {r['gap_model']:<20} "
              f"[{r['lo']:+.4f}, {r['hi']:+.4f}]  {r['verdict']}")
    print("\nwrote reports/canary_dilution_stage_c.json, reports/gaps_stage_c_exploratory.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
