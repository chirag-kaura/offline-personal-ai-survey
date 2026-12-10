# Privacy & Data Notice (Draft for Public Launch)

**Notice Version:** `2026-12-v1`  
**Research Project:** Offline-First Personal AI Smartphone Assistant (Early Concept Validation)

> **Important Disclosure:** Although we are researching a proposed *offline-first* personal AI assistant, **this survey itself is an online web research form** — not part of an offline app. Your answers are transmitted over encrypted HTTPS to our online research server and database.

---

## 1. What Data We Collect

1. **Anonymous Survey Responses (Levels 1–7):**
   - Lightweight non-identifying context (role category, smartphone OS, general usage level).
   - Everyday phone frustrations, problem frequency, and optional workarounds.
   - Usefulness ratings, top-3 capability priorities, optional open-ended ideas, privacy boundaries, and prototype interest.
2. **Anonymous Session & Funnel Metadata:**
   - A random browser-generated `explorer_id` (UUID) used to prevent duplicate submissions and measure stage completion/drop-off.
   - Approximate completion time (seconds).
   - Non-identifying campaign attribution parameters (`utm_source`, `utm_medium`, `utm_campaign`, `utm_content`) if you arrived via a shared link.
3. **Optional Beta Tester Email (Strictly Separate):**
   - Only collected if you voluntarily enter your email at the end **and** explicitly tick the unchecked-by-default consent box.

### What We Do NOT Collect
- We do **not** ask for or want your name, phone number, Aadhaar, PAN, passwords, financial account numbers, private messages, medical information, or precise GPS location.
- We do **not** store IP addresses or perform invasive browser fingerprinting. (In-memory rate limiting uses a temporary salted hash strictly in RAM for 60 seconds and is never written to logs or disk.)

---

## 2. Why We Collect This Data

We use your responses strictly for early-stage product research:
- Understanding which everyday smartphone frustrations are real and frequent.
- Prioritizing which offline AI capabilities (if any) are worth prototyping.
- Designing privacy controls and permission boundaries that respect user comfort.
- Contacting voluntary beta signups only if and when an early prototype is ready for testing.

---

## 3. Where Data Is Stored & Processed

- **Survey Frontend:** Served as static files over HTTPS via **Render Static Site** (global CDN).
- **Survey API:** Processed over HTTPS via a **FastAPI** service hosted on **Render**.
- **Database:** Stored in a managed **PostgreSQL** database hosted on **Supabase** with TLS encryption and Row-Level Security blocking all public database access.
- **Separation of Beta Emails:** Optional beta emails are stored in a dedicated `beta_signups` table with **no link or foreign key** to the `survey_responses` table.

---

## 4. Who Can Access the Data

- Only authorized members of the research team can view aggregate survey analytics and anonymized exports via a private, token-protected admin dashboard.
- Beta tester email addresses are **never** shown in general analytics views or public reports and are never sold or shared with third-party advertisers.

---

## 5. Data Retention

- **Survey responses & funnel events:** Retained for up to **12 months** after the market validation campaign concludes, after which raw records are deleted or retained only in anonymized aggregate form.
- **Optional beta emails:** Retained until early prototype testing concludes or until you withdraw consent (whichever comes first).

---

## 6. How to Request Deletion or Withdraw Consent

- **Survey responses:** On the completion screen, your anonymous `explorer_id` is displayed. To delete your anonymous survey answers and funnel events, email the research operator *(replace `CONTACT_EMAIL` in `frontend/config.js` with your real founder contact email before public launch)* quoting your `explorer_id`.
- **Beta tester list:** Email the research operator from (or specifying) the subscribed email address to be permanently removed from the `beta_signups` table. Deletion requests are processed promptly via authenticated admin deletion endpoints.
