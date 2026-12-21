"""Integration and security regression tests for the optional FastAPI server adapter."""

from __future__ import annotations

import io
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from sydrel.server.app import create_app
from sydrel.server.db import Base, User, create_db_session_factory
from sydrel.server.security import hash_password

_TEST_SECRET = "test-secret-key-for-sydrel-api-suite-32chars"
_TEST_BOOTSTRAP_TOKEN = "bootstrap-admin-secret-token-at-least-32-bytes"


@pytest.fixture()
def api_client(tmp_path: Path):
    db_path = tmp_path / "server_test.db"
    app = create_app(
        database_url=f"sqlite:///{db_path}",
        secret_key=_TEST_SECRET,
        bootstrap_token=_TEST_BOOTSTRAP_TOKEN,
        upload_dir=tmp_path / "uploads",
    )
    with TestClient(app) as client:
        yield client


def test_health_metrics_and_auth_guards(api_client: TestClient):
    res = api_client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"

    # Unauthenticated calls to protected endpoints and /metrics must fail with 401
    assert api_client.get("/metrics").status_code == 401
    assert api_client.get("/api/v1/models").status_code == 401
    assert api_client.get("/api/v1/alerts").status_code == 401


def test_admin_bootstrap_and_public_registration_never_grants_admin(api_client: TestClient):
    # 1. Public registration (even as very first user, even passing role="admin") -> analyst
    r_first = api_client.post(
        "/api/v1/auth/register",
        json={
            "username": "first_user",
            "email": "first@example.com",
            "password": "strongpassword1",
            "role": "admin",
        },
    )
    assert r_first.status_code == 200
    assert r_first.json()["role"] == "analyst"

    # 2. Missing or wrong bootstrap token rejected
    bad_tok = api_client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "username": "root_admin",
            "email": "root@example.com",
            "password": "VeryStrongAdminPassword123!",
        },
        headers={"X-Bootstrap-Token": "wrong-token"},
    )
    assert bad_tok.status_code == 403

    # 3. Valid bootstrap token succeeds once
    ok_boot = api_client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "username": "root_admin",
            "email": "root@example.com",
            "password": "VeryStrongAdminPassword123!",
        },
        headers={"X-Bootstrap-Token": _TEST_BOOTSTRAP_TOKEN},
    )
    assert ok_boot.status_code == 200
    assert ok_boot.json()["role"] == "admin"

    # 4. Subsequent bootstrap attempt rejected with 409 Conflict
    dup_boot = api_client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "username": "second_admin",
            "email": "s@example.com",
            "password": "VeryStrongAdminPassword123!",
        },
        headers={"X-Bootstrap-Token": _TEST_BOOTSTRAP_TOKEN},
    )
    assert dup_boot.status_code == 409


