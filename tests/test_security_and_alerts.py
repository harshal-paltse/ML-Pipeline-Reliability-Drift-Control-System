"""Regression tests for webhook SSRF controls, secret management, bootstrap concurrency, and app lifecycle."""

from __future__ import annotations

import logging
import os
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi import HTTPException

from sydrel.adapters.alerts import (
    AlertDispatcher,
    UnsafeWebhookURLError,
    _NoRedirectHandler,
    validate_webhook_url,
)
from sydrel.server.db import Base, create_db_session_factory
from sydrel.server.security import (
    bootstrap_admin_user,
    resolve_bootstrap_token,
    resolve_secret_key,
    verify_bootstrap_token,
)


def _fake_resolver(ip: str):
    def _resolve(host, port, type=0):  # noqa: ARG001
        family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (ip, port))]

    return _resolve


def test_webhook_url_blocks_ssrf_schemes_ports_hosts_and_private_ips():
    # Unsafe schemes
    for bad in [
        "file:///etc/passwd",
        "ftp://example.com/hook",
        "http://hooks.slack.com/services/T/B/X",
        "https://user:pass@hooks.slack.com/services/T/B/X",
        "https://hooks.slack.com/services/T/B/X#frag",
        "https://hooks.slack.com:8080/services/T/B/X",
        "https://localhost/hook",
        "https://metadata.google.internal/computeMetadata/v1/",
        "https://169.254.169.254/latest/meta-data/",
        "https://127.0.0.1/hook",
    ]:
        with pytest.raises(UnsafeWebhookURLError):
            validate_webhook_url(bad, resolver=_fake_resolver("93.184.216.34"))

    # DNS resolving to private / loopback / link-local / IPv4-mapped IPv6 blocked
    for internal_ip in [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.0.1",
        "192.168.1.10",
        "169.254.169.254",
        "::1",
        "::ffff:127.0.0.1",
        "::ffff:169.254.169.254",
    ]:
        with pytest.raises(UnsafeWebhookURLError):
            validate_webhook_url(
                "https://hooks.example.com/secret-token", resolver=_fake_resolver(internal_ip)
            )

    # Valid public HTTPS endpoint passes and redacts token path
    validated, redacted = validate_webhook_url(
        "https://hooks.slack.com/services/T000/B000/SECRET_TOKEN",
        resolver=_fake_resolver("54.230.1.1"),
    )
    assert validated.startswith("https://hooks.slack.com/")
    assert redacted == "https://hooks.slack.com"
    assert "SECRET_TOKEN" not in redacted


def test_webhook_blocks_redirects_and_redacts_logs(caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.WARNING)
    handler = _NoRedirectHandler()
    with pytest.raises(UnsafeWebhookURLError, match="redirect"):
        handler.redirect_request(None, None, 302, "Found", {}, "http://169.254.169.254/latest")

    dispatcher = AlertDispatcher(
        webhook_url="https://internal.local/secret-path-token",
        resolver=_fake_resolver("10.0.0.2"),
    )
    assert (
        dispatcher.send_webhook(
            "https://internal.local/secret-path-token", {"ok": True}, timeout=999
        )
        is False
    )
    assert "secret-path-token" not in caplog.text


