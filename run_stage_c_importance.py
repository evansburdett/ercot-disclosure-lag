"""Permutation importance over Stage C's confidential block.

    python run_stage_c_importance.py --config configs/stage_c.yaml

Item 5 of docs/preregistration_stage_c.md asks for this and the grid runner did not
produce it, so it runs as its own pass rather than going unreported. It rebuilds the
reference cell by the same code path the grid used and calls the same fitting entry
point, so the estimator examined here is the one the reported scores came from.

Both preregistered gap models are covered, because the two families disagree about
whether the confidential block helps at all and the disagreement is itself a finding.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys

import numpy as np
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from run import ensure_adder_archives
from run_grid import mask_between
from run_stage_c import TIERS, load_parquet_dir
from src.data.adders import build_interval_table
from src.data.regimes import resolve_tau
from src.eval.importance import confidential_importance
from src.features.dayahead_tiers import assert_no_future_features, build_dayahead_tiers

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("stage_c_importance")


def main() -> int:
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--config", default="configs/stage_c.yaml")
    args = ap_.parse_args()
    cfg = yaml.safe_load(open(args.config))
    seed = cfg["run"]["seed"]
    np.random.seed(seed)
    sp, ev = cfg["splits"], cfg["evaluation"]

    table = build_interval_table(ensure_adder_archives(cfg["data"]["adder_years"]),
                                 tuple(cfg["data"]["prc_valid_range"]))
    table = table.loc[str(cfg["data"]["start"]): str(cfg["data"]["end"])]
    forecasts = load_parquet_dir("data/processed/dayahead", "day-ahead forecasts")
    dam = load_parquet_dir("data/processed/dam_disclosure", "DAM disclosure")
    assert_no_future_features(forecasts, dam)
    tiers = build_dayahead_tiers(table, forecasts, dam,
                                 lag_days=cfg["disclosure"]["lag_days"])
    for t in TIERS:
        tiers[t] = tiers[t].replace([np.inf, -np.inf], np.nan).astype(np.float32)

    t2_ok = tiers["T2p"].filter(like="t2p_dam_").notna().any(axis=1)
    t3_ok = tiers["T3p"].filter(like="t3p_dam_").notna().any(axis=1)
    fc_ok = tiers["T0"].filter(like="t0_fc_").notna().any(axis=1)
    col = cfg["target"]["column"].lower()
    tau_spec = cfg["target"]["reference_tau"]
    tau_series, levels, tau_label = resolve_tau(table[col], tau_spec)
    y_all = (table[col] > tau_series).astype(float)
    y_all[table[col].isna()] = np.nan
    usable = y_all.notna() & t2_ok & t3_ok & fc_ok & table[col].notna()
    idx = table.index[usable]
    y = y_all[usable].to_numpy()

    tr = mask_between(idx, *[str(x) for x in sp["train"]])
    va = mask_between(idx, *[str(x) for x in sp["validation"]])
    te = mask_between(idx, *[str(x) for x in sp["test"]])
    fit_rows = tr | va
    val_in_fit = mask_between(idx[fit_rows], *[str(x) for x in sp["validation"]])
    logger.info("reference cell %s (%s): fit=%d pos=%d, test=%d pos=%d", tau_spec,
                tau_label, int(fit_rows.sum()), int(y[fit_rows].sum()),
                int(te.sum()), int(y[te].sum()))

    pi = cfg["permutation_importance"]
    out = {"reference": {"tau_spec": tau_spec, "tau_label": tau_label,
                         "n_test": int(te.sum()), "n_pos": int(y[te].sum())},
           "by_model": {}}
    X2 = tiers["T2p"].loc[usable]
    for model in ev["gap_models"]:
        out["by_model"][model] = confidential_importance(
            X2, y, fit_rows, te, "t2p_dam_", model, cfg["models"], seed,
            n_repeats=pi["n_repeats"], top_k=pi["top_k"], val_mask=val_in_fit)

    path = "reports/importance_stage_c.json"
    with open(path, "w") as fh:
        json.dump(out, fh, indent=2, default=str)
    print(f"\nwrote {path}")
    for model, blk in out["by_model"].items():
        print(f"\n{model}: baseline AP {blk['baseline_ap']:.4f}, "
              f"{blk['n_features_permuted']} confidential features permuted")
        print(f"  summed positive drop {blk['summed_positive_drop']:.4f}")
        for r in blk["top"][:6]:
            print(f"    {r['feature']:<34} {r['drop_in_ap']:+.4f}  (sd {r['std']:.4f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
