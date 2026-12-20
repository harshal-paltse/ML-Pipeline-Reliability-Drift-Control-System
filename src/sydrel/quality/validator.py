"""Schema and data-quality validation for live feature batches."""

from __future__ import annotations

import pandas as pd
from pydantic import BaseModel

from sydrel.core.types import (
    FeatureProfile,
    FeatureQualityIssue,
    QualityReport,
    ReferenceProfile,
    Severity,
)


class QualityConfig(BaseModel):
    """Thresholds controlling data quality checks."""

    null_threshold: float = 0.40
    min_unique_values: int = 2
    check_ranges: bool = True
    range_tolerance_ratio: float = 0.10
    out_of_range_rate_threshold: float = 0.05
    unseen_category_rate_threshold: float = 0.10


def _check_feature_quality(
    series: pd.Series,
    feat_name: str,
    ref_profile: FeatureProfile | None,
    config: QualityConfig,
) -> tuple[list[FeatureQualityIssue], float]:
    """Run quality checks on a single existing feature column."""
    issues: list[FeatureQualityIssue] = []
    null_rate = float(series.isnull().mean()) if len(series) > 0 else 1.0

    if null_rate > config.null_threshold:
        issues.append(
            FeatureQualityIssue(
                feature=feat_name,
                issue_type="high_null_rate",
                severity=Severity.HIGH if null_rate < 0.8 else Severity.CRITICAL,
                value=round(null_rate, 4),
                threshold=config.null_threshold,
                message=f"Feature '{feat_name}' null rate {null_rate:.1%} exceeds {config.null_threshold:.1%}.",
            )
        )

    non_null = series.dropna()
    if len(non_null) > 1 and int(non_null.nunique()) < config.min_unique_values:
        issues.append(
            FeatureQualityIssue(
                feature=feat_name,
                issue_type="constant_feature",
                severity=Severity.HIGH,
                value=int(non_null.nunique()),
                threshold=config.min_unique_values,
                message=f"Feature '{feat_name}' has only {int(non_null.nunique())} unique non-null value(s).",
            )
        )

    if ref_profile is None:
        return issues, null_rate

    if ref_profile.dtype == "numeric":
        if not pd.api.types.is_numeric_dtype(series):
            coerced = pd.to_numeric(series, errors="coerce")
            if coerced.dropna().empty and not non_null.empty:
                issues.append(
                    FeatureQualityIssue(
                        feature=feat_name,
                        issue_type="dtype_mismatch",
                        severity=Severity.CRITICAL,
                        value=str(series.dtype),
                        threshold="numeric",
                        message=f"Feature '{feat_name}' expected numeric dtype, got {series.dtype}.",
                    )
                )
                return issues, null_rate
            non_null_num = coerced.dropna()
        else:
            non_null_num = non_null

        if (
            config.check_ranges
            and len(non_null_num) > 0
            and ref_profile.min is not None
            and ref_profile.max is not None
        ):
            span = max(ref_profile.max - ref_profile.min, 0.0)
            tol = span * config.range_tolerance_ratio
            low_bound = ref_profile.min - tol
            high_bound = ref_profile.max + tol
            oor_rate = float(((non_null_num < low_bound) | (non_null_num > high_bound)).mean())
            if oor_rate > config.out_of_range_rate_threshold:
                issues.append(
                    FeatureQualityIssue(
                        feature=feat_name,
                        issue_type="out_of_range",
                        severity=Severity.MEDIUM,
                        value=round(oor_rate, 4),
                        threshold=config.out_of_range_rate_threshold,
                        message=(
                            f"Feature '{feat_name}' has {oor_rate:.1%} values outside "
                            f"[{low_bound:.4g}, {high_bound:.4g}]."
                        ),
                    )
                )
    elif (
        ref_profile.dtype == "categorical"
        and len(non_null) > 0
        and ref_profile.category_proportions
    ):
        known = set(ref_profile.category_proportions.keys())
        unseen_rate = float((~non_null.astype(str).isin(known)).mean())
        if unseen_rate > config.unseen_category_rate_threshold:
            issues.append(
                FeatureQualityIssue(
                    feature=feat_name,
                    issue_type="unseen_categories",
                    severity=Severity.MEDIUM,
                    value=round(unseen_rate, 4),
                    threshold=config.unseen_category_rate_threshold,
                    message=f"Feature '{feat_name}' has {unseen_rate:.1%} unseen categories.",
                )
            )

    return issues, null_rate


def validate_batch_quality(
    df: pd.DataFrame,
    reference: ReferenceProfile | None = None,
    features: list[str] | None = None,
    config: QualityConfig | None = None,
) -> QualityReport:
    """Validate schema, null rates, variance, dtypes, and domain bounds of a batch."""
    cfg = config or QualityConfig()

    if features is not None:
        target_features = list(features)
    elif reference is not None and reference.feature_names:
        target_features = reference.feature_names
    else:
        target_features = list(df.columns)

    if len(df) == 0:
        return QualityReport(
            failure_score=1.0 if target_features else 0.0,
            row_count=0,
            schema_valid=False,
            issues=[
                FeatureQualityIssue(
                    feature="__batch__",
                    issue_type="empty_batch",
                    severity=Severity.CRITICAL,
                    value=0,
                    threshold=1,
                    message="Input batch contains 0 rows.",
                )
            ],
            feature_failures={f: True for f in target_features},
            null_rates={f: 1.0 for f in target_features},
        )

    issues: list[FeatureQualityIssue] = []
    feature_failures: dict[str, bool] = {}
    null_rates: dict[str, float] = {}
    schema_valid = True

    for feat in target_features:
        if feat not in df.columns:
            schema_valid = False
            feature_failures[feat] = True
            null_rates[feat] = 1.0
            issues.append(
                FeatureQualityIssue(
                    feature=feat,
                    issue_type="missing_column",
                    severity=Severity.CRITICAL,
                    message=f"Required feature column '{feat}' is missing from batch.",
                )
            )
            continue

        ref_prof = reference.features.get(feat) if reference is not None else None
        feat_issues, null_rate = _check_feature_quality(df[feat], feat, ref_prof, cfg)
        null_rates[feat] = round(null_rate, 4)
        issues.extend(feat_issues)

        # Critical/high issues mark feature as failed in composite score
        has_failure = any(i.severity in (Severity.CRITICAL, Severity.HIGH) for i in feat_issues)
        feature_failures[feat] = has_failure
        if any(i.issue_type == "dtype_mismatch" for i in feat_issues):
            schema_valid = False

    total = len(target_features)
    failed_count = sum(1 for v in feature_failures.values() if v)
    failure_score = round(failed_count / total, 4) if total > 0 else 0.0

    return QualityReport(
        failure_score=failure_score,
        row_count=len(df),
        schema_valid=schema_valid,
        issues=issues,
        feature_failures=feature_failures,
        null_rates=null_rates,
    )
