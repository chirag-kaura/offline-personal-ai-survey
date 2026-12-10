"""Security tests: admin auth, rate limits, payload size limits, honeypot, CORS, and headers."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from tests.conftest import TEST_ADMIN_TOKEN, sample_response_payload


def test_unauthorized_admin_requests_blocked(client: TestClient):
    # Missing token
    assert client.get("/api/admin/summary").status_code == 401
    assert client.get("/api/admin/export/responses.csv").status_code == 401
    assert client.get("/api/admin/beta-signups").status_code == 401
    assert client.get("/api/admin/export/beta-signups.csv").status_code == 401
    assert client.delete("/api/admin/responses/explorer-123456").status_code == 401

    # Wrong token
    assert client.get("/api/admin/summary", headers={"X-Admin-Token": "wrong-token"}).status_code == 401
    assert client.get("/api/admin/beta-signups", headers={"X-Admin-Token": "wrong-token"}).status_code == 401


def test_authorized_admin_headers_include_no_store(client: TestClient):
    resp = client.get("/api/admin/summary", headers={"X-Admin-Token": TEST_ADMIN_TOKEN})
    assert resp.status_code == 200
    assert "no-store" in resp.headers.get("cache-control", "")
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"


def test_honeypot_spam_rejected(client: TestClient):
    payload = sample_response_payload("explorer-bot-001")
    payload["website"] = "https://spam-bot.example"
    assert client.post("/api/responses", json=payload).status_code == 422

    beta_bot = {"email": "bot@example.com", "consent": True, "website": "spam"}
    assert client.post("/api/beta-signups", json=beta_bot).status_code == 422


def test_payload_size_limit_enforced(client: TestClient):
    huge = sample_response_payload("explorer-huge-001")
    huge["answers"]["magic_wand"] = "x" * 40000
    resp = client.post("/api/responses", json=huge)
    assert resp.status_code == 413


def test_rate_limiting_enforced(tmp_path: Path):
    strict_settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{tmp_path / 'rl.db'}",
        admin_token=TEST_ADMIN_TOKEN,
        cors_origins=["https://survey-example.netlify.app"],
        rate_limit_beta_per_min=2,
        log_level="WARNING",
    )
    app = create_app(strict_settings)
    with TestClient(app) as c:
        for idx in range(2):
            r = c.post(
                "/api/beta-signups",
                json={"email": f"user{idx}@example.com", "consent": True, "source": "direct"},
            )
            assert r.status_code == 201

        r3 = c.post(
            "/api/beta-signups",
            json={"email": "user3@example.com", "consent": True, "source": "direct"},
        )
        assert r3.status_code == 429
        assert "retry-after" in r3.headers


def test_cors_restricted_to_configured_origin(client: TestClient):
    allowed = client.options(
        "/api/responses",
        headers={
            "Origin": "https://survey-example.netlify.app",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "https://survey-example.netlify.app"

    blocked = client.options(
        "/api/responses",
        headers={
            "Origin": "https://evil-site.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert blocked.headers.get("access-control-allow-origin") is None
