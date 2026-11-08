"""Stage B: the full (tau, h) grid across four tiers and four models.

    python run_grid.py --config configs/stage_b.yaml

Protocol is fixed in docs/preregistration.md:
  * window 2024-05-23 .. 2025-12-04, spanning the January 2025 ORDC change
  * train and tune entirely BEFORE the change, test entirely AFTER it
  * the primary label uses a per-regime quantile threshold, because the change moved
    the 90th percentile of the nonzero adder from $2.97 to $0.51
  * hyperparameters are tuned ONCE per (tier, model) at the reference cell and held
    fixed across all 16 cells - identically for every tier, so the comparison is fair
  * every cell is reported, not the best one
"""
from __future__ import annotations

import argparse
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

from run import ensure_adder_archives, load_disclosure, load_public_hourly
from src.data.adders import build_interval_table
from src.data.public_t0 import align_actuals_to_grid, align_day_ahead_to_grid
from src.data.regimes import add_target_regime, resolve_tau
from src.eval.metrics import evaluate
from src.eval.validity import inject_leak_canary, insample_monotonicity, shuffle_confidential
from src.features.tiers import build_tiers
from src.models.train import fit_and_score, make_model

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("stage_b")
TIERS = ["T0", "T1", "T2", "T3"]


def mask_between(index: pd.DatetimeIndex, lo: str, hi: str) -> np.ndarray:
    return np.asarray((index >= pd.Timestamp(lo)) & (index <= pd.Timestamp(hi + " 23:59:59")))


def paired_gaps(y, scores, block, n_boot, seed):
    """95% CIs for tier gaps, resampling the SAME contiguous blocks for every tier."""
    rng = np.random.default_rng(seed)
    n_blocks = max(int(np.ceil(len(y) / block)), 1)
    keys = ["T2-T0", "T3-T0", "T2-T3", "T2-T1", "T3-T1"]
    draws = {k: [] for k in keys}
    for _ in range(n_boot):
        pick = rng.integers(0, n_blocks, n_blocks)
        idx = np.concatenate([np.arange(b * block, min((b + 1) * block, len(y))) for b in pick])
        yb = y[idx]
        if yb.sum() < 2:
            continue
        ap = {t: average_precision_score(yb, s[idx]) for t, s in scores.items()}
        draws["T2-T0"].append(ap["T2"] - ap["T0"])
        draws["T3-T0"].append(ap["T3"] - ap["T0"])
        draws["T2-T3"].append(ap["T2"] - ap["T3"])
        draws["T2-T1"].append(ap["T2"] - ap["T1"])
        draws["T3-T1"].append(ap["T3"] - ap["T1"])
    return {k: ((float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5)))
                if len(v) >= 20 else (float("nan"), float("nan"))) for k, v in draws.items()}


