"""Reference baseline profile construction and serialization."""

from __future__ import annotations

import numpy as np
import pandas as pd

from sydrel.core.types import FeatureProfile, ReferenceProfile, TaskType


def _build_numeric_profile(
    name: str,
    series: pd.Series,
    n_bins: int,
    max_sample_size: int,
    rng: np.random.Generator,
) -> FeatureProfile:
    null_rate = float(series.isnull().mean()) if len(series) > 0 else 0.0
    vals = pd.to_numeric(series, errors="coerce").dropna().to_numpy(dtype=float)

    if len(vals) == 0:
        return FeatureProfile(
            name=name,
            dtype="numeric",
            count=len(series),
            null_rate=round(null_rate, 6),
            unique_count=0,
        )

    quantiles = {
        "p05": float(np.quantile(vals, 0.05)),
        "p25": float(np.quantile(vals, 0.25)),
        "p50": float(np.quantile(vals, 0.50)),
        "p75": float(np.quantile(vals, 0.75)),
        "p95": float(np.quantile(vals, 0.95)),
    }

    # Quantile-based bin edges for PSI; deduplicate edges if distribution has ties/constants
    raw_edges = np.quantile(vals, np.linspace(0.0, 1.0, n_bins + 1))
    edges = np.unique(raw_edges)
    bin_edges: list[float] = []
    bin_proportions: list[float] = []
    if len(edges) >= 2:
        counts, _ = np.histogram(vals, bins=edges)
        total = max(int(counts.sum()), 1)
        bin_edges = [float(x) for x in edges]
        bin_proportions = [float(c / total) for c in counts]

    if len(vals) > max_sample_size:
        idx = rng.choice(len(vals), size=max_sample_size, replace=False)
        sample_values = [float(x) for x in vals[idx]]
    else:
        sample_values = [float(x) for x in vals]

    return FeatureProfile(
        name=name,
        dtype="numeric",
        count=len(series),
        null_rate=round(null_rate, 6),
        unique_count=int(pd.Series(vals).nunique()),
        mean=float(np.mean(vals)),
        std=float(np.std(vals, ddof=0)),
        min=float(np.min(vals)),
        max=float(np.max(vals)),
        quantiles=quantiles,
        bin_edges=bin_edges,
        bin_proportions=bin_proportions,
        sample_values=sample_values,
    )


def _build_categorical_profile(name: str, series: pd.Series) -> FeatureProfile:
    null_rate = float(series.isnull().mean()) if len(series) > 0 else 0.0
    non_null = series.dropna().astype(str)
    counts = non_null.value_counts(normalize=True)
    return FeatureProfile(
        name=name,
        dtype="categorical",
        count=len(series),
        null_rate=round(null_rate, 6),
        unique_count=int(non_null.nunique()),
        category_proportions={str(k): float(v) for k, v in counts.items()},
    )


def build_reference_profile(
    df: pd.DataFrame,
    *,
    model_name: str = "default",
    model_version: str = "v1",
    features: list[str] | None = None,
    target_column: str | None = None,
    task_type: TaskType = TaskType.CLASSIFICATION,
    baseline_metrics: dict[str, float] | None = None,
    baseline_importances: dict[str, float] | None = None,
    max_sample_size: int = 5000,
    n_bins: int = 10,
    seed: int = 42,
) -> ReferenceProfile:
    """Create a compact, serializable ReferenceProfile from a reference DataFrame."""
    if features is not None:
        selected = [f for f in features if f in df.columns]
    else:
        selected = [c for c in df.columns if c != target_column]

    rng = np.random.default_rng(seed)
    feature_profiles: dict[str, FeatureProfile] = {}

    for col in selected:
        series = df[col]
        if pd.api.types.is_bool_dtype(series) or not pd.api.types.is_numeric_dtype(series):
            feature_profiles[col] = _build_categorical_profile(col, series)
        else:
            feature_profiles[col] = _build_numeric_profile(
                col, series, n_bins=n_bins, max_sample_size=max_sample_size, rng=rng
            )

    return ReferenceProfile(
        model_name=model_name,
        model_version=model_version,
        task_type=task_type,
        target_column=target_column,
        row_count=len(df),
        features=feature_profiles,
        baseline_metrics=dict(baseline_metrics or {}),
        baseline_importances=dict(baseline_importances or {}),
    )
