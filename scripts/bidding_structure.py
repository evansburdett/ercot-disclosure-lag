"""Is bidding behaviour systematic, and did it stay systematic?

    python scripts/bidding_structure.py

WHY THIS EXISTS
---------------
The tier ablation asks whether the confidential bidding record improves a scarcity
forecast. At the day-ahead horizon it does not, but that test is carried by 150 positive
intervals and a null there is weak evidence about the bidding record itself.

The question underneath is better posed and far better powered: do generators bid
similarly under similar conditions? If they do, then the hidden record is largely
RECONSTRUCTABLE from public information, which would explain the forecasting null
directly: you cannot gain from seeing something you could already have inferred. If they
do not, the null means something else.

This uses all 13,464 operating hours rather than the 150 spike intervals, so it can
answer at a precision the ablation cannot reach.

TWO MEASUREMENTS
----------------
1. ACROSS THE BREAK. Fit on the pre-change regime, score on the post-change regime.
   This is the operational question: could a public observer have reconstructed the
   bidding record going forward?
2. WITHIN THE POST-CHANGE REGIME. Fit on the first 70% of the post-change window, score
   on the last 30%. This separates "bidding is intrinsically hard to predict" from
   "bidding is predictable but the rules changed underneath the mapping".

Reported as out-of-sample R squared per confidential feature. R squared is the right
metric here because these are continuous megawatt quantities, not rare events, so the
base-rate argument that governs the classification work does not apply.
"""
from __future__ import annotations

import glob
import json
import logging

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import RidgeCV
from sklearn.metrics import r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.data.regimes import ORDC_CHANGE

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("bidding")

ALPHAS = (0.1, 1.0, 10.0, 100.0, 1000.0)

# Two targets are the same physical quantity as a public input, not a prediction of it.
# A wind farm's high sustained limit in the day-ahead market IS its forecast output, and
# likewise for solar, so public forecasts reproduce them by definition. They score 1.000
# and reporting that as evidence that bidding is reconstructable would be circular. They
# are kept in the per-feature table, flagged, and excluded from every headline number.
TAUTOLOGICAL = {"dam_hsl_wind", "dam_hsl_pvgr"}


def load(path: str) -> pd.DataFrame:
    files = sorted(glob.glob(f"{path}/**/*.parquet", recursive=True))
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    df["operating_day"] = pd.to_datetime(df["operating_day"]).dt.normalize()
    keys = ["operating_day", "hour_ending"]
    num = [c for c in df.columns if c not in keys and pd.api.types.is_numeric_dtype(df[c])]
    return df[keys + num].drop_duplicates(keys, keep="last")


def public_matrix(fc: pd.DataFrame) -> pd.DataFrame:
    """Everything a public observer knows about the conditions of that hour."""
    X = fc.drop(columns=["operating_day", "hour_ending"]).copy()
    day = fc["operating_day"]
    X["cal_hour"] = fc["hour_ending"]
    X["cal_dow"] = day.dt.dayofweek
    X["cal_month"] = day.dt.month
    X["cal_sin_h"] = np.sin(2 * np.pi * fc["hour_ending"] / 24.0)
    X["cal_cos_h"] = np.cos(2 * np.pi * fc["hour_ending"] / 24.0)
    X["cal_sin_y"] = np.sin(2 * np.pi * day.dt.dayofyear / 365.25)
    X["cal_cos_y"] = np.cos(2 * np.pi * day.dt.dayofyear / 365.25)
    # Net load is the quantity that actually drives scarcity, so give the public side
    # its best shot rather than making it rediscover the subtraction.
    if {"load_fcst_total", "wind_stwpf_system_wide", "solar_stppf_system_wide"} <= set(fc.columns):
        X["net_load"] = (fc["load_fcst_total"] - fc["wind_stwpf_system_wide"]
                         - fc["solar_stppf_system_wide"])
    return X


