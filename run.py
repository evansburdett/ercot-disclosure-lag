"""Reproduce the study end to end.

    python run.py --config configs/stage_a.yaml

Steps: load the adder/reserve archive -> build the target -> load the reduced 60-day
disclosure -> assemble the four information tiers -> train each model on each tier with
identical budgets -> run the validity checks -> write the results table and figure.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime

import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import average_precision_score

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.data.adders import add_target, build_interval_table
from src.data.mis import RTID_HIST_SCED_PRICE_ADDERS, download_cached, list_documents
from src.data.public_t0 import (
    RTID_DAM_AS_MCPC,
    RTID_DAM_HUB_SPP,
    RTID_HOURLY_WIND_SOLAR,
    align_actuals_to_grid,
    align_day_ahead_to_grid,
    parse_dam_as_mcpc,
    parse_dam_hub_spp,
    parse_hourly_wind_solar,
)
from src.eval.metrics import evaluate
from src.eval.figures import gap_intervals, tier_comparison
from src.eval.validity import inject_leak_canary, insample_monotonicity, shuffle_confidential
from src.features.tiers import build_tiers
from src.models.train import fit_and_score

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("run")

ADDER_DIR = "data/raw/hist_rt_sced_price_adder"
DISCLOSURE_DIR = "data/processed/disclosure"
RESULTS_DIR = "reports"
ARCHIVE_PREFIX = "RTM_ORDC_REL_DPLY_PRC_ADDR_RSRV"


def ensure_adder_archives(years: list[int]) -> list[str]:
    """Download the annual adder/reserve archives for ``years`` (cached)."""
    paths = []
    docs = None
    for year in years:
        local = os.path.join(ADDER_DIR, f"{ARCHIVE_PREFIX}_{year}.zip")
        if os.path.exists(local):
            paths.append(local)
            continue
        if docs is None:
            docs = list_documents(RTID_HIST_SCED_PRICE_ADDERS)
        match = [d for d in docs if d.friendly_name == f"{ARCHIVE_PREFIX}_{year}"]
        if not match:
            raise FileNotFoundError(
                f"ERCOT no longer lists {ARCHIVE_PREFIX}_{year}. Available: "
                f"{sorted({d.friendly_name for d in docs})}"
            )
        paths.append(download_cached(match[0], ADDER_DIR, filename=f"{ARCHIVE_PREFIX}_{year}.zip"))
    return paths


PUBLIC_DIR = "data/raw/public_t0"
PUBLIC_PRODUCTS = {
    RTID_HOURLY_WIND_SOLAR: ("ERCOT_{year}_Hourly_WindSolar_Output", parse_hourly_wind_solar, "actual"),
    RTID_DAM_AS_MCPC: ("DAMASMCPC_{year}", parse_dam_as_mcpc, "day_ahead"),
    RTID_DAM_HUB_SPP: ("DAMLZHBSPP_{year}", parse_dam_hub_spp, "day_ahead"),
}


def load_public_hourly(years: list[int]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Download and parse the free public annual archives that make T0 a fair baseline.

    Returns (actuals, day_ahead): hourly frames indexed by hour-ending stamp. They are
    kept apart because they have different availability rules (see src/data/public_t0.py).
    """
    actual_frames, da_frames = [], []
    for rtid, (pattern, parser, kind) in PUBLIC_PRODUCTS.items():
        docs = None
        for year in years:
            name = pattern.format(year=year)
            local = os.path.join(PUBLIC_DIR, f"{name}.zip")
            if not os.path.exists(local):
                if docs is None:
                    docs = list_documents(rtid)
                match = [d for d in docs if d.friendly_name == name]
                if not match:
                    raise FileNotFoundError(
                        f"ERCOT no longer lists {name} (RTID {rtid}). Available: "
                        f"{sorted({d.friendly_name for d in docs})[:12]}"
                    )
                local = download_cached(match[0], PUBLIC_DIR, filename=f"{name}.zip")
            parsed = parser(local)
            (actual_frames if kind == "actual" else da_frames).append(parsed)

    actuals = pd.concat(actual_frames, axis=0).sort_index() if actual_frames else pd.DataFrame()
    day_ahead = pd.concat(da_frames, axis=1).sort_index() if da_frames else pd.DataFrame()
    actuals = actuals[~actuals.index.duplicated(keep="last")]
    day_ahead = day_ahead.loc[:, ~day_ahead.columns.duplicated()]
    day_ahead = day_ahead[~day_ahead.index.duplicated(keep="last")]
    logger.info("public hourly: %d actual rows x %d cols, %d day-ahead rows x %d cols",
                len(actuals), actuals.shape[1], len(day_ahead), day_ahead.shape[1])
    return actuals, day_ahead


