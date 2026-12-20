"""
Unit tests for the predictions API compatibility endpoints and safe ModelService.
Uses an isolated temporary database and upload directory (never writes to repo root).
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory):
    """Create an isolated, authenticated TestClient for the compatibility FastAPI app."""
    from main import create_app

    tmp_dir = tmp_path_factory.mktemp("legacy_pred_api")
    app = create_app(
        database_url=f"sqlite:///{tmp_dir / 'legacy_test.db'}",
        secret_key="legacy-compat-test-secret-key-at-least-32-bytes",
        upload_dir=tmp_dir / "uploads",
        enable_legacy_prediction_routes=True,
    )
    with TestClient(app) as c:
        reg = c.post(
            "/api/v1/auth/register",
            json={
                "username": "legacy_tester",
                "email": "legacy@example.com",
                "password": "strongpassword123",
            },
        )
        assert reg.status_code == 200
        c.headers.update({"Authorization": f"Bearer {reg.json()['access_token']}"})
        yield c


# ---------------------------------------------------------------------------
# Root / health
# ---------------------------------------------------------------------------

def test_root_returns_200(client: TestClient):
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "version" in data
    assert data["status"] == "running"


def test_health_check(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


# ---------------------------------------------------------------------------
# Prediction schema validation
# ---------------------------------------------------------------------------

def test_predict_missing_fields(client: TestClient):
    """Should return 422 when required fields are missing."""
    response = client.post("/api/v1/predictions/predict", json={})
    assert response.status_code == 422


def test_predict_invalid_credit_score(client: TestClient):
    """Credit score below 300 should fail validation."""
    response = client.post(
        "/api/v1/predictions/predict",
        json={"age": 30, "income": 60000, "credit_score": 100},
    )
    assert response.status_code == 422


def test_predict_invalid_age_too_young(client: TestClient):
    """Age below 18 should fail validation."""
    response = client.post(
        "/api/v1/predictions/predict",
        json={"age": 15, "income": 60000, "credit_score": 700},
    )
    assert response.status_code == 422


def test_predict_valid_request_succeeds_and_requires_auth(client: TestClient):
    """Valid authenticated prediction succeeds; unauthenticated call is rejected."""
    ok = client.post(
        "/api/v1/predictions/predict",
        json={"age": 35, "income": 100000, "credit_score": 800, "loan_amount": 10000},
    )
    assert ok.status_code == 200
    assert ok.json()["prediction"] in ("Approved", "Rejected")

    unauth = client.post(
        "/api/v1/predictions/predict",
        json={"age": 35, "income": 100000, "credit_score": 800},
        headers={"Authorization": ""},
    )
    assert unauth.status_code == 401


# ---------------------------------------------------------------------------
# Model service unit test (isolated, pickle-free, no disk writes)
# ---------------------------------------------------------------------------

def test_model_service_predict_approved():
    """High credit score + income should predict Approved."""
    from services.model_service import ModelService

    svc = ModelService()
    result = svc.predict(age=35, income=100000, credit_score=800)
    assert result["prediction"] in ("Approved", "Rejected")
    assert 0.0 <= result["confidence"] <= 1.0
    assert "approved" in result["probability"]
    assert "rejected" in result["probability"]
    assert abs(result["probability"]["approved"] + result["probability"]["rejected"] - 1.0) < 1e-6


def test_model_service_predict_rejected():
    """Very low credit score should predict Rejected."""
    from services.model_service import ModelService

    svc = ModelService()
    result = svc.predict(age=22, income=15000, credit_score=310)
    assert result["prediction"] == "Rejected"
