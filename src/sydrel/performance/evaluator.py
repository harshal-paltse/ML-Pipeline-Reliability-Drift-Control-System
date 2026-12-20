"""Pure-NumPy/SciPy model performance, confidence, calibration, and importance evaluation."""

from __future__ import annotations

from typing import Sequence

import numpy as np

from sydrel.core.types import PerformanceReport, TaskType


def compute_importance_similarity(
    current_importances: dict[str, float] | None,
    baseline_importances: dict[str, float] | None,
) -> float:
    """Cosine similarity in [0, 1] between baseline and current feature importances."""
    if not current_importances or not baseline_importances:
        return 1.0

    keys = sorted(set(current_importances.keys()) | set(baseline_importances.keys()))
    curr = np.array([float(current_importances.get(k, 0.0)) for k in keys], dtype=float)
    base = np.array([float(baseline_importances.get(k, 0.0)) for k in keys], dtype=float)

    norm_curr = float(np.linalg.norm(curr))
    norm_base = float(np.linalg.norm(base))
    if norm_curr == 0.0 or norm_base == 0.0:
        return 1.0

    cos_sim = float(np.dot(curr, base) / (norm_curr * norm_base))
    return round(max(0.0, min(1.0, cos_sim)), 4)


def _classification_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    accuracy = float(np.mean(y_true == y_pred))
    labels = np.unique(np.concatenate([y_true, y_pred]))

    precisions, recalls, f1s, supports = [], [], [], []
    for lbl in labels:
        tp = float(np.sum((y_true == lbl) & (y_pred == lbl)))
        fp = float(np.sum((y_true != lbl) & (y_pred == lbl)))
        fn = float(np.sum((y_true == lbl) & (y_pred != lbl)))
        support = float(np.sum(y_true == lbl))

        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

        precisions.append(prec)
        recalls.append(rec)
        f1s.append(f1)
        supports.append(support)

    total_support = sum(supports) or 1.0
    w_prec = sum(p * s for p, s in zip(precisions, supports, strict=True)) / total_support
    w_rec = sum(r * s for r, s in zip(recalls, supports, strict=True)) / total_support
    w_f1 = sum(f * s for f, s in zip(f1s, supports, strict=True)) / total_support

    return {
        "accuracy": round(accuracy, 4),
        "precision": round(w_prec, 4),
        "recall": round(w_rec, 4),
        "f1_score": round(w_f1, 4),
    }


def _regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    yt = y_true.astype(float)
    yp = y_pred.astype(float)
    err = yt - yp
    mse = float(np.mean(err**2))
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(mse))
    ss_res = float(np.sum(err**2))
    ss_tot = float(np.sum((yt - np.mean(yt)) ** 2))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 0.0
    return {
        "mse": round(mse, 6),
        "rmse": round(rmse, 6),
        "mae": round(mae, 6),
        "r2": round(r2, 4),
    }


def _calibration_metrics(
    y_true_binary: np.ndarray,
    y_prob: np.ndarray,
    n_bins: int = 10,
) -> dict[str, float]:
    probs = np.clip(y_prob.astype(float), 0.0, 1.0)
    yt = y_true_binary.astype(float)
    brier = float(np.mean((probs - yt) ** 2))

    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(probs)
    for i in range(n_bins):
        low, high = bin_edges[i], bin_edges[i + 1]
        mask = (probs >= low) & (probs <= high if i == n_bins - 1 else probs < high)
        count = int(np.sum(mask))
        if count > 0:
            avg_conf = float(np.mean(probs[mask]))
            avg_acc = float(np.mean(yt[mask]))
            ece += (count / n) * abs(avg_acc - avg_conf)

    return {"brier_score": round(brier, 4), "ece": round(ece, 4)}


def _is_valid_value(v: object) -> bool:
    if v is None:
        return False
    if isinstance(v, float) and np.isnan(v):
        return False
    return True


def evaluate_performance(
    *,
    y_pred: Sequence | None = None,
    y_true: Sequence | None = None,
    confidences: Sequence[float] | None = None,
    y_prob: Sequence[float | None] | None = None,
    task_type: TaskType = TaskType.CLASSIFICATION,
    baseline_metrics: dict[str, float] | None = None,
    baseline_importances: dict[str, float] | None = None,
    current_importances: dict[str, float] | None = None,
    low_confidence_threshold: float = 0.5,
) -> PerformanceReport:
    """Compute supervised, confidence, calibration, and feature-importance metrics."""
    warnings: list[str] = []
    metrics: dict[str, float] = {}
    conf_metrics: dict[str, float] = {}
    calib_metrics: dict[str, float] = {}
    baseline_deltas: dict[str, float] = {}

    total_predictions = (
        len(y_pred) if y_pred is not None else (len(confidences) if confidences is not None else 0)
    )

    # Confidence stats (available even without ground truth)
    if confidences is not None and len(confidences) > 0:
        valid_confs = np.asarray([float(c) for c in confidences if _is_valid_value(c)], dtype=float)
        if len(valid_confs) > 0:
            conf_metrics = {
                "avg_confidence": round(float(np.mean(valid_confs)), 4),
                "confidence_std": round(float(np.std(valid_confs)), 4),
                "min_confidence": round(float(np.min(valid_confs)), 4),
                "max_confidence": round(float(np.max(valid_confs)), 4),
                "low_confidence_ratio": round(
                    float(np.mean(valid_confs < low_confidence_threshold)), 4
                ),
            }

    # Supervised metrics (handle partial ground truth safely)
    labeled_count = 0
    if y_pred is not None and y_true is not None:
        if len(y_pred) != len(y_true):
            raise ValueError(f"Length mismatch: y_pred ({len(y_pred)}) != y_true ({len(y_true)}).")
        pairs = [
            (p, a)
            for p, a in zip(y_pred, y_true, strict=True)
            if _is_valid_value(p) and _is_valid_value(a)
        ]
        labeled_count = len(pairs)
        if labeled_count > 0:
            preds_arr = np.asarray([p for p, _ in pairs])
            actuals_arr = np.asarray([a for _, a in pairs])
            if task_type == TaskType.CLASSIFICATION:
                metrics = _classification_metrics(actuals_arr, preds_arr)
            else:
                metrics = _regression_metrics(actuals_arr, preds_arr)

            # Binary calibration if y_prob provided and binary numeric labels {0, 1}
            if y_prob is not None and len(y_prob) == len(y_true):
                prob_pairs = [
                    (float(pr), a)
                    for pr, a in zip(y_prob, y_true, strict=True)
                    if pr is not None and _is_valid_value(pr) and _is_valid_value(a)
                ]
                if prob_pairs:
                    probs_arr = np.asarray([pr for pr, _ in prob_pairs], dtype=float)
                    act_bin = np.asarray([a for _, a in prob_pairs])
                    if set(np.unique(act_bin)).issubset({0, 1}):
                        calib_metrics = _calibration_metrics(act_bin, probs_arr)
        else:
            warnings.append("No non-null ground-truth labels found; supervised metrics skipped.")

    if baseline_metrics and metrics:
        for k, cur_val in metrics.items():
            if k in baseline_metrics:
                baseline_deltas[k] = round(cur_val - float(baseline_metrics[k]), 4)

    imp_score = compute_importance_similarity(current_importances, baseline_importances)

    return PerformanceReport(
        task_type=task_type,
        total_predictions=total_predictions,
        labeled_count=labeled_count,
        metrics=metrics,
        confidence_metrics=conf_metrics,
        calibration_metrics=calib_metrics,
        baseline_deltas=baseline_deltas,
        importance_score=imp_score,
        warnings=warnings,
    )
