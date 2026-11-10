"""Stage C: the day-ahead bidding question.

    python run_stage_c.py --config configs/stage_c.yaml

Protocol is fixed in docs/preregistration_stage_c.md. In short: predict whether ERCOT's
scarcity adder exceeds a per-regime threshold in each five-minute interval of operating
day D, using only what a trader knew at the 10:00 bid deadline on D-1. Train and tune
entirely before the January 2025 ORDC change, test entirely after it.

Gaps are reported from BOTH logistic regression and random forest, preregistered that
way because Stage B committed to one model and that model turned out to degrade as
features were added.
"""
from __future__ import annotations

import argparse
import glob
import json
import logging
import os
import sys
import time

import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import average_precision_score

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from run import ensure_adder_archives
from run_grid import mask_between
from src.data.adders import build_interval_table
from src.data.regimes import ORDC_CHANGE, resolve_tau
from src.eval.metrics import evaluate
from src.eval.importance import confidential_importance
from src.eval.validity import insample_monotonicity, shuffle_confidential
from src.features.dayahead_tiers import (assert_no_future_features, build_dayahead_tiers,
                                         deadline_for)
from src.models.train import fit_and_score, make_model

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("stage_c")
TIERS = ["T0", "T1", "T2p", "T3p"]
GAPS = ["T2p-T0", "T3p-T0", "T2p-T3p", "T2p-T1", "T3p-T1"]


def load_parquet_dir(path: str, label: str) -> pd.DataFrame:
    files = sorted(glob.glob(os.path.join(path, "**", "*.parquet"), recursive=True))
    if not files:
        raise FileNotFoundError(f"no {label} parquet under {path}")
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    df["operating_day"] = pd.to_datetime(df["operating_day"]).dt.normalize()
    df = df.drop_duplicates(["operating_day", "hour_ending"], keep="last")
    # Keep the keys and numeric columns only. The ingest writes some metadata columns
    # (for example which products were missing that day), which are useful for auditing
    # the pull but must never reach a model as a feature.
    keys = ["operating_day", "hour_ending"]
    numeric = [c for c in df.columns
               if c not in keys and pd.api.types.is_numeric_dtype(df[c])]
    dropped = [c for c in df.columns if c not in keys + numeric]
    if dropped:
        logger.info("%s: dropping non-numeric columns %s", label, dropped)
    df = df[keys + numeric]
    logger.info("%s: %d rows, %d features, %s..%s", label, len(df), len(numeric),
                df["operating_day"].min().date(), df["operating_day"].max().date())
    return df


def paired_gaps(y, scores, block, n_boot, seed) -> dict:
    rng = np.random.default_rng(seed)
    n_blocks = max(int(np.ceil(len(y) / block)), 1)
    draws = {k: [] for k in GAPS}
    for _ in range(n_boot):
        pick = rng.integers(0, n_blocks, n_blocks)
        idx = np.concatenate([np.arange(b * block, min((b + 1) * block, len(y))) for b in pick])
        yb = y[idx]
        if yb.sum() < 2:
            continue
        ap = {t: average_precision_score(yb, s[idx]) for t, s in scores.items()}
        for k in GAPS:
            lhs, rhs = k.split("-")
            draws[k].append(ap[lhs] - ap[rhs])
    out = {}
    for k, v in draws.items():
        out[k] = ((float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5)))
                  if len(v) >= 20 else (float("nan"), float("nan")))
    return out