def res_lookup(rows: list[dict], tier: str, model: str) -> float:
    """Test-split average precision for one tier/model, or NaN if it was not run."""
    for r in rows:
        if r.get("tier") == tier and r.get("model") == model and r.get("split") == "test":
            return float(r["average_precision"])
    return float("nan")


def load_disclosure() -> pd.DataFrame:
    """Load every reduced disclosure day written by src.data.ingest_disclosure."""
    files = []
    for root, _dirs, names in os.walk(DISCLOSURE_DIR):
        files.extend(os.path.join(root, n) for n in names if n.endswith(".parquet"))
    if not files:
        raise FileNotFoundError(
            "no reduced disclosure found. Run: "
            "python -m src.data.ingest_disclosure --start YYYY-MM-DD --end YYYY-MM-DD"
        )
    df = pd.concat([pd.read_parquet(f) for f in sorted(files)]).sort_index()
    df = df[~df.index.duplicated(keep="last")]
    logger.info("disclosure: %d intervals, %s..%s, %d features",
                len(df), df.index.min(), df.index.max(), df.shape[1])
    return df


def paired_block_bootstrap_gaps(
    y: np.ndarray,
    scores: dict[str, np.ndarray],
    block: int,
    n_boot: int,
    seed: int,
) -> dict[str, tuple[float, float]]:
    """95% CIs for tier gaps, resampling the SAME contiguous blocks for every tier.

    Pairing matters: the tiers are evaluated on identical intervals, so their errors are
    correlated. Bootstrapping them independently would overstate the gap uncertainty.
    """
    rng = np.random.default_rng(seed)
    n_blocks = max(int(np.ceil(len(y) / block)), 1)
    draws: dict[str, list[float]] = {"T2-T0": [], "T3-T0": [], "T2-T3": [], "T2-T1": [], "T3-T1": []}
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
    out = {}
    for k, v in draws.items():
        out[k] = (float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))) if len(v) >= 20 else (float("nan"),) * 2
    return out


