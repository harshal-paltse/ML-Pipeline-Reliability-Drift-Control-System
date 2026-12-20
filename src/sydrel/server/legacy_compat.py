"""
Deprecated legacy prediction compatibility router for `backend/main.py` shims.
Uses pure-math logistic scoring (zero pickle/joblib deserialization) and requires auth.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from sydrel.server.db import InferenceEvent, MonitoredModel, User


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
    """Deterministic, pickle-free credit scoring helper shared by compatibility routes."""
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
    router = APIRouter()

    @router.post("/predict", response_model=LegacyPredictionResponse, deprecated=True)
    def make_legacy_prediction(
        request: LegacyPredictionRequest,
        user: User = Depends(require_writer),
        db: Session = Depends(get_db),
    ):
        result = score_credit_features(
            age=request.age,
            income=request.income,
            credit_score=request.credit_score,
            loan_amount=request.loan_amount,
        )
        now = datetime.now(timezone.utc)

        active_model = db.query(MonitoredModel).filter(MonitoredModel.is_active.is_(True)).first()
        if active_model is None:
            active_model = MonitoredModel(
                name="Credit Approval Model",
                version="legacy-compat-v1",
                task_type="classification",
                is_active=True,
                created_by=user.id,
            )
            db.add(active_model)
            db.flush()

        db.add(
            InferenceEvent(
                model_id=active_model.id,
                timestamp=now,
                features={
                    "age": request.age,
                    "income": request.income,
                    "credit_score": request.credit_score,
                    "loan_amount": request.loan_amount,
                },
                prediction=result["prediction"],
                confidence=result["confidence"],
                y_prob=result["probability"]["approved"],
            )
        )
        db.commit()

        return LegacyPredictionResponse(
            prediction=result["prediction"],
            confidence=result["confidence"],
            probability=result["probability"],
            timestamp=now,
        )

    return router
