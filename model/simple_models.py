"""Small numpy versions of three standard classifiers (no scikit-learn needed). fit(x, y) -> self, proba(x) -> P(y=1)."""
from __future__ import annotations

import numpy as np


def sigmoid(z: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-np.clip(z, -35, 35)))


class Logistic:
    """L2-regularised logistic regression on standardised features, fitted by Newton steps."""

    def __init__(self, l2: float = 1.0):
        self.l2 = l2

    def _design(self, x):
        return np.column_stack([np.ones(len(x)), (x - self.mean) / self.std])

    def fit(self, x, y):
        self.mean, self.std = x.mean(0), x.std(0)
        self.std[self.std == 0] = 1
        a = self._design(x)
        penalty = np.diag([0.0] + [self.l2] * x.shape[1])
        self.w = np.zeros(a.shape[1])
        for _ in range(100):
            p = sigmoid(a @ self.w)
            hess = (a * (p * (1 - p))[:, None]).T @ a + penalty + 1e-9 * np.eye(len(self.w))
            step = np.linalg.solve(hess, a.T @ (p - y) + penalty @ self.w)
            self.w -= step
            if np.abs(step).max() < 1e-8:
                break
        return self

    def proba(self, x):
        return sigmoid(self._design(x) @ self.w)


class Tree:
    """Binary tree splitting on squared error (the same ordering as Gini for a 0/1 target)."""

    def __init__(self, max_depth: int, min_leaf: int, max_features: int | None = None, rng=None):
        self.max_depth, self.min_leaf, self.max_features, self.rng = max_depth, min_leaf, max_features, rng

    def fit(self, x, y, hess=None):
        # Leaf value is sum(y) / sum(hess): the mean for a plain tree, a Newton step for boosting.
        self.root = self._grow(x, y, np.ones(len(y)) if hess is None else hess, 0)
        return self

    def _grow(self, x, y, h, depth):
        leaf = y.sum() / max(h.sum(), 1e-9)
        n, m = len(y), self.min_leaf
        if depth >= self.max_depth or n < 2 * m or np.all(y == y[0]):
            return leaf
        k = x.shape[1]
        cols = np.arange(k) if self.max_features is None else self.rng.choice(k, self.max_features, replace=False)
        order = np.argsort(x[:, cols], axis=0, kind="stable")
        xs, cum = np.take_along_axis(x[:, cols], order, 0), np.cumsum(y[order], axis=0)
        left_n = np.arange(1, n)[:, None]
        gain = cum[:-1] ** 2 / left_n + (cum[-1] - cum[:-1]) ** 2 / (n - left_n) - y.sum() ** 2 / n
        gain[(xs[1:] == xs[:-1]) | (left_n < m) | (n - left_n < m)] = -1
        i, j = np.unravel_index(gain.argmax(), gain.shape)
        if gain[i, j] <= 1e-12:
            return leaf
        cut = (xs[i, j] + xs[i + 1, j]) / 2
        go = x[:, cols[j]] <= cut
        return (cols[j], cut, self._grow(x[go], y[go], h[go], depth + 1), self._grow(x[~go], y[~go], h[~go], depth + 1))

    def predict(self, x):
        out = np.empty(len(x))
        stack = [(self.root, np.arange(len(x)))]
        while stack:
            node, idx = stack.pop()
            if not isinstance(node, tuple):
                out[idx] = node
                continue
            go = x[idx, node[0]] <= node[1]
            stack += [(node[2], idx[go]), (node[3], idx[~go])]
        return out


class RandomForest:
    def __init__(self, trees: int = 100, min_leaf: int = 5, max_features: int = 2, seed: int = 0):
        self.n, self.min_leaf, self.max_features, self.seed = trees, min_leaf, max_features, seed

    def fit(self, x, y):
        rng = np.random.default_rng(self.seed)
        self.trees = []
        for _ in range(self.n):
            b = rng.integers(0, len(y), len(y))
            self.trees.append(Tree(12, self.min_leaf, self.max_features, rng).fit(x[b], y[b].astype(float)))
        return self

    def proba(self, x):
        return np.mean([t.predict(x) for t in self.trees], axis=0)


class GradientBoosting:
    def __init__(self, trees: int = 100, depth: int = 3, rate: float = 0.05, min_leaf: int = 20):
        self.n, self.depth, self.rate, self.min_leaf = trees, depth, rate, min_leaf

    def fit(self, x, y):
        self.base = np.log(y.mean() / (1 - y.mean()))
        f, self.trees = np.full(len(y), self.base), []
        for _ in range(self.n):
            p = sigmoid(f)
            t = Tree(self.depth, self.min_leaf).fit(x, y - p, p * (1 - p))
            f = f + self.rate * t.predict(x)
            self.trees.append(t)
        return self

    def proba(self, x):
        return sigmoid(self.base + self.rate * sum(t.predict(x) for t in self.trees))
