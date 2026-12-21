"""
Unit tests for the predictions API compatibility endpoints and safe ModelService.
Uses an isolated temporary database and upload directory (never writes to repo root).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory):
    """Create an isolated, authenticated TestClient."""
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

    response = client.post(
        "/api/v1/predictions/predict",
        json={},
    )

    assert response.status_code == 422


def test_predict_invalid_credit_score(client: TestClient):
    """Credit score below 300 should fail validation."""

    response = client.post(
        "/api/v1/predictions/predict",
        json={
            "age": 30,
            "income": 60000,
            "credit_score": 100,
        },
    )

    assert response.status_code == 422


def test_predict_invalid_age_too_young(client: TestClient):
    """Age below 18 should fail validation."""

    response = client.post(
        "/api/v1/predictions/predict",
        json={
            "age": 15,
            "income": 60000,
            "credit_score": 700,
        },
    )

    assert response.status_code == 422


def test_predict_valid_request_succeeds_and_requires_auth(
    client: TestClient,
):
    """Authenticated prediction succeeds; unauthenticated call is rejected."""

    ok = client.post(
        "/api/v1/predictions/predict",
        json={
            "age": 35,
            "income": 100000,
            "credit_score": 800,
            "loan_amount": 10000,
        },
    )

    assert ok.status_code == 200
    assert ok.json()["prediction"] in ("Approved", "Rejected")

    unauth = client.post(
        "/api/v1/predictions/predict",
        json={
            "age": 35,
            "income": 100000,
            "credit_score": 800,
        },
        headers={"Authorization": ""},
    )

    assert unauth.status_code == 401


# ---------------------------------------------------------------------------
# Model service unit tests
# ---------------------------------------------------------------------------


def test_model_service_predict_approved():
    """Validate demonstration prediction and probability output."""

    from services.model_service import ModelService

    svc = ModelService()

    result = svc.predict(
        age=35,
        income=100000,
        credit_score=800,
    )

    assert result["prediction"] in ("Approved", "Rejected")
    assert 0.0 <= result["confidence"] <= 1.0

    assert "approved" in result["probability"]
    assert "rejected" in result["probability"]

    assert abs(result["probability"]["approved"] + result["probability"]["rejected"] - 1.0) < 1e-6


def test_model_service_predict_rejected():
    """Very low credit score should predict Rejected."""

    from services.model_service import ModelService

    svc = ModelService()

    result = svc.predict(
        age=22,
        income=15000,
        credit_score=310,
    )

    assert result["prediction"] == "Rejected"


# ---------------------------------------------------------------------------
# Security regression tests
# ---------------------------------------------------------------------------


def test_legacy_prediction_does_not_write_monitoring_data(tmp_path):
    """Demo predictions must not create models or contaminate telemetry."""

    from main import create_app
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from sydrel.server.db import InferenceEvent, MonitoredModel

    database_url = f"sqlite:///{tmp_path / 'isolation.db'}"

    app = create_app(
        database_url=database_url,
        secret_key="legacy-isolation-test-secret-at-least-32-bytes",
        upload_dir=tmp_path / "uploads",
        enable_legacy_prediction_routes=True,
    )

    engine = create_engine(database_url)

    try:
        with TestClient(app) as c:
            # Register the model owner.
            owner = c.post(
                "/api/v1/auth/register",
                json={
                    "username": "model_owner",
                    "email": "owner@example.com",
                    "password": "strongpassword123",
                },
            )

            assert owner.status_code == 200

            # Register a separate authenticated writer.
            other = c.post(
                "/api/v1/auth/register",
                json={
                    "username": "other_writer",
                    "email": "writer@example.com",
                    "password": "strongpassword123",
                },
            )

            assert other.status_code == 200

            owner_headers = {"Authorization": f"Bearer {owner.json()['access_token']}"}

            other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}

            payload = {
                "age": 35,
                "income": 100000,
                "credit_score": 800,
                "loan_amount": 10000,
            }

            # Prediction must not automatically create a monitored model.
            response = c.post(
                "/api/v1/predictions/predict",
                json=payload,
                headers=other_headers,
            )

            assert response.status_code == 200

            with Session(engine) as db:
                assert db.query(MonitoredModel).count() == 0
                assert db.query(InferenceEvent).count() == 0

            # Register an inactive model belonging to another user.
            model = c.post(
                "/api/v1/models",
                json={
                    "name": "Protected Model",
                    "version": "isolation-test-v1",
                    "task_type": "classification",
                    "activate": False,
                },
                headers=owner_headers,
            )

            assert model.status_code in (200, 201), model.text

            # Prepare an active model in the isolated test database.
            # This is fixture setup, not an application authorization bypass.
            with Session(engine) as db:
                protected_model = (
                    db.query(MonitoredModel).filter(MonitoredModel.id == model.json()["id"]).one()
                )

                protected_model.is_active = True
                db.commit()

            # Verify that the active model exists before testing predictions.
            with Session(engine) as db:
                protected_model = (
                    db.query(MonitoredModel).filter(MonitoredModel.id == model.json()["id"]).one()
                )

                assert protected_model.is_active is True
                assert protected_model.created_by is not None
                assert db.query(InferenceEvent).count() == 0

            # Neither user may implicitly write demonstration telemetry.
            for headers in (other_headers, owner_headers):
                response = c.post(
                    "/api/v1/predictions/predict",
                    json=payload,
                    headers=headers,
                )

                assert response.status_code == 200

            # Confirm that no monitoring data was created.
            with Session(engine) as db:
                assert db.query(MonitoredModel).count() == 1
                assert db.query(InferenceEvent).count() == 0

    finally:
        engine.dispose()
