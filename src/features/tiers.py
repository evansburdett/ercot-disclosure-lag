"""Assemble the four information tiers.

THE CORE EXPERIMENT
-------------------
  T0  public baseline available in real time (price, adders, calendar)
  T1  T0 + public operational detail (reserves, capacity, ramp headroom)
  T2  T1 + confidential disclosure data used contemporaneously  -> upper bound, NOT
      available in real time
  T3  T1 + the same confidential features lagged 60 days        -> the realistic case

Three quantities of interest:
  T2 - T0  what the hidden information is worth in principle (the cost of the lag)
  T3 - T0  what a participant can actually capture today from public archives
  T2 - T3  how much value the 60-day delay destroys

LEAKAGE DISCIPLINE
------------------
Every feature must be *knowable at prediction time t*, accounting for real publication
latency - not merely timestamped before t. Two rules are enforced here:

1. All lags, differences and rolling windows look strictly backward.
2. Disclosure snapshots are 15-minute quantities whose SCED run executes 15-35 seconds
   AFTER the stamped block boundary. A prediction at the boundary therefore must not use
   that block. We use ``floor_15(t - snapshot_safety_minutes)``, the most recent block
   whose run provably completed before t.

See docs/feature_provenance.md for the per-feature table.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

PRICE_FEATURES = ["system_lambda", "rtorpa", "rtoffpa", "rtordpa"]
RESERVE_FEATURES = [
    "prc", "rtolcap", "rtoffcap", "rtolhsl", "rtbp", "rtolnsrs",
    "rtclrcap", "rtollasl", "rtolhasl", "rtnclrrrs", "rtcst30hsl", "rtoffnshsl",
]
PRICE_LAGS = (1, 2, 3, 6, 12, 36)
PRICE_WINDOWS = (6, 12, 36)
RESERVE_LAGS = (1, 3, 6, 12)
RESERVE_WINDOWS = (12, 36)


def calendar_features(index: pd.DatetimeIndex) -> pd.DataFrame:
    """Time-of-day / day-of-week structure. Known arbitrarily far in advance."""
    minute_of_day = index.hour * 60 + index.minute
    return pd.DataFrame(
        {
            "cal_hour": index.hour,
            "cal_dayofweek": index.dayofweek,
            "cal_month": index.month,
            "cal_minute_of_day": minute_of_day,
            "cal_is_weekend": (index.dayofweek >= 5).astype(int),
            "cal_sin_day": np.sin(2 * np.pi * minute_of_day / 1440.0),
            "cal_cos_day": np.cos(2 * np.pi * minute_of_day / 1440.0),
            "cal_sin_week": np.sin(2 * np.pi * index.dayofweek / 7.0),
            "cal_cos_week": np.cos(2 * np.pi * index.dayofweek / 7.0),
        },
        index=index,
    )


def _history_block(df: pd.DataFrame, cols: list[str], lags, windows, prefix: str) -> pd.DataFrame:
    """Current value, backward lags, backward differences and backward rolling stats."""
    out = {}
    for c in cols:
        if c not in df.columns:
            continue
        s = df[c]
        out[f"{prefix}{c}"] = s
        for L in lags:
            out[f"{prefix}{c}_lag{L}"] = s.shift(L)
            out[f"{prefix}{c}_d{L}"] = s - s.shift(L)
        for w in windows:
            out[f"{prefix}{c}_mean{w}"] = s.rolling(w, min_periods=max(2, w // 2)).mean()
            out[f"{prefix}{c}_std{w}"] = s.rolling(w, min_periods=max(2, w // 2)).std()
    return pd.DataFrame(out, index=df.index)


def tier0(interval_table: pd.DataFrame) -> pd.DataFrame:
    """Public baseline: calendar plus prices and adders, all published in real time.

    NOTE: RTORPA at time t IS public at time t. Including it (and its history) is what
    makes T0 an honest baseline rather than a strawman - T0 is at least as strong as the
    persistence baseline. Omitting it would inflate every tier gap.
    """
    cal = calendar_features(interval_table.index)
    hist = _history_block(interval_table, PRICE_FEATURES, PRICE_LAGS, PRICE_WINDOWS, "t0_")
    return pd.concat([cal, hist], axis=1)


def tier1(interval_table: pd.DataFrame) -> pd.DataFrame:
    """T0 + public operational detail: reserve levels and online capability."""
    base = tier0(interval_table)
    res = _history_block(interval_table, RESERVE_FEATURES, RESERVE_LAGS, RESERVE_WINDOWS, "t1_")
    # Reserve *margin* ratios: the ORDC curve is a function of reserve level, so the
    # ratio of reserves to online capability is the physically meaningful quantity.
    extra = pd.DataFrame(index=interval_table.index)
    with np.errstate(divide="ignore", invalid="ignore"):
        extra["t1_prc_over_hsl"] = interval_table["prc"] / interval_table["rtolhsl"]
        extra["t1_headroom_online"] = interval_table["rtolhasl"] - interval_table["rtbp"]
        extra["t1_ratio_bp_hsl"] = interval_table["rtbp"] / interval_table["rtolhsl"]
    return pd.concat([base, res, extra], axis=1)


def align_disclosure(
    disclosure: pd.DataFrame,
    target_index: pd.DatetimeIndex,
    shift: pd.Timedelta,
    safety_minutes: int,
    max_staleness_minutes: int,
) -> pd.DataFrame:
    """Map 15-minute disclosure snapshots onto the 5-minute target grid.

    For prediction time t we take the snapshot for block
    ``floor_15(t - safety_minutes) - shift``. ``shift`` is zero for T2 and 60 days
    (plus a publication safety margin) for T3. A snapshot older than
    ``max_staleness_minutes`` relative to its own block is refused, so a gap in ERCOT's
    archive propagates as NaN rather than a silently stale number.
    """
    safe_t = target_index - pd.Timedelta(minutes=safety_minutes)
    block = safe_t.floor("15min") - shift

    disc = disclosure.sort_index()
    aligned = disc.reindex(block)
    aligned.index = target_index

    # Staleness: how far the used block sits behind the prediction time, net of shift.
    staleness = (target_index - (block + shift)).total_seconds() / 60.0
    too_stale = staleness > max_staleness_minutes
    if too_stale.any():
        aligned.loc[too_stale, :] = np.nan
        logger.info("%d rows exceeded max staleness and were set NaN", int(too_stale.sum()))
    return aligned


def build_tiers(
    interval_table: pd.DataFrame,
    disclosure: pd.DataFrame,
    lag_days: int,
    safety_minutes: int,
    max_staleness_minutes: int,
    t3_safety_hours: int,
) -> dict[str, pd.DataFrame]:
    """Return {'T0': X0, 'T1': X1, 'T2': X2, 'T3': X3} on a common index."""
    idx = interval_table.index
    x0 = tier0(interval_table)
    x1 = tier1(interval_table)

    d_now = align_disclosure(disclosure, idx, pd.Timedelta(0), safety_minutes, max_staleness_minutes)
    d_lag = align_disclosure(
        disclosure,
        idx,
        pd.Timedelta(days=lag_days) + pd.Timedelta(hours=t3_safety_hours),
        safety_minutes,
        max_staleness_minutes + lag_days * 24 * 60 + t3_safety_hours * 60,
    )

    x2 = pd.concat([x1, d_now.add_prefix("t2_disc_")], axis=1)
    x3 = pd.concat([x1, d_lag.add_prefix("t3_disc_")], axis=1)

    return {"T0": x0, "T1": x1, "T2": x2, "T3": x3}
