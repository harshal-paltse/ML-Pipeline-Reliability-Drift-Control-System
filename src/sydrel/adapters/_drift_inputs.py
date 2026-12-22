"""Shared input validation for optional and legacy drift integrations."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import numpy as np
import pandas as pd

MIN_SAMPLES = 30
_MAX_SAFE_NUMERIC = 2**53 - 1


def _validate_numeric_precision(series: pd.Series) -> None:
    """Reject unsupported values before lossy conversion."""

    for value in series:
        if isinstance(value, (bool, np.bool_)):
            raise ValueError("Invalid numerical feature values.")

        if not isinstance(
            value,
            (int, float, np.integer, np.floating, str, Decimal),
        ):
            raise ValueError("Invalid numerical feature values.")

        try:
            exact = Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise ValueError("Invalid numerical feature values.") from None

        if not exact.is_finite():
            raise ValueError("Non-finite numerical feature values.")

        if exact.copy_abs() > _MAX_SAFE_NUMERIC:
            raise ValueError("Unsafe numerical precision.")


def _categorical_kind(series: pd.Series) -> str:
    """Identify supported categorical types without coercion."""

    kinds: set[str] = set()

    for value in series:
        if isinstance(value, (bool, np.bool_)):
            kinds.add("boolean")
        elif isinstance(value, str):
            kinds.add("string")
        else:
            raise ValueError("Incompatible categorical feature types.")

        if len(kinds) > 1:
            raise ValueError("Incompatible categorical feature types.")

    if len(kinds) != 1:
        raise ValueError("Incompatible categorical feature types.")

    return next(iter(kinds))


@dataclass(frozen=True)
class PreparedDriftInputs:
    """Validated feature data prepared for drift evaluation."""

    reference: pd.DataFrame
    current: pd.DataFrame
    features: tuple[str, ...]
    numerical: tuple[str, ...]
    categorical: tuple[str, ...]


def prepare_drift_inputs(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    *,
    target_column: str | None = None,
    min_samples: int = MIN_SAMPLES,
    max_columns: int | None = None,
) -> PreparedDriftInputs:
    """Validate and normalize copies of reference and current feature data."""

    if not isinstance(reference, pd.DataFrame) or not isinstance(current, pd.DataFrame):
        raise ValueError("Expected pandas DataFrames.")

    if type(min_samples) is not int or min_samples < MIN_SAMPLES:
        raise ValueError("Invalid minimum sample count.")

    if max_columns is not None and (type(max_columns) is not int or max_columns < 1):
        raise ValueError("Invalid feature limit.")

    if reference.empty or current.empty:
        raise ValueError("Reference or current dataset is empty.")

    if len(reference) < min_samples or len(current) < min_samples:
        raise ValueError("Insufficient dataset samples.")

    if not reference.columns.is_unique or not current.columns.is_unique:
        raise ValueError("Duplicate feature names.")

    if not all(isinstance(column, str) for column in reference.columns):
        raise ValueError("Feature names must be strings.")

    features = tuple(column for column in reference.columns if column != target_column)

    if not features:
        raise ValueError("No eligible features.")

    if any(column not in current.columns for column in features):
        raise ValueError("Missing required features.")

    if max_columns is not None and len(features) > max_columns:
        raise ValueError("Evidently feature limit exceeded.")

    ref = reference.loc[:, list(features)].copy()
    cur = current.loc[:, list(features)].copy()

    numerical: list[str] = []
    categorical: list[str] = []

    for column in features:
        reference_series = ref[column]

        is_numerical = pd.api.types.is_numeric_dtype(
            reference_series
        ) and not pd.api.types.is_bool_dtype(reference_series)

        reference_kind: str | None = None

        if is_numerical:
            numerical.append(column)
        else:
            categorical.append(column)

            reference_non_null = reference_series.dropna()

            if len(reference_non_null) < min_samples:
                raise ValueError("Insufficient valid feature samples.")

            reference_kind = _categorical_kind(reference_non_null)

        for frame in (ref, cur):
            series = frame[column]
            non_null = series.dropna()

            if len(non_null) < min_samples:
                raise ValueError("Insufficient valid feature samples.")

            if is_numerical:
                if (
                    pd.api.types.is_bool_dtype(series)
                    or pd.api.types.is_complex_dtype(series)
                    or pd.api.types.is_datetime64_any_dtype(series)
                    or pd.api.types.is_timedelta64_dtype(series)
                ):
                    raise ValueError("Invalid numerical feature values.")

                _validate_numeric_precision(non_null)

                converted = pd.to_numeric(series, errors="coerce")

                if converted.isna().sum() != series.isna().sum():
                    raise ValueError("Invalid numerical feature values.")

                if pd.api.types.is_complex_dtype(converted):
                    raise ValueError("Invalid numerical feature values.")

                values = converted.dropna().to_numpy(dtype=float)

                if not np.isfinite(values).all():
                    raise ValueError("Non-finite numerical feature values.")

                frame[column] = converted.astype(float)

            else:
                if _categorical_kind(non_null) != reference_kind:
                    raise ValueError("Incompatible categorical feature types.")

                # Normalize only compatible categorical values.
                # Preserve missing values.
                frame[column] = series.astype("string")

    return PreparedDriftInputs(
        reference=ref,
        current=cur,
        features=features,
        numerical=tuple(numerical),
        categorical=tuple(categorical),
    )
