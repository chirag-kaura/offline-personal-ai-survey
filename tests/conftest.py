"""Pytest fixtures providing isolated test databases and FastAPI TestClient instances."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app

TEST_ADMIN_TOKEN = "test-super-secret-admin-token-1234567890"


def sample_answers(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "role": "Working professional",
        "phone_os": "Android",
        "phone_use": "Most of the day",
        "pain_points": [
            "I can't find a photo, file or note when I need it",
            "I forget tasks, follow-ups or important dates",
        ],
        "pain_frequency": "Almost every day",
        "workaround": "Scroll through gallery and set manual alarms",
        "scenario_gallery": 5,
        "scenario_planner": 4,
        "scenario_docs": 4,
        "scenario_voice": 3,
        "scenario_expenses": 4,
        "top_features": [
            "Smart photo & file finder",
            "Daily planner, reminders & calendar help",
            "Private document search & summaries",
        ],
        "magic_wand": "Find receipts and summarize PDFs without uploading anything to the cloud.",
        "last_incident": "Spent 10 minutes looking for a flight receipt yesterday.",
        "processing_pref": "Only on my device",
        "permission_concerns": ["Photos and files", "Financial information"],
        "trust_control": "Sensitive data never leaves my device",
        "privacy_adoption": 5,
        "beta_interest": "Yes, definitely",
        "anything_else": "Keep battery usage reasonable.",
    }
    base.update(overrides)
    return base


def sample_response_payload(
    respondent_id: str = "explorer-test-0001",
    utm: dict[str, Any] | None = None,
    duration_seconds: int = 165,
    **answer_overrides: Any,
) -> dict[str, Any]:
    return {
        "respondent_id": respondent_id,
        "answers": sample_answers(**answer_overrides),
        "survey_version": "v2",
        "privacy_notice_version": "2026-12-v1",
        "duration_seconds": duration_seconds,
        "utm": utm or {"utm_source": "linkedin", "utm_medium": "social", "utm_campaign": "launch"},
        "website": "",
    }


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "test_survey.db"


@pytest.fixture()
def test_settings(db_path: Path) -> Settings:
    return Settings(
        app_env="test",
        database_url=f"sqlite:///{db_path}",
        admin_token=TEST_ADMIN_TOKEN,
        cors_origins=["https://survey-example.netlify.app"],
        survey_version="v2",
        privacy_notice_version="2026-12-v1",
        max_request_bytes=32768,
        rate_limit_responses_per_min=50,
        rate_limit_beta_per_min=50,
        rate_limit_events_per_min=200,
        rate_limit_admin_per_min=100,
        log_level="WARNING",
        serve_static=False,
    )


@pytest.fixture()
def client(test_settings: Settings):
    app = create_app(test_settings)
    with TestClient(app) as tc:
        yield tc
