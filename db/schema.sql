-- Offline Personal AI Market Research Survey
-- Production PostgreSQL Schema (Supabase-compatible)
-- Keeps anonymous survey responses strictly separated from optional beta contact emails.

BEGIN;

-- 1. Anonymous Survey Responses
CREATE TABLE IF NOT EXISTS survey_responses (
    id BIGSERIAL PRIMARY KEY,
    respondent_id VARCHAR(100) NOT NULL UNIQUE,
    survey_version VARCHAR(32) NOT NULL DEFAULT 'v2',
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    duration_seconds INTEGER CHECK (duration_seconds IS NULL OR (duration_seconds >= 0 AND duration_seconds <= 86400)),
    utm_source VARCHAR(100),
    utm_medium VARCHAR(100),
    utm_campaign VARCHAR(120),
    utm_content VARCHAR(120),
    privacy_notice_version VARCHAR(32) NOT NULL DEFAULT '2026-12-v1',
    answers JSONB NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_survey_responses_submitted_at
    ON survey_responses (submitted_at DESC);

CREATE INDEX IF NOT EXISTS idx_survey_responses_utm_source
    ON survey_responses (utm_source);

CREATE INDEX IF NOT EXISTS idx_survey_responses_utm_campaign
    ON survey_responses (utm_campaign);

CREATE INDEX IF NOT EXISTS idx_survey_responses_role
    ON survey_responses ((answers ->> 'role'));

CREATE INDEX IF NOT EXISTS idx_survey_responses_phone_os
    ON survey_responses ((answers ->> 'phone_os'));

CREATE INDEX IF NOT EXISTS idx_survey_responses_answers_gin
    ON survey_responses USING GIN (answers);

-- 2. Optional Beta Signups (Strictly decoupled from survey_responses; no respondent_id link)
CREATE TABLE IF NOT EXISTS beta_signups (
    id BIGSERIAL PRIMARY KEY,
    email VARCHAR(320) NOT NULL UNIQUE,
    consent BOOLEAN NOT NULL CHECK (consent = TRUE),
    consent_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    privacy_notice_version VARCHAR(32) NOT NULL DEFAULT '2026-12-v1',
    source VARCHAR(100) NOT NULL DEFAULT 'direct',
    utm_medium VARCHAR(100),
    utm_campaign VARCHAR(120),
    utm_content VARCHAR(120),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_beta_signups_created_at
    ON beta_signups (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_beta_signups_source
    ON beta_signups (source);

-- 3. Non-Identifying Funnel & Stage Analytics Events
CREATE TABLE IF NOT EXISTS analytics_events (
    id BIGSERIAL PRIMARY KEY,
    respondent_id VARCHAR(100) NOT NULL,
    event_name VARCHAR(64) NOT NULL,
    survey_stage SMALLINT CHECK (survey_stage IS NULL OR (survey_stage >= 0 AND survey_stage <= 7)),
    event_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    utm_source VARCHAR(100),
    utm_medium VARCHAR(100),
    utm_campaign VARCHAR(120),
    utm_content VARCHAR(120),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_analytics_events_timestamp
    ON analytics_events (event_timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_analytics_events_name_stage
    ON analytics_events (event_name, survey_stage);

CREATE INDEX IF NOT EXISTS idx_analytics_events_utm_source
    ON analytics_events (utm_source);

-- Prevent duplicate counts for idempotent milestone events (allow multiple survey_error events)
CREATE UNIQUE INDEX IF NOT EXISTS uq_analytics_events_milestone
    ON analytics_events (respondent_id, event_name, COALESCE(survey_stage, -1))
    WHERE event_name <> 'survey_error';

-- 4. Lock down Supabase PostgREST public/anon access via RLS (no public policies)
-- Direct PostgreSQL connections from FastAPI using the DB owner/service role bypass RLS.
ALTER TABLE survey_responses ENABLE ROW LEVEL SECURITY;
ALTER TABLE beta_signups ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics_events ENABLE ROW LEVEL SECURITY;

COMMIT;
