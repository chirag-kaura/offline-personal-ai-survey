"""Analytics aggregation, funnel drop-off, UTM attribution, filtering, MVP scoring, and CSV export tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import TEST_ADMIN_TOKEN, sample_response_payload


def test_event_tracking_deduplication_and_stage_funnel(client: TestClient):
    utm_li = {"utm_source": "linkedin", "utm_medium": "social", "utm_campaign": "launch"}

    # Respondent A starts, views stage 1 twice (should deduplicate), completes stage 1, views stage 2 and drops off
    r1 = client.post(
        "/api/events",
        json={"respondent_id": "explorer-funnel-A", "event_name": "survey_started", "survey_stage": 0, "utm": utm_li},
    )
    assert r1.status_code == 202
    assert r1.json()["deduplicated"] is False

    r_dup = client.post(
        "/api/events",
        json={"respondent_id": "explorer-funnel-A", "event_name": "survey_started", "survey_stage": 0, "utm": utm_li},
    )
    assert r_dup.status_code == 202
    assert r_dup.json()["deduplicated"] is True

    client.post(
        "/api/events",
        json={"respondent_id": "explorer-funnel-A", "event_name": "stage_viewed", "survey_stage": 1, "utm": utm_li},
    )
    client.post(
        "/api/events",
        json={"respondent_id": "explorer-funnel-A", "event_name": "stage_viewed", "survey_stage": 1, "utm": utm_li},
    )
    client.post(
        "/api/events",
        json={"respondent_id": "explorer-funnel-A", "event_name": "stage_completed", "survey_stage": 1, "utm": utm_li},
    )
    client.post(
        "/api/events",
        json={"respondent_id": "explorer-funnel-A", "event_name": "stage_viewed", "survey_stage": 2, "utm": utm_li},
    )

    # Error events should NOT deduplicate
    e1 = client.post(
        "/api/events",
        json={"respondent_id": "explorer-funnel-A", "event_name": "survey_error", "survey_stage": 2, "metadata": {"error_code": "timeout"}},
    )
    e2 = client.post(
        "/api/events",
        json={"respondent_id": "explorer-funnel-A", "event_name": "survey_error", "survey_stage": 2, "metadata": {"error_code": "network"}},
    )
    assert e1.json()["deduplicated"] is False
    assert e2.json()["deduplicated"] is False

    # Respondent B completes full survey
    client.post(
        "/api/events",
        json={"respondent_id": "explorer-funnel-B", "event_name": "survey_started", "survey_stage": 0, "utm": utm_li},
    )
    for st in range(1, 8):
        client.post(
            "/api/events",
            json={"respondent_id": "explorer-funnel-B", "event_name": "stage_viewed", "survey_stage": st, "utm": utm_li},
        )
        client.post(
            "/api/events",
            json={"respondent_id": "explorer-funnel-B", "event_name": "stage_completed", "survey_stage": st, "utm": utm_li},
        )
    assert client.post("/api/responses", json=sample_response_payload("explorer-funnel-B", utm=utm_li)).status_code == 201

    summary = client.get("/api/admin/summary", headers={"X-Admin-Token": TEST_ADMIN_TOKEN}).json()
    ov = summary["overview"]
    assert ov["total_starts"] == 2
    assert ov["completed_responses"] == 1
    assert ov["completion_rate_pct"] == 50.0
    assert ov["error_events"] == 2

    # Level 2 viewed by 2, completed by 1 -> 50% drop-off
    stage2 = next(s for s in ov["stage_funnel"] if s["stage"] == 2)
    assert stage2["viewed"] == 2
    assert stage2["completed"] == 1
    assert stage2["drop_off_count"] == 1
    assert stage2["drop_off_pct"] == 50.0


def test_utm_attribution_filters_and_mvp_prioritization(client: TestClient):
    # Submit 3 responses across LinkedIn, Instagram, WhatsApp
    r_li = sample_response_payload(
        "explorer-utm-001",
        utm={"utm_source": "linkedin", "utm_medium": "social", "utm_campaign": "launch"},
        role="Working professional",
        phone_os="iPhone",
        duration_seconds=120,
    )
    r_ig = sample_response_payload(
        "explorer-utm-002",
        utm={"utm_source": "instagram", "utm_medium": "reel", "utm_campaign": "launch"},
        role="Student",
        phone_os="Android",
        duration_seconds=180,
        magic_wand="=HYPERLINK(\"http://evil.example\",\"click\") Summarize lecture PDFs offline",
    )
    r_wa = sample_response_payload(
        "explorer-utm-003",
        utm={"utm_source": "whatsapp", "utm_medium": "community", "utm_campaign": "launch"},
        role="Business owner",
        phone_os="Android",
        duration_seconds=240,
        beta_interest="No, thanks",
    )

    for payload in (r_li, r_ig, r_wa):
        assert client.post("/api/responses", json=payload).status_code == 201

    client.post(
        "/api/beta-signups",
        json={"email": "li-user@example.com", "consent": True, "source": "linkedin"},
    )

    # Full summary check
    summary = client.get("/api/admin/summary", headers={"X-Admin-Token": TEST_ADMIN_TOKEN}).json()
    assert summary["overview"]["completed_responses"] == 3
    assert summary["overview"]["avg_duration_seconds"] == 180.0
    assert summary["overview"]["beta_signups"] == 1

    # Campaign attribution breakdown
    by_src = {row["source"]: row for row in summary["campaign_performance"]}
    assert by_src["linkedin"]["completions"] == 1
    assert by_src["linkedin"]["beta_signups"] == 1
    assert by_src["instagram"]["completions"] == 1
    assert by_src["whatsapp"]["completions"] == 1

    # Role filter
    filtered = client.get(
        "/api/admin/summary",
        params={"role": "Student", "phone_os": "Android", "utm_source": "instagram"},
        headers={"X-Admin-Token": TEST_ADMIN_TOKEN},
    ).json()
    assert filtered["overview"]["completed_responses"] == 1
    assert filtered["demographics"]["sample_size"] == 1

    # MVP prioritization checks
    mvp_items = summary["mvp_prioritization"]["items"]
    assert len(mvp_items) == 9
    top_item = mvp_items[0]
    assert 0.0 <= top_item["priority_score"] <= 100.0
    assert "privacy_constraint" in top_item
    assert "gate_level" in top_item["privacy_constraint"]

    # CSV export & formula injection protection
    csv_resp = client.get("/api/admin/export/responses.csv", headers={"X-Admin-Token": TEST_ADMIN_TOKEN})
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    csv_text = csv_resp.text
    assert "li-user@example.com" not in csv_text
    assert "'=HYPERLINK" in csv_text  # Neutralized formula cell
