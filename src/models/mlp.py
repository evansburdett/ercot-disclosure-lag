"""A small PyTorch MLP wrapped to behave like a scikit-learn classifier.

Why a wrapper rather than sklearn's MLPClassifier: the course covered PyTorch, and the
severe class imbalance here (positives are well under 1% of intervals) needs a weighted
loss. ``BCEWithLogitsLoss(pos_weight=...)`` does that directly; sklearn's MLP has no
class-weight option at all, so it would simply learn to predict "no spike" everywhere.

Implementing ``fit`` / ``predict_proba`` / ``get_params`` / ``set_params`` lets this slot
into the same Pipeline and GridSearchCV as every other model, so the tiers are compared
on exactly equal terms.
"""
from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin


class TorchMLP(ClassifierMixin, BaseEstimator):
    # Mixin first: from scikit-learn 1.6 the estimator tags are resolved through the
    # MRO, and with BaseEstimator first this is not recognised as a classifier. The
    # scorer then hands average_precision_score the full (n, 2) probability array
    # instead of the positive column, every CV score comes back NaN, and the search
    # silently falls back to the first parameter set.
    """Small feed-forward network for rare-event binary classification.

    Parameters
    ----------
    hidden : tuple of int
        Width of each hidden layer.
    lr, weight_decay, epochs, batch_size : float / int
        Standard Adam training settings.
    dropout : float
        Applied after each hidden layer.
    pos_weight_cap : float
        The positive class is up-weighted by (negatives / positives), which at a 0.2%
        base rate is about 500. Left unchecked that makes the loss wildly unstable, so
        it is capped.
    seed : int
        Seeds Python, NumPy and Torch, so runs are reproducible.
    """

    def __init__(self, hidden=(64, 32), lr=1e-3, weight_decay=1e-4, epochs=40,
                 batch_size=512, dropout=0.1, pos_weight_cap=100.0, seed=0, device=None):
        self.hidden = hidden
        self.lr = lr
        self.weight_decay = weight_decay
        self.epochs = epochs
        self.batch_size = batch_size
        self.dropout = dropout
        self.pos_weight_cap = pos_weight_cap
        self.seed = seed
        self.device = device

    def _build(self, n_features: int):
        import torch.nn as nn
        layers, prev = [], n_features
        for width in self.hidden:
            layers += [nn.Linear(prev, width), nn.ReLU(), nn.Dropout(self.dropout)]
            prev = width
        layers.append(nn.Linear(prev, 1))
        return nn.Sequential(*layers)

    def fit(self, X, y):
        import torch
        import torch.nn as nn

        torch.manual_seed(self.seed)
        np.random.seed(self.seed)

        X = np.asarray(X, dtype=np.float32)
        y = np.asarray(y, dtype=np.float32).reshape(-1)
        self.classes_ = np.array([0.0, 1.0])

        dev = self.device or ("mps" if torch.backends.mps.is_available() else "cpu")
        self.device_ = dev
        self.model_ = self._build(X.shape[1]).to(dev)

        n_pos = max(float(y.sum()), 1.0)
        n_neg = max(float(len(y) - y.sum()), 1.0)
        pos_weight = min(n_neg / n_pos, self.pos_weight_cap)
        loss_fn = nn.BCEWithLogitsLoss(pos_weight=torch.tensor(pos_weight, device=dev))
        opt = torch.optim.Adam(self.model_.parameters(), lr=self.lr,
                               weight_decay=self.weight_decay)

        xt = torch.tensor(X, device=dev)
        yt = torch.tensor(y, device=dev).unsqueeze(1)
        n = len(xt)
        rng = np.random.default_rng(self.seed)

        self.model_.train()
        for _ in range(self.epochs):
            order = rng.permutation(n)
            for start in range(0, n, self.batch_size):
                idx = order[start:start + self.batch_size]
                if len(idx) < 2:
                    continue
                batch = torch.tensor(idx, device=dev)
                opt.zero_grad()
                loss = loss_fn(self.model_(xt[batch]), yt[batch])
                loss.backward()
                opt.step()
        return self

    def predict_proba(self, X):
        import torch
        self.model_.eval()
        X = np.asarray(X, dtype=np.float32)
        with torch.no_grad():
            logits = self.model_(torch.tensor(X, device=self.device_)).cpu().numpy().reshape(-1)
        # Numerically stable sigmoid: np.exp(-logits) overflows for large negative
        # logits, which this model produces routinely at a sub-1% base rate.
        p = np.where(logits >= 0,
                     1.0 / (1.0 + np.exp(-np.clip(logits, 0, None))),
                     np.exp(np.clip(logits, None, 0)) / (1.0 + np.exp(np.clip(logits, None, 0))))
        return np.column_stack([1.0 - p, p])

    def predict(self, X):
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(float)
