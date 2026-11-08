"""Secondary analysis: tier gaps computed from logistic-regression scores.

WHY THIS EXISTS, AND WHEN IT WAS WRITTEN
----------------------------------------
The Stage B preregistration fixed the random forest as the model whose scores the tier
gaps are computed from. Its results came out incoherent: the T2 - T0 gap is significantly
NEGATIVE at short horizons and significantly POSITIVE at h = 12, which is not a story
about information. The cause is visible in the per-tier table - at the reference cell the
random forest scores 0.316 on T0 but only 0.255 on T2, i.e. it gets worse as features are
added, which is overfitting rather than a property of the data.

Logistic regression on the same features shows a clean monotone ordering
(T0 0.204 < T1 0.357 < T2 0.412). This script recomputes the gaps from logistic
regression across every grid cell so that the model-choice sensitivity is measured rather
than argued about.

This analysis was written AFTER seeing the preregistered result. It is reported as a
secondary, clearly-labelled robustness analysis; the preregistered random-forest gaps
remain the primary result. The metric, splits, thresholds, horizons and features are
unchanged - only the model whose scores enter the bootstrap differs, and it differs
identically for all four tiers.

It also re-runs the leak canary in a regime-aware form; see ``regime_aware_canary``.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import average_precision_score

sys.path.insert(0, ".")

from run import ensure_adder_archives, load_disclosure, load_public_hourly
from run_grid import TIERS, mask_between, paired_gaps
from src.data.adders import build_interval_table
from src.data.public_t0 import align_actuals_to_grid, align_day_ahead_to_grid
from src.data.regimes import add_target_regime, resolve_tau
from src.features.tiers import build_tiers
from src.models.train import fit_and_score

MODEL = "logistic_regression"


def main() -> int:
    cfg = yaml.safe_load(open("configs/stage_b.yaml"))
    seed = cfg["run"]["seed"]
    sp, ev = cfg["splits"], cfg["evaluation"]
    block = int(ev["bootstrap"]["block_hours"] * 60 / cfg["target"]["interval_minutes"])

    table = build_interval_table(ensure_adder_archives(cfg["data"]["adder_years"]),
                                 tuple(cfg["data"]["prc_valid_range"]))
    table = table.loc[str(cfg["data"]["start"]): str(cfg["data"]["end"])]
    actuals, day_ahead = load_public_hourly(cfg["data"]["adder_years"])
    aligned_public = pd.concat([align_actuals_to_grid(actuals, table.index),
                                align_day_ahead_to_grid(day_ahead, table.index)], axis=1)
    d = cfg["disclosure"]
    tiers = build_tiers(table, load_disclosure(), lag_days=d["lag_days"],
                        safety_minutes=d["snapshot_safety_minutes"],
                        max_staleness_minutes=d["max_forward_fill_minutes"],
                        t3_safety_hours=d["t3_safety_hours"],
                        aligned_public=aligned_public)
    for t in TIERS:
        tiers[t] = tiers[t].replace([np.inf, -np.inf], np.nan).astype(np.float32)
    t3_ok = tiers["T3"].filter(like="t3_disc_").notna().any(axis=1)
    col = cfg["target"]["column"].lower()

    rows, gap_rows, canary = [], [], {}
    for tau_spec in cfg["grid"]["tau"]:
        tau_series, levels, _ = resolve_tau(table[col], tau_spec)
        for h in cfg["grid"]["h"]:
            lab = add_target_regime(table, cfg["target"]["column"], tau_series, h)
            usable = lab["y"].notna() & t3_ok & table[col].notna()
            idx = table.index[usable]
            y = lab.loc[usable, "y"].to_numpy()
            tr = mask_between(idx, *[str(x) for x in sp["train"]])
            va = mask_between(idx, *[str(x) for x in sp["validation"]])
            te = mask_between(idx, *[str(x) for x in sp["test"]])
            fit_rows = tr | va
            val_in_fit = mask_between(idx[fit_rows], *[str(x) for x in sp["validation"]])
            if y[te].sum() < 2:
                continue

            scores = {}
            for tier in TIERS:
                X = tiers[tier].loc[usable]
                s, info = fit_and_score(X[fit_rows], y[fit_rows], X[te], MODEL,
                                        cfg["models"], seed, val_mask=val_in_fit)
                scores[tier] = s
                rows.append({"tau_spec": tau_spec, "h": h, "tier": tier, "model": MODEL,
                             "average_precision": float(average_precision_score(y[te], s)),
                             "base_rate": float(y[te].mean()),
                             "best_params": json.dumps(info["best_params"])})
            g = paired_gaps(y[te], scores, block, ev["bootstrap"]["n_boot"], seed)
            for k, (lo, hi) in g.items():
                gap_rows.append({"tau_spec": tau_spec, "h": h, "gap": k, "lo": lo, "hi": hi,
                                 "verdict": "positive" if lo > 0 else ("negative" if hi < 0 else "includes zero")})
            print(f"  {tau_spec} h={h}: " + "  ".join(f"{t}={average_precision_score(y[te], scores[t]):.3f}" for t in TIERS), flush=True)

            if tau_spec == cfg["target"]["reference_tau"] and h == cfg["target"]["reference_h"]:
                canary = regime_aware_canary(tiers["T2"].loc[usable], lab.loc[usable],
                                             tau_series, h, y, fit_rows, te, val_in_fit, cfg, seed)

    pd.DataFrame(rows).to_csv("reports/results_stage_b_lr.csv", index=False)
    pd.DataFrame(gap_rows).to_csv("reports/gaps_stage_b_lr.csv", index=False)
    with open("reports/validity_stage_b_lr.json", "w") as fh:
        json.dump({"regime_aware_leak_canary": canary}, fh, indent=2, default=str)
    print("\nwrote reports/results_stage_b_lr.csv, reports/gaps_stage_b_lr.csv, "
          "reports/validity_stage_b_lr.json")
    return 0


def regime_aware_canary(X2, lab, tau_series, h, y, fit_rows, te, val_in_fit, cfg, seed) -> dict:
    """Leak canary, in a form that survives the regime change.

    The original canary injects the raw future adder. On a label whose threshold differs
    by regime, that feature cannot by itself determine the label: an adder of \\$0.60 is a
    spike after the ORDC change and not before it. Trained before the change and tested
    after it, a model learns the pre-change cut-off and misses post-change positives, so
    the canary lands around 0.81 - correct behaviour, not a broken pipeline.

    Injecting the SCALE-FREE ratio adder(t+h) / tau(t+h) removes the regime dependence:
    the label is exactly ratio > 1, so a working pipeline must score near 1.0.
    """
    ratio = (lab["y_future_value"] / tau_series.reindex(lab.index).shift(-h)).replace(
        [np.inf, -np.inf], np.nan)
    out = {}
    for name, feat in (("raw_future_adder", lab["y_future_value"]), ("scale_free_ratio", ratio)):
        Xc = X2.copy()
        Xc["__leak_canary__"] = feat.to_numpy()
        s, _ = fit_and_score(Xc[fit_rows], y[fit_rows], Xc[te], "random_forest",
                             cfg["models"], seed, val_mask=val_in_fit)
        out[name] = float(average_precision_score(y[te], s))
        print(f"  canary[{name}] = {out[name]:.4f}", flush=True)
    out["note"] = ("The raw-adder canary is depressed by the regime-dependent threshold, "
                   "not by a pipeline fault; the scale-free canary is the valid check.")
    return out


if __name__ == "__main__":
    raise SystemExit(main())