def main() -> int:
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--config", default="configs/stage_b.yaml")
    ap_.add_argument("--models", default="logistic_regression,decision_tree,random_forest,mlp")
    ap_.add_argument("--skip-importance", action="store_true")
    args = ap_.parse_args()

    cfg = yaml.safe_load(open(args.config))
    seed = cfg["run"]["seed"]
    np.random.seed(seed)
    models = args.models.split(",")
    os.makedirs("reports/figures", exist_ok=True)

    # ---- data, built once; features do not depend on (tau, h) -------------------
    table = build_interval_table(ensure_adder_archives(cfg["data"]["adder_years"]),
                                 tuple(cfg["data"]["prc_valid_range"]))
    table = table.loc[str(cfg["data"]["start"]): str(cfg["data"]["end"])]
    logger.info("interval table: %d rows %s..%s", len(table), table.index.min(), table.index.max())

    actuals, day_ahead = load_public_hourly(cfg["data"]["adder_years"])
    aligned_public = pd.concat([align_actuals_to_grid(actuals, table.index),
                                align_day_ahead_to_grid(day_ahead, table.index)], axis=1)
    disclosure = load_disclosure()
    d = cfg["disclosure"]
    tiers = build_tiers(table, disclosure, lag_days=d["lag_days"],
                        safety_minutes=d["snapshot_safety_minutes"],
                        max_staleness_minutes=d["max_forward_fill_minutes"],
                        t3_safety_hours=d["t3_safety_hours"],
                        aligned_public=aligned_public)
    for name in TIERS:
        tiers[name] = tiers[name].replace([np.inf, -np.inf], np.nan).astype(np.float32)
        logger.info("%s: %d features", name, tiers[name].shape[1])

    t3_ok = tiers["T3"].filter(like="t3_disc_").notna().any(axis=1)
    sp = cfg["splits"]
    ev = cfg["evaluation"]
    block = int(ev["bootstrap"]["block_hours"] * 60 / cfg["target"]["interval_minutes"])

    ref_tau, ref_h = cfg["target"]["reference_tau"], cfg["target"]["reference_h"]
    tuned: dict[tuple[str, str], dict] = {}
    rows, gap_rows = [], []
    checks: dict = {}

    # Reference cell first, so its tuned hyperparameters can be reused everywhere.
    cells = [(ref_tau, ref_h)] + [(t, h) for t in cfg["grid"]["tau"] for h in cfg["grid"]["h"]
                                  if not (t == ref_tau and h == ref_h)]

    for tau_spec, h in cells:
        is_ref = (tau_spec == ref_tau and h == ref_h)
        tau_series, levels, tau_label = resolve_tau(table[cfg["target"]["column"].lower()], tau_spec)
        lab = add_target_regime(table, cfg["target"]["column"], tau_series, h)
        # The adder itself must be known at t: it is the persistence baseline's score and
        # a T0 feature. ERCOT's archive has a handful of genuinely missing intervals
        # (52 over this window) and those rows are dropped rather than filled.
        col_now = table[cfg["target"]["column"].lower()]
        usable = lab["y"].notna() & t3_ok & col_now.notna()
        idx = table.index[usable]
        y = lab.loc[usable, "y"].to_numpy()

        tr = mask_between(idx, *[str(x) for x in sp["train"]])
        va = mask_between(idx, *[str(x) for x in sp["validation"]])
        te = mask_between(idx, *[str(x) for x in sp["test"]])
        val_in_train = mask_between(idx[tr], *[str(x) for x in sp["validation"]])
        # Train rows for fitting = train window; the validation window is used only to
        # choose hyperparameters, via a PredefinedSplit inside fit_and_score.
        fit_rows = tr | va
        val_in_fit = mask_between(idx[fit_rows], *[str(x) for x in sp["validation"]])

        n_pos_te = int(y[te].sum())
        logger.info("CELL tau=%s h=%d | fit=%d (pos=%d) test=%d (pos=%d) | %s",
                    tau_spec, h, int(fit_rows.sum()), int(y[fit_rows].sum()),
                    int(te.sum()), n_pos_te, tau_label)
        if n_pos_te < 2:
            logger.warning("skipping cell: only %d test positives", n_pos_te)
            continue

        pers = table.loc[usable, cfg["target"]["column"].lower()].to_numpy()
        rows.append({"tau_spec": tau_spec, "h": h, "tier": "persistence", "model": "current_adder",
                     "tau_pre": levels["pre"], "tau_post": levels["post"],
                     **evaluate(y[te], pers[te], idx[te], ev["false_alarm_budget_per_week"])})

        cell_scores: dict[str, np.ndarray] = {}
        for tier in TIERS:
            X = tiers[tier].loc[usable]
            for model in models:
                key = (tier, model)
                t0 = time.time()
                if is_ref or key not in tuned:
                    s, info = fit_and_score(X[fit_rows], y[fit_rows], X[te], model,
                                            cfg["models"], seed, val_mask=val_in_fit)
                    tuned[key] = info["best_params"]
                else:
                    est, _ = make_model(model, cfg["models"], seed)
                    est.set_params(**tuned[key])
                    est.fit(X[fit_rows], y[fit_rows])
                    s = est.predict_proba(X[te])[:, 1]
                    info = {"best_params": tuned[key], "cv_best_ap": float("nan")}
                m = evaluate(y[te], s, idx[te], ev["false_alarm_budget_per_week"])
                rows.append({"tau_spec": tau_spec, "h": h, "tier": tier, "model": model,
                             "tau_pre": levels["pre"], "tau_post": levels["post"],
                             "n_features": X.shape[1], "tuned": is_ref,
                             "best_params": json.dumps(info["best_params"]), **m})
                logger.info("  %s %-20s AP=%.4f lift=%5.1fx (%.0fs)",
                            tier, model, m["average_precision"], m["lift_over_base"], time.time() - t0)
                if model == ev["gap_model"]:
                    cell_scores[tier] = s

        if len(cell_scores) == len(TIERS):
            g = paired_gaps(y[te], cell_scores, block, ev["bootstrap"]["n_boot"], seed)
            for k, (lo, hi) in g.items():
                gap_rows.append({"tau_spec": tau_spec, "h": h, "gap": k, "lo": lo, "hi": hi,
                                 "verdict": "positive" if lo > 0 else ("negative" if hi < 0 else "includes zero")})

        # Validity checks and permutation importance run at the reference cell only.
        if is_ref:
            X2 = tiers["T2"].loc[usable]
            canary = inject_leak_canary(X2, lab.loc[usable, "y_future_value"])
            s_c, _ = fit_and_score(canary[fit_rows], y[fit_rows], canary[te],
                                   "random_forest", cfg["models"], seed, val_mask=val_in_fit)
            checks["leak_canary_T2_ap"] = float(average_precision_score(y[te], s_c))

            sh = []
            for k in range(3):
                X2s = shuffle_confidential(X2, "t2_disc_", seed=seed + k)
                s_s, _ = fit_and_score(X2s[fit_rows], y[fit_rows], X2s[te],
                                       "logistic_regression", cfg["models"], seed,
                                       val_mask=val_in_fit)
                sh.append(float(average_precision_score(y[te], s_s)))
            checks["shuffle_control"] = {"n_permutations": 3,
                                         "shuffled_T2_ap_mean": float(np.mean(sh)),
                                         "shuffled_T2_ap_min": float(np.min(sh)),
                                         "shuffled_T2_ap_max": float(np.max(sh))}
            checks["insample_monotonicity"] = insample_monotonicity(
                {t: tiers[t].loc[usable] for t in TIERS}, y[fit_rows], fit_rows, seed)
            checks["reference_cell"] = {"tau_spec": tau_spec, "h": h, "tau_label": tau_label,
                                        "tau_pre": levels["pre"], "tau_post": levels["post"]}

            if not args.skip_importance:
                checks["permutation_importance_T2"] = permutation_importance_t2(
                    tiers["T2"].loc[usable], y, fit_rows, te, idx, cfg, seed, tuned)

    res = pd.DataFrame(rows)
    res.to_csv("reports/results_stage_b.csv", index=False)
    pd.DataFrame(gap_rows).to_csv("reports/gaps_stage_b.csv", index=False)
    with open("reports/validity_stage_b.json", "w") as fh:
        json.dump(checks, fh, indent=2, default=str)
    print("\nwrote reports/results_stage_b.csv, reports/gaps_stage_b.csv, reports/validity_stage_b.json")
    return 0


