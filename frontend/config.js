// Runtime configuration for the public survey frontend.
// NEVER place secrets or admin tokens in this file — it is publicly served.
window.SURVEY_CONFIG = {
  // Set to your live HTTPS FastAPI backend origin (no trailing slash), e.g.:
  // "https://offline-ai-survey-api.onrender.com"
  // Leave empty ("") when served from the same origin as FastAPI during local testing.
  API_BASE: "https://offline-personal-ai-survey-api.onrender.com",
  SURVEY_VERSION: "v2",
  PRIVACY_NOTICE_VERSION: "2026-12-v1",
  CONTACT_EMAIL: "research@offline-personal-ai.example"
};
