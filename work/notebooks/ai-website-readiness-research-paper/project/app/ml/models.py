"""Pure-Python machine learning models for tabular readiness & citation modeling."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from statistics import median
from typing import Dict, List, Optional, Sequence, Tuple


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-min(z, 35.0)))
    ez = math.exp(max(z, -35.0))
    return ez / (1.0 + ez)


@dataclass
class MedianStandardScaler:
    """Fits median imputation and z-score scaling strictly on training data."""

    medians: List[float] = field(default_factory=list)
    means: List[float] = field(default_factory=list)
    stds: List[float] = field(default_factory=list)

    def fit(self, X: List[List[Optional[float]]]) -> "MedianStandardScaler":
        if not X:
            return self
        n_cols = len(X[0])
        self.medians = []
        self.means = []
        self.stds = []

        for j in range(n_cols):
            col_vals = [float(row[j]) for row in X if row[j] is not None and not math.isnan(float(row[j]))]
            med = float(median(col_vals)) if col_vals else 0.0
            self.medians.append(med)
            imputed = [float(row[j]) if (row[j] is not None and not math.isnan(float(row[j]))) else med for row in X]
            mean_v = sum(imputed) / len(imputed)
            var_v = sum((v - mean_v) ** 2 for v in imputed) / max(1, len(imputed))
            std_v = math.sqrt(var_v) if var_v > 1e-12 else 1.0
            self.means.append(mean_v)
            self.stds.append(std_v)
        return self

    def transform(self, X: List[List[Optional[float]]]) -> List[List[float]]:
        out: List[List[float]] = []
        for row in X:
            vec: List[float] = []
            for j, val in enumerate(row):
                v = float(val) if (val is not None and not math.isnan(float(val))) else self.medians[j]
                vec.append((v - self.means[j]) / self.stds[j])
            out.append(vec)
        return out

    def fit_transform(self, X: List[List[Optional[float]]]) -> List[List[float]]:
        return self.fit(X).transform(X)

    def to_dict(self) -> Dict[str, List[float]]:
        return {"medians": self.medians, "means": self.means, "stds": self.stds}

    @classmethod
    def from_dict(cls, data: Dict[str, List[float]]) -> "MedianStandardScaler":
        return cls(
            medians=list(data["medians"]),
            means=list(data["means"]),
            stds=list(data["stds"]),
        )


class LogisticRegressionClassifier:
    """L2-regularized Logistic Regression with balanced class weighting."""

    def __init__(
        self, c_reg: float = 1.0, lr: float = 0.15, epochs: int = 450, class_weight_balanced: bool = True
    ) -> None:
        self.c_reg = c_reg
        self.lr = lr
        self.epochs = epochs
        self.class_weight_balanced = class_weight_balanced
        self.weights: List[float] = []
        self.bias: float = 0.0

    def fit(self, X: List[List[float]], y: Sequence[int]) -> "LogisticRegressionClassifier":
        n = len(X)
        if n == 0:
            return self
        d = len(X[0])
        self.weights = [0.0] * d
        self.bias = 0.0

        pos_cnt = sum(1 for v in y if v == 1)
        neg_cnt = n - pos_cnt
        if self.class_weight_balanced and pos_cnt > 0 and neg_cnt > 0:
            w_pos = n / (2.0 * pos_cnt)
            w_neg = n / (2.0 * neg_cnt)
        else:
            w_pos = w_neg = 1.0

        lam = 1.0 / max(1e-6, self.c_reg * n)

        for epoch in range(self.epochs):
            grad_w = [0.0] * d
            grad_b = 0.0
            for xi, yi in zip(X, y):
                z = self.bias + sum(w * x for w, x in zip(self.weights, xi))
                p = _sigmoid(z)
                sw = w_pos if yi == 1 else w_neg
                err = (p - yi) * sw
                grad_b += err
                for j in range(d):
                    grad_w[j] += err * xi[j]

            step = self.lr / (1.0 + 0.005 * epoch)
            self.bias -= step * (grad_b / n)
            for j in range(d):
                reg_term = lam * self.weights[j]
                self.weights[j] -= step * ((grad_w[j] / n) + reg_term)

        return self

    def predict_proba(self, X: List[List[float]]) -> List[float]:
        probs: List[float] = []
        for xi in X:
            z = self.bias + sum(w * x for w, x in zip(self.weights, xi))
            probs.append(_sigmoid(z))
        return probs

    def explain_instance(self, x_scaled: List[float], feature_names: List[str]) -> Dict[str, float]:
        """Exact additive log-odds contribution per feature."""
        return {
            name: round(w * x, 4) for name, w, x in zip(feature_names, self.weights, x_scaled)
        }

    def to_dict(self) -> Dict[str, object]:
        return {
            "c_reg": self.c_reg,
            "weights": self.weights,
            "bias": self.bias,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> "LogisticRegressionClassifier":
        obj = cls(c_reg=float(data["c_reg"]))  # type: ignore[arg-type]
        obj.weights = [float(v) for v in data["weights"]]  # type: ignore[attr-defined]
        obj.bias = float(data["bias"])  # type: ignore[arg-type]
        return obj


@dataclass
class _TreeNode:
    feature_idx: Optional[int] = None
    threshold: Optional[float] = None
    left: Optional["_TreeNode"] = None
    right: Optional["_TreeNode"] = None
    value: float = 0.0  # probability for classifier or residual value for GBDT


def _build_tree(
    X: List[List[float]],
    targets: List[float],
    sample_weights: List[float],
    depth: int,
    max_depth: int,
    min_samples_leaf: int,
    feature_indices: List[int],
    mode: str,
    rng: random.Random,
    max_features: Optional[int] = None,
) -> _TreeNode:
    n = len(X)
    total_w = sum(sample_weights) or 1.0
    mean_val = sum(t * w for t, w in zip(targets, sample_weights)) / total_w

    if depth >= max_depth or n < 2 * min_samples_leaf or len(set(targets)) <= 1:
        return _TreeNode(value=mean_val)

    cand_features = list(feature_indices)
    if max_features is not None and max_features < len(cand_features):
        cand_features = rng.sample(cand_features, max_features)

    best_gain = 1e-9
    best_feat: Optional[int] = None
    best_thresh: Optional[float] = None
    best_left_idx: List[int] = []
    best_right_idx: List[int] = []

    def _impurity(idxs: List[int]) -> float:
        w_sum = sum(sample_weights[i] for i in idxs)
        if w_sum <= 0:
            return 0.0
        avg = sum(targets[i] * sample_weights[i] for i in idxs) / w_sum
        if mode == "gini":
            return 2.0 * avg * (1.0 - avg)
        return sum(sample_weights[i] * ((targets[i] - avg) ** 2) for i in idxs) / w_sum

    all_idx = list(range(n))
    parent_imp = _impurity(all_idx)

    for f_idx in cand_features:
        vals = sorted({X[i][f_idx] for i in all_idx})
        if len(vals) <= 1:
            continue
        # Evaluate up to 12 quantile candidate thresholds for speed & stability
        if len(vals) > 12:
            step = len(vals) / 12
            thresholds = [
                0.5 * (vals[int(k * step)] + vals[min(len(vals) - 1, int(k * step) + 1)])
                for k in range(11)
            ]
        else:
            thresholds = [0.5 * (vals[k] + vals[k + 1]) for k in range(len(vals) - 1)]

        for thr in thresholds:
            left_idx = [i for i in all_idx if X[i][f_idx] <= thr]
            right_idx = [i for i in all_idx if X[i][f_idx] > thr]
            if len(left_idx) < min_samples_leaf or len(right_idx) < min_samples_leaf:
                continue
            w_l = sum(sample_weights[i] for i in left_idx)
            w_r = sum(sample_weights[i] for i in right_idx)
            gain = parent_imp - (w_l / total_w) * _impurity(left_idx) - (w_r / total_w) * _impurity(right_idx)
            if gain > best_gain:
                best_gain = gain
                best_feat = f_idx
                best_thresh = thr
                best_left_idx = left_idx
                best_right_idx = right_idx

    if best_feat is None or best_thresh is None:
        return _TreeNode(value=mean_val)

    left_node = _build_tree(
        [X[i] for i in best_left_idx],
        [targets[i] for i in best_left_idx],
        [sample_weights[i] for i in best_left_idx],
        depth + 1,
        max_depth,
        min_samples_leaf,
        feature_indices,
        mode,
        rng,
        max_features=max_features,
    )
    right_node = _build_tree(
        [X[i] for i in best_right_idx],
        [targets[i] for i in best_right_idx],
        [sample_weights[i] for i in best_right_idx],
        depth + 1,
        max_depth,
        min_samples_leaf,
        feature_indices,
        mode,
        rng,
        max_features=max_features,
    )
    return _TreeNode(
        feature_idx=best_feat,
        threshold=best_thresh,
        left=left_node,
        right=right_node,
        value=mean_val,
    )


def _predict_tree(node: _TreeNode, x: List[float]) -> float:
    cur = node
    while cur.feature_idx is not None and cur.threshold is not None:
        if x[cur.feature_idx] <= cur.threshold:
            if cur.left is None:
                break
            cur = cur.left
        else:
            if cur.right is None:
                break
            cur = cur.right
    return cur.value


class RandomForestClassifier:
    """Bagged CART ensemble with feature subsampling and balanced class weights."""

    def __init__(
        self, n_estimators: int = 35, max_depth: int = 4, min_samples_leaf: int = 2, seed: int = 42
    ) -> None:
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.seed = seed
        self.trees: List[_TreeNode] = []

    def fit(self, X: List[List[float]], y: Sequence[int]) -> "RandomForestClassifier":
        n = len(X)
        if n == 0:
            return self
        d = len(X[0])
        max_features = max(1, int(math.sqrt(d)))
        rng = random.Random(self.seed)

        pos_cnt = sum(1 for v in y if v == 1)
        neg_cnt = n - pos_cnt
        w_pos = (n / (2.0 * pos_cnt)) if (pos_cnt > 0 and neg_cnt > 0) else 1.0
        w_neg = (n / (2.0 * neg_cnt)) if (pos_cnt > 0 and neg_cnt > 0) else 1.0
        base_weights = [w_pos if yi == 1 else w_neg for yi in y]

        self.trees = []
        feat_idxs = list(range(d))
        for _ in range(self.n_estimators):
            sample_idxs = [rng.randrange(n) for _ in range(n)]
            Xb = [X[i] for i in sample_idxs]
            yb = [float(y[i]) for i in sample_idxs]
            wb = [base_weights[i] for i in sample_idxs]
            tree = _build_tree(
                Xb,
                yb,
                wb,
                0,
                self.max_depth,
                self.min_samples_leaf,
                feat_idxs,
                "gini",
                rng,
                max_features=max_features,
            )
            self.trees.append(tree)
        return self

    def predict_proba(self, X: List[List[float]]) -> List[float]:
        if not self.trees:
            return [0.5] * len(X)
        return [
            sum(_predict_tree(t, xi) for t in self.trees) / len(self.trees) for xi in X
        ]


class GradientBoostingClassifier:
    """Stagewise additive log-loss Gradient Boosted Trees."""

    def __init__(
        self,
        n_estimators: int = 40,
        learning_rate: float = 0.12,
        max_depth: int = 2,
        min_samples_leaf: int = 2,
        seed: int = 42,
    ) -> None:
        self.n_estimators = n_estimators
        self.learning_rate = learning_rate
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.seed = seed
        self.init_log_odds: float = 0.0
        self.trees: List[_TreeNode] = []

    def fit(self, X: List[List[float]], y: Sequence[int]) -> "GradientBoostingClassifier":
        n = len(X)
        if n == 0:
            return self
        d = len(X[0])
        pos = sum(1 for v in y if v == 1)
        p0 = min(0.95, max(0.05, pos / n))
        self.init_log_odds = math.log(p0 / (1.0 - p0))

        raw_preds = [self.init_log_odds] * n
        unit_weights = [1.0] * n
        feat_idxs = list(range(d))
        rng = random.Random(self.seed)
        self.trees = []

        for _ in range(self.n_estimators):
            residuals = [float(yi) - _sigmoid(f) for yi, f in zip(y, raw_preds)]
            tree = _build_tree(
                X,
                residuals,
                unit_weights,
                0,
                self.max_depth,
                self.min_samples_leaf,
                feat_idxs,
                "mse",
                rng,
                max_features=None,
            )
            self.trees.append(tree)
            for i in range(n):
                raw_preds[i] += self.learning_rate * _predict_tree(tree, X[i])
        return self

    def predict_proba(self, X: List[List[float]]) -> List[float]:
        out: List[float] = []
        for xi in X:
            f = self.init_log_odds
            for t in self.trees:
                f += self.learning_rate * _predict_tree(t, xi)
            out.append(_sigmoid(f))
        return out
