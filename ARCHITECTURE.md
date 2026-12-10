# System Architecture — Offline Personal AI Market Research Survey

## 1. High-Level Architecture

```mermaid
flowchart LR
    U["Respondent Mobile / Desktop Browser<br/>(LinkedIn, Instagram, WhatsApp UTM links)"]
    FE["Render Static Site CDN (HTTPS, Always-On)<br/>frontend/index.html + config.js"]
    API["Render Web Service (HTTPS)<br/>FastAPI Backend (backend/main.py)"]
    DB[("Supabase PostgreSQL (TLS)<br/>survey_responses | beta_signups | analytics_events")]
    ADM["Streamlit Community Cloud (Private)<br/>Founder Control Room (admin/dashboard.py)"]
    F["Authorized Researcher / Founder"]

    U -->|"HTTPS GET"| FE
    U -->|"HTTPS POST /api/events<br/>POST /api/responses<br/>POST /api/beta-signups"| API
    API -->|"Parameterized SQL (psycopg3)<br/>SSL Required"| DB
    F -->|"Private Invite + Token Auth"| ADM
    ADM -->|"HTTPS GET /api/admin/summary<br/>GET /api/admin/export/responses.csv<br/>Header: X-Admin-Token"| API
```

---

## 2. Component Responsibilities & Security Boundaries

### 2.1 Public Survey Frontend (`frontend/`)
- **Platform:** **Render Static Site** (`https://offline-personal-ai-survey.onrender.com`, Free $0/mo always-on global CDN, automatic HTTPS, custom HTTP security headers).
  - *Architecture Note:* Pivoted from Netlify to Render Static Site because Netlify account login was unavailable, while Render Static Sites offer always-on HTTPS CDN hosting ($0/mo, no spin-down, 5 GB/mo Hobby workspace bandwidth, native security headers, and zero deploy-credit depletion). `netlify.toml` remains included if migrating later.
- **Design:** Zero external JS/CSS frameworks; fast single-page 7-level mobile-first experience (< 35 KB uncompressed).
- **Privacy boundary:**
  - Contains **zero** admin tokens, database keys, or backend secrets.
  - Only communicates with public endpoints (`/health`, `/api/events`, `/api/responses`, `/api/beta-signups`).
  - Generates a random anonymous `explorer_id` (`crypto.randomUUID()`) stored in `localStorage`; captures non-PII UTM parameters in `sessionStorage`.
  - Explicitly discloses that this is an **online concept research form**, not an offline product.

### 2.2 API & Validation Layer (`backend/`)
- **Platform:** Render Free Web Service (`uvicorn backend.main:app`).
- **Responsibilities:**
  - Strict Pydantic v2 schema validation (`backend/schemas.py`) rejecting unknown fields, invalid ratings, invalid Top-3 counts, mutually exclusive contradictions, and honeypot bot payloads.
  - Request payload cap (`MaxBodySizeMiddleware`, default 32 KB) preventing memory exhaustion.
  - Ephemeral in-memory sliding-window rate limiter (`EphemeralRateLimiter`) using a process-local salted hash (no client IPs stored in DB or logs).
  - Restricted CORS allowing only the deployed Netlify frontend origin (`CORS_ORIGINS`).
  - Constant-time `X-Admin-Token` authentication (`hmac.compare_digest`) for `/api/admin/*`.
  - Structured JSON logging omitting all respondent answers, beta emails, and IP addresses.
  - Live database connectivity check in `GET /health` (`SELECT 1`).

### 2.3 Persistent Database (`db/schema.sql`)
- **Platform:** Supabase Managed PostgreSQL (TLS required, IPv4-compatible Supabase Session/Transaction Pooler).
- **Data Separation:**
  - `survey_responses`: Anonymous survey answers (`JSONB`), `respondent_id` (`UNIQUE`), UTM tags, `duration_seconds`, server-stamped `submitted_at`.
  - `beta_signups`: Optional tester emails (`UNIQUE`), explicit `consent = TRUE`, `consent_timestamp`, campaign `source`. **Zero foreign key or `respondent_id` link to `survey_responses`.**
  - `analytics_events`: Non-identifying stage progression (`survey_started`, `stage_viewed`, `stage_completed`, `survey_submitted`, `beta_signup_submitted`, `survey_error`) with partial unique index preventing double-counting on back/refresh.
- **Access Lockout:** PostgreSQL Row-Level Security (RLS) is enabled on all tables with zero public policies, blocking all Supabase PostgREST anon/public API access.

### 2.4 Private Admin Analytics Dashboard (`admin/dashboard.py`)
- **Platform:** Streamlit Community Cloud (Private app or token-gated deployment).
- **Responsibilities:**
  - Authenticates against FastAPI via `X-Admin-Token` (never queries PostgreSQL directly from the UI layer, preserving a single security choke point).
  - Provides Sections A–H (Funnel, Demographics, Problems, Feature Demand, Privacy/Trust, Prototype Interest, UTM Campaign Performance, Qualitative Feedback), sidebar filters, anonymized CSV export, and the transparent **MVP Prioritization Engine** with separate non-compensable Privacy Constraint Gates.
  - Never retrieves or renders beta email addresses in general analytics views.

---

## 3. Free-Tier Platform Constraints & Mitigations (Verified Dec 2026)

| Service | Free Tier Limits | Persistence / Sleep Behavior | Mitigation Implemented |
|---|---|---|---|
| **Supabase** | 500 MB PostgreSQL, 5 GB egress/mo, max 2 active projects | Persistent storage; pauses after **7 days of zero DB activity** (unpausable in dashboard) | Use Supabase Pooler (`sslmode=require`, `prepare_threshold=None`); periodic campaign traffic or weekly health check keeps DB active during campaign. |
| **Render** | 750 free instance hrs/mo | Web services **spin down after 15 min idle** (~20–50s cold start). Render free Postgres expires in 30 days (not used!). | Frontend fires a silent `GET /health` warm-up ping on intro load and uses a 55s timeout with friendly cold-start messaging + retry on Stage 7. |
| **Render Static Site** | $0/mo always-free hosting, 5 GB/mo shared Hobby workspace outbound bandwidth ($0.15/GB overage on paid plans), 2 custom domains | **Always-on global CDN** (no spin-down), automatic HTTPS, native custom security headers | Tiny ~30 KB static survey bundle supports ~160,000+ monthly page loads within 5 GB; zero deploy credit limits. |
| **Streamlit Cloud** | 1 private app (or password/token-gated), 690 MB–2.7 GB RAM | Sleeps after **12 hours of inactivity** (wakes on click) | Acceptable for internal founder analytics; always backed by `ADMIN_TOKEN` login gate. |
