"""Evaluation metrics for classification and retrieval ranking (pure Python)."""

from __future__ import annotations

import math
from typing import Dict, List, Sequence


def compute_classification_metrics(
    y_true: Sequence[int], y_prob: Sequence[float], threshold: float = 0.5
) -> Dict[str, float]:
    """Compute Precision, Recall, F1, Accuracy, ROC-AUC, PR-AUC, and NDCG@10."""
    n = len(y_true)
    if n == 0:
        return {
            "accuracy": 0.0,
            "precision": 0.0,
            "recall": 0.0,
            "f1": 0.0,
            "roc_auc": 0.5,
            "pr_auc": 0.0,
            "ndcg_at_10": 0.0,
        }

    tp = fp = tn = fn = 0
    for yt, yp in zip(y_true, y_prob):
        pred = 1 if yp >= threshold else 0
        if yt == 1 and pred == 1:
            tp += 1
        elif yt == 0 and pred == 1:
            fp += 1
        elif yt == 0 and pred == 0:
            tn += 1
        else:
            fn += 1

    accuracy = (tp + tn) / n
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    roc_auc = compute_roc_auc(y_true, y_prob)
    pr_auc = compute_pr_auc(y_true, y_prob)
    ndcg_10 = compute_ndcg_at_k(y_true, y_prob, k=min(10, n))

    return {
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "roc_auc": round(roc_auc, 4),
        "pr_auc": round(pr_auc, 4),
        "ndcg_at_10": round(ndcg_10, 4),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
    }


def compute_roc_auc(y_true: Sequence[int], y_score: Sequence[float]) -> float:
    """Exact ROC-AUC via Mann-Whitney U statistic with average tie handling."""
    pos_scores = [s for y, s in zip(y_true, y_score) if y == 1]
    neg_scores = [s for y, s in zip(y_true, y_score) if y == 0]
    if not pos_scores or not neg_scores:
        return 0.5

    wins = 0.0
    for ps in pos_scores:
        for ns in neg_scores:
            if ps > ns:
                wins += 1.0
            elif ps == ns:
                wins += 0.5
    return wins / (len(pos_scores) * len(neg_scores))


def compute_pr_auc(y_true: Sequence[int], y_score: Sequence[float]) -> float:
    """Average Precision (step-wise PR-AUC)."""
    total_pos = sum(1 for y in y_true if y == 1)
    if total_pos == 0:
        return 0.0
    paired = sorted(zip(y_score, y_true), key=lambda x: x[0], reverse=True)
    tp = 0
    ap = 0.0
    for rank, (_, yt) in enumerate(paired, start=1):
        if yt == 1:
            tp += 1
            ap += tp / rank
    return ap / total_pos


def compute_ndcg_at_k(y_true: Sequence[int], y_score: Sequence[float], k: int = 10) -> float:
    """Normalized Discounted Cumulative Gain at rank k."""
    if k <= 0 or not y_true:
        return 0.0
    ranked = [y for _, y in sorted(zip(y_score, y_true), key=lambda x: x[0], reverse=True)][:k]
    ideal = sorted(y_true, reverse=True)[:k]

    def _dcg(rels: Sequence[int]) -> float:
        return sum((rel / math.log2(idx + 2)) for idx, rel in enumerate(rels))

    idcg = _dcg(ideal)
    if idcg == 0.0:
        return 0.0
    return _dcg(ranked) / idcg
