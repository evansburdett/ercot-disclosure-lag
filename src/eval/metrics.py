"""Evaluation metrics for a very rare positive class.

WHY PR-AUC AND WHY THE BASE RATE IS ALWAYS PRINTED
--------------------------------------------------
Scarcity intervals are rare (well under 1% here). Under that class balance ROC-AUC
flatters a model, because its denominator is dominated by the enormous negative class.
Average precision (PR-AUC) is the primary metric.

A PR-AUC number is meaningless without its base rate. At a 0.5% base rate a PR-AUC of
0.4 is roughly 80x the trivial baseline; a reader who assumes 0.5 is the no-skill point
will misread every number in the paper. So ``evaluate`` always returns ``base_rate`` and
``lift_over_base`` alongside, and the reporting code prints them together.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score


def recall_at_alarm_budget(y_true: np.ndarray, scores: np.ndarray, n_alarms: int) -> float:
    """Fraction of true spikes caught if we may raise only ``n_alarms`` alarms.

    This is the operationally meaningful question: a trader or operator cannot act on a
    probability, only on a finite number of alerts.
    """
    if n_alarms <= 0 or y_true.sum() == 0:
        return float("nan")
    n_alarms = min(n_alarms, len(scores))
    top = np.argsort(scores)[::-1][:n_alarms]
    return float(y_true[top].sum() / y_true.sum())


def evaluate(
    y_true: np.ndarray,
    scores: np.ndarray,
    index: pd.DatetimeIndex | None = None,
    alarms_per_week: int = 5,
) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    scores = np.asarray(scores, dtype=float)
    base_rate = float(y_true.mean())
    ap = float(average_precision_score(y_true, scores)) if y_true.sum() > 0 else float("nan")

    n_weeks = 1.0
    if index is not None and len(index) > 1:
        n_weeks = max((index[-1] - index[0]).total_seconds() / (7 * 86400.0), 1e-9)
    budget = int(round(alarms_per_week * n_weeks))

    return {
        "n": int(len(y_true)),
        "n_positive": int(y_true.sum()),
        "base_rate": base_rate,
        "average_precision": ap,
        "lift_over_base": float(ap / base_rate) if base_rate > 0 else float("nan"),
        "roc_auc": float(roc_auc_score(y_true, scores)) if 0 < y_true.sum() < len(y_true) else float("nan"),
        "recall_at_budget": recall_at_alarm_budget(y_true, scores, budget),
        "alarm_budget": budget,
        "weeks_in_test": float(n_weeks),
    }


def block_bootstrap_ap(
    y_true: np.ndarray,
    scores: np.ndarray,
    block_hours: int = 24,
    interval_minutes: int = 5,
    n_boot: int = 500,
    seed: int = 0,
) -> tuple[float, float]:
    """Percentile CI for average precision, resampling contiguous time blocks.

    Spikes cluster in time, so i.i.d. bootstrap would badly understate uncertainty.
    Resampling whole days preserves that clustering. A tier gap quoted without an
    interval is not a result.
    """
    rng = np.random.default_rng(seed)
    block = int(block_hours * 60 / interval_minutes)
    n_blocks = max(int(np.ceil(len(y_true) / block)), 1)
    aps = []
    for _ in range(n_boot):
        pick = rng.integers(0, n_blocks, n_blocks)
        idx = np.concatenate([np.arange(b * block, min((b + 1) * block, len(y_true))) for b in pick])
        if len(idx) == 0:
            continue
        yb, sb = y_true[idx], scores[idx]
        if yb.sum() == 0:
            continue
        aps.append(average_precision_score(yb, sb))
    if len(aps) < 20:
        return (float("nan"), float("nan"))
    return (float(np.percentile(aps, 2.5)), float(np.percentile(aps, 97.5)))
