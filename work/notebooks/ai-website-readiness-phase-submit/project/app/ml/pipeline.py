"""Module 5: Domain-Grouped ML Pipeline, Hyperparameter Tuning, and Interpretability."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.ml.metrics import compute_classification_metrics
from app.ml.models import (
    GradientBoostingClassifier,
    LogisticRegressionClassifier,
    MedianStandardScaler,
    RandomForestClassifier,
)


# Structural & technical crawl features used to predict downstream extractability quality
# without target leakage, or used alongside NLP features when predicting real AI citations.
STRUCTURAL_TECH_FEATURES: List[str] = [
    "response_time_ms",
    "title_length",
    "meta_description_length",
    "has_canonical",
    "heading_hierarchy_valid",
    "h1_count",
    "h2_count",
    "h3_count",
    "internal_link_count",
    "image_alt_ratio",
    "json_ld_valid_count",
    "sitemap_available",
    "robots_txt_available",
    "llms_txt_available",
    "ai_bots_allowed_ratio",
    "main_to_boilerplate_ratio",
]

ALL_AUDIT_FEATURES: List[str] = STRUCTURAL_TECH_FEATURES + [
    "extracted_word_count",
    "readability_flesch_ease",
    "heading_organization_score",
    "answer_completeness_score",
    "information_clarity_score",
    "entity_count",
    "factual_claim_count",
    "external_citation_count",
    "source_attribution_present",
    "semantic_coherence_score",
    "overall_readiness_score",
]


def extract_feature_dict_from_page(page: Dict[str, Any]) -> Dict[str, Optional[float]]:
    """Extract normalized numeric feature dictionary from a page audit record."""
    heading_counts = page.get("heading_counts") or {}
    img_count = int(page.get("image_count") or 0)
    img_alt = int(page.get("images_with_alt_count") or 0)
    alt_ratio = (img_alt / img_count) if img_count > 0 else 1.0

    policies = page.get("ai_crawler_policies") or []
    if policies:
        allowed = sum(
            1 for p in policies if p.get("robots_directive") in {"allowed", "unspecified"}
        )
        bot_ratio = allowed / len(policies)
    else:
        bot_ratio = 0.5

    return {
        "response_time_ms": float(page["response_time_ms"]) if page.get("response_time_ms") is not None else None,
        "title_length": float(page.get("title_length") or 0),
        "meta_description_length": float(page.get("meta_description_length") or 0),
        "has_canonical": 1.0 if page.get("canonical_url") else 0.0,
        "heading_hierarchy_valid": 1.0 if page.get("heading_hierarchy_valid") else 0.0,
        "h1_count": float(heading_counts.get("h1", 0)),
        "h2_count": float(heading_counts.get("h2", 0)),
        "h3_count": float(heading_counts.get("h3", 0)),
        "internal_link_count": float(page.get("internal_link_count") or 0),
        "image_alt_ratio": round(alt_ratio, 4),
        "json_ld_valid_count": float(page.get("json_ld_valid_count") or 0),
        "sitemap_available": 1.0 if page.get("sitemap_available") else 0.0,
        "robots_txt_available": 1.0 if page.get("robots_txt_available") else 0.0,
        "llms_txt_available": 1.0 if page.get("llms_txt_available") else 0.0,
        "ai_bots_allowed_ratio": round(bot_ratio, 4),
        "main_to_boilerplate_ratio": float(page.get("main_to_boilerplate_ratio") or 0.0),
        "extracted_word_count": float(page.get("extracted_word_count") or 0),
        "readability_flesch_ease": (
            float(page["readability_flesch_ease"])
            if page.get("readability_flesch_ease") is not None
            else None
        ),
        "heading_organization_score": float(page.get("heading_organization_score") or 0.0),
        "answer_completeness_score": float(page.get("answer_completeness_score") or 0.0),
        "information_clarity_score": float(page.get("information_clarity_score") or 0.0),
        "entity_count": float(page.get("entity_count") or 0),
        "factual_claim_count": float(page.get("factual_claim_count") or 0),
        "external_citation_count": float(page.get("external_citation_count") or 0),
        "source_attribution_present": 1.0 if page.get("source_attribution_present") else 0.0,
        "semantic_coherence_score": (
            float(page["semantic_coherence_score"])
            if page.get("semantic_coherence_score") is not None
            else None
        ),
        "overall_readiness_score": (
            float(page["overall_score"]) if page.get("overall_score") is not None else None
        ),
    }


def make_domain_grouped_folds(
    domains: Sequence[str], y: Sequence[int], n_splits: int = 5, seed: int = 42
) -> List[Tuple[List[int], List[int]]]:
    """GroupKFold ensuring all pages from a domain reside in the same fold."""
    domain_to_indices: Dict[str, List[int]] = defaultdict(list)
    for idx, dom in enumerate(domains):
        domain_to_indices[dom].append(idx)

    unique_domains = list(domain_to_indices.keys())
    if len(unique_domains) < 2:
        raise ValueError("Need at least 2 distinct domains for domain-grouped splitting.")

    actual_splits = min(n_splits, len(unique_domains))
    # Sort domains by positive rate + size for balanced fold allocation
    rng = random.Random(seed)
    rng.shuffle(unique_domains)
    unique_domains.sort(
        key=lambda d: (
            sum(y[i] for i in domain_to_indices[d]) / len(domain_to_indices[d]),
            len(domain_to_indices[d]),
        ),
        reverse=True,
    )

    folds: List[List[int]] = [[] for _ in range(actual_splits)]
    for i, dom in enumerate(unique_domains):
        fold_id = i % actual_splits
        folds[fold_id].extend(domain_to_indices[dom])

    splits: List[Tuple[List[int], List[int]]] = []
    all_idx = set(range(len(domains)))
    for k in range(actual_splits):
        val_idx = sorted(folds[k])
        train_idx = sorted(all_idx - set(val_idx))
        if train_idx and val_idx:
            splits.append((train_idx, val_idx))
    return splits


def compute_permutation_importance(
    predict_fn,
    X_val: List[List[float]],
    y_val: Sequence[int],
    feature_names: List[str],
    seed: int = 42,
) -> List[Dict[str, object]]:
    """Permutation feature importance measured by drop in ROC-AUC on held-out domains."""
    base_probs = predict_fn(X_val)
    base_auc = compute_classification_metrics(y_val, base_probs)["roc_auc"]
    rng = random.Random(seed)

    results: List[Dict[str, object]] = []
    n = len(X_val)
    for j, fname in enumerate(feature_names):
        drops: List[float] = []
        for _ in range(5):
            perm_vals = [X_val[i][j] for i in range(n)]
            rng.shuffle(perm_vals)
            X_perm = [list(row) for row in X_val]
            for i in range(n):
                X_perm[i][j] = perm_vals[i]
            auc_perm = compute_classification_metrics(y_val, predict_fn(X_perm))["roc_auc"]
            drops.append(base_auc - auc_perm)
        mean_drop = sum(drops) / len(drops)
        results.append({"feature": fname, "importance_auc_drop": round(mean_drop, 4)})

    results.sort(key=lambda r: float(r["importance_auc_drop"]), reverse=True)  # type: ignore[arg-type]
    return results


def train_and_evaluate_suite(
    rows: List[Dict[str, Any]],
    feature_names: List[str],
    target_col: str,
    group_col: str = "domain",
    n_splits: int = 4,
    save_model_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run domain-grouped cross-validation with fixed hyperparameters; only structural-feature classifiers are compared."""
    domains = [str(r[group_col]) for r in rows]
    y = [int(r[target_col]) for r in rows]
    X_raw: List[List[Optional[float]]] = [
        [r.get(f) for f in feature_names] for r in rows
    ]
    folds = make_domain_grouped_folds(domains, y, n_splits=n_splits, seed=42)

    # Fixed regularization avoids selecting hyperparameters on an outer held-out fold.
    # All reported model comparisons use the same domain-grouped out-of-fold predictions.
    best_c = 1.0

    oof_preds: Dict[str, List[float]] = {
        "logistic_regression": [0.0] * len(rows),
        "random_forest": [0.0] * len(rows),
        "gradient_boosting": [0.0] * len(rows),
    }

    domain_fold_records: List[Dict[str, Any]] = []

    for fold_idx, (train_idx, val_idx) in enumerate(folds):
        scaler = MedianStandardScaler()
        X_train = scaler.fit_transform([X_raw[i] for i in train_idx])
        X_val = scaler.transform([X_raw[i] for i in val_idx])
        y_train = [y[i] for i in train_idx]
        y_val = [y[i] for i in val_idx]

        lr = LogisticRegressionClassifier(c_reg=best_c).fit(X_train, y_train)
        rf = RandomForestClassifier(n_estimators=35, max_depth=4).fit(X_train, y_train)
        gb = GradientBoostingClassifier(n_estimators=40, learning_rate=0.12, max_depth=2).fit(
            X_train, y_train
        )

        p_lr = lr.predict_proba(X_val)
        p_rf = rf.predict_proba(X_val)
        p_gb = gb.predict_proba(X_val)

        for k, orig_i in enumerate(val_idx):
            oof_preds["logistic_regression"][orig_i] = p_lr[k]
            oof_preds["random_forest"][orig_i] = p_rf[k]
            oof_preds["gradient_boosting"][orig_i] = p_gb[k]

        val_domains = sorted({domains[i] for i in val_idx})
        fold_rf_metrics = compute_classification_metrics(y_val, p_rf)
        domain_fold_records.append(
            {
                "fold": fold_idx + 1,
                "held_out_domains": val_domains,
                "n_pages": len(val_idx),
                "positive_rate": round(sum(y_val) / len(y_val), 3),
                "rf_roc_auc": fold_rf_metrics["roc_auc"],
                "rf_f1": fold_rf_metrics["f1"],
            }
        )

    model_metrics = {
        name: compute_classification_metrics(y, probs) for name, probs in oof_preds.items()
    }

    # Fit final production Logistic Regression + Random Forest on full corpus for inference & explainability
    full_scaler = MedianStandardScaler()
    X_full = full_scaler.fit_transform(X_raw)
    final_lr = LogisticRegressionClassifier(c_reg=best_c).fit(X_full, y)
    final_rf = RandomForestClassifier(n_estimators=40, max_depth=4).fit(X_full, y)

    perm_importance = compute_permutation_importance(
        final_rf.predict_proba, X_full, y, feature_names
    )
    lr_coefficients = sorted(
        [
            {"feature": fname, "coefficient": round(w, 4)}
            for fname, w in zip(feature_names, final_lr.weights)
        ],
        key=lambda x: abs(float(x["coefficient"])),  # type: ignore[arg-type]
        reverse=True,
    )

    if save_model_path is not None:
        save_model_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "task_name": target_col,
            "feature_names": feature_names,
            "best_c": best_c,
            "scaler": full_scaler.to_dict(),
            "logistic_regression": final_lr.to_dict(),
            "oos_metrics": model_metrics,
        }
        save_model_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    return {
        "target": target_col,
        "n_samples": len(rows),
        "n_domains": len(set(domains)),
        "positive_count": sum(y),
        "positive_rate": round(sum(y) / max(1, len(y)), 4),
        "lr_c_fixed": best_c,
        "model_comparison": model_metrics,
        "domain_folds": domain_fold_records,
        "permutation_importance": perm_importance,
        "lr_coefficients": lr_coefficients,
        "oof_predictions": oof_preds,
    }


def predict_from_saved_model(
    page_dict: Dict[str, Any], model_path: Path
) -> Optional[Dict[str, Any]]:
    """Run local inference and additive feature attribution from serialized model."""
    if not model_path.exists():
        return None
    saved = json.loads(model_path.read_text(encoding="utf-8"))
    feature_names: List[str] = saved["feature_names"]
    scaler = MedianStandardScaler.from_dict(saved["scaler"])
    lr = LogisticRegressionClassifier.from_dict(saved["logistic_regression"])

    feats = extract_feature_dict_from_page(page_dict)
    raw_row: List[Optional[float]] = [feats.get(f) for f in feature_names]
    scaled = scaler.transform([raw_row])[0]
    prob = lr.predict_proba([scaled])[0]
    contributions = lr.explain_instance(scaled, feature_names)
    sorted_drivers = sorted(contributions.items(), key=lambda kv: abs(kv[1]), reverse=True)[:6]

    return {
        "task": saved["task_name"],
        "predicted_probability": round(prob, 4),
        "predicted_class": int(prob >= 0.5),
        "confidence": round(abs(prob - 0.5) * 2.0, 4),
        "top_feature_contributions": [
            {"feature": k, "log_odds_contribution": v} for k, v in sorted_drivers
        ],
    }
