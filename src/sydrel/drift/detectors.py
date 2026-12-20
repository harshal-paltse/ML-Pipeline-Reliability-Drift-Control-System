"""Statistical drift detection algorithms (pure NumPy/SciPy, zero DB/web deps)."""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel
from scipy import stats

from sydrel.core.types import (
    DriftReport,
    FeatureDriftResult,
    FeatureProfile,
    ReferenceProfile,
    Severity,
)
from sydrel.drift.profile import build_reference_profile

_EPS = 1e-6


class DriftConfig(BaseModel):
    """Configuration for multi-method drift detection."""

    p_value_threshold: float = 0.05
    psi_warning_threshold: float = 0.20
    psi_critical_threshold: float = 0.35
    min_samples: int = 30
    min_ks_effect: float = 0.10
    correction: Literal["none", "bonferroni", "bh"] = "none"
    numeric_method: Literal["ks", "wasserstein", "psi", "ks+psi"] = "ks+psi"


def compute_psi(ref_props: np.ndarray, cur_props: np.ndarray) -> float:
    """Population Stability Index with epsilon smoothing."""
    ref = np.clip(ref_props.astype(float), _EPS, None)
    cur = np.clip(cur_props.astype(float), _EPS, None)
    ref = ref / ref.sum()
    cur = cur / cur.sum()
    return float(np.sum((cur - ref) * np.log(cur / ref)))


def compute_jsd(p: np.ndarray, q: np.ndarray) -> float:
    """Jensen-Shannon divergence (base-2, bounded in [0, 1])."""
    p_norm = np.clip(p.astype(float), 0.0, None)
    q_norm = np.clip(q.astype(float), 0.0, None)
    if p_norm.sum() == 0 or q_norm.sum() == 0:
        return 0.0
    p_norm = p_norm / p_norm.sum()
    q_norm = q_norm / q_norm.sum()
    m = 0.5 * (p_norm + q_norm)
    # Use base-2 logs so JSD in [0, 1]
    kl_pm = np.sum(np.where(p_norm > 0, p_norm * np.log2(p_norm / np.maximum(m, _EPS)), 0.0))
    kl_qm = np.sum(np.where(q_norm > 0, q_norm * np.log2(q_norm / np.maximum(m, _EPS)), 0.0))
    return float(max(0.0, min(1.0, 0.5 * (kl_pm + kl_qm))))


def _severity_from_psi(psi: float, is_drifted: bool, cfg: DriftConfig) -> Severity:
    if not is_drifted and psi < cfg.psi_warning_threshold:
        return Severity.INFO
    if psi >= cfg.psi_critical_threshold:
        return Severity.CRITICAL
    if psi >= cfg.psi_warning_threshold or is_drifted:
        return Severity.HIGH if psi >= 0.20 else Severity.MEDIUM
    return Severity.LOW


