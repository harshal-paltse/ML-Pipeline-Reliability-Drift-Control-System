"""
Deprecated demonstration prediction compatibility router.

Provides deterministic, pickle-free demonstration scoring.
Does not create monitored models or persist inference telemetry.
Not intended for real-world credit decisions.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field


class LegacyPredictionRequest(BaseModel):
    age: float = Field(..., ge=18, le=100, description="Age of the applicant")
    income: float = Field(..., ge=0, description="Annual income")
    credit_score: float = Field(..., ge=300, le=850, description="Credit score")
    loan_amount: float = Field(default=0.0, ge=0, description="Requested loan amount")


class LegacyPredictionResponse(BaseModel):
    prediction: str
    confidence: float
    probability: dict[str, float]
    timestamp: datetime


def score_credit_features(
    *, age: float, income: float, credit_score: float, loan_amount: float = 0.0
) -> dict:
    """Deterministic demonstration scoring, not a validated credit model."""
    logit = (
        -3.5
        + 0.015 * (age - 30.0)
        + 0.000035 * (income - 45000.0)
        + 0.012 * (credit_score - 600.0)
        - 0.00002 * max(loan_amount, 0.0)
    )

    prob_approved = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, logit))))
    prob_rejected = 1.0 - prob_approved

    prediction = "Approved" if prob_approved >= 0.5 else "Rejected"
    confidence = max(prob_approved, prob_rejected)

    return {
        "prediction": prediction,
        "confidence": float(confidence),
        "probability": {
            "approved": float(prob_approved),
            "rejected": float(prob_rejected),
        },
    }


def build_legacy_prediction_router(*, get_db, require_writer) -> APIRouter:
    """Build the deprecated demonstration router.

    The get_db argument is retained for compatibility with existing callers.
    Prediction execution does not create models or persist telemetry.
    """
    router = APIRouter()

    @router.post(
        "/predict",
        response_model=LegacyPredictionResponse,
        deprecated=True,
        dependencies=[Depends(require_writer)],
        summary="Legacy demonstration prediction",
        description=(
            "Returns deterministic demonstration scoring. "
            "Does not create monitored models or persist inference telemetry. "
            "Not intended for real-world credit decisions."
        ),
    )
    def make_legacy_prediction(request: LegacyPredictionRequest):
        result = score_credit_features(
            age=request.age,
            income=request.income,
            credit_score=request.credit_score,
            loan_amount=request.loan_amount,
        )

        return LegacyPredictionResponse(
            prediction=result["prediction"],
            confidence=result["confidence"],
            probability=result["probability"],
            timestamp=datetime.now(timezone.utc),
        )

    return router
