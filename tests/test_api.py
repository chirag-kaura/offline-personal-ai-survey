"""Core API, validation, consent, duplicate protection, persistence, and deletion tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from tests.conftest import TEST_ADMIN_TOKEN, sample_response_payload


def test_health_endpoint(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["database"] == "connected"
    assert body["survey_version"] == "v2"


def test_valid_response_submission(client: TestClient):
    payload = sample_response_payload("explorer-valid-001")
    resp = client.post("/api/responses", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["ok"] is True
    assert "submitted_at" in data


def test_duplicate_response_submission_rejected(client: TestClient):
    payload = sample_response_payload("explorer-dup-001")
    r1 = client.post("/api/responses", json=payload)
    assert r1.status_code == 201

    r2 = client.post("/api/responses", json=payload)
    assert r2.status_code == 409


def test_invalid_response_payloads(client: TestClient):
    # Only 2 top features instead of exact 3
    bad_features = sample_response_payload(
        "explorer-bad-001",
        top_features=["Smart photo & file finder", "Daily planner, reminders & calendar help"],
    )
    assert client.post("/api/responses", json=bad_features).status_code == 422

    # Out-of-range rating (6)
    bad_rating = sample_response_payload("explorer-bad-002", scenario_gallery=6)
    assert client.post("/api/responses", json=bad_rating).status_code == 422

    # Mutually exclusive pain point combined with another pain point
    bad_pain = sample_response_payload(
        "explorer-bad-003",
        pain_points=[
            "None of these / my phone works fine",
            "I forget tasks, follow-ups or important dates",
        ],
    )
    assert client.post("/api/responses", json=bad_pain).status_code == 422

    # Unknown extra field inside answers
    bad_extra = sample_response_payload("explorer-bad-004")
    bad_extra["answers"]["aadhaar_number"] = "1234-5678-9012"
    assert client.post("/api/responses", json=bad_extra).status_code == 422

    # Invalid respondent_id characters
    bad_id = sample_response_payload("bad id; DROP TABLE")
    assert client.post("/api/responses", json=bad_id).status_code == 422


def test_beta_signup_without_consent_rejected(client: TestClient):
    resp = client.post(
        "/api/beta-signups",
        json={"email": "noconsent@example.com", "consent": False, "source": "linkedin"},
    )
    assert resp.status_code == 400
    assert "consent" in resp.json()["detail"].lower()


def test_beta_signup_with_consent_and_duplicate_handling(client: TestClient):
    r1 = client.post(
        "/api/beta-signups",
        json={
            "email": "Tester@Example.com",
            "consent": True,
            "source": "instagram",
            "utm": {"utm_source": "instagram", "utm_medium": "reel", "utm_campaign": "launch"},
        },
    )
    assert r1.status_code == 201
    assert r1.json()["ok"] is True
    assert r1.json()["already_registered"] is False

    # Case-insensitive duplicate
    r2 = client.post(
        "/api/beta-signups",
        json={"email": "tester@example.com", "consent": True, "source": "instagram"},
    )
    assert r2.status_code == 200
    assert r2.json()["ok"] is True
    assert r2.json()["already_registered"] is True


def test_database_persistence_across_app_restart(test_settings: Settings):
    app1 = create_app(test_settings)
    with TestClient(app1) as c1:
        assert c1.post("/api/responses", json=sample_response_payload("explorer-persist-001")).status_code == 201
        assert (
            c1.post(
                "/api/beta-signups",
                json={"email": "persist@example.com", "consent": True, "source": "whatsapp"},
            ).status_code
            == 201
        )

    # Create a brand new FastAPI app instance pointing to the same database
    app2 = create_app(test_settings)
    with TestClient(app2) as c2:
        summary = c2.get("/api/admin/summary", headers={"X-Admin-Token": TEST_ADMIN_TOKEN})
        assert summary.status_code == 200
        body = summary.json()
        assert body["overview"]["completed_responses"] == 1
        assert body["overview"]["beta_signups"] == 1
        # Verify email is NEVER exposed in general summary payload
        assert "persist@example.com" not in summary.text


def test_admin_deletion_endpoints(client: TestClient):
    rid = "explorer-delete-001"
    assert client.post("/api/responses", json=sample_response_payload(rid)).status_code == 201
    assert (
        client.post(
            "/api/beta-signups",
            json={"email": "delete.me@example.com", "consent": True, "source": "direct"},
        ).status_code
        == 201
    )

    del_resp = client.delete(f"/api/admin/responses/{rid}", headers={"X-Admin-Token": TEST_ADMIN_TOKEN})
    assert del_resp.status_code == 200
    assert del_resp.json()["responses_deleted"] == 1

    del_beta = client.delete(
        "/api/admin/beta-signups",
        params={"email": "delete.me@example.com"},
        headers={"X-Admin-Token": TEST_ADMIN_TOKEN},
    )
    assert del_beta.status_code == 200
    assert del_beta.json()["deleted"] == 1

    summary = client.get("/api/admin/summary", headers={"X-Admin-Token": TEST_ADMIN_TOKEN}).json()
    assert summary["overview"]["completed_responses"] == 0
    assert summary["overview"]["beta_signups"] == 0


def test_admin_beta_signups_list_and_csv_export(client: TestClient):
    assert (
        client.post(
            "/api/beta-signups",
            json={
                "email": "early.tester@example.com",
                "consent": True,
                "source": "linkedin",
                "utm": {"utm_source": "linkedin", "utm_campaign": "launch"},
            },
        ).status_code
        == 201
    )

    # Dedicated private beta endpoints return opted-in tester email with valid admin token
    r_list = client.get("/api/admin/beta-signups", headers={"X-Admin-Token": TEST_ADMIN_TOKEN})
    assert r_list.status_code == 200
    body = r_list.json()
    assert body["total"] == 1
    assert body["signups"][0]["email"] == "early.tester@example.com"
    assert body["signups"][0]["consent"] is True
    assert body["signups"][0]["source"] == "linkedin"

    r_csv = client.get("/api/admin/export/beta-signups.csv", headers={"X-Admin-Token": TEST_ADMIN_TOKEN})
    assert r_csv.status_code == 200
    assert "early.tester@example.com" in r_csv.text

    # General analytics summary and survey CSV STILL never leak beta emails
    r_summary = client.get("/api/admin/summary", headers={"X-Admin-Token": TEST_ADMIN_TOKEN})
    assert "early.tester@example.com" not in r_summary.text
    r_resp_csv = client.get("/api/admin/export/responses.csv", headers={"X-Admin-Token": TEST_ADMIN_TOKEN})
    assert "early.tester@example.com" not in r_resp_csv.text