def main() -> int:
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--config", default="configs/stage_c.yaml")
    ap_.add_argument("--models", default="logistic_regression,decision_tree,random_forest,mlp")
    ap_.add_argument("--skip-importance", action="store_true")
    args = ap_.parse_args()

    cfg = yaml.safe_load(open(args.config))
    seed = cfg["run"]["seed"]
    np.random.seed(seed)
    models = args.models.split(",")
    sp, ev = cfg["splits"], cfg["evaluation"]
    block = int(ev["bootstrap"]["block_hours"] * 60 / cfg["target"]["interval_minutes"])
    os.makedirs("reports/figures", exist_ok=True)

    table = build_interval_table(ensure_adder_archives(cfg["data"]["adder_years"]),
                                 tuple(cfg["data"]["prc_valid_range"]))
    table = table.loc[str(cfg["data"]["start"]): str(cfg["data"]["end"])]
    forecasts = load_parquet_dir("data/processed/dayahead", "day-ahead forecasts")
    dam = load_parquet_dir("data/processed/dam_disclosure", "DAM disclosure")

    # Refuse to fit anything if either confidential source reaches past the bid deadline.
    assert_no_future_features(forecasts, dam)
    tiers = build_dayahead_tiers(table, forecasts, dam, lag_days=cfg["disclosure"]["lag_days"])
    for t in TIERS:
        tiers[t] = tiers[t].replace([np.inf, -np.inf], np.nan).astype(np.float32)

    # A day is usable only if both confidential arms have something to say.
    t2_ok = tiers["T2p"].filter(like="t2p_dam_").notna().any(axis=1)
    t3_ok = tiers["T3p"].filter(like="t3p_dam_").notna().any(axis=1)
    fc_ok = tiers["T0"].filter(like="t0_fc_").notna().any(axis=1)
    col = cfg["target"]["column"].lower()

    rows, gap_rows, checks = [], [], {}
    ref_tau = cfg["target"]["reference_tau"]

    for tau_spec in cfg["grid"]["tau"]:
        tau_series, levels, tau_label = resolve_tau(table[col], tau_spec)
        y_all = (table[col] > tau_series).astype(float)
        y_all[table[col].isna()] = np.nan
        usable = y_all.notna() & t2_ok & t3_ok & fc_ok & table[col].notna()
        idx = table.index[usable]
        if len(idx) < 2000:
            logger.warning("tau=%s: only %d usable rows, skipping", tau_spec, len(idx))
            continue
        y = y_all[usable].to_numpy()

        tr = mask_between(idx, *[str(x) for x in sp["train"]])
        va = mask_between(idx, *[str(x) for x in sp["validation"]])
        te = mask_between(idx, *[str(x) for x in sp["test"]])
        fit_rows = tr | va
        val_in_fit = mask_between(idx[fit_rows], *[str(x) for x in sp["validation"]])
        logger.info("tau=%s | fit=%d (pos=%d) test=%d (pos=%d) | %s", tau_spec,
                    int(fit_rows.sum()), int(y[fit_rows].sum()),
                    int(te.sum()), int(y[te].sum()), tau_label)
        if y[te].sum() < 2:
            continue

        # Persistence at a day-ahead horizon: the adder as it stood at the deadline.
        pers = tiers["T0"].loc[usable, "t0_hist_rtorpa_at_deadline"].to_numpy()
        rows.append({"tau_spec": tau_spec, "tier": "persistence", "model": "adder_at_deadline",
                     "tau_pre": levels["pre"], "tau_post": levels["post"],
                     **evaluate(y[te], np.nan_to_num(pers[te]), idx[te],
                                ev["false_alarm_budget_per_week"])})

        scores_by_model: dict[str, dict[str, np.ndarray]] = {m: {} for m in models}
        for tier in TIERS:
            X = tiers[tier].loc[usable]
            for model in models:
                t0 = time.time()
                s, info = fit_and_score(X[fit_rows], y[fit_rows], X[te], model,
                                        cfg["models"], seed, val_mask=val_in_fit)
                m = evaluate(y[te], s, idx[te], ev["false_alarm_budget_per_week"])
                rows.append({"tau_spec": tau_spec, "tier": tier, "model": model,
                             "tau_pre": levels["pre"], "tau_post": levels["post"],
                             "n_features": X.shape[1],
                             "best_params": json.dumps(info["best_params"]), **m})
                logger.info("  %-4s %-20s AP=%.4f lift=%6.1fx (%.0fs)",
                            tier, model, m["average_precision"], m["lift_over_base"],
                            time.time() - t0)
                scores_by_model[model][tier] = s

        for model in ev["gap_models"]:
            if len(scores_by_model.get(model, {})) != len(TIERS):
                continue
            g = paired_gaps(y[te], scores_by_model[model], block,
                            ev["bootstrap"]["n_boot"], seed)
            for k, (lo, hi) in g.items():
                gap_rows.append({"tau_spec": tau_spec, "gap_model": model, "gap": k,
                                 "lo": lo, "hi": hi,
                                 "verdict": "positive" if lo > 0 else
                                            ("negative" if hi < 0 else "includes zero")})

        if tau_spec == ref_tau:
            X2 = tiers["T2p"].loc[usable]
            # Scale-free canary: the label is exactly ratio > 1, so a sound pipeline
            # must score near 1.0 even though the threshold differs by regime.
            ratio = (table.loc[usable, col] / tau_series[usable]).replace(
                [np.inf, -np.inf], np.nan)
            Xc = X2.copy()
            Xc["__leak_canary__"] = ratio.to_numpy()
            s_c, _ = fit_and_score(Xc[fit_rows], y[fit_rows], Xc[te], "random_forest",
                                   cfg["models"], seed, val_mask=val_in_fit)
            checks["leak_canary_scale_free"] = float(average_precision_score(y[te], s_c))

            sh = []
            for k in range(3):
                Xs = shuffle_confidential(X2, "t2p_dam_", seed=seed + k)
                s_s, _ = fit_and_score(Xs[fit_rows], y[fit_rows], Xs[te],
                                       "logistic_regression", cfg["models"], seed,
                                       val_mask=val_in_fit)
                sh.append(float(average_precision_score(y[te], s_s)))
            checks["shuffle_control"] = {"mean": float(np.mean(sh)),
                                         "min": float(np.min(sh)), "max": float(np.max(sh))}
            checks["insample_monotonicity"] = insample_monotonicity(
                {"T0": tiers["T0"].loc[usable], "T1": tiers["T1"].loc[usable],
                 "T2": tiers["T2p"].loc[usable]}, y[fit_rows], fit_rows, seed)
            checks["reference"] = {"tau_spec": tau_spec, "tau_label": tau_label,
                                   "n_test": int(te.sum()), "n_pos": int(y[te].sum())}

            # Item 5 of the preregistration: which hidden variables carry the signal.
            # Both gap models, since the two families disagree about whether the
            # confidential block helps and that disagreement is itself a result.
            if not args.skip_importance:
                pi = cfg["permutation_importance"]
                checks["importance"] = {
                    m: confidential_importance(X2, y, fit_rows, te, "t2p_dam_", m,
                                               cfg["models"], seed,
                                               n_repeats=pi["n_repeats"],
                                               top_k=pi["top_k"], val_mask=val_in_fit)
                    for m in ev["gap_models"]}

    pd.DataFrame(rows).to_csv("reports/results_stage_c.csv", index=False)
    pd.DataFrame(gap_rows).to_csv("reports/gaps_stage_c.csv", index=False)
    with open("reports/validity_stage_c.json", "w") as fh:
        json.dump(checks, fh, indent=2, default=str)
    print("\nwrote reports/results_stage_c.csv, gaps_stage_c.csv, validity_stage_c.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
