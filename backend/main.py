"""Production FastAPI application for the Offline Personal AI Market Research Survey."""

from __future__ import annotations

import csv
import io
import json
import logging
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.analytics import build_admin_summary
from backend.config import Settings, load_settings
from backend.database import Database, DuplicateResponseError
from backend.schemas import AnalyticsEventIn, BetaSignupIn, ResponseIn
from backend.security import (
    EphemeralRateLimiter,
    MaxBodySizeMiddleware,
    SecurityHeadersMiddleware,
    verify_admin_token,
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def _configure_logging(level: str) -> logging.Logger:
    logger = logging.getLogger("survey_api")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.setLevel(getattr(logging, level, logging.INFO))
    return logger


def _log_event(logger: logging.Logger, event: str, **fields: Any) -> None:
    """Emit structured JSON logs containing zero PII, response bodies, or IP addresses."""
    payload = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **fields,
    }
    logger.info(json.dumps(payload, ensure_ascii=False))


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    cfg = settings or load_settings()
    logger = _configure_logging(cfg.log_level)
    db = Database(cfg)
    limiter = EphemeralRateLimiter(window_seconds=60)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if cfg.app_env == "production":
            if not cfg.is_postgres:
                logger.warning(json.dumps({"event": "startup_warning", "detail": "Running without PostgreSQL in production"}))
            if len(cfg.admin_token) < 24:
                logger.warning(json.dumps({"event": "startup_warning", "detail": "ADMIN_TOKEN is missing or shorter than 24 chars"}))
        db.init_schema()
        _log_event(
            logger,
            "app_started",
            app_env=cfg.app_env,
            db_engine="postgresql" if cfg.is_postgres else "sqlite",
            cors_origin_count=len(cfg.cors_origins),
        )
        yield

    app = FastAPI(
        title="Offline Personal AI Market Research Survey API",
        version="2.0.0",
        docs_url="/docs" if cfg.app_env != "production" else None,
        redoc_url=None,
        openapi_url="/openapi.json" if cfg.app_env != "production" else None,
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.db = db
    app.state.limiter = limiter

    # Middleware order: Size cap -> Security headers -> CORS
    app.add_middleware(MaxBodySizeMiddleware, max_bytes=cfg.max_request_bytes)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Admin-Token"],
        max_age=600,
    )

    @app.get("/health")
    def health():
        try:
            db_ok = db.health_check()
        except Exception as exc:
            _log_event(logger, "health_check_failed", error_type=type(exc).__name__)
            return JSONResponse(
                status_code=503,
                content={
                    "ok": False,
                    "database": "unreachable",
                    "engine": "postgresql" if cfg.is_postgres else "sqlite",
                },
            )
        if not db_ok:
            return JSONResponse(status_code=503, content={"ok": False, "database": "unhealthy"})
        return {
            "ok": True,
            "status": "healthy",
            "database": "connected",
            "engine": "postgresql" if cfg.is_postgres else "sqlite",
            "survey_version": cfg.survey_version,
            "privacy_notice_version": cfg.privacy_notice_version,
        }

    @app.post("/api/responses", status_code=201)
    def submit_response(body: ResponseIn, request: Request):
        limiter.check(request, "responses", cfg.rate_limit_responses_per_min)
        try:
            saved = db.insert_response(
                respondent_id=body.respondent_id,
                survey_version=body.survey_version,
                duration_seconds=body.duration_seconds,
                utm_source=body.utm.utm_source,
                utm_medium=body.utm.utm_medium,
                utm_campaign=body.utm.utm_campaign,
                utm_content=body.utm.utm_content,
                privacy_notice_version=body.privacy_notice_version,
                answers=body.answers.model_dump(),
            )
        except DuplicateResponseError:
            _log_event(logger, "response_duplicate", survey_version=body.survey_version)
            raise HTTPException(
                status_code=409,
                detail="Your survey response has already been recorded. Thank you!",
            )

        # Record idempotent survey_submitted milestone automatically on the server
        db.insert_event(
            respondent_id=body.respondent_id,
            event_name="survey_submitted",
            survey_stage=7,
            utm_source=body.utm.utm_source,
            utm_medium=body.utm.utm_medium,
            utm_campaign=body.utm.utm_campaign,
            utm_content=body.utm.utm_content,
            metadata={
                "survey_version": body.survey_version,
                "duration_seconds": body.duration_seconds,
            },
        )
        _log_event(
            logger,
            "response_recorded",
            survey_version=body.survey_version,
            utm_source=body.utm.utm_source or "direct",
        )
        return {
            "ok": True,
            "submitted_at": saved["submitted_at"],
            "survey_version": body.survey_version,
        }

    @app.post("/api/beta-signups", status_code=201)
    def create_beta_signup(body: BetaSignupIn, request: Request):
        limiter.check(request, "beta_signups", cfg.rate_limit_beta_per_min)
        if not body.consent:
            raise HTTPException(
                status_code=400,
                detail="Explicit consent is required before joining the optional prototype tester list.",
            )
        effective_source = body.utm.utm_source or body.source or "direct"
        res = db.insert_beta_signup(
            email=str(body.email),
            consent=True,
            privacy_notice_version=body.privacy_notice_version,
            source=effective_source,
            utm_medium=body.utm.utm_medium,
            utm_campaign=body.utm.utm_campaign,
            utm_content=body.utm.utm_content,
        )
        _log_event(
            logger,
            "beta_signup_recorded",
            already_registered=res["already_registered"],
            source=effective_source,
        )
        if res["already_registered"]:
            return JSONResponse(
                status_code=200,
                content={"ok": True, "already_registered": True},
            )
        return {"ok": True, "already_registered": False}

    @app.post("/api/events", status_code=202)
    def track_event(body: AnalyticsEventIn, request: Request):
        limiter.check(request, "events", cfg.rate_limit_events_per_min)
        res = db.insert_event(
            respondent_id=body.respondent_id,
            event_name=body.event_name,
            survey_stage=body.survey_stage,
            utm_source=body.utm.utm_source,
            utm_medium=body.utm.utm_medium,
            utm_campaign=body.utm.utm_campaign,
            utm_content=body.utm.utm_content,
            metadata=body.metadata,
        )
        _log_event(
            logger,
            "analytics_event",
            event_name=body.event_name,
            stage=body.survey_stage,
            deduplicated=res["deduplicated"],
        )
        return res

    @app.get("/api/admin/summary")
    def admin_summary(
        request: Request,
        x_admin_token: str = Header(default="", alias="X-Admin-Token"),
        start_date: Optional[date] = Query(default=None),
        end_date: Optional[date] = Query(default=None),
        role: Optional[str] = Query(default=None),
        phone_os: Optional[str] = Query(default=None),
        utm_source: Optional[str] = Query(default=None),
    ):
        limiter.check(request, "admin", cfg.rate_limit_admin_per_min)
        verify_admin_token(x_admin_token, cfg.admin_token)
        responses = db.fetch_responses()
        events = db.fetch_events()
        beta_meta = db.fetch_beta_signups_meta()
        return build_admin_summary(
            responses=responses,
            events=events,
            beta_meta=beta_meta,
            start_date=start_date,
            end_date=end_date,
            role=role,
            phone_os=phone_os,
            utm_source=utm_source,
        )

    @app.get("/api/admin/export/responses.csv")
    def export_responses_csv(
        request: Request,
        x_admin_token: str = Header(default="", alias="X-Admin-Token"),
        start_date: Optional[date] = Query(default=None),
        end_date: Optional[date] = Query(default=None),
        role: Optional[str] = Query(default=None),
        phone_os: Optional[str] = Query(default=None),
        utm_source: Optional[str] = Query(default=None),
    ):
        """Export anonymized survey responses as CSV (never includes beta emails)."""
        limiter.check(request, "admin", cfg.rate_limit_admin_per_min)
        verify_admin_token(x_admin_token, cfg.admin_token)

        rows = db.fetch_responses()
        buf = io.StringIO()
        fieldnames = [
            "id",
            "submitted_at",
            "survey_version",
            "duration_seconds",
            "utm_source",
            "utm_medium",
            "utm_campaign",
            "utm_content",
            "role",
            "phone_os",
            "phone_use",
            "pain_points",
            "pain_frequency",
            "workaround",
            "scenario_gallery",
            "scenario_planner",
            "scenario_docs",
            "scenario_voice",
            "scenario_expenses",
            "top_features",
            "magic_wand",
            "last_incident",
            "processing_pref",
            "permission_concerns",
            "trust_control",
            "privacy_adoption",
            "beta_interest",
            "anything_else",
        ]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()

        def _csv_safe(val: Optional[str]) -> str:
            text = val or ""
            if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
                return "'" + text
            return text

        for r in rows:
            dt = datetime.fromisoformat(r["submitted_at"].replace("Z", "+00:00")).astimezone(timezone.utc).date()
            ans = r["answers"]
            src = (r.get("utm_source") or "direct").strip().lower()
            if start_date and dt < start_date:
                continue
            if end_date and dt > end_date:
                continue
            if role and ans.get("role") != role:
                continue
            if phone_os and ans.get("phone_os") != phone_os:
                continue
            if utm_source and src != utm_source.strip().lower():
                continue

            writer.writerow(
                {
                    "id": r["id"],
                    "submitted_at": r["submitted_at"],
                    "survey_version": r["survey_version"],
                    "duration_seconds": r["duration_seconds"],
                    "utm_source": _csv_safe(src),
                    "utm_medium": _csv_safe(r.get("utm_medium")),
                    "utm_campaign": _csv_safe(r.get("utm_campaign")),
                    "utm_content": _csv_safe(r.get("utm_content")),
                    "role": ans.get("role", ""),
                    "phone_os": ans.get("phone_os", ""),
                    "phone_use": ans.get("phone_use", ""),
                    "pain_points": " | ".join(ans.get("pain_points") or []),
                    "pain_frequency": ans.get("pain_frequency", ""),
                    "workaround": _csv_safe(ans.get("workaround")),
                    "scenario_gallery": ans.get("scenario_gallery", ""),
                    "scenario_planner": ans.get("scenario_planner", ""),
                    "scenario_docs": ans.get("scenario_docs", ""),
                    "scenario_voice": ans.get("scenario_voice", ""),
                    "scenario_expenses": ans.get("scenario_expenses", ""),
                    "top_features": " | ".join(ans.get("top_features") or []),
                    "magic_wand": _csv_safe(ans.get("magic_wand")),
                    "last_incident": _csv_safe(ans.get("last_incident")),
                    "processing_pref": ans.get("processing_pref", ""),
                    "permission_concerns": " | ".join(ans.get("permission_concerns") or []),
                    "trust_control": ans.get("trust_control", ""),
                    "privacy_adoption": ans.get("privacy_adoption", ""),
                    "beta_interest": ans.get("beta_interest", ""),
                    "anything_else": _csv_safe(ans.get("anything_else")),
                }
            )

        buf.seek(0)
        filename = f"survey_responses_anonymized_{datetime.now(timezone.utc).strftime('%Y%m%d')}.csv"
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/admin/beta-signups")
    def list_beta_signups(
        request: Request,
        x_admin_token: str = Header(default="", alias="X-Admin-Token"),
        start_date: Optional[date] = Query(default=None),
        end_date: Optional[date] = Query(default=None),
        utm_source: Optional[str] = Query(default=None),
    ):
        """Return opted-in beta tester emails for authorized admins (strictly separate from survey answers)."""
        limiter.check(request, "admin", cfg.rate_limit_admin_per_min)
        verify_admin_token(x_admin_token, cfg.admin_token)

        rows = db.fetch_beta_signups_full()
        filtered = []
        for r in rows:
            dt = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")).astimezone(timezone.utc).date()
            src = (r.get("source") or "direct").strip().lower()
            if start_date and dt < start_date:
                continue
            if end_date and dt > end_date:
                continue
            if utm_source and src != utm_source.strip().lower():
                continue
            filtered.append(r)

        _log_event(logger, "admin_beta_list_viewed", count=len(filtered))
        return {"total": len(filtered), "signups": filtered}

    @app.get("/api/admin/export/beta-signups.csv")
    def export_beta_signups_csv(
        request: Request,
        x_admin_token: str = Header(default="", alias="X-Admin-Token"),
        start_date: Optional[date] = Query(default=None),
        end_date: Optional[date] = Query(default=None),
        utm_source: Optional[str] = Query(default=None),
    ):
        """Export opted-in beta tester list as CSV for authorized admins."""
        limiter.check(request, "admin", cfg.rate_limit_admin_per_min)
        verify_admin_token(x_admin_token, cfg.admin_token)

        def _csv_safe(val: Optional[str]) -> str:
            text = val or ""
            if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
                return "'" + text
            return text

        rows = db.fetch_beta_signups_full()
        buf = io.StringIO()
        fieldnames = [
            "id",
            "email",
            "consent",
            "consent_timestamp",
            "source",
            "utm_medium",
            "utm_campaign",
            "utm_content",
            "created_at",
        ]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()

        for r in rows:
            dt = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")).astimezone(timezone.utc).date()
            src = (r.get("source") or "direct").strip().lower()
            if start_date and dt < start_date:
                continue
            if end_date and dt > end_date:
                continue
            if utm_source and src != utm_source.strip().lower():
                continue
            writer.writerow(
                {
                    "id": r["id"],
                    "email": _csv_safe(r["email"]),
                    "consent": r["consent"],
                    "consent_timestamp": r["consent_timestamp"],
                    "source": _csv_safe(src),
                    "utm_medium": _csv_safe(r.get("utm_medium")),
                    "utm_campaign": _csv_safe(r.get("utm_campaign")),
                    "utm_content": _csv_safe(r.get("utm_content")),
                    "created_at": r["created_at"],
                }
            )

        buf.seek(0)
        filename = f"beta_testers_private_{datetime.now(timezone.utc).strftime('%Y%m%d')}.csv"
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.delete("/api/admin/responses/{respondent_id}")
    def delete_respondent_data(
        respondent_id: str,
        request: Request,
        x_admin_token: str = Header(default="", alias="X-Admin-Token"),
    ):
        """Fulfill a respondent's anonymous data deletion request by explorer_id."""
        limiter.check(request, "admin", cfg.rate_limit_admin_per_min)
        verify_admin_token(x_admin_token, cfg.admin_token)
        result = db.delete_response(respondent_id)
        _log_event(logger, "respondent_deleted", **result)
        return {"ok": True, **result}

    @app.delete("/api/admin/beta-signups")
    def delete_beta_signup(
        request: Request,
        email: str = Query(..., min_length=3, max_length=320),
        x_admin_token: str = Header(default="", alias="X-Admin-Token"),
    ):
        """Fulfill a beta tester's withdrawal / deletion request by email."""
        limiter.check(request, "admin", cfg.rate_limit_admin_per_min)
        verify_admin_token(x_admin_token, cfg.admin_token)
        deleted = db.delete_beta_signup(email)
        _log_event(logger, "beta_signup_deleted", deleted_count=deleted)
        return {"ok": True, "deleted": deleted}

    if cfg.serve_static and FRONTEND_DIR.exists():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

    return app


app = create_app()
