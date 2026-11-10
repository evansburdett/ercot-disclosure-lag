"""Model fitting for the tier comparison.

WHY SIMPLE MODELS FIRST
-----------------------
Logistic regression and a decision tree come before the random forest on purpose. If a
regularized linear model on T2 beats a random forest on T0, the gain is attributable to
*information* rather than to model capacity - which is precisely this paper's claim.
Every tier gets the same feature pipeline, the same time-based splits and the same
tuning budget, so nothing differs across tiers except the information available.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GridSearchCV, PredefinedSplit, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

logger = logging.getLogger(__name__)


def make_model(name: str, cfg: dict, seed: int):
    """Return (estimator, param_grid). Grids are identical across tiers by construction."""
    if name == "logistic_regression":
        pipe = Pipeline([
            ("impute", SimpleImputer(strategy="median")),
            ("scale", StandardScaler()),
            ("clf", LogisticRegression(
                max_iter=cfg["logistic_regression"]["max_iter"],
                class_weight=cfg["logistic_regression"]["class_weight"],
                random_state=seed,
            )),
        ])
        return pipe, {"clf__C": cfg["logistic_regression"]["C"]}

    if name == "decision_tree":
        pipe = Pipeline([
            ("impute", SimpleImputer(strategy="median")),
            ("clf", DecisionTreeClassifier(class_weight="balanced", random_state=seed)),
        ])
        return pipe, {"clf__max_depth": [4, 8, 16, None], "clf__min_samples_leaf": [5, 20]}

    if name == "random_forest":
        rf = cfg["random_forest"]
        pipe = Pipeline([
            ("impute", SimpleImputer(strategy="median")),
            ("clf", RandomForestClassifier(
                n_estimators=rf["n_estimators"],
                class_weight=rf["class_weight"],
                random_state=seed,
                n_jobs=-1,
            )),
        ])
        return pipe, {"clf__max_depth": rf["max_depth"], "clf__min_samples_leaf": rf["min_samples_leaf"]}

    if name == "mlp":
        from src.models.mlp import TorchMLP
        cfg_mlp = cfg.get("mlp", {})
        pipe = Pipeline([
            ("impute", SimpleImputer(strategy="median")),
            ("scale", StandardScaler()),          # a net needs scaled inputs
            ("clf", TorchMLP(seed=seed,
                             epochs=cfg_mlp.get("epochs", 40),
                             batch_size=cfg_mlp.get("batch_size", 512))),
        ])
        return pipe, {
            "clf__hidden": cfg_mlp.get("hidden", [(64, 32), (128, 64)]),
            "clf__lr": cfg_mlp.get("lr", [1e-3, 3e-4]),
        }

    raise ValueError(f"unknown model {name}")


def fit_and_score(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_test: pd.DataFrame,
    model_name: str,
    model_cfg: dict,
    seed: int,
    val_mask: np.ndarray | None = None,
    n_splits: int = 3,
    return_estimator: bool = False,
) -> tuple[np.ndarray, dict]:
    """Tune on the TRAIN window only, then score the test window.

    Selection protocol. With only 65-133 positive intervals in the training window,
    3-fold forward-chaining cross-validation leaves individual folds with a handful of
    positives, and average precision computed on a handful of positives is far too noisy
    to choose a hyperparameter by: it repeatedly selected C=0.01, the most heavily
    shrunk model in the grid, which loses to a one-variable persistence rule. Passing
    ``val_mask`` replaces that with a single fixed held-out validation window carved
    from the end of the training period - more positives in one block, and the same
    split for every tier and model, so nothing about the comparison changes between
    tiers. ``refit=True`` then refits the winner on the whole training window.
    """
    est, grid = make_model(model_name, model_cfg, seed)

    if val_mask is not None and val_mask.any() and (~val_mask).any():
        # PredefinedSplit: -1 = always train, 0 = the single validation fold.
        test_fold = np.where(val_mask, 0, -1)
        cv = PredefinedSplit(test_fold)
    else:
        cv = TimeSeriesSplit(n_splits=n_splits)

    search = GridSearchCV(est, grid, scoring="average_precision", cv=cv, n_jobs=-1, refit=True)
    search.fit(X_train, y_train)
    scores = search.predict_proba(X_test)[:, 1]
    info = {"best_params": search.best_params_, "cv_best_ap": float(search.best_score_)}
    # Permutation importance needs the fitted estimator itself. It is handed back only on
    # request so that the ordinary path keeps returning scores and nothing else, and so
    # that the importance analysis is provably examining the same model the grid scored.
    if return_estimator:
        info["estimator"] = search.best_estimator_
    return scores, info
