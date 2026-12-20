"""Optional FastAPI application delegating reliability computation to Sydrel core."""

from __future__ import annotations

import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from sydrel import __version__
from sydrel.adapters.io import load_dataframe
from sydrel.core.types import ReferenceProfile, TaskType
from sydrel.diagnosis.engine import DiagnosisEngine
from sydrel.drift.profile import build_reference_profile
from sydrel.health.scorer import evaluate_health
from sydrel.policy.engine import PolicyEngine
from sydrel.policy.schema import ReliabilityPolicy
from sydrel.remediation.engine import RemediationExecutor
from sydrel.server.db import (
    AlertRecord,
    ApiKey,
    Base,
    InferenceEvent,
    MonitoredModel,
    ReliabilitySnapshot,
    User,
    create_db_session_factory,
    db_session_dependency,
)
from sydrel.server.security import (
    bootstrap_admin_user,
    build_auth_dependencies,
    create_access_token,
    generate_api_key,
    hash_password,
    resolve_bootstrap_token,
    resolve_secret_key,
    verify_bootstrap_token,
    verify_password,
)

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB


class RegisterDTO(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=8)


class BootstrapAdminDTO(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=12)


class LoginDTO(BaseModel):
    username: str
    password: str


class CreateApiKeyDTO(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)