def main() -> int:
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--config", default="configs/stage_a.yaml")
    ap_.add_argument("--models", default="logistic_regression,random_forest")
    ap_.add_argument("--n-boot", type=int, default=500)
    args = ap_.parse_args()

    cfg = yaml.safe_load(open(args.config))
    seed = cfg["run"]["seed"]
    np.random.seed(seed)
    tgt = cfg["target"]
    os.makedirs(RESULTS_DIR, exist_ok=True)
    os.makedirs(f"{RESULTS_DIR}/figures", exist_ok=True)

    # ---- data -------------------------------------------------------------------
    paths = ensure_adder_archives(cfg["data"]["adder_years"])
    table = build_interval_table(paths, tuple(cfg["data"]["prc_valid_range"]))
    table = table.loc[str(cfg["data"]["start"]): str(cfg["data"]["end"])]
    table = add_target(table, tgt["column"], tau=tgt["tau"], h=tgt["h"])
    logger.info("interval table: %d rows %s..%s", len(table), table.index.min(), table.index.max())

    actuals, day_ahead = load_public_hourly(cfg["data"]["adder_years"])
    aligned_public = pd.concat(
        [align_actuals_to_grid(actuals, table.index),
         align_day_ahead_to_grid(day_ahead, table.index)], axis=1)
    logger.info("aligned public T0 block: %d features", aligned_public.shape[1])

    disclosure = load_disclosure()
    d = cfg["disclosure"]
    tiers = build_tiers(
        table.drop(columns=["y", "y_future_value"]),
        disclosure,
        lag_days=d["lag_days"],
        safety_minutes=d["snapshot_safety_minutes"],
        max_staleness_minutes=d["max_forward_fill_minutes"],
        t3_safety_hours=d["t3_safety_hours"],
        aligned_public=aligned_public,
    )

    y_all = table["y"]
    tr0, tr1 = [str(x) for x in cfg["splits"]["train"]]
    te0, te1 = [str(x) for x in cfg["splits"]["test"]]

    # Rows usable = label known AND the tier with the most history is populated.
    # The adder must be known at t: it is the persistence score and a T0 feature.
    # ERCOT's archive has a few genuinely missing intervals; those rows are dropped.
    usable = y_all.notna() & table[tgt["column"].lower()].notna()
    # T3 needs disclosure from 60 days before the window start, which may not exist.
    t3_ok = tiers["T3"].filter(like="t3_disc_").notna().any(axis=1)
    logger.info("rows with usable label: %d; with T3 disclosure available: %d",
                int(usable.sum()), int((usable & t3_ok).sum()))
    common = usable & t3_ok
    if common.sum() < 1000:
        logger.error("only %d rows have both a label and T3 disclosure coverage. "
                     "Ingest disclosure for 60 days BEFORE the study window.", int(common.sum()))
        return 2

    idx = table.index[common]
    train_mask = (idx >= pd.Timestamp(tr0)) & (idx <= pd.Timestamp(tr1 + " 23:59:59"))
    test_mask = (idx >= pd.Timestamp(te0)) & (idx <= pd.Timestamp(te1 + " 23:59:59"))
    val_cfg = cfg["splits"].get("validation")
    if val_cfg:
        v0, v1 = [str(x) for x in val_cfg]
        tr_idx = idx[train_mask]
        val_within_train = np.asarray((tr_idx >= pd.Timestamp(v0)) &
                                      (tr_idx <= pd.Timestamp(v1 + " 23:59:59")))
        logger.info("hyperparameter validation fold: %s..%s (%d of %d train rows)",
                    v0, v1, int(val_within_train.sum()), len(tr_idx))
    else:
        val_within_train = None

    y = y_all[common].to_numpy()
    logger.info("train rows=%d (pos=%d)  test rows=%d (pos=%d)",
                int(train_mask.sum()), int(y[train_mask].sum()),
                int(test_mask.sum()), int(y[test_mask].sum()))
    if y[test_mask].sum() < 2:
        logger.error("test window has %d positives - PR-AUC undefined. Pick a window "
                     "containing scarcity events.", int(y[test_mask].sum()))
        return 2

    rows = []
    test_index = idx[test_mask]
    scores_by_tier: dict[str, np.ndarray] = {}

    # ---- persistence baseline ---------------------------------------------------
    persistence = table.loc[common, tgt["column"].lower()].to_numpy()
    rows.append({"tier": "persistence", "model": "current_adder", "split": "test",
                 **evaluate(y[test_mask], persistence[test_mask], test_index,
                            cfg["evaluation"]["false_alarm_budget_per_week"])})

    # ---- tiers x models ---------------------------------------------------------
    for tier_name in ["T0", "T1", "T2", "T3"]:
        X = tiers[tier_name].loc[common]
        X = X.replace([np.inf, -np.inf], np.nan)
        for model_name in args.models.split(","):
            s, info = fit_and_score(X[train_mask], y[train_mask], X[test_mask],
                                    model_name, cfg["models"], seed,
                                    val_mask=val_within_train)
            m = evaluate(y[test_mask], s, test_index, cfg["evaluation"]["false_alarm_budget_per_week"])
            rows.append({"tier": tier_name, "model": model_name, "split": "test",
                         "n_features": X.shape[1], "cv_best_ap": info["cv_best_ap"],
                         "best_params": json.dumps(info["best_params"]), **m})
            logger.info("%s %s: AP=%.4f (base=%.5f, lift=%.1fx)",
                        tier_name, model_name, m["average_precision"], m["base_rate"], m["lift_over_base"])
            if model_name == "random_forest":
                scores_by_tier[tier_name] = s

    # ---- validity checks --------------------------------------------------------
    checks = {}
    X2 = tiers["T2"].loc[common].replace([np.inf, -np.inf], np.nan)
    canary = inject_leak_canary(X2, table.loc[common, "y_future_value"])
    s_c, _ = fit_and_score(canary[train_mask], y[train_mask], canary[test_mask],
                           "random_forest", cfg["models"], seed, val_mask=val_within_train)
    checks["leak_canary_T2_ap"] = float(average_precision_score(y[test_mask], s_c))

    # Shuffle control, averaged over several permutations. A single permutation is noisy
    # enough to land above the unshuffled model by chance, which would look like a failed
    # check when it is only variance.
    shuffle_aps = []
    for k in range(3):
        shuffled = shuffle_confidential(X2, "t2_disc_", seed=seed + k)
        s_s, _ = fit_and_score(shuffled[train_mask], y[train_mask], shuffled[test_mask],
                               "logistic_regression", cfg["models"], seed,
                               val_mask=val_within_train)
        shuffle_aps.append(float(average_precision_score(y[test_mask], s_s)))
    t1_lr = res_lookup(rows, "T1", "logistic_regression")
    t2_lr = res_lookup(rows, "T2", "logistic_regression")
    checks["shuffle_control"] = {
        "n_permutations": len(shuffle_aps),
        "shuffled_T2_ap_mean": float(np.mean(shuffle_aps)),
        "shuffled_T2_ap_min": float(np.min(shuffle_aps)),
        "shuffled_T2_ap_max": float(np.max(shuffle_aps)),
        "unshuffled_T2_ap": t2_lr,
        "T1_ap_for_comparison": t1_lr,
        "note": "shuffled T2 should fall back to roughly T1; T2 is built on T1, so it "
                "cannot collapse below that",
    }

    res = pd.DataFrame(rows)
    tiers_common = {k: v.loc[common].replace([np.inf, -np.inf], np.nan) for k, v in tiers.items()}
    checks["insample_monotonicity"] = insample_monotonicity(
        tiers_common, y[train_mask], train_mask, seed)

    if len(scores_by_tier) == 4:
        block = int(24 * 60 / tgt["interval_minutes"])
        gaps = paired_block_bootstrap_gaps(y[test_mask], scores_by_tier, block, args.n_boot, seed)
        checks["gap_ci_95"] = gaps

    # ---- outputs ----------------------------------------------------------------
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    res["run"] = cfg["run"]["name"]
    res["seed"] = seed
    res["tau"] = tgt["tau"]
    res["h"] = tgt["h"]
    out_csv = f"{RESULTS_DIR}/results_{cfg['run']['name']}.csv"
    res.to_csv(out_csv, index=False)
    with open(f"{RESULTS_DIR}/validity_{cfg['run']['name']}.json", "w") as fh:
        json.dump(checks, fh, indent=2, default=str)

    figs = []
    for model_name in args.models.split(","):
        if ((res.split == "test") & (res.model == model_name)).any():
            figs.append(tier_comparison(
                res, model_name,
                f"{RESULTS_DIR}/figures/tiers_{cfg['run']['name']}_{model_name}.png",
                label=cfg["run"]["label"]))
    if "gap_ci_95" in checks:
        figs.append(gap_intervals(
            checks["gap_ci_95"], f"{RESULTS_DIR}/figures/gaps_{cfg['run']['name']}.png",
            label=cfg["run"]["label"]))

    print("\n" + "=" * 78)
    print(f"RESULT  tau=${tgt['tau']:g}/MWh  h={tgt['h']} intervals ({tgt['h']*tgt['interval_minutes']} min ahead)")
    print(f"        label: {cfg['run']['label'].upper()}")
    print("=" * 78)
    t = res[res.split == "test"]
    print(t[["tier", "model", "n_positive", "base_rate", "average_precision",
             "lift_over_base", "roc_auc", "recall_at_budget"]].to_string(index=False))
    print(f"\nBASE RATE = {t['base_rate'].iloc[0]:.5f}  "
          f"({t['n_positive'].iloc[0]} positives of {t['n'].iloc[0]} test intervals)")
    print("\nVALIDITY CHECKS:")
    print(json.dumps(checks, indent=2, default=str))
    print(f"\nwrote {out_csv}")
    for f in figs:
        print(f"wrote {f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
