# Offline Personal AI — Gamified Market Research Survey

**Campaign Identity:** *"YOUR PHONE. YOUR AI. YOUR RULES."*  
**Headline:** *"GIVE YOUR PHONE A SUPERPOWER."*

A production-hardened, mobile-first, seven-stage gamified market research survey, PostgreSQL-backed FastAPI service, and private Streamlit founder analytics & MVP prioritization control room for validating an early-stage offline-first personal AI smartphone assistant concept.

> **Important:** This is concept-validation research for a proposed offline-first assistant. The survey itself is hosted online and transmits responses over HTTPS to a secure PostgreSQL database.

---

## Live Production Deployment

- **Public Survey (HTTPS):** https://offline-personal-ai-survey.onrender.com
- **Backend API (HTTPS):** https://offline-personal-ai-survey-api.onrender.com
- **API Health Check:** https://offline-personal-ai-survey-api.onrender.com/health
- **Private Admin Dashboard:** https://offline-personal-ai-survey-console.streamlit.app *(Private invite-only + `ADMIN_TOKEN` login gate)*
- **GitHub Repository:** https://github.com/chirag-kaura/offline-personal-ai-survey

## Architecture Overview

- **Frontend (`frontend/`):** Static HTML/CSS/JS deployed on **Render Static Site** (Free $0/mo always-on global CDN, automatic HTTPS, custom security headers; `netlify.toml` also retained if migrating to Netlify). Zero third-party trackers, mobile-first 7-level experience, live 3-slot MVP loadout, UTM attribution, deduplicated funnel analytics, accessible Privacy & Data Notice.
- **Backend (`backend/`):** **FastAPI** service deployed on **Render** (strict Pydantic v2 validation, rate limiting, 32 KB payload cap, honeypot spam protection, restricted CORS, constant-time admin auth, structured PII-free JSON logs).
- **Database (`db/schema.sql`):** Managed **Supabase PostgreSQL** with three strictly separated tables (`survey_responses`, `beta_signups`, `analytics_events`), analytics indexes, milestone deduplication, and RLS lockdown blocking public PostgREST access.
- **Admin Dashboard (`admin/dashboard.py`):** Private **Streamlit** control room featuring Sections A–H (Overview & Drop-off Funnel, Demographics, Problem Discovery, Feature Demand, Privacy & Trust, Prototype Interest, UTM Campaign Performance, Qualitative Feedback), filters, anonymized CSV export, and the transparent **MVP Prioritization Engine** with independent Privacy Constraint Gates.

---

## Project Structure

```text
├── frontend/
│   ├── index.html               # Mobile-first 7-stage gamified survey
│   ├── config.js                # Public runtime API URL & notice config (no secrets)
│   └── _headers                 # Netlify security headers
├── backend/
│   ├── main.py                  # FastAPI routes, middleware, CSV export, deletion endpoints
│   ├── config.py                # Environment-based settings
│   ├── database.py              # PostgreSQL (psycopg3) & SQLite test/dev database layer
│   ├── schemas.py               # Strict Pydantic v2 validation & canonical option lists
│   ├── security.py              # Admin auth, ephemeral rate limiter, size cap, security headers
│   └── analytics.py             # Funnel, segmentation, theme clustering, MVP prioritization
├── admin/
│   ├── dashboard.py             # Private Streamlit founder analytics dashboard
│   └── requirements.txt         # Lean Streamlit dependencies
├── db/
│   ├── schema.sql               # Production PostgreSQL DDL + indexes + RLS
│   └── migrations/001_initial.sql
├── tests/
│   ├── conftest.py              # Isolated test DB & TestClient fixtures
│   ├── test_api.py              # Health, validation, consent, duplicates, persistence, deletion
│   ├── test_analytics.py        # Funnel deduplication, UTM, filters, MVP engine, CSV safety
│   └── test_security.py         # Auth, rate limiting, body size limit, honeypot, CORS
├── render.yaml                  # Render Blueprint for FastAPI
├── netlify.toml                 # Netlify config (publish = "frontend")
├── requirements-backend.txt     # Lean backend production dependencies
├── requirements.txt             # Full local dev + test dependencies
└── .env.example                 # Environment variable template (never commit .env)
```

---

## Run Locally

1. **Install dependencies** (Python 3.10+):
   ```bash
   pip install -r requirements.txt
   ```
2. **Start FastAPI (serving both API and frontend locally):**
   ```powershell
   $env:ADMIN_TOKEN = "local-dev-admin-token-change-in-production-123456"
   $env:SERVE_STATIC = "true"
   uvicorn backend.main:app --reload --port 8000
   ```
   Open `http://localhost:8000` in your browser to test the 7-stage survey.
3. **Start the Private Admin Dashboard:**
   ```powershell
   streamlit run admin/dashboard.py
   ```
   Enter `http://localhost:8000` and your `ADMIN_TOKEN` to unlock the analytics dashboard.
4. **Run Automated Tests:**
   ```bash
   pytest -v
   ```

---

## Documentation Suite

- [PROJECT_AUDIT.md](file:///e:/Praxis/offline_personal_ai_survey_starter/PROJECT_AUDIT.md) — Full audit of starter code findings and implemented fixes
- [ARCHITECTURE.md](file:///e:/Praxis/offline_personal_ai_survey_starter/ARCHITECTURE.md) — End-to-end architecture, security boundaries, and verified free-tier limits
- [DATABASE_SCHEMA.md](file:///e:/Praxis/offline_personal_ai_survey_starter/DATABASE_SCHEMA.md) — Tables, indexes, RLS rules, backup & deletion procedures
- [DEPLOYMENT_GUIDE.md](file:///e:/Praxis/offline_personal_ai_survey_starter/DEPLOYMENT_GUIDE.md) — Step-by-step cloud deployment, redeploy, rollback, and operations runbook
- [ENVIRONMENT_VARIABLES.md](file:///e:/Praxis/offline_personal_ai_survey_starter/ENVIRONMENT_VARIABLES.md) — Complete configuration & secrets reference
- [PRIVACY_NOTICE_DRAFT.md](file:///e:/Praxis/offline_personal_ai_survey_starter/PRIVACY_NOTICE_DRAFT.md) — Transparent respondent privacy & data handling notice
- [TEST_REPORT.md](file:///e:/Praxis/offline_personal_ai_survey_starter/TEST_REPORT.md) — Automated and end-to-end verification results
