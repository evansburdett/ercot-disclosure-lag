"""Regime-aware labelling across ERCOT's January 2025 ORDC parameter change.

WHY THIS EXISTS
---------------
In January 2025 ERCOT changed the parameters of the Operating Reserve Demand Curve, the
rule that converts a reserve shortfall into a price adder. The same physical tightness
now produces a different adder. Measured on the study window:

    regime   nonzero RTORPA   90th pct of nonzero   95th pct
    pre           3.41%             $2.97            $10.00
    post          1.54%             $0.51             $2.37

So a fixed dollar threshold labels genuinely different physical conditions before and
after. The primary label therefore uses the *same rule* - a percentile of the nonzero
adder - applied separately within each regime, so "scarcity" denotes the same
statistical event on both sides. Fixed-dollar thresholds remain available as a
robustness view.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ORDC_CHANGE = pd.Timestamp("2025-01-01")


def regime_of(index: pd.DatetimeIndex) -> pd.Series:
    """'pre' before the January 2025 ORDC change, 'post' from it onward."""
    return pd.Series(np.where(index >= ORDC_CHANGE, "post", "pre"), index=index)


def regime_quantile_thresholds(adder: pd.Series, quantile: float) -> dict[str, float]:
    """The given percentile of the NONZERO adder, computed within each regime.

    Zero intervals are excluded because they are the overwhelming majority and would
    drag any percentile to zero; the question is how large an adder is, given that one
    occurred at all.
    """
    reg = regime_of(adder.index)
    out = {}
    for name in ("pre", "post"):
        s = adder[(reg == name).to_numpy()]
        nz = s[s > 0].dropna()
        if nz.empty:
            raise ValueError(f"no nonzero adder values in regime {name!r}")
        out[name] = float(nz.quantile(quantile))
    return out


def threshold_series(index: pd.DatetimeIndex, thresholds: dict[str, float]) -> pd.Series:
    """Expand a {'pre': x, 'post': y} mapping to a per-interval threshold."""
    return pd.Series(np.where(index >= ORDC_CHANGE, thresholds["post"], thresholds["pre"]),
                     index=index)


def resolve_tau(adder: pd.Series, spec: str) -> tuple[pd.Series, dict[str, float], str]:
    """Turn a grid threshold specification into a per-interval threshold series.

    ``spec`` is one of ``regime_q90``, ``regime_q95`` (per-regime quantile of the nonzero
    adder) or ``fixed_<dollars>`` e.g. ``fixed_10``.

    Returns (threshold per interval, the two regime levels, a human-readable label).
    """
    if spec.startswith("regime_q"):
        q = float(spec.split("q")[1]) / 100.0
        th = regime_quantile_thresholds(adder, q)
        label = (f"per-regime {spec.split('q')[1]}th pct of nonzero "
                 f"(pre ${th['pre']:.2f}, post ${th['post']:.2f})")
        return threshold_series(adder.index, th), th, label
    if spec.startswith("fixed_"):
        v = float(spec.split("_")[1])
        th = {"pre": v, "post": v}
        return threshold_series(adder.index, th), th, f"fixed ${v:g}/MWh"
    raise ValueError(f"unrecognised tau spec {spec!r}")


def add_target_regime(df: pd.DataFrame, column: str, tau: pd.Series, h: int) -> pd.DataFrame:
    """Binary label y(t) = 1 if adder(t+h) > tau(t+h), with a per-interval threshold.

    The threshold is evaluated at the OUTCOME interval t+h, not at t: the question is
    whether the future adder is large by the standards of the regime it occurs in.
    """
    out = df.copy()
    col = column.lower() if column.lower() in out.columns else column
    future = out[col].shift(-h)
    future_tau = tau.shift(-h)
    out["y"] = (future > future_tau).astype("float")
    out.loc[future.isna() | future_tau.isna(), "y"] = np.nan
    out["y_future_value"] = future
    return out
