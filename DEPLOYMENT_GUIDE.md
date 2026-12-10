# Deployment & Operations Guide

This guide covers end-to-end deployment, redeploy, rollback, backup, export, and deletion procedures across **GitHub**, **Supabase**, **Render**, **Netlify**, and **Streamlit Community Cloud**.

---

## 1. Prerequisites

- GitHub account (source repository)
- Supabase account (Free tier managed PostgreSQL)
- Render account (Free tier FastAPI Web Service)
- Netlify account (Free tier static HTTPS hosting)
- Streamlit Community Cloud account (Free private app hosting)

---

## 2. Step-by-Step Deployment Sequence

### Phase A — GitHub Repository
1. Ensure `.env`, `*.db`, and secrets are excluded by `.gitignore`.
2. Push this repository to GitHub (`main` branch).

### Phase B — Supabase PostgreSQL Database
1. Create a new Supabase project on the Free tier (choose a region near your primary respondents, e.g., `ap-south-1` Mumbai or `us-east-1`).
2. Open **SQL Editor** → New Query → paste and run [`db/schema.sql`](file:///e:/Praxis/offline_personal_ai_survey_starter/db/schema.sql).
3. Verify the three tables (`survey_responses`, `beta_signups`, `analytics_events`) exist and show **RLS enabled** with no public policies.
4. Open **Connect** → **Session Pooler** (IPv4-compatible, port `5432`) and copy the PostgreSQL URI. Replace `[YOUR-PASSWORD]` and append `?sslmode=require`.

### Phase C — FastAPI Backend on Render
1. In Render, click **New +** → **Blueprint** (or **Web Service**) and connect the GitHub repository.
   - `render.yaml` pre-configures:
     - Build command: `pip install -r requirements-backend.txt`
     - Start command: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
     - Health check path: `/health`
2. Set secret environment variables in Render Dashboard → **Environment**:
   - `DATABASE_URL`: Supabase Session Pooler URI with `?sslmode=require`
   - `ADMIN_TOKEN`: Strong 32+ char random secret (e.g. `python -c "import secrets; print(secrets.token_urlsafe(36))"`)
   - `CORS_ORIGINS`: Temporary placeholder until Netlify URL is ready, then update to exact `https://<your-site>.netlify.app`
   - `APP_ENV`: `production`
3. Wait for deploy to complete and verify `GET https://<render-service>.onrender.com/health` returns `{"ok": true, "database": "connected", "engine": "postgresql", ...}`.

### Phase D — Static Frontend on Render Static Site (Deployed; Netlify Alternative Supported)
1. Update `API_BASE` and `CONTACT_EMAIL` in [`frontend/config.js`](file:///e:/Praxis/offline_personal_ai_survey_starter/frontend/config.js) to your Render HTTPS URL (no trailing slash) and real operator email, then commit & push.
2. In Render, click **New +** → **Static Site** → connect `chirag-kaura/offline-personal-ai-survey`:
   - Branch: `main`
   - Build Command: *(blank)*
   - Publish Directory: `frontend`
   - Headers (`/*`): `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`
3. Copy the live HTTPS URL (`https://offline-personal-ai-survey.onrender.com`).
4. Return to Render Backend → **Environment** → verify `CORS_ORIGINS` matches `https://offline-personal-ai-survey.onrender.com` exactly.
   *(If you later prefer Netlify, `netlify.toml` and `frontend/_headers` are already configured for `publish = "frontend"`.)*

### Phase E — Private Admin Dashboard on Streamlit Community Cloud
1. Go to [share.streamlit.io](https://share.streamlit.io/) → **Create app** → connect the GitHub repository:
   - Main file path: `admin/dashboard.py`
   - Requirements: Streamlit auto-detects `admin/requirements.txt` (or root `requirements.txt`).
2. Under **Advanced settings → Secrets**, add:
   ```toml
   API_BASE_URL = "https://<your-render-service>.onrender.com"
   SURVEY_PUBLIC_URL = "https://<your-site>.netlify.app"
   ```
3. Under **Settings → Sharing**, set the app to **Private (only invited email addresses)** so only authorized founders can open it, in addition to the `ADMIN_TOKEN` authentication gate.

---

## 3. Operational Runbook

### How to Redeploy
- **Render / Netlify / Streamlit Cloud:** Push commits to the `main` branch on GitHub; all three platforms auto-deploy from `main`.
- **Schema updates:** Run additive SQL migrations in `db/migrations/` via Supabase SQL Editor before deploying backend code that depends on new columns.

### How to Roll Back
- **Netlify:** *Deploys → select previous known-good deploy → Publish deploy* (0 Netlify credits).
- **Render:** *Events / Deploys → select previous deploy → Rollback to this deploy*.
- **Streamlit Cloud:** Revert commit on GitHub (`git revert <sha> && git push`) to trigger automatic rebuild.

### How to Export Responses
- **Via Admin Dashboard:** Sign in to the Streamlit dashboard → apply optional filters → click **Download Anonymized CSV** in the sidebar.
- **Via CLI:**
  ```bash
  curl -H "X-Admin-Token: $ADMIN_TOKEN" \
    "https://<api-host>/api/admin/export/responses.csv" \
    -o survey_responses.csv
  ```
- **Optional Beta Signups (Strictly Separate):** Export directly from Supabase Dashboard → Table Editor → `beta_signups` (or via `psql \copy`) only when sending prototype invitations.

### How to Delete Respondent Data
- **Anonymous survey response + funnel events (by Explorer ID):**
  ```bash
  curl -X DELETE -H "X-Admin-Token: $ADMIN_TOKEN" \
    "https://<api-host>/api/admin/responses/<explorer_id>"
  ```
- **Beta tester email withdrawal:**
  ```bash
  curl -X DELETE -H "X-Admin-Token: $ADMIN_TOKEN" \
    "https://<api-host>/api/admin/beta-signups?email=user%40example.com"
  ```

### How to Back Up the Database
Run a weekly logical dump during active campaigns:
```bash
pg_dump "$DATABASE_URL" --format=custom --no-owner --file="survey_backup_$(date +%Y%m%d).dump"
```
Store backups encrypted and purge after the 12-month retention window.