def _detect_numeric_feature_drift(
    feat: str,
    ref_prof: FeatureProfile,
    cur_series: pd.Series,
    cfg: DriftConfig,
) -> FeatureDriftResult:
    cur_vals = pd.to_numeric(cur_series, errors="coerce").dropna().to_numpy(dtype=float)
    n_cur = len(cur_vals)

    if n_cur < cfg.min_samples or len(ref_prof.sample_values) == 0:
        return FeatureDriftResult(
            feature=feat,
            dtype="numeric",
            method=cfg.numeric_method,
            sample_count=n_cur,
            details={"skipped_reason": "insufficient_samples"},
        )

    ref_vals = np.asarray(ref_prof.sample_values, dtype=float)
    ks_stat, p_val = stats.ks_2samp(ref_vals, cur_vals)
    ks_stat = float(ks_stat)
    p_val = float(p_val)

    ref_mean = ref_prof.mean if ref_prof.mean is not None else float(np.mean(ref_vals))
    ref_std = ref_prof.std if ref_prof.std is not None else float(np.std(ref_vals))
    cur_mean = float(np.mean(cur_vals))
    mean_diff = abs(cur_mean - ref_mean)

    w_dist = float(stats.wasserstein_distance(ref_vals, cur_vals))
    norm_w = w_dist / ref_std if ref_std > _EPS else w_dist

    psi_val = 0.0
    if (
        len(ref_prof.bin_edges) >= 2
        and len(ref_prof.bin_proportions) == len(ref_prof.bin_edges) - 1
    ):
        edges = np.asarray(ref_prof.bin_edges, dtype=float).copy()
        # Extend outer edges to -inf/+inf so out-of-range live values land in outer bins
        edges[0] = -np.inf
        edges[-1] = np.inf
        cur_counts, _ = np.histogram(cur_vals, bins=edges)
        if cur_counts.sum() > 0:
            psi_val = compute_psi(
                np.asarray(ref_prof.bin_proportions, dtype=float),
                cur_counts / cur_counts.sum(),
            )

    if cfg.numeric_method == "psi":
        stat, is_drifted, eff = psi_val, psi_val >= cfg.psi_warning_threshold, psi_val
    elif cfg.numeric_method == "wasserstein":
        stat, is_drifted, eff = norm_w, (p_val < cfg.p_value_threshold and norm_w > 0.1), norm_w
    elif cfg.numeric_method == "ks":
        stat = ks_stat
        is_drifted = (p_val < cfg.p_value_threshold) and (ks_stat >= cfg.min_ks_effect)
        eff = ks_stat
    else:  # ks+psi
        stat = ks_stat
        ks_flag = (p_val < cfg.p_value_threshold) and (ks_stat >= cfg.min_ks_effect)
        is_drifted = ks_flag or (psi_val >= cfg.psi_warning_threshold)
        eff = max(ks_stat, psi_val)

    return FeatureDriftResult(
        feature=feat,
        dtype="numeric",
        method=cfg.numeric_method,
        statistic=round(stat, 6),
        p_value=round(p_val, 6),
        psi=round(psi_val, 6),
        effect_size=round(eff, 6),
        mean_diff=round(mean_diff, 6),
        is_drifted=bool(is_drifted),
        severity=_severity_from_psi(psi_val, bool(is_drifted), cfg),
        sample_count=n_cur,
        details={
            "ks_statistic": round(ks_stat, 6),
            "wasserstein": round(w_dist, 6),
            "normalized_wasserstein": round(norm_w, 6),
            "ref_mean": round(ref_mean, 6),
            "cur_mean": round(cur_mean, 6),
        },
    )


def _detect_categorical_feature_drift(
    feat: str,
    ref_prof: FeatureProfile,
    cur_series: pd.Series,
    cfg: DriftConfig,
) -> FeatureDriftResult:
    cur_non_null = cur_series.dropna().astype(str)
    n_cur = len(cur_non_null)
    if n_cur < cfg.min_samples or not ref_prof.category_proportions:
        return FeatureDriftResult(
            feature=feat,
            dtype="categorical",
            method="chi2+psi",
            sample_count=n_cur,
            details={"skipped_reason": "insufficient_samples"},
        )

    cur_counts_s = cur_non_null.value_counts()
    categories = sorted(
        set(ref_prof.category_proportions.keys()) | set(cur_counts_s.index.tolist())
    )

    ref_probs = np.array(
        [ref_prof.category_proportions.get(c, 0.0) for c in categories], dtype=float
    )
    cur_counts = np.array([float(cur_counts_s.get(c, 0)) for c in categories], dtype=float)
    cur_probs = cur_counts / max(cur_counts.sum(), 1.0)

    psi_val = compute_psi(ref_probs, cur_probs)
    jsd_val = compute_jsd(ref_probs, cur_probs)
    tvd_val = float(0.5 * np.sum(np.abs(cur_probs - ref_probs)))

    # Chi-square test comparing current counts to expected proportions from reference
    ref_n = max(ref_prof.count, n_cur)
    ref_pseudo_counts = np.maximum(ref_probs * ref_n, _EPS)
    contingency = np.vstack([ref_pseudo_counts, np.maximum(cur_counts, _EPS)])
    chi2_stat, p_val, _, _ = stats.chi2_contingency(contingency)
    chi2_stat = float(chi2_stat)
    p_val = float(p_val)

    is_drifted = (p_val < cfg.p_value_threshold and tvd_val > 0.05) or (
        psi_val >= cfg.psi_warning_threshold
    )

    return FeatureDriftResult(
        feature=feat,
        dtype="categorical",
        method="chi2+psi",
        statistic=round(chi2_stat, 6),
        p_value=round(p_val, 6),
        psi=round(psi_val, 6),
        effect_size=round(tvd_val, 6),
        mean_diff=0.0,
        is_drifted=bool(is_drifted),
        severity=_severity_from_psi(psi_val, bool(is_drifted), cfg),
        sample_count=n_cur,
        details={"jsd": round(jsd_val, 6), "tvd": round(tvd_val, 6)},
    )


