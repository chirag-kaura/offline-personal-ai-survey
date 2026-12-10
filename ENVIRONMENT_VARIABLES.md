# Environment Variables & Secrets Reference

> **Security Rule:** Never commit `.env`, `.streamlit/secrets.toml`, database passwords, or `ADMIN_TOKEN` to Git or place them in `frontend/config.js`.

---

## 1. Backend API (FastAPI on Render)

| Variable | Required | Default | Secret? | Description |
|---|---|---|---|---|
| `DATABASE_URL` | **Yes (Prod)** | `sqlite:///survey_dev.db` | **Yes** | Supabase PostgreSQL connection string (`postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require`). Use the **Session Pooler** (IPv4-compatible) on Render. |
| `ADMIN_TOKEN` | **Yes** | *(empty — blocks admin)* | **Yes** | Random high-entropy secret (minimum 32 characters; generate via `python -c "import secrets; print(secrets.token_urlsafe(36))"`). Required in `X-Admin-Token` header for all `/api/admin/*` endpoints. |
| `CORS_ORIGINS` | **Yes (Prod)** | `http://localhost:8000,...` | No | Comma-separated list of exact allowed frontend origins, e.g. `https://your-survey-site.netlify.app`. Never use `*` in production. |
| `APP_ENV` | Recommended | `development` | No | Set to `production` on Render (disables `/docs` and `/openapi.json`). |
| `SURVEY_VERSION` | Optional | `v2` | No | Survey version tag stamped onto `/health` and responses. |
| `PRIVACY_NOTICE_VERSION` | Optional | `2026-12-v1` | No | Active privacy notice version tag. |
| `MAX_REQUEST_BYTES` | Optional | `32768` | No | Maximum HTTP POST body size in bytes (32 KB). |
| `RATE_LIMIT_RESPONSES_PER_MIN` | Optional | `10` | No | Max `POST /api/responses` requests per minute per ephemeral client bucket. |
| `RATE_LIMIT_BETA_PER_MIN` | Optional | `10` | No | Max `POST /api/beta-signups` requests per minute per ephemeral client bucket. |
| `RATE_LIMIT_EVENTS_PER_MIN` | Optional | `120` | No | Max `POST /api/events` requests per minute per ephemeral client bucket. |
| `RATE_LIMIT_ADMIN_PER_MIN` | Optional | `60` | No | Max `/api/admin/*` requests per minute per ephemeral client bucket. |
| `LOG_LEVEL` | Optional | `INFO` | No | Structured JSON log level (`INFO`, `WARNING`, `ERROR`). |
| `SERVE_STATIC` | Optional | `false` | No | Keep `false` in production (Netlify serves frontend). Set `true` only for all-in-one local preview. |

---

## 2. Admin Dashboard (Streamlit Community Cloud / Private Host)

| Variable / Secret | Required | Default | Secret? | Description |
|---|---|---|---|---|
| `API_BASE_URL` | Recommended | `http://localhost:8000` | No | HTTPS origin of the deployed FastAPI backend (e.g. `https://offline-personal-ai-survey-api.onrender.com`). Pre-fills the login form. |
| `SURVEY_PUBLIC_URL` | Optional | `https://your-survey-site.netlify.app` | No | Pre-fills the UTM campaign link generator in Tab G. |

> **Note on `ADMIN_TOKEN` in Streamlit:** By design, the dashboard prompts the authorized founder to enter `ADMIN_TOKEN` at login and stores it only in Streamlit session state — avoiding hardcoded credentials in code. Additionally configure Streamlit Community Cloud app visibility to **Private (invite-only)** so unauthorized users cannot even load the dashboard shell.

---

## 3. Public Frontend (`frontend/config.js` on Netlify)

| Property | Secret? | Description |
|---|---|---|
| `API_BASE` | No (Public) | HTTPS origin of the Render FastAPI backend (no trailing slash). |
| `SURVEY_VERSION` | No (Public) | `"v2"` |
| `PRIVACY_NOTICE_VERSION` | No (Public) | `"2026-12-v1"` |
| `CONTACT_EMAIL` | No (Public) | Operator contact email shown in the Privacy & Deletion Notice. |

---

## 4. Secrets You Must Retain Privately

Keep these stored exclusively in your password manager and the respective hosting secret vaults:
1. **Supabase Database Password** & full `DATABASE_URL`
2. **`ADMIN_TOKEN`** (configured in Render Environment Variables)
3. **GitHub / Render / Netlify / Supabase / Streamlit account credentials**