def permutation_importance_t2(X, y, fit_rows, te, idx, cfg, seed, tuned):
    """Which hidden variables carry the signal?

    Permutation importance on the T2 model: shuffle one feature in the test window and
    measure how much average precision falls. Reported for the confidential block in
    particular, since that is what the study is about.
    """
    logger.info("permutation importance on T2's confidential block")
    est, _ = make_model(cfg["evaluation"]["gap_model"], cfg["models"], seed)
    params = tuned.get(("T2", cfg["evaluation"]["gap_model"]))
    if params:
        est.set_params(**params)
    est.fit(X[fit_rows], y[fit_rows])

    # Only the confidential columns are permuted. The question this answers is which
    # HIDDEN variables carry signal, and permuting all ~540 features would mean
    # thousands of scoring passes over a 97k-row test window - hours for no extra
    # insight. sklearn.inspection.permutation_importance has no column subset option,
    # so the loop is written out here.
    Xte = X[te].copy()
    yte = y[te]
    baseline = float(average_precision_score(yte, est.predict_proba(Xte)[:, 1]))
    cols = [c for c in X.columns if str(c).startswith("t2_disc_")]
    n_repeats = cfg["permutation_importance"]["n_repeats"]
    rng = np.random.default_rng(seed)
    out = []
    values = Xte.to_numpy(copy=True)
    col_pos = {c: i for i, c in enumerate(Xte.columns)}
    for c in cols:
        j = col_pos[c]
        original = values[:, j].copy()
        drops = []
        for _ in range(n_repeats):
            values[:, j] = rng.permutation(original)
            ap = float(average_precision_score(yte, est.predict_proba(values)[:, 1]))
            drops.append(baseline - ap)
        values[:, j] = original
        out.append({"feature": str(c), "drop_in_ap": float(np.mean(drops)),
                    "std": float(np.std(drops)), "confidential": True})
    out.sort(key=lambda r: r["drop_in_ap"], reverse=True)
    logger.info("baseline AP %.4f; top feature %s", baseline, out[0]["feature"] if out else "-")
    return {"baseline_ap": baseline, "n_features_permuted": len(cols),
            "top": out[:cfg["permutation_importance"]["top_k"]]}


if __name__ == "__main__":
    raise SystemExit(main())
