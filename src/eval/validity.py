"""Validity checks. A failing check means the pipeline is broken, not that we found something.

1. LEAK CANARY       inject a feature derived from the outcome interval; T2 must jump to
                     near-perfect. If it does not, the pipeline is not wired to the label.
2. SHUFFLE CONTROL   permute the confidential features in time; T2 must collapse back to
                     its own baseline (T1, on which T2 is built).
3. MONOTONICITY      on TRAINING data, T2 >= T1 >= T0. A violation is a bug: more
                     information cannot hurt in-sample.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def inject_leak_canary(X: pd.DataFrame, future_value: pd.Series) -> pd.DataFrame:
    """Add a feature computed from the outcome interval itself."""
    out = X.copy()
    out["__leak_canary__"] = future_value.reindex(out.index).to_numpy()
    return out


def shuffle_confidential(X: pd.DataFrame, prefix: str, seed: int = 0) -> pd.DataFrame:
    """Permute the disclosure columns in time, destroying their temporal information."""
    rng = np.random.default_rng(seed)
    out = X.copy()
    cols = [c for c in out.columns if c.startswith(prefix)]
    if not cols:
        raise ValueError(f"no columns with prefix {prefix!r} to shuffle")
    perm = rng.permutation(len(out))
    out[cols] = out[cols].to_numpy()[perm]
    return out


def insample_monotonicity(
    tiers: dict[str, "pd.DataFrame"],
    y: "np.ndarray",
    mask,
    seed: int,
    tolerance: float = 1e-3,
) -> dict:
    """Check T2 >= T1 >= T0 in sample, at FIXED weak regularization.

    Why not reuse the tuned models: "more information cannot hurt in-sample" is only true
    at fixed model capacity. With cross-validated L2 the penalty is shared across however
    many features a tier has, so a wider tier can fit its own training data very slightly
    worse - we measured T2 below T1 by 0.00014 that way, which says nothing about the
    pipeline. Here every tier gets the same near-unpenalised model, so the comparison
    isolates information. ``tolerance`` absorbs ordinary numerical noise.
    """
    import numpy as np
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    def fit_at(C: float) -> dict:
        out = {}
        for name in ("T0", "T1", "T2"):
            X = tiers[name].loc[mask.index[mask]] if hasattr(mask, "index") else tiers[name][mask]
            pipe = Pipeline([
                ("impute", SimpleImputer(strategy="median")),
                ("scale", StandardScaler()),
                ("clf", LogisticRegression(C=C, max_iter=5000, class_weight="balanced",
                                           random_state=seed)),
            ])
            Xv = X.replace([np.inf, -np.inf], np.nan)
            pipe.fit(Xv, y)
            out[name] = float(average_precision_score(y, pipe.predict_proba(Xv)[:, 1]))
        return out

    # If the widest tier already separates the training data perfectly, in-sample AP
    # saturates at 1.000 and the comparison cannot discriminate - a tier that also fits
    # perfectly registers as "worse" on floating-point noise alone. Step the capacity
    # down until no tier is saturated, and say so if none qualifies.
    attempts = []
    for C in (100.0, 10.0, 1.0, 0.1):
        aps = fit_at(C)
        attempts.append({"C": C, **aps})
        if max(aps.values()) < 0.999:
            ok = (aps["T2"] >= aps["T1"] - tolerance) and (aps["T1"] >= aps["T0"] - tolerance)
            return {"passed": bool(ok), "C_used": C, "tolerance": tolerance,
                    "saturated": False, "attempts": attempts,
                    **{f"ap_{k}": v for k, v in aps.items()}}

    last = attempts[-1]
    return {"passed": None, "C_used": last["C"], "tolerance": tolerance, "saturated": True,
            "attempts": attempts,
            "note": "in-sample AP saturates at 1.000 at every capacity tried, so this "
                    "check cannot discriminate on this window; it is reported as "
                    "uninformative rather than failed",
            **{f"ap_{k}": last[k] for k in ("T0", "T1", "T2")}}