def test_end_to_end_monitoring_ownership_rbac_and_api_key_revocation(
    api_client: TestClient,
    caplog: pytest.LogCaptureFixture,
):
    caplog.set_level(logging.INFO)

    # Bootstrap admin
    admin_res = api_client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "username": "admin_user",
            "email": "admin@example.com",
            "password": "VeryStrongAdminPassword123!",
        },
        headers={"X-Bootstrap-Token": _TEST_BOOTSTRAP_TOKEN},
    )
    assert admin_res.status_code == 200
    admin_headers = {"Authorization": f"Bearer {admin_res.json()['access_token']}"}

    # Register two separate analysts
    a1 = api_client.post(
        "/api/v1/auth/register",
        json={"username": "analyst_one", "email": "a1@example.com", "password": "strongpassword1"},
    )
    a2 = api_client.post(
        "/api/v1/auth/register",
        json={"username": "analyst_two", "email": "a2@example.com", "password": "strongpassword2"},
    )
    assert a1.json()["role"] == "analyst"
    assert a2.json()["role"] == "analyst"
    a1_headers = {"Authorization": f"Bearer {a1.json()['access_token']}"}
    a2_headers = {"Authorization": f"Bearer {a2.json()['access_token']}"}

    # Non-admin cannot create an already-active model or activate another model
    forbid_create = api_client.post(
        "/api/v1/models",
        json={"name": "credit-risk", "version": "v0.9.0", "activate": True},
        headers=a1_headers,
    )
    assert forbid_create.status_code == 403

    # Analyst 1 creates a model (activate=False)
    m_res = api_client.post(
        "/api/v1/models",
        json={"name": "credit-risk", "version": "v1.0.0", "task_type": "classification"},
        headers=a1_headers,
    )
    assert m_res.status_code == 200
    model_id = m_res.json()["id"]

    # Non-admin cannot activate model
    assert (
        api_client.post(f"/api/v1/models/{model_id}/activate", headers=a1_headers).status_code
        == 403
    )
    assert (
        api_client.post(f"/api/v1/models/{model_id}/activate", headers=admin_headers).status_code
        == 200
    )

    # Analyst 2 cannot upload reference, ingest telemetry, evaluate, or read latest for Analyst 1's model
    rng = np.random.default_rng(5)
    ref_df = pd.DataFrame({"age": rng.normal(35, 8, 200), "income": rng.normal(60000, 10000, 200)})
    csv_bytes = ref_df.to_csv(index=False).encode("utf-8")

    assert (
        api_client.post(
            f"/api/v1/models/{model_id}/reference",
            files={"file": ("ref.csv", io.BytesIO(csv_bytes), "text/csv")},
            headers=a2_headers,
        ).status_code
        == 403
    )

    # Unsafe .pkl upload rejected
    assert (
        api_client.post(
            f"/api/v1/models/{model_id}/reference",
            files={"file": ("evil.pkl", io.BytesIO(b"picklebytes"), "application/octet-stream")},
            headers=a1_headers,
        ).status_code
        == 400
    )

    # Analyst 1 uploads reference CSV (with traversal prefix sanitized)
    ref_res = api_client.post(
        f"/api/v1/models/{model_id}/reference",
        files={"file": ("../../traversal.csv", io.BytesIO(csv_bytes), "text/csv")},
        headers=a1_headers,
    )
    assert ref_res.status_code == 200
    assert set(ref_res.json()["features"]) == {"age", "income"}

    # Create API key for Analyst 1
    key_res = api_client.post("/api/v1/api-keys", json={"name": "ingest-key"}, headers=a1_headers)
    assert key_res.status_code == 200
    raw_key = key_res.json()["key"]
    key_id = key_res.json()["id"]
    api_key_headers = {"X-API-Key": raw_key}

    # Analyst 2 cannot revoke Analyst 1's API key
    assert api_client.delete(f"/api/v1/api-keys/{key_id}", headers=a2_headers).status_code == 403

    # Ingest shifted events via X-API-Key
    events = [
        {"features": {"age": 72.0, "income": 15000.0}, "prediction": 0, "confidence": 0.52}
        for _ in range(60)
    ]
    ing_res = api_client.post(
        "/api/v1/telemetry/ingest",
        json={"model_id": model_id, "events": events},
        headers=api_key_headers,
    )
    assert ing_res.status_code == 200
    assert ing_res.json()["ingested"] == 60

    # Verify API key usage counter updated
    keys_list = api_client.get("/api/v1/api-keys", headers=a1_headers).json()
    assert keys_list[0]["request_count"] == 1
    assert keys_list[0]["last_used"] is not None

    # Revoke API key -> subsequent call must fail with 401
    assert api_client.delete(f"/api/v1/api-keys/{key_id}", headers=a1_headers).status_code == 200
    assert (
        api_client.post(
            "/api/v1/telemetry/ingest",
            json={"model_id": model_id, "events": events[:1]},
            headers=api_key_headers,
        ).status_code
        == 401
    )

    # Analyst 2 cannot ingest, evaluate, or view latest snapshot for Analyst 1's model
    assert (
        api_client.post(
            "/api/v1/telemetry/ingest",
            json={"model_id": model_id, "events": events[:1]},
            headers=a2_headers,
        ).status_code
        == 403
    )
    assert (
        api_client.post(
            "/api/v1/monitoring/evaluate",
            json={"model_id": model_id, "limit": 100},
            headers=a2_headers,
        ).status_code
        == 403
    )

    # Analyst 1 evaluates reliability -> triggers alert
    eval_res = api_client.post(
        "/api/v1/monitoring/evaluate",
        json={"model_id": model_id, "limit": 100},
        headers=a1_headers,
    )
    assert eval_res.status_code == 200
    assert eval_res.json()["diagnosis"]["is_incident"] is True

    assert (
        api_client.get(f"/api/v1/monitoring/latest/{model_id}", headers=a2_headers).status_code
        == 403
    )
    assert (
        api_client.get(f"/api/v1/monitoring/latest/{model_id}", headers=a1_headers).status_code
        == 200
    )

    # Analyst 2 sees no alerts for Analyst 1's model and cannot resolve them
    assert api_client.get("/api/v1/alerts", headers=a2_headers).json() == []
    a1_alerts = api_client.get("/api/v1/alerts", headers=a1_headers).json()
    assert len(a1_alerts) >= 1
    aid = a1_alerts[0]["id"]
    assert api_client.post(f"/api/v1/alerts/{aid}/resolve", headers=a2_headers).status_code == 403
    assert api_client.post(f"/api/v1/alerts/{aid}/resolve", headers=a1_headers).status_code == 200

    # Authenticated /metrics works
    assert api_client.get("/metrics", headers=a1_headers).status_code == 200

    # Secrets must never appear in logs
    all_logs = caplog.text
    assert raw_key not in all_logs
    assert key_res.json()["key_prefix"] not in all_logs
    assert _TEST_BOOTSTRAP_TOKEN not in all_logs
    assert "VeryStrongAdminPassword123!" not in all_logs


