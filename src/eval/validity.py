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