def fit_score(Xtr, ytr, Xte, yte) -> float:
    pipe = Pipeline([("imp", SimpleImputer(strategy="median")),
                     ("sc", StandardScaler()),
                     ("m", RidgeCV(alphas=ALPHAS))])
    ok_tr, ok_te = np.isfinite(ytr), np.isfinite(yte)
    if ok_tr.sum() < 200 or ok_te.sum() < 100 or np.std(yte[ok_te]) == 0:
        return float("nan")
    pipe.fit(Xtr[ok_tr], ytr[ok_tr])
    return float(r2_score(yte[ok_te], pipe.predict(Xte[ok_te])))


def main() -> int:
    fc, dam = load("data/processed/dayahead"), load("data/processed/dam_disclosure")
    df = fc.merge(dam, on=["operating_day", "hour_ending"], how="inner",
                  suffixes=("", "_dam"))
    logger.info("%d operating hours on both sides, %s to %s", len(df),
                df.operating_day.min().date(), df.operating_day.max().date())

    X = public_matrix(fc.merge(df[["operating_day", "hour_ending"]], on=["operating_day", "hour_ending"]))
    X = public_matrix(df[fc.columns])
    targets = [c for c in dam.columns if c not in ("operating_day", "hour_ending")]

    pre = (df.operating_day < ORDC_CHANGE).to_numpy()
    post = ~pre
    post_idx = np.where(post)[0]
    cut = post_idx[int(0.7 * len(post_idx))]
    post_a = post.copy(); post_a[cut:] = False          # first 70% of post-change
    post_b = np.zeros(len(df), bool); post_b[cut:] = True
    logger.info("pre=%d post=%d (post split %d / %d)", pre.sum(), post.sum(),
                post_a.sum(), post_b.sum())

    rows = []
    for t in targets:
        y = df[t].to_numpy(dtype=float)
        rows.append({
            "feature": t,
            "definitional": t in TAUTOLOGICAL,
            "r2_across_break": fit_score(X[pre], y[pre], X[post], y[post]),
            "r2_within_post": fit_score(X[post_a], y[post_a], X[post_b], y[post_b]),
            "std_post": float(np.nanstd(y[post])),
        })
    out = pd.DataFrame(rows).sort_values("r2_within_post", ascending=False)
    out.to_csv("reports/bidding_structure.csv", index=False)

    real = out[~out.definitional]
    summary = {
        "n_hours": int(len(df)),
        "n_features": len(targets),
        "n_definitional_excluded": int(out.definitional.sum()),
        "n_features_scored": int(len(real)),
        "median_r2_across_break": float(real.r2_across_break.median()),
        "median_r2_within_post": float(real.r2_within_post.median()),
        "n_within_post_above_0p5": int((real.r2_within_post > 0.5).sum()),
        "n_across_break_above_0p5": int((real.r2_across_break > 0.5).sum()),
        "n_across_break_negative": int((real.r2_across_break < 0).sum()),
        "n_dropped_by_half_across_break": int(
            ((real.r2_within_post - real.r2_across_break) > 0.5 * real.r2_within_post.abs())
            .sum()),
    }
    with open("reports/bidding_structure.json", "w") as fh:
        json.dump(summary, fh, indent=2)

    print(f"\n{len(df)} operating hours, {len(targets)} confidential features\n")
    print(f"{'feature':<34} {'across break':>13} {'within post':>12}")
    for _, r in out.iterrows():
        flag = "  (definitional, excluded)" if r.definitional else ""
        print(f"{r.feature:<34} {r.r2_across_break:>13.3f} {r.r2_within_post:>12.3f}{flag}")
    print(f"\nmedian R2 within the post-change regime : {summary['median_r2_within_post']:.3f}")
    print(f"median R2 across the regime change      : {summary['median_r2_across_break']:.3f}")
    n = summary["n_features_scored"]
    print(f"features above 0.5 within regime        : {summary['n_within_post_above_0p5']} of {n}")
    print(f"features above 0.5 across the break     : {summary['n_across_break_above_0p5']} of {n}")
    print(f"features with NEGATIVE R2 across break  : {summary['n_across_break_negative']} of {n}")
    print(f"(2 definitional targets excluded from the headline numbers)")
    print("\nwrote reports/bidding_structure.csv, reports/bidding_structure.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
