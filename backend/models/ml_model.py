"""
ML model management: training, loading, saving, prediction.
Uses RandomForestClassifier from scikit-learn.
"""
import logging
import os
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

_SRC = Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from sydrel.remediation import SafeArtifactLoader  # noqa: E402

logger = logging.getLogger(__name__)

FEATURES = ["age", "income", "credit_score", "employment_years", "loan_amount"]
MODEL_DIR = os.getenv("MODEL_DIR", "./saved_models")


def get_model_path(version: str) -> str:
    return os.path.join(MODEL_DIR, f"model_{version}.joblib")


def get_scaler_path(version: str) -> str:
    return os.path.join(MODEL_DIR, f"scaler_{version}.joblib")


def train_model(df: pd.DataFrame, version: str) -> Dict:
    """
    Train a RandomForest on the provided dataframe.
    Returns metrics dict.
    """
    os.makedirs(MODEL_DIR, exist_ok=True)

    X = df[FEATURES].values
    y = df["approved"].values

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # Scale features
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s  = scaler.transform(X_test)

    # Train
    clf = RandomForestClassifier(
        n_estimators=100,
        max_depth=8,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=-1
    )
    clf.fit(X_train_s, y_train)

    # Evaluate
    y_pred = clf.predict(X_test_s)
    acc = float(accuracy_score(y_test, y_pred))
    f1  = float(f1_score(y_test, y_pred))

    # Persist safely with skops when available (never write untrusted pickle by default)
    try:
        from skops import io as skops_io

        skops_io.dump(clf, os.path.join(MODEL_DIR, f"model_{version}.skops"))
        skops_io.dump(scaler, os.path.join(MODEL_DIR, f"scaler_{version}.skops"))
    except ImportError:
        logger.warning("skops not installed; skipping artifact persistence for %s.", version)

    logger.info(f"Model {version} trained — acc={acc:.4f}, f1={f1:.4f}, rows={len(df)}")

    return {
        "version":       version,
        "accuracy":      acc,
        "f1_score":      f1,
        "training_rows": len(df),
        "feature_importances": dict(zip(FEATURES, clf.feature_importances_.tolist()))
    }


def load_model(
    version: str,
    *,
    allow_unsafe_pickle: bool = False,
    expected_model_sha256: Optional[str] = None,
    expected_scaler_sha256: Optional[str] = None,
) -> Tuple[RandomForestClassifier, StandardScaler]:
    """Load a saved model + scaler via SafeArtifactLoader (blocks .pkl/.joblib by default)."""
    loader = SafeArtifactLoader()
    skops_model = Path(MODEL_DIR) / f"model_{version}.skops"
    skops_scaler = Path(MODEL_DIR) / f"scaler_{version}.skops"
    model_path = skops_model if skops_model.exists() else Path(get_model_path(version))
    scaler_path = skops_scaler if skops_scaler.exists() else Path(get_scaler_path(version))
    clf = loader.load(
        model_path,
        expected_sha256=expected_model_sha256,
        allow_unsafe_pickle=allow_unsafe_pickle,
    )
    scaler = loader.load(
        scaler_path,
        expected_sha256=expected_scaler_sha256,
        allow_unsafe_pickle=allow_unsafe_pickle,
    )
    return clf, scaler


def predict(
    clf: RandomForestClassifier,
    scaler: StandardScaler,
    features: Dict[str, float]
) -> Tuple[int, float, Dict[str, float]]:
    """
    Run inference on a single sample.
    Returns (prediction, confidence, explanation).
    Explanation = per-feature contribution via mean decrease impurity.
    """
    row = np.array([[features[f] for f in FEATURES]])
    row_s = scaler.transform(row)

    pred       = int(clf.predict(row_s)[0])
    proba      = clf.predict_proba(row_s)[0]
    confidence = float(max(proba))

    # Simple explanation: feature importance × normalised feature value
    importances = clf.feature_importances_
    row_norm    = (row_s[0] - row_s[0].min()) / (row_s[0].max() - row_s[0].min() + 1e-9)
    contributions = {
        f: round(float(importances[i] * row_norm[i]), 4)
        for i, f in enumerate(FEATURES)
    }

    return pred, confidence, contributions


def list_saved_versions() -> list:
    """Return sorted list of saved model version strings."""
    if not os.path.exists(MODEL_DIR):
        return []
    files = os.listdir(MODEL_DIR)
    versions = [
        f.replace("model_", "").replace(".joblib", "")
        for f in files if f.startswith("model_") and f.endswith(".joblib")
    ]
    return sorted(versions)
