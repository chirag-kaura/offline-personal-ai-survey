"""Strict Pydantic v2 schemas and canonical survey option definitions."""

from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

RESPONDENT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,100}$")
UTM_RE = re.compile(r"^[A-Za-z0-9._-]{1,120}$")
CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

ROLES = (
    "Student",
    "Working professional",
    "Freelancer / creator",
    "Business owner",
    "Homemaker / caregiver",
    "Other / prefer not to say",
)

PHONE_OS_OPTIONS = (
    "Android",
    "iPhone",
    "Both / other",
)

PHONE_USE_OPTIONS = (
    "Occasionally",
    "A few hours a day",
    "Most of the day",
)

PAIN_NONE_OPTION = "None of these / my phone works fine"
PAIN_POINTS = (
    "I can't find a photo, file or note when I need it",
    "I forget tasks, follow-ups or important dates",
    "I keep switching between apps to finish one task",
    "I struggle to find or understand information in documents",
    "I lose track of spending, bills or subscriptions",
    "I repeat the same small actions again and again",
    "My notifications, messages or information feel scattered",
    PAIN_NONE_OPTION,
)

PAIN_FREQUENCIES = (
    "Less than once a week",
    "1–3 times a week",
    "Almost every day",
    "Several times a day",
)

TOP_FEATURES = (
    "Smart photo & file finder",
    "Daily planner, reminders & calendar help",
    "Voice assistant for phone tasks",
    "Private document search & summaries",
    "Personal expense and bill tracker",
    "Personal memory for things I choose to save",
    "Automate repetitive phone workflows",
    "Camera-based visual understanding",
    "Privacy controls and on-device AI",
)

PROCESSING_PREFS = (
    "Only on my device",
    "Cloud is okay if secure and transparent",
    "A mix, with clear control",
    "Not sure / it depends",
)

PERMISSION_NONE_OPTION = "None / comfortable with permissions"
PERMISSION_CONCERNS = (
    "Photos and files",
    "Microphone",
    "Camera",
    "Contacts",
    "Messages and notifications",
    "Location",
    "Calendar and reminders",
    "Financial information",
    PERMISSION_NONE_OPTION,
)

TRUST_CONTROLS = (
    "I approve every action",
    "I can see what the AI accessed and why",
    "I can inspect and delete its memory",
    "I can pause or disable it instantly",
    "Sensitive data never leaves my device",
)

BETA_INTEREST_OPTIONS = (
    "Yes, definitely",
    "Maybe — show me more first",
    "Not right now",
    "No, thanks",
)

ALLOWED_EVENT_NAMES = (
    "survey_started",
    "stage_viewed",
    "stage_completed",
    "survey_submitted",
    "beta_signup_submitted",
    "survey_error",
)

ALLOWED_METADATA_KEYS = {"error_code", "survey_version", "duration_seconds", "stage_name"}


def clean_text(value: Optional[str], max_len: int) -> Optional[str]:
    if value is None:
        return None
    cleaned = CONTROL_CHARS_RE.sub("", value).strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"Text exceeds maximum length of {max_len} characters")
    return cleaned


def clean_utm_value(value: Optional[str], max_len: int = 100) -> Optional[str]:
    if value is None:
        return None
    v = CONTROL_CHARS_RE.sub("", value).strip().lower()
    if not v:
        return None
    # Strip anything that looks like an email address to prevent PII in UTM fields
    if "@" in v:
        return None
    v = re.sub(r"[^a-z0-9._-]", "_", v)[:max_len]
    return v or None


class UTMAttribution(BaseModel):
    model_config = ConfigDict(extra="ignore")

    utm_source: Optional[str] = None
    utm_medium: Optional[str] = None
    utm_campaign: Optional[str] = None
    utm_content: Optional[str] = None

    @field_validator("utm_source", "utm_medium")
    @classmethod
    def validate_short_utm(cls, v: Optional[str]) -> Optional[str]:
        return clean_utm_value(v, 100)

    @field_validator("utm_campaign", "utm_content")
    @classmethod
    def validate_long_utm(cls, v: Optional[str]) -> Optional[str]:
        return clean_utm_value(v, 120)


