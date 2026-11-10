"""Permutation importance over a tier's confidential feature block.

Shuffle one hidden feature in the test window, refit nothing, and measure how far
average precision falls. A larger drop means the model leaned on that feature more.

Only the confidential columns are permuted. The question is which HIDDEN variables
carry signal, and permuting every feature would mean thousands of scoring passes over a
96k-row window for no extra insight. ``sklearn.inspection.permutation_importance`` has no
column-subset option, so the loop is written out.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

logger = logging.getLogger(__name__)


def confidential_importance(
    X: pd.DataFrame,
    y: np.ndarray,
    fit_rows: np.ndarray,
    te: np.ndarray,
    prefix: str,
    model: str,
    model_cfg: dict,
    seed: int,
    n_repeats: int = 5,
    top_k: int = 25,
    val_mask: np.ndarray | None = None,
) -> dict:
    """Importance of every column starting with ``prefix``, for one fitted model.

    The model is tuned and fitted by exactly the procedure the grid used, so the
    estimator examined here is the same one the reported scores came from.
    """
    from src.models.train import fit_and_score

    cols = [c for c in X.columns if str(c).startswith(prefix)]
    if not cols:
        return {"error": f"no columns with prefix {prefix!r}"}

    # Refit through the same entry point the grid used, so tuning and seeding match.
    # fit_and_score returns scores rather than the estimator, so we ask it for the
    # estimator too via the info dict it already builds.
    scores, info = fit_and_score(X[fit_rows], y[fit_rows], X[te], model, model_cfg, seed,
                                 val_mask=val_mask, return_estimator=True)
    est = info["estimator"]
    baseline = float(average_precision_score(y[te], scores))

    Xte = X[te]
    values = Xte.to_numpy(copy=True)
    col_pos = {c: i for i, c in enumerate(Xte.columns)}
    rng = np.random.default_rng(seed)
    frame = pd.DataFrame(values, columns=Xte.columns, index=Xte.index)
    out = []
    for c in cols:
        j = col_pos[c]
        original = values[:, j].copy()
        drops = []
        for _ in range(n_repeats):
            values[:, j] = rng.permutation(original)
            frame.iloc[:, j] = values[:, j]
            ap = float(average_precision_score(y[te], est.predict_proba(frame)[:, 1]))
            drops.append(baseline - ap)
        values[:, j] = original
        frame.iloc[:, j] = original
        out.append({"feature": str(c), "drop_in_ap": float(np.mean(drops)),
                    "std": float(np.std(drops))})
    out.sort(key=lambda r: r["drop_in_ap"], reverse=True)
    total = float(sum(max(r["drop_in_ap"], 0.0) for r in out))
    logger.info("%s on %s: baseline AP %.4f, %d features permuted, largest drop %s (%.4f)",
                model, prefix, baseline, len(cols),
                out[0]["feature"] if out else "-", out[0]["drop_in_ap"] if out else 0.0)
    return {"model": model, "prefix": prefix, "baseline_ap": baseline,
            "n_features_permuted": len(cols),
            "summed_positive_drop": total,
            "best_params": info.get("best_params"),
            "top": out[:top_k]}
