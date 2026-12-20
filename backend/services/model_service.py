"""
Legacy ML Model Service — safe, pickle-free credit scoring wrapper.
Never deserializes .pkl/.joblib files or creates artifacts on module import.
"""
from __future__ import annotations

import json
import logging
import math
import sys
from pathlib import Path
from typing import Dict, Optional

_SRC = Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from sydrel.remediation import SafeArtifactLoader  # noqa: E402

logger = logging.getLogger(__name__)

_DEFAULT_PARAMS = {
    "intercept": -3.5,
    "age_coef": 0.015,
    "age_offset": 30.0,
    "income_coef": 0.000035,
    "income_offset": 45000.0,
    "credit_coef": 0.012,
    "credit_offset": 600.0,
}


class ModelService:
    """Safe, lazy credit scoring service backed by JSON parameters (no pickle/joblib)."""

    def __init__(self, models_dir: Optional[str | Path] = None) -> None:
        self.models_dir = Path(models_dir) if models_dir is not None else None
        self.model_path = (self.models_dir / "credit_model.json") if self.models_dir else None
        self._params: Dict[str, float] = dict(_DEFAULT_PARAMS)
        self._loaded = False

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        if self.model_path is not None and self.model_path.exists():
            loaded = SafeArtifactLoader().load(self.model_path)
            if isinstance(loaded, dict):
                self._params.update({k: float(v) for k, v in loaded.items()})
                logger.info("Loaded safe JSON model parameters from %s.", self.model_path)
        self._loaded = True

    def save_safe_params(self, target_dir: str | Path) -> Path:
        """Persist JSON model parameters safely (no pickle/joblib)."""
        out_dir = Path(target_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / "credit_model.json"
        out_path.write_text(json.dumps(self._params, indent=2), encoding="utf-8")
        return out_path

    def predict(self, age: float, income: float, credit_score: float) -> Dict:
        """
        Make a deterministic prediction on user input without unsafe deserialization.
        """
        self._ensure_loaded()
        p = self._params
        logit = (
            p["intercept"]
            + p["age_coef"] * (float(age) - p["age_offset"])
            + p["income_coef"] * (float(income) - p["income_offset"])
            + p["credit_coef"] * (float(credit_score) - p["credit_offset"])
        )
        prob_approved = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, logit))))
        prob_rejected = 1.0 - prob_approved
        prediction_label = "Approved" if prob_approved >= 0.5 else "Rejected"
        confidence = float(max(prob_approved, prob_rejected))
        return {
            "prediction": prediction_label,
            "confidence": confidence,
            "probability": {
                "approved": float(prob_approved),
                "rejected": float(prob_rejected),
            },
        }

    def get_model_info(self) -> Dict:
        """Get information about the current safe model configuration."""
        return {
            "model_path": str(self.model_path) if self.model_path else "in-memory-json-params",
            "model_exists": bool(self.model_path and self.model_path.exists()),
            "model_loaded": self._loaded,
            "format": "json",
        }


_model_service: Optional[ModelService] = None


def get_model_service() -> ModelService:
    """Lazy singleton accessor (avoids import-time I/O)."""
    global _model_service
    if _model_service is None:
        _model_service = ModelService()
    return _model_service


def __getattr__(name: str):
    if name == "model_service":
        return get_model_service()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