class SurveyAnswers(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Level 1 — Your World
    role: Literal[
        "Student",
        "Working professional",
        "Freelancer / creator",
        "Business owner",
        "Homemaker / caregiver",
        "Other / prefer not to say",
    ]
    phone_os: Literal["Android", "iPhone", "Both / other"]
    phone_use: Literal["Occasionally", "A few hours a day", "Most of the day"]

    # Level 2 — The Friction Finder
    pain_points: list[str] = Field(min_length=1, max_length=3)
    pain_frequency: Literal[
        "Less than once a week",
        "1–3 times a week",
        "Almost every day",
        "Several times a day",
    ]
    workaround: Optional[str] = None

    # Level 3 — Try The Superpowers
    scenario_gallery: int = Field(ge=1, le=5)
    scenario_planner: int = Field(ge=1, le=5)
    scenario_docs: int = Field(ge=1, le=5)
    scenario_voice: int = Field(ge=1, le=5)
    scenario_expenses: int = Field(ge=1, le=5)

    # Level 4 — Build Your Loadout (exactly 3)
    top_features: list[str] = Field(min_length=3, max_length=3)

    # Level 5 — The Magic Wand
    magic_wand: Optional[str] = None
    last_incident: Optional[str] = None

    # Level 6 — The Trust Check
    processing_pref: Literal[
        "Only on my device",
        "Cloud is okay if secure and transparent",
        "A mix, with clear control",
        "Not sure / it depends",
    ]
    permission_concerns: list[str] = Field(default_factory=list, max_length=9)
    trust_control: Literal[
        "I approve every action",
        "I can see what the AI accessed and why",
        "I can inspect and delete its memory",
        "I can pause or disable it instantly",
        "Sensitive data never leaves my device",
    ]
    privacy_adoption: int = Field(ge=1, le=5)

    # Level 7 — Your Call
    beta_interest: Literal[
        "Yes, definitely",
        "Maybe — show me more first",
        "Not right now",
        "No, thanks",
    ]
    anything_else: Optional[str] = None

    @field_validator("pain_points")
    @classmethod
    def validate_pain_points(cls, values: list[str]) -> list[str]:
        unique = list(dict.fromkeys(values))
        invalid = [v for v in unique if v not in PAIN_POINTS]
        if invalid:
            raise ValueError(f"Invalid pain_points option(s): {invalid}")
        if PAIN_NONE_OPTION in unique and len(unique) > 1:
            raise ValueError(f"'{PAIN_NONE_OPTION}' cannot be combined with other frustrations")
        if not (1 <= len(unique) <= 3):
            raise ValueError("Choose between 1 and 3 recent frustrations")
        return unique

    @field_validator("top_features")
    @classmethod
    def validate_top_features(cls, values: list[str]) -> list[str]:
        unique = list(dict.fromkeys(values))
        invalid = [v for v in unique if v not in TOP_FEATURES]
        if invalid:
            raise ValueError(f"Invalid top_features option(s): {invalid}")
        if len(unique) != 3:
            raise ValueError("Choose exactly 3 distinct powers for your loadout")
        return unique

    @field_validator("permission_concerns")
    @classmethod
    def validate_permission_concerns(cls, values: list[str]) -> list[str]:
        unique = list(dict.fromkeys(values))
        invalid = [v for v in unique if v not in PERMISSION_CONCERNS]
        if invalid:
            raise ValueError(f"Invalid permission_concerns option(s): {invalid}")
        if PERMISSION_NONE_OPTION in unique and len(unique) > 1:
            raise ValueError(f"'{PERMISSION_NONE_OPTION}' cannot be combined with other permissions")
        return unique

    @field_validator("workaround")
    @classmethod
    def validate_workaround(cls, v: Optional[str]) -> Optional[str]:
        return clean_text(v, 500)

    @field_validator("last_incident")
    @classmethod
    def validate_last_incident(cls, v: Optional[str]) -> Optional[str]:
        return clean_text(v, 800)

    @field_validator("magic_wand", "anything_else")
    @classmethod
    def validate_long_text(cls, v: Optional[str]) -> Optional[str]:
        return clean_text(v, 1500)


class ResponseIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    respondent_id: str = Field(min_length=8, max_length=100)
    answers: SurveyAnswers
    survey_version: str = Field(default="v2", min_length=1, max_length=32)
    privacy_notice_version: str = Field(default="2026-12-v1", min_length=1, max_length=32)
    duration_seconds: Optional[int] = Field(default=None, ge=0, le=86400)
    utm: UTMAttribution = Field(default_factory=UTMAttribution)
    website: str = Field(default="", max_length=200)  # Honeypot anti-bot field

    @field_validator("respondent_id")
    @classmethod
    def validate_respondent_id(cls, v: str) -> str:
        v = v.strip()
        if not RESPONDENT_ID_RE.match(v):
            raise ValueError("Invalid anonymous respondent_id format")
        return v

    @model_validator(mode="after")
    def reject_honeypot(self) -> "ResponseIn":
        if self.website.strip():
            raise ValueError("Spam submission detected")
        return self


class BetaSignupIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    email: EmailStr
    consent: bool
    privacy_notice_version: str = Field(default="2026-12-v1", min_length=1, max_length=32)
    source: str = Field(default="direct", max_length=100)
    utm: UTMAttribution = Field(default_factory=UTMAttribution)
    website: str = Field(default="", max_length=200)  # Honeypot anti-bot field

    @field_validator("source")
    @classmethod
    def normalize_source(cls, v: str) -> str:
        return clean_utm_value(v, 100) or "direct"

    @model_validator(mode="after")
    def reject_honeypot(self) -> "BetaSignupIn":
        if self.website.strip():
            raise ValueError("Spam submission detected")
        return self


class AnalyticsEventIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    respondent_id: str = Field(min_length=8, max_length=100)
    event_name: Literal[
        "survey_started",
        "stage_viewed",
        "stage_completed",
        "survey_submitted",
        "beta_signup_submitted",
        "survey_error",
    ]
    survey_stage: Optional[int] = Field(default=None, ge=0, le=7)
    utm: UTMAttribution = Field(default_factory=UTMAttribution)
    metadata: dict[str, str | int | float | bool | None] = Field(default_factory=dict)

    @field_validator("respondent_id")
    @classmethod
    def validate_respondent_id(cls, v: str) -> str:
        v = v.strip()
        if not RESPONDENT_ID_RE.match(v):
            raise ValueError("Invalid anonymous respondent_id format")
        return v

    @field_validator("metadata")
    @classmethod
    def sanitize_metadata(
        cls, value: dict[str, str | int | float | bool | None]
    ) -> dict[str, str | int | float | bool | None]:
        sanitized: dict[str, str | int | float | bool | None] = {}
        for k, v in value.items():
            if k not in ALLOWED_METADATA_KEYS:
                continue
            if isinstance(v, str):
                sanitized[k] = CONTROL_CHARS_RE.sub("", v).strip()[:120]
            else:
                sanitized[k] = v
        return sanitized
