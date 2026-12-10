# Project Audit — Offline Personal AI Market Research Survey

**Audit Date:** 2026-12-10  
**Audited Source:** `offline_personal_ai_survey_starter` (`index.html`, `backend/main.py`, `admin/dashboard.py`, `requirements.txt`, `README.md`)

---

## 1. Executive Summary

The supplied starter project provides a clean, lightweight conceptual prototype of a seven-stage gamified survey, a minimal FastAPI + SQLite backend, and a basic Streamlit summary view. However, it is **not production-ready** and contains functional bugs, missing analytics/funnel instrumentation, ephemeral storage blockers, absent abuse protections, incomplete privacy disclosures, and an unfinished admin dashboard.

All identified findings below are mapped directly to concrete fixes implemented in the production revision.

---

## 2. Detailed Findings & Fixes

### 2.1 Frontend (`index.html`)

| Severity | Area | Finding | Planned Fix |
|---|---|---|---|
| **High** | Branding & Copy | Header says `YOUR PHONE, REIMAGINED` and lead text differs from the required campaign identity (`"YOUR PHONE. YOUR AI. YOUR RULES."`, `"GIVE YOUR PHONE A SUPERPOWER."`, and exact supporting message). | Update hero, header, and meta tags to match the campaign identity while preserving honest concept-research framing. |
| **High** | Privacy Compliance | No structured privacy notice detailing what is collected, why, where it is stored, who can access it, retention period, deletion instructions, and explicit disclosure that submissions go to an online research server (not offline). | Add an expandable, accessible Privacy & Data Notice on the intro screen and footer, plus a concise reminder at beta signup. |
| **High** | Validation Bug | `validate()` checks `top_features` (must equal 3) but never enforces selection limits/requirements on `pain_points` or mutual exclusion for `"None of these / my phone works fine"` and `"None / comfortable with permissions"`. | Enforce mutual exclusion when "None" options are selected and validate required fields cleanly with clear inline messages. |
| **High** | UX Bug (Level 6) | Level 6 `privacy_adoption` ("how likely would you be to try it?") reuses the Level 3 `"Not useful / Very useful"` scale labels instead of likelihood labels. | Support per-field rating scale anchors (`"Very unlikely"` to `"Very likely"` for `privacy_adoption`, `"Not useful"` to `"Very useful"` for scenarios). |
| **High** | Error & Outage Handling | On submission failure, the UI hides `#survey`, displays `#done` with a local-preview message, and leaves `#next` permanently disabled with no retry button. | Keep user on Stage 7 with an explicit, friendly retry message on network/server failure, re-enable submit button, and auto-save draft state locally with clear indication. |
| **High** | Funnel & UTM Tracking | Zero tracking of `survey_started`, `stage_viewed`, `stage_completed`, `survey_submitted`, `beta_signup_submitted`, `survey_error`, completion duration, or `utm_source`/`utm_medium`/`utm_campaign`/`utm_content`. | Implement deduplicated anonymous funnel event emitter (`POST /api/events`), persist UTM attribution in `sessionStorage`, and send attribution + elapsed duration with submissions. |
| **Medium** | Level 4 Gamification | Level 4 (`top_features`) lacks visual loadout slots or a live `X / 3 equipped` counter, and its label says `(maximum 3)` even though validation requires *exactly* 3. | Add a live 3-slot visual "Power Loadout" indicator and update wording to "Choose exactly 3 powers". |
| **Medium** | Contradictory Copy | `#skipNote` says `"You can skip any question that doesn't feel relevant."` on every stage, including stages with required questions. | Show accurate stage-specific helper text distinguishing required selections from optional free-text fields. |
| **Medium** | Accessibility | Groups use `<label>` instead of `<fieldset>`/`<legend>`; text inputs lack `id`/`for` binding; emojis are not `aria-hidden="true"`; progress bar lacks ARIA attributes; `.scale` radios lack focus-visible styling; stage transitions do not shift focus to the stage heading. | Refactor to semantic `<fieldset>`/`<legend>`, proper `id`/`for` attributes, `role="progressbar"`, visible keyboard focus rings on all custom controls, and focus management on stage change. |
| **Medium** | Beta Signup UX | Hardcodes `source: "survey"` (loses UTM campaign attribution), does not handle `already_registered` cleanly, and lacks pre-submit email format validation. | Preserve UTM source, validate email format client-side, handle duplicate signups gracefully, and enforce unchecked-by-default consent checkbox. |
| **Medium** | Deployment Config | `API_BASE = ""` is hardcoded for same-origin only; deploying static frontend on Netlify with FastAPI on Render requires configurable API origin. | Extract runtime config (`config.js`) so Netlify can point cleanly to the HTTPS Render API without hardcoding secrets. |

---

### 2.2 Backend & Database (`backend/main.py`)