def test_production_secret_validation_and_bootstrap_token_strength(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SYDREL_ENV", "production")
    monkeypatch.delenv("SYDREL_SECRET_KEY", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SYDREL_SECRET_KEY"):
        resolve_secret_key()

    monkeypatch.setenv("SYDREL_SECRET_KEY", "change-me-in-production")
    with pytest.raises(RuntimeError, match="SYDREL_SECRET_KEY"):
        resolve_secret_key()

    monkeypatch.setenv("SYDREL_SECRET_KEY", "short-key")
    with pytest.raises(RuntimeError, match="SYDREL_SECRET_KEY"):
        resolve_secret_key()

    strong = "prod-secret-key-with-at-least-32-characters-long"
    monkeypatch.setenv("SYDREL_SECRET_KEY", strong)
    assert resolve_secret_key() == strong

    assert resolve_bootstrap_token("too-short") is None
    with pytest.raises(HTTPException) as exc:
        verify_bootstrap_token("anything", None)
    assert exc.value.status_code == 503


def test_concurrent_admin_bootstrap_allows_only_single_winner(tmp_path: Path):
    db_url = f"sqlite:///{tmp_path / 'concurrent_bootstrap.db'}"
    engine, session_factory = create_db_session_factory(db_url)
    Base.metadata.create_all(bind=engine)

    def _attempt(idx: int) -> str:
        with session_factory() as db:
            try:
                bootstrap_admin_user(
                    db,
                    username=f"admin_{idx}",
                    email=f"admin_{idx}@example.com",
                    password="StrongPassword1234!",
                )
                return "ok"
            except HTTPException as exc:
                return f"err:{exc.status_code}"

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(_attempt, range(6)))

    engine.dispose()
    assert outcomes.count("ok") == 1
    assert sum(1 for o in outcomes if o == "err:409") == 5


def test_importing_server_modules_has_no_db_or_filesystem_side_effects(tmp_path: Path):
    """Importing sydrel.server / app / backend.main must not create sydrel.db or fail on prod env."""
    src_path = str(Path(__file__).resolve().parents[1] / "src")
    repo_root = str(Path(__file__).resolve().parents[1])
    code = (
        "import os, sys; "
        f"sys.path.insert(0, {src_path!r}); "
        f"sys.path.insert(0, {repo_root!r}); "
        "import sydrel.server; "
        "import sydrel.server.app; "
        "import backend.main; "
        "print('clean_import_ok')"
    )
    env = os.environ.copy()
    env.pop("SYDREL_SECRET_KEY", None)
    env.pop("SECRET_KEY", None)
    env["SYDREL_ENV"] = "production"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    res = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "clean_import_ok" in res.stdout
    assert not (tmp_path / "sydrel.db").exists()
    assert not (tmp_path / ".sydrel").exists()


def test_allow_public_metrics_opt_in_only(tmp_path: Path):
    from fastapi.testclient import TestClient

    from sydrel.server.app import create_app

    app = create_app(
        database_url=f"sqlite:///{tmp_path / 'pub_metrics.db'}",
        secret_key="test-secret-key-for-sydrel-api-suite-32chars",
        allow_public_metrics=True,
        upload_dir=tmp_path / "uploads",
    )
    with TestClient(app) as client:
        r = client.get("/metrics")
        assert r.status_code == 200
        assert "sydrel_models_total" in r.text


def test_api_key_generation_uses_secure_randomness(
    monkeypatch: pytest.MonkeyPatch,
):
    from sydrel.server import security

    calls = []

    def fake_token_urlsafe(nbytes: int) -> str:
        calls.append(nbytes)
        return "A" * 43

    monkeypatch.setattr(
        security.secrets,
        "token_urlsafe",
        fake_token_urlsafe,
    )

    raw, hashed, prefix = security.generate_api_key()

    assert calls == [32]
    assert raw == "syd_" + "A" * 43
    assert hashed == security.hash_api_key(raw)
    assert prefix == raw[:12]


def test_api_key_hash_is_stable_and_not_plaintext():
    from sydrel.server.security import (
        generate_api_key,
        hash_api_key,
    )

    raw, hashed, prefix = generate_api_key()

    assert raw.startswith("syd_")
    assert len(raw) == 47
    assert len(hashed) == 64
    assert hashed != raw
    assert hash_api_key(raw) == hashed
    assert prefix == raw[:12]


def test_generated_api_keys_are_distinct():
    from sydrel.server.security import generate_api_key

    generated = [generate_api_key() for _ in range(100)]

    assert len({raw for raw, _, _ in generated}) == 100
    assert len({hashed for _, hashed, _ in generated}) == 100