def _apply_multiple_testing_correction(
    results: list[FeatureDriftResult],
    cfg: DriftConfig,
) -> None:
    """Optionally adjust p-values (Bonferroni or Benjamini-Hochberg) and recompute KS/chi2 flags."""
    if cfg.correction == "none" or not results:
        return

    tested = [r for r in results if r.details.get("skipped_reason") is None]
    m = len(tested)
    if m == 0:
        return

    if cfg.correction == "bonferroni":
        for r in tested:
            adj = min(1.0, r.p_value * m)
            r.adjusted_p_value = round(adj, 6)
            eff_ok = (
                r.statistic >= cfg.min_ks_effect if r.dtype == "numeric" else r.effect_size > 0.05
            )
            p_flag = (adj < cfg.p_value_threshold) and eff_ok
            r.is_drifted = bool(p_flag or (r.psi >= cfg.psi_warning_threshold))
            r.severity = _severity_from_psi(r.psi, r.is_drifted, cfg)
    elif cfg.correction == "bh":
        ordered = sorted(tested, key=lambda x: x.p_value)
        adj_values = [0.0] * m
        running_min = 1.0
        for rank_idx in range(m - 1, -1, -1):
            rank = rank_idx + 1
            raw_adj = ordered[rank_idx].p_value * m / rank
            running_min = min(running_min, raw_adj)
            adj_values[rank_idx] = min(1.0, running_min)
        for r, adj in zip(ordered, adj_values, strict=True):
            r.adjusted_p_value = round(adj, 6)
            eff_ok = (
                r.statistic >= cfg.min_ks_effect if r.dtype == "numeric" else r.effect_size > 0.05
            )
            p_flag = (adj < cfg.p_value_threshold) and eff_ok
            r.is_drifted = bool(p_flag or (r.psi >= cfg.psi_warning_threshold))
            r.severity = _severity_from_psi(r.psi, r.is_drifted, cfg)


def detect_drift(
    current: pd.DataFrame,
    reference: ReferenceProfile | pd.DataFrame,
    *,
    features: list[str] | None = None,
    config: DriftConfig | None = None,
) -> DriftReport:
    """
    Detect feature distribution drift between a reference baseline (DataFrame or ReferenceProfile)
    and a current production DataFrame.
    """
    cfg = config or DriftConfig()
    ref_profile = (
        reference
        if isinstance(reference, ReferenceProfile)
        else build_reference_profile(reference, features=features)
    )

    target_features = features if features is not None else ref_profile.feature_names
    warnings: list[str] = []

    if len(current) == 0:
        return DriftReport(
            drift_score=0.0,
            total_features=len(target_features),
            method=cfg.numeric_method,
            sample_count=0,
            warnings=["Current batch is empty; drift check skipped."],
        )

    results: list[FeatureDriftResult] = []
    for feat in target_features:
        if feat not in ref_profile.features:
            warnings.append(f"Feature '{feat}' not found in reference profile; skipped.")
            continue
        if feat not in current.columns:
            warnings.append(f"Feature '{feat}' missing from current batch; skipped.")
            continue

        ref_prof = ref_profile.features[feat]
        if ref_prof.dtype == "numeric":
            results.append(_detect_numeric_feature_drift(feat, ref_prof, current[feat], cfg))
        else:
            results.append(_detect_categorical_feature_drift(feat, ref_prof, current[feat], cfg))

    _apply_multiple_testing_correction(results, cfg)

    drifted_features = [r.feature for r in results if r.is_drifted]
    total_checked = len(results)
    drift_score = round(len(drifted_features) / total_checked, 4) if total_checked > 0 else 0.0

    return DriftReport(
        drift_score=drift_score,
        drifted_features=drifted_features,
        total_features=total_checked,
        method=cfg.numeric_method,
        sample_count=len(current),
        features=results,
        warnings=warnings,
    )