| Severity | Area | Finding | Planned Fix |
|---|---|---|---|
| **Critical** | Persistence / Storage | Uses local SQLite (`survey.db`), which is ephemeral on cloud platforms like Render and unsafe under concurrent writes. | Migrate to PostgreSQL (`psycopg` + connection pool) for Supabase, with SQLite fallback strictly for local unit tests or dev if configured via `DATABASE_URL`. |
| **Critical** | Schema Gaps | Missing `analytics_events` table, UTM columns, `privacy_notice_version`, `duration_seconds`, `consent_timestamp` on `beta_signups`, duplicate respondent protection, and indexes. | Create reproducible SQL schema & migration (`db/schema.sql`) with `survey_responses`, `beta_signups`, and `analytics_events`, strict separation of beta emails from responses, `UNIQUE(respondent_id)` on responses, and targeted analytics indexes. |
| **Critical** | Input Validation | `answers: dict[str, Any]` performs no field validation, type enforcement, range checks, length limits, or enum checks. | Replace with strict Pydantic v2 models validating every allowed survey field, rating bounds (`1..5`), `top_features` exact count (`3`), max text lengths, sanitized strings, and honeypot check. |
| **High** | Abuse & DoS Protection | No request body size limit, no rate limiting, no bot/spam honeypot, and no admin brute-force protection. | Add middleware enforcing max payload size (32 KB), per-route rate limiting (without persisting raw client IPs to the database), honeypot spam rejection, and strict HTTP status codes (`400`, `401`, `409`, `413`, `422`, `429`). |
| **High** | Lifecycle & Health Check | Uses deprecated `@app.on_event("startup")`; `GET /health` always returns `{"ok": true}` without verifying DB connectivity. | Use FastAPI `lifespan`, verify live database connectivity (`SELECT 1`) in `GET /health`, and return `503` if DB is unreachable. |
| **High** | Missing API Capabilities | No `POST /api/events`, no query filters on `/api/admin/summary`, no CSV export endpoints, no GDPR/deletion endpoint, and `mean()` can crash on non-numeric values. | Implement `POST /api/events`, rich filtered `GET /api/admin/summary`, `GET /api/admin/responses/export` (CSV, anonymized), `GET /api/admin/beta-signups/export` (explicitly separate, admin-only), and `DELETE` endpoints for respondent/beta deletion requests. |
| **Medium** | CORS & Security Headers | `CORS_ORIGINS` split does not trim whitespace; no defensive security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control` on admin endpoints). | Normalize `CORS_ORIGINS` strictly to configured frontend origins and add security headers middleware. |
| **Medium** | Privacy & Logging | No structured logging; client-supplied `submitted_at` trusted unconditionally; unused `hashlib` import. | Add structured JSON logging that explicitly omits answers/emails/IPs, stamp `submitted_at` server-side in UTC, and clean imports. |

---

### 2.3 Admin Dashboard (`admin/dashboard.py`)

| Severity | Area | Finding | Planned Fix |
|---|---|---|---|
| **High** | Missing Analytics Sections | Only displays 6 raw tables; missing funnel/drop-off, completion time, phone usage, pain frequency, workarounds, role segmentation, pain-vs-feature comparison, permission concerns, trust controls, UTM campaign performance, and qualitative feedback (`magic_wand`, `last_incident`, `anything_else`). | Build a comprehensive multi-tab founder dashboard covering Sections A–H plus the MVP Prioritization Engine. |
| **High** | Missing MVP Prioritization | No feature prioritization scoring view, normalization disclosure, privacy constraint gating, or low-sample-size warnings. | Implement transparent MVP Prioritization Engine using the exact heuristic (`0.25*Feature Priority + 0.20*Problem Frequency + 0.20*Scenario Usefulness + 0.15*Adoption Intent + 0.20*Implementation Feasibility`), separate Privacy Constraint status, editable feasibility assumptions, sample size (`n`) beside every percentage, and small-sample warnings. |
| **High** | Auth UX & Config | Immediately sends unauthenticated request on page load (displaying an error before login) and hardcodes `http://localhost:8000`. | Render a clean login screen until a valid admin token is entered (or verified via session state), read default `API_BASE_URL` from environment/secrets, and never expose credentials in frontend code. |
| **Medium** | Filters & Export | No date range, user category, OS, or campaign source filters; no CSV export. | Add sidebar filters wired to backend query parameters and authenticated CSV download for anonymized survey responses. |

---

### 2.4 DevOps, Testing & Documentation

| Severity | Area | Finding | Planned Fix |
|---|---|---|---|
| **High** | No Automated Tests | Zero pytest tests or fixtures. | Add comprehensive `pytest` suite (`tests/`) covering health, validation, consent, duplicates, persistence, admin auth, analytics aggregation, UTM attribution, event deduplication, rate limiting, and deletion. |
| **High** | No Deployment Artifacts | Missing `.gitignore`, `.env.example`, `render.yaml`, `netlify.toml`, `db/schema.sql`, and pinned production dependencies. | Create clean repository structure (`frontend/`, `backend/`, `admin/`, `db/`, `tests/`) with full deployment configs and complete documentation suite. |

---

## 3. Preservation of Original Intent

All seven original survey stages, questions, response options, and ethical non-manipulative research principles are preserved intact. Enhancements improve clarity, accessibility, validation, privacy transparency, and analytical rigor without removing any survey question or introducing dark patterns.