class CreateModelDTO(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    version: str = Field(..., min_length=1, max_length=64)
    task_type: TaskType = TaskType.CLASSIFICATION
    policy_yaml: str | None = None
    activate: bool = False


class TelemetryEventDTO(BaseModel):
    features: dict[str, Any]
    prediction: Any
    actual: Any = None
    confidence: float | None = None
    y_prob: float | None = None


class IngestBatchDTO(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    model_id: int
    events: list[TelemetryEventDTO] = Field(..., min_length=1, max_length=5000)


class EvaluateRequestDTO(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    model_id: int
    limit: int = Field(default=500, ge=1, le=10000)
    strict_warnings: bool = False


def _assert_model_access(model: MonitoredModel, user: User) -> None:
    """Enforce admin or resource-owner access on model operations."""
    if user.role != "admin" and model.created_by != user.id:
        raise HTTPException(
            status_code=403, detail="Not authorized to access or modify this model."
        )


def create_app(
    *,
    database_url: str | None = None,
    secret_key: str | None = None,
    bootstrap_token: str | None = None,
    upload_dir: str | Path | None = None,
    allow_public_metrics: bool | None = None,
    enable_legacy_prediction_routes: bool | None = None,
) -> FastAPI:
    resolved_secret = secret_key or resolve_secret_key()
    resolved_bootstrap_token = resolve_bootstrap_token(bootstrap_token)
    public_metrics = (
        allow_public_metrics
        if allow_public_metrics is not None
        else os.getenv("SYDREL_PUBLIC_METRICS", "false").lower() == "true"
    )
    legacy_routes_enabled = (
        enable_legacy_prediction_routes
        if enable_legacy_prediction_routes is not None
        else os.getenv("SYDREL_ENABLE_LEGACY_ROUTES", "false").lower() == "true"
    )
    engine, session_factory = create_db_session_factory(database_url)
    base_upload_dir = Path(
        upload_dir or os.getenv("SYDREL_UPLOAD_DIR", "./.sydrel/uploads")
    ).resolve()

    def get_db():
        yield from db_session_dependency(session_factory)

    require_auth, require_admin, require_writer = build_auth_dependencies(get_db, resolved_secret)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        Base.metadata.create_all(bind=engine)
        base_upload_dir.mkdir(parents=True, exist_ok=True)
        yield
        engine.dispose()

    app = FastAPI(
        title="Sydrel Reliability API",
        description="Optional REST server adapter for Sydrel — The Reliability Layer for AI.",
        version=__version__,
        lifespan=lifespan,
    )

    allowed_origins = [
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")
        if o.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Bootstrap-Token"],
    )

    # ── Health & Metrics ───────────────────────────────────────────────────────

    @app.get("/", tags=["System"])
    def root():
        return {
            "name": "Sydrel Reliability API",
            "version": __version__,
            "docs": "/docs",
            "status": "running",
        }

    @app.get("/health", tags=["System"])
    def health_check():
        return {"status": "healthy", "version": __version__}

    def _build_prometheus_text(db: Session) -> str:
        active_alerts = db.query(AlertRecord).filter(AlertRecord.status == "active").count()
        total_models = db.query(MonitoredModel).count()
        latest = (
            db.query(ReliabilitySnapshot).order_by(ReliabilitySnapshot.timestamp.desc()).first()
        )
        lines = [
            "# HELP sydrel_models_total Total registered monitored models",
            "# TYPE sydrel_models_total gauge",
            f"sydrel_models_total {total_models}",
            "# HELP sydrel_active_alerts Total active reliability alerts",
            "# TYPE sydrel_active_alerts gauge",
            f"sydrel_active_alerts {active_alerts}",
        ]
        if latest:
            lines.extend(
                [
                    "# HELP sydrel_latest_health_score Latest computed model health score (0-100)",
                    "# TYPE sydrel_latest_health_score gauge",
                    f"sydrel_latest_health_score {latest.health_score}",
                    "# HELP sydrel_latest_drift_score Latest computed drift score (0-1)",
                    "# TYPE sydrel_latest_drift_score gauge",
                    f"sydrel_latest_drift_score {latest.drift_score}",
                ]
            )
        return "\n".join(lines) + "\n"

    if public_metrics:

        @app.get("/metrics", response_class=PlainTextResponse, tags=["System"])
        def prometheus_metrics_public(db: Session = Depends(get_db)):
            return _build_prometheus_text(db)
    else:

        @app.get("/metrics", response_class=PlainTextResponse, tags=["System"])
        def prometheus_metrics_protected(
            _user: User = Depends(require_auth),
            db: Session = Depends(get_db),
        ):
            return _build_prometheus_text(db)

    # ── Auth, Explicit Admin Bootstrap & API Keys ──────────────────────────────

    @app.post("/api/v1/auth/bootstrap-admin", tags=["Auth"])
    def bootstrap_admin(
        payload: BootstrapAdminDTO,
        x_bootstrap_token: str | None = Header(default=None, alias="X-Bootstrap-Token"),
        db: Session = Depends(get_db),
    ):
        verify_bootstrap_token(x_bootstrap_token, resolved_bootstrap_token)
        admin = bootstrap_admin_user(
            db,
            username=payload.username,
            email=payload.email,
            password=payload.password,
        )
        logger.info(
            "Initial administrator bootstrapped (user_id=%d, username=%s).",
            admin.id,
            admin.username,
        )
        token = create_access_token(admin.id, admin.role, resolved_secret)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user_id": admin.id,
            "username": admin.username,
            "role": admin.role,
        }

    @app.post("/api/v1/auth/register", tags=["Auth"])
    def register(payload: RegisterDTO, db: Session = Depends(get_db)):
        existing = (
            db.query(User)
            .filter((User.username == payload.username) | (User.email == payload.email))
            .first()
        )
        if existing:
            raise HTTPException(status_code=400, detail="Username or email already registered.")

        # Public self-registration must NEVER grant admin privileges.
        user = User(
            username=payload.username,
            email=payload.email,
            hashed_password=hash_password(payload.password),
            role="analyst",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_access_token(user.id, user.role, resolved_secret)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user_id": user.id,
            "username": user.username,
            "role": user.role,
        }

    @app.post("/api/v1/auth/login", tags=["Auth"])
    def login(payload: LoginDTO, db: Session = Depends(get_db)):
        user = db.query(User).filter(User.username == payload.username).first()
        if not user or not verify_password(payload.password, user.hashed_password):
            raise HTTPException(status_code=401, detail="Invalid credentials.")
        if not user.is_active:
            raise HTTPException(status_code=403, detail="User account is disabled.")
        user.last_login = datetime.now(timezone.utc)
        db.commit()
        token = create_access_token(user.id, user.role, resolved_secret)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user_id": user.id,
            "username": user.username,
            "role": user.role,
        }

    @app.get("/api/v1/auth/me", tags=["Auth"])
    def get_me(user: User = Depends(require_auth)):
        return {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
        }

    @app.post("/api/v1/api-keys", tags=["Auth"])
    def create_key(
        payload: CreateApiKeyDTO,
        user: User = Depends(require_writer),
        db: Session = Depends(get_db),
    ):
        raw, hashed, prefix = generate_api_key()
        key = ApiKey(user_id=user.id, name=payload.name, key_hash=hashed, key_prefix=prefix)
        db.add(key)
        db.commit()
        db.refresh(key)
        logger.info("API key created (key_id=%d, user_id=%d).", key.id, user.id)
        return {"id": key.id, "name": key.name, "key": raw, "key_prefix": key.key_prefix}

    @app.get("/api/v1/api-keys", tags=["Auth"])
    def list_keys(user: User = Depends(require_auth), db: Session = Depends(get_db)):
        keys = db.query(ApiKey).filter(ApiKey.user_id == user.id).all()
        return [
            {
                "id": k.id,
                "name": k.name,
                "key_prefix": k.key_prefix,
                "is_active": k.is_active,
                "request_count": k.request_count,
                "last_used": k.last_used,
                "created_at": k.created_at,
            }
            for k in keys
        ]

    @app.delete("/api/v1/api-keys/{key_id}", tags=["Auth"])
    def revoke_key(key_id: int, user: User = Depends(require_auth), db: Session = Depends(get_db)):
        key = db.query(ApiKey).filter(ApiKey.id == key_id).first()
        if not key:
            raise HTTPException(status_code=404, detail="API key not found.")
        if user.role != "admin" and key.user_id != user.id:
            raise HTTPException(status_code=403, detail="Not authorized to revoke this API key.")
        key.is_active = False
        db.commit()
        logger.info("API key revoked (key_id=%d, by_user_id=%d).", key_id, user.id)
        return {"revoked": True, "id": key_id}

    # ── Models & Safe Reference Upload ─────────────────────────────────────────

    @app.post("/api/v1/models", tags=["Models"])
    def create_model(
        payload: CreateModelDTO,
        user: User = Depends(require_writer),
        db: Session = Depends(get_db),
    ):
        if payload.activate and user.role != "admin":
            raise HTTPException(status_code=403, detail="Only administrators can activate models.")
        if db.query(MonitoredModel).filter(MonitoredModel.version == payload.version).first():
            raise HTTPException(status_code=400, detail="Model version already exists.")
        if payload.policy_yaml:
            try:
                ReliabilityPolicy.from_yaml_text(payload.policy_yaml)
            except Exception as exc:
                raise HTTPException(status_code=422, detail=f"Invalid policy_yaml: {exc}") from exc

        if payload.activate:
            db.query(MonitoredModel).update({"is_active": False})

        model = MonitoredModel(
            name=payload.name,
            version=payload.version,
            task_type=payload.task_type.value,
            policy_yaml=payload.policy_yaml,
            is_active=payload.activate,
            created_by=user.id,
        )
        db.add(model)
        db.commit()
        db.refresh(model)
        return {
            "id": model.id,
            "name": model.name,
            "version": model.version,
            "task_type": model.task_type,
            "is_active": model.is_active,
        }

    @app.get("/api/v1/models", tags=["Models"])
    def list_models(user: User = Depends(require_auth), db: Session = Depends(get_db)):
        q = db.query(MonitoredModel)
        if user.role != "admin":
            q = q.filter(MonitoredModel.created_by == user.id)
        rows = q.order_by(MonitoredModel.created_at.desc()).all()
        return [
            {
                "id": m.id,
                "name": m.name,
                "version": m.version,
                "task_type": m.task_type,
                "is_active": m.is_active,
                "has_reference": m.reference_profile is not None,
                "created_at": m.created_at,
            }
            for m in rows
        ]

    @app.post("/api/v1/models/{model_id}/activate", tags=["Models"])
    def activate_model(
        model_id: int,
        _admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
    ):
        model = db.query(MonitoredModel).filter(MonitoredModel.id == model_id).first()
        if not model:
            raise HTTPException(status_code=404, detail="Model not found.")
        db.query(MonitoredModel).update({"is_active": False})
        model.is_active = True
        db.commit()
        return {"activated": True, "model_id": model.id, "version": model.version}

    @app.post("/api/v1/models/{model_id}/reference", tags=["Models"])
    async def upload_reference_dataset(
        model_id: int,
        file: UploadFile = File(...),
        user: User = Depends(require_writer),
        db: Session = Depends(get_db),
    ):
        model = db.query(MonitoredModel).filter(MonitoredModel.id == model_id).first()
        if not model:
            raise HTTPException(status_code=404, detail="Model not found.")
        _assert_model_access(model, user)

        safe_name = Path(file.filename or "reference.csv").name
        ext = Path(safe_name).suffix.lower()
        if ext not in {".parquet", ".csv", ".json", ".jsonl"}:
            raise HTTPException(
                status_code=400,
                detail="Unsupported format. Upload .parquet, .csv, .json, or .jsonl (pickle/joblib rejected).",
            )

        base_upload_dir.mkdir(parents=True, exist_ok=True)
        allowed_extensions = {
            ".csv": ".csv",
            ".parquet": ".parquet",
            ".json": ".json",
            ".jsonl": ".jsonl",
        }
        storage_ext = allowed_extensions[ext]
        dest = (base_upload_dir / f"{uuid.uuid4().hex}{storage_ext}").resolve()
        if not dest.is_relative_to(base_upload_dir):
            raise HTTPException(status_code=400, detail="Invalid file path.")

        total_bytes = 0
        try:
            with dest.open("wb") as fh:
                while chunk := await file.read(1024 * 1024):
                    total_bytes += len(chunk)
                    if total_bytes > MAX_UPLOAD_BYTES:
                        raise HTTPException(status_code=413, detail="Upload exceeds 50 MB limit.")
                    fh.write(chunk)

            df = load_dataframe(dest)
            profile = build_reference_profile(
                df,
                model_name=model.name,
                model_version=model.version,
                task_type=TaskType(model.task_type),
            )
            model.reference_profile = profile.model_dump(mode="json")
            db.commit()
            return {
                "model_id": model.id,
                "features": profile.feature_names,
                "row_count": profile.row_count,
            }
        finally:
            if dest.exists():
                dest.unlink(missing_ok=True)

    # ── Telemetry & Reliability Evaluation ─────────────────────────────────────

    @app.post("/api/v1/telemetry/ingest", tags=["Telemetry"])
    def ingest_telemetry(
        payload: IngestBatchDTO,
        user: User = Depends(require_writer),
        db: Session = Depends(get_db),
    ):
        model = db.query(MonitoredModel).filter(MonitoredModel.id == payload.model_id).first()
        if not model:
            raise HTTPException(status_code=404, detail="Model not found.")
        _assert_model_access(model, user)

        rows = [
            InferenceEvent(
                model_id=payload.model_id,
                features=ev.features,
                prediction=ev.prediction,
                actual=ev.actual,
                confidence=ev.confidence,
                y_prob=ev.y_prob,
            )
            for ev in payload.events
        ]
        db.bulk_save_objects(rows)
        db.commit()
        return {"ingested": len(rows), "model_id": payload.model_id}

    @app.post("/api/v1/monitoring/evaluate", tags=["Monitoring"])
    def evaluate_model_reliability(
        payload: EvaluateRequestDTO,
        user: User = Depends(require_writer),
        db: Session = Depends(get_db),
    ):
        model = db.query(MonitoredModel).filter(MonitoredModel.id == payload.model_id).first()
        if not model:
            raise HTTPException(status_code=404, detail="Model not found.")
        _assert_model_access(model, user)
        if not model.reference_profile:
            raise HTTPException(
                status_code=400, detail="Model has no reference profile uploaded yet."
            )

        events = (
            db.query(InferenceEvent)
            .filter(InferenceEvent.model_id == model.id)
            .order_by(InferenceEvent.timestamp.desc())
            .limit(payload.limit)
            .all()
        )
        if not events:
            raise HTTPException(status_code=400, detail="No inference events found for this model.")

        df_cur = pd.DataFrame([e.features for e in events])
        y_pred = [e.prediction for e in events]
        y_true = [e.actual for e in events] if any(e.actual is not None for e in events) else None
        confs = [e.confidence for e in events if e.confidence is not None]
        y_prob = [e.y_prob for e in events] if any(e.y_prob is not None for e in events) else None

        ref = ReferenceProfile.model_validate(model.reference_profile)
        policy = (
            ReliabilityPolicy.from_yaml_text(model.policy_yaml)
            if model.policy_yaml
            else ReliabilityPolicy(model_name=model.name)
        )

        report = evaluate_health(
            df_cur,
            ref,
            y_pred=y_pred,
            y_true=y_true,
            confidences=confs or None,
            y_prob=y_prob,
            degraded_threshold=policy.health.min_score_warn,
            critical_threshold=policy.health.min_score_fail,
        )
        gate = PolicyEngine().evaluate(report, policy, strict_warnings=payload.strict_warnings)
        diagnosis = DiagnosisEngine().diagnose(report, reference=ref)
        rem_plan = RemediationExecutor().plan(diagnosis, gate=gate)

        snap = ReliabilitySnapshot(
            model_id=model.id,
            health_score=report.health_score,
            status=report.status.value,
            drift_score=report.drift.drift_score,
            failure_score=report.quality.failure_score,
            report=report.model_dump(mode="json"),
            diagnosis=diagnosis.model_dump(mode="json"),
            gate_decision=gate.model_dump(mode="json"),
        )
        db.add(snap)

        if diagnosis.is_incident and diagnosis.primary_cause:
            existing_active = (
                db.query(AlertRecord)
                .filter(
                    AlertRecord.model_id == model.id,
                    AlertRecord.alert_type == diagnosis.primary_cause.category.value,
                    AlertRecord.status == "active",
                )
                .first()
            )
            if not existing_active:
                db.add(
                    AlertRecord(
                        model_id=model.id,
                        alert_type=diagnosis.primary_cause.category.value,
                        severity=diagnosis.primary_cause.severity.value,
                        message=diagnosis.narrative,
                        details={"remediation_plan": rem_plan.model_dump(mode="json")},
                    )
                )

        db.commit()
        return {
            "snapshot_id": snap.id,
            "report": report.model_dump(mode="json"),
            "gate": gate.model_dump(mode="json"),
            "diagnosis": diagnosis.model_dump(mode="json"),
            "remediation_plan": rem_plan.model_dump(mode="json"),
        }

    @app.get("/api/v1/monitoring/latest/{model_id}", tags=["Monitoring"])
    def get_latest_snapshot(
        model_id: int,
        user: User = Depends(require_auth),
        db: Session = Depends(get_db),
    ):
        model = db.query(MonitoredModel).filter(MonitoredModel.id == model_id).first()
        if not model:
            raise HTTPException(status_code=404, detail="Model not found.")
        _assert_model_access(model, user)

        snap = (
            db.query(ReliabilitySnapshot)
            .filter(ReliabilitySnapshot.model_id == model_id)
            .order_by(ReliabilitySnapshot.timestamp.desc())
            .first()
        )
        if not snap:
            raise HTTPException(status_code=404, detail="No evaluation snapshots found.")
        return {
            "snapshot_id": snap.id,
            "timestamp": snap.timestamp,
            "health_score": snap.health_score,
            "status": snap.status,
            "report": snap.report,
            "diagnosis": snap.diagnosis,
            "gate": snap.gate_decision,
        }

    # ── Alerts ─────────────────────────────────────────────────────────────────

    @app.get("/api/v1/alerts", tags=["Alerts"])
    def list_alerts(
        status: str | None = "active",
        limit: int = 50,
        user: User = Depends(require_auth),
        db: Session = Depends(get_db),
    ):
        q = db.query(AlertRecord)
        if user.role != "admin":
            owned_ids = [
                m.id
                for m in db.query(MonitoredModel.id)
                .filter(MonitoredModel.created_by == user.id)
                .all()
            ]
            if not owned_ids:
                return []
            q = q.filter(AlertRecord.model_id.in_(owned_ids))
        if status:
            q = q.filter(AlertRecord.status == status)
        rows = q.order_by(AlertRecord.created_at.desc()).limit(limit).all()
        return [
            {
                "id": a.id,
                "model_id": a.model_id,
                "type": a.alert_type,
                "severity": a.severity,
                "message": a.message,
                "status": a.status,
                "details": a.details,
                "created_at": a.created_at,
                "resolved_at": a.resolved_at,
            }
            for a in rows
        ]

    @app.post("/api/v1/alerts/{alert_id}/resolve", tags=["Alerts"])
    def resolve_alert(
        alert_id: int,
        user: User = Depends(require_writer),
        db: Session = Depends(get_db),
    ):
        alert = db.query(AlertRecord).filter(AlertRecord.id == alert_id).first()
        if not alert:
            raise HTTPException(status_code=404, detail="Alert not found.")
        if user.role != "admin":
            if alert.model_id is None:
                raise HTTPException(
                    status_code=403, detail="Only administrators can resolve unassigned alerts."
                )
            model = db.query(MonitoredModel).filter(MonitoredModel.id == alert.model_id).first()
            if not model or model.created_by != user.id:
                raise HTTPException(status_code=403, detail="Not authorized to resolve this alert.")

        alert.status = "resolved"
        alert.resolved_at = datetime.now(timezone.utc)
        db.commit()
        return {"resolved": True, "id": alert_id}

    if legacy_routes_enabled:
        from sydrel.server.legacy_compat import build_legacy_prediction_router

        app.include_router(
            build_legacy_prediction_router(get_db=get_db, require_writer=require_writer),
            prefix="/api/v1/predictions",
            tags=["Legacy Predictions (Deprecated)"],
        )

    return app


def __getattr__(name: str):
    """Lazily construct default ASGI app only when explicitly requested by legacy runners."""
    if name == "app":
        return create_app()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