def test_viewer_role_blocked_from_mutations(tmp_path: Path):
    db_path = tmp_path / "viewer_test.db"
    db_url = f"sqlite:///{db_path}"
    engine, session_factory = create_db_session_factory(db_url)
    Base.metadata.create_all(bind=engine)
    with session_factory() as db:
        db.add(
            User(
                username="viewer_user",
                email="viewer@example.com",
                hashed_password=hash_password("viewerpassword123"),
                role="viewer",
            )
        )
        db.commit()
    engine.dispose()

    app = create_app(database_url=db_url, secret_key=_TEST_SECRET, upload_dir=tmp_path / "uploads")
    with TestClient(app) as client:
        tok = client.post(
            "/api/v1/auth/login",
            json={"username": "viewer_user", "password": "viewerpassword123"},
        ).json()["access_token"]
        headers = {"Authorization": f"Bearer {tok}"}
        assert client.get("/api/v1/models", headers=headers).status_code == 200
        assert (
            client.post("/api/v1/api-keys", json={"name": "k"}, headers=headers).status_code == 403
        )
        assert (
            client.post(
                "/api/v1/models", json={"name": "m", "version": "v1"}, headers=headers
            ).status_code
            == 403
        )


def test_api_key_storage_and_authentication_guards(
    api_client: TestClient,
    tmp_path: Path,
):
    from sydrel.server.db import ApiKey
    from sydrel.server.security import hash_api_key

    registration = api_client.post(
        "/api/v1/auth/register",
        json={
            "username": "key_security_user",
            "email": "key_security@example.com",
            "password": "TestPassword123!",
        },
    )
    assert registration.status_code == 200

    headers = {"Authorization": f"Bearer {registration.json()['access_token']}"}

    response = api_client.post(
        "/api/v1/api-keys",
        json={"name": "security-test-key"},
        headers=headers,
    )
    assert response.status_code == 200

    raw_key = response.json()["key"]
    key_id = response.json()["id"]

    key_headers = {"X-API-Key": raw_key}

    assert api_client.get("/api/v1/models", headers=key_headers).status_code == 200

    assert (
        api_client.get(
            "/api/v1/models",
            headers={"X-API-Key": raw_key + "invalid"},
        ).status_code
        == 401
    )

    keys = api_client.get("/api/v1/api-keys", headers=headers)
    assert keys.status_code == 200

    for item in keys.json():
        assert "key" not in item
        assert "key_hash" not in item

    assert raw_key not in keys.text

    db_url = f"sqlite:///{tmp_path / 'server_test.db'}"
    engine, session_factory = create_db_session_factory(db_url)

    try:
        with session_factory() as db:
            stored = db.query(ApiKey).filter(ApiKey.id == key_id).one()

            assert stored.key_hash == hash_api_key(raw_key)
            assert stored.key_hash != raw_key
            assert stored.key_prefix == raw_key[:12]

            owner = db.query(User).filter(User.id == stored.user_id).one()

            owner.is_active = False
            db.commit()

        assert api_client.get("/api/v1/models", headers=key_headers).status_code == 401

        assert api_client.get("/api/v1/models", headers=headers).status_code == 401

    finally:
        engine.dispose()
