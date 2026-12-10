# Database Schema & Data Model

The canonical PostgreSQL DDL lives in [db/schema.sql](file:///e:/Praxis/offline_personal_ai_survey_starter/db/schema.sql) and migration [db/migrations/001_initial.sql](file:///e:/Praxis/offline_personal_ai_survey_starter/db/migrations/001_initial.sql).

---

## 1. Entity Separation Principle

Anonymous market research responses (`survey_responses`) and optional beta tester contact details (`beta_signups`) are stored in **strictly separate tables with no shared identifier or foreign key**. Deleting or exporting survey answers never exposes beta email addresses, and a respondent's beta email cannot be joined back to their individual survey answers.

---

## 2. Tables

### 2.1 `survey_responses`

Stores one validated, complete anonymous 7-stage submission per anonymous Explorer ID.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Internal monotonic sequence ID |
| `respondent_id` | `VARCHAR(100)` | `NOT NULL UNIQUE` | Client-generated random UUID (`explorer_id`) preventing duplicate submissions |
| `survey_version` | `VARCHAR(32)` | `NOT NULL DEFAULT 'v2'` | Survey instrument version |
| `submitted_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Server-recorded UTC submission timestamp |
| `duration_seconds` | `INTEGER` | `CHECK (0..86400)` | Elapsed seconds from `Start` click to submission |
| `utm_source` | `VARCHAR(100)` | Nullable | Campaign source (e.g., `linkedin`, `instagram`, `whatsapp`) |
| `utm_medium` | `VARCHAR(100)` | Nullable | Campaign medium (e.g., `social`, `reel`, `community`) |
| `utm_campaign` | `VARCHAR(120)` | Nullable | Campaign name (e.g., `launch`) |
| `utm_content` | `VARCHAR(120)` | Nullable | Creative/post variant tag |
| `privacy_notice_version` | `VARCHAR(32)` | `NOT NULL DEFAULT '2026-12-v1'` | Version of the privacy notice displayed at submission |
| `answers` | `JSONB` | `NOT NULL` | Strict Pydantic-validated JSON document containing Levels 1–7 answers |

**Indexes:**
- `idx_survey_responses_submitted_at` (`submitted_at DESC`)
- `idx_survey_responses_utm_source` (`utm_source`)
- `idx_survey_responses_utm_campaign` (`utm_campaign`)
- `idx_survey_responses_role` (`(answers ->> 'role')`)
- `idx_survey_responses_phone_os` (`(answers ->> 'phone_os')`)
- `idx_survey_responses_answers_gin` (`GIN (answers)`)

---

### 2.2 `beta_signups`

Stores optional early-prototype tester contact emails only after explicit, unchecked-by-default consent.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Internal sequence ID |
| `email` | `VARCHAR(320)` | `NOT NULL UNIQUE` | Lowercased email address |
| `consent` | `BOOLEAN` | `NOT NULL CHECK (consent = TRUE)` | Database-enforced explicit consent |
| `consent_timestamp` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Server UTC timestamp when consent was recorded |
| `privacy_notice_version` | `VARCHAR(32)` | `NOT NULL DEFAULT '2026-12-v1'` | Privacy notice version accepted |
| `source` | `VARCHAR(100)` | `NOT NULL DEFAULT 'direct'` | Campaign source (`utm_source` or `direct`) |
| `utm_medium` | `VARCHAR(100)` | Nullable | Campaign medium |
| `utm_campaign` | `VARCHAR(120)` | Nullable | Campaign name |
| `utm_content` | `VARCHAR(120)` | Nullable | Campaign content |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Server UTC creation timestamp |

**Indexes:**
- `idx_beta_signups_created_at` (`created_at DESC`)
- `idx_beta_signups_source` (`source`)

---

### 2.3 `analytics_events`

Stores non-identifying funnel progression and error telemetry (no PII, no IP addresses, no device fingerprints).

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Internal sequence ID |
| `respondent_id` | `VARCHAR(100)` | `NOT NULL` | Anonymous Explorer ID for stage funnel grouping |
| `event_name` | `VARCHAR(64)` | `NOT NULL` | One of: `survey_started`, `stage_viewed`, `stage_completed`, `survey_submitted`, `beta_signup_submitted`, `survey_error` |
| `survey_stage` | `SMALLINT` | `CHECK (0..7)` | Stage index (`0` = start, `1..7` = Levels 1–7) |
| `event_timestamp` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Server UTC timestamp |
| `utm_source` | `VARCHAR(100)` | Nullable | Campaign source |
| `utm_medium` | `VARCHAR(100)` | Nullable | Campaign medium |
| `utm_campaign` | `VARCHAR(120)` | Nullable | Campaign name |
| `utm_content` | `VARCHAR(120)` | Nullable | Campaign content |
| `metadata` | `JSONB` | `NOT NULL DEFAULT '{}'` | Allowlisted non-identifying metadata (`error_code`, `survey_version`, `duration_seconds`, `stage_name`) |

**Indexes:**
- `idx_analytics_events_timestamp` (`event_timestamp DESC`)
- `idx_analytics_events_name_stage` (`event_name, survey_stage`)
- `idx_analytics_events_utm_source` (`utm_source`)
- `uq_analytics_events_milestone` (`UNIQUE (respondent_id, event_name, COALESCE(survey_stage, -1)) WHERE event_name <> 'survey_error'`) — guarantees back-navigation or refreshes never inflate funnel counts.

---

## 3. Row-Level Security (RLS)

All three tables have `ENABLE ROW LEVEL SECURITY` with **zero public policies**. Supabase PostgREST anon/authenticated public API requests are completely denied; only the FastAPI backend connecting over TLS with database credentials can read or write records.

---

## 4. Backup, Export & Data Deletion Procedures

### Backup (Supabase / PostgreSQL)
1. **Logical backup via `pg_dump`:**
   ```bash
   pg_dump "$DATABASE_URL" --format=custom --no-owner --file="backup_$(date +%Y%m%d).dump"
   ```
2. **Supabase Dashboard:** Download scheduled/manual SQL exports from *Database → Backups* (note: automated daily backups require Supabase Pro; on Free tier, run a weekly `pg_dump` locally or via encrypted storage).

### Data Deletion (Respondent Rights)
- **Delete anonymous survey answers & events by Explorer ID:**
  ```bash
  curl -X DELETE "https://<api-host>/api/admin/responses/<explorer_id>" \
    -H "X-Admin-Token: <ADMIN_TOKEN>"
  ```
- **Withdraw & delete optional beta email:**
  ```bash
  curl -X DELETE "https://<api-host>/api/admin/beta-signups?email=user%40example.com" \
    -H "X-Admin-Token: <ADMIN_TOKEN>"
  ```
