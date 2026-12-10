"""Analytics aggregation, funnel calculation, qualitative theme extraction, and MVP prioritization."""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from typing import Any, Optional

from backend.schemas import (
    BETA_INTEREST_OPTIONS,
    PAIN_FREQUENCIES,
    PAIN_POINTS,
    PERMISSION_CONCERNS,
    PHONE_OS_OPTIONS,
    PHONE_USE_OPTIONS,
    PROCESSING_PREFS,
    ROLES,
    TOP_FEATURES,
    TRUST_CONTROLS,
)

STAGE_NAMES = {
    1: "Level 1 · Your World",
    2: "Level 2 · The Friction Finder",
    3: "Level 3 · Try The Superpowers",
    4: "Level 4 · Build Your Loadout",
    5: "Level 5 · The Magic Wand",
    6: "Level 6 · The Trust Check",
    7: "Level 7 · Your Call",
}

SCENARIO_LABELS = {
    "scenario_gallery": "Photo & receipt search",
    "scenario_planner": "Daily planning & calendar",
    "scenario_docs": "Document search & summaries",
    "scenario_voice": "Voice-based phone actions",
    "scenario_expenses": "Local expense understanding",
}

PAIN_FREQUENCY_WEIGHTS = {
    "Less than once a week": 25.0,
    "1–3 times a week": 50.0,
    "Almost every day": 75.0,
    "Several times a day": 100.0,
}

BETA_INTEREST_WEIGHTS = {
    "Yes, definitely": 100.0,
    "Maybe — show me more first": 60.0,
    "Not right now": 25.0,
    "No, thanks": 0.0,
}

# Transparent engineering assumptions & mappings for the MVP Prioritization Engine.
# Implementation Feasibility reflects on-device mobile complexity (0-100, editable in dashboard).
FEATURE_PRIORITIZATION_SPEC: dict[str, dict[str, Any]] = {
    "Smart photo & file finder": {
        "pain_point": "I can't find a photo, file or note when I need it",
        "scenario_key": "scenario_gallery",
        "default_feasibility": 75.0,
        "feasibility_note": "On-device CLIP/OCR indexing is proven on mid-range smartphones with modest storage overhead.",
        "required_permissions": ["Photos and files"],
    },
    "Daily planner, reminders & calendar help": {
        "pain_point": "I forget tasks, follow-ups or important dates",
        "scenario_key": "scenario_planner",
        "default_feasibility": 85.0,
        "feasibility_note": "Structured local calendar/task APIs + lightweight on-device LLM summarization.",
        "required_permissions": ["Calendar and reminders"],
    },
    "Private document search & summaries": {
        "pain_point": "I struggle to find or understand information in documents",
        "scenario_key": "scenario_docs",
        "default_feasibility": 80.0,
        "feasibility_note": "Local PDF/text extraction + compact embedding index + small quantized summarizer.",
        "required_permissions": ["Photos and files"],
    },
    "Voice assistant for phone tasks": {
        "pain_point": "I repeat the same small actions again and again",
        "scenario_key": "scenario_voice",
        "default_feasibility": 60.0,
        "feasibility_note": "Requires low-latency on-device ASR (e.g. Whisper tiny/small) plus OS action intents.",
        "required_permissions": ["Microphone"],
    },
    "Personal expense and bill tracker": {
        "pain_point": "I lose track of spending, bills or subscriptions",
        "scenario_key": "scenario_expenses",
        "default_feasibility": 70.0,
        "feasibility_note": "Feasible via user-added receipts/CSV/manual entries; automatic SMS/bank parsing has strict OS & trust constraints.",
        "required_permissions": ["Financial information", "Messages and notifications"],
    },
    "Personal memory for things I choose to save": {
        "pain_point": "I can't find a photo, file or note when I need it",
        "scenario_key": None,
        "default_feasibility": 82.0,
        "feasibility_note": "User-curated local vector/FTS vault with explicit inspect & delete controls.",
        "required_permissions": ["Photos and files"],
    },
    "Automate repetitive phone workflows": {
        "pain_point": "I keep switching between apps to finish one task",
        "scenario_key": None,
        "default_feasibility": 45.0,
        "feasibility_note": "Cross-app automation faces heavy iOS sandboxing and Android accessibility permission hurdles.",
        "required_permissions": ["Messages and notifications", "Contacts"],
    },
    "Camera-based visual understanding": {
        "pain_point": "I struggle to find or understand information in documents",
        "scenario_key": None,
        "default_feasibility": 55.0,
        "feasibility_note": "On-device vision-language models require newer NPUs and substantial RAM/battery.",
        "required_permissions": ["Camera"],
    },
    "Privacy controls and on-device AI": {
        "pain_point": "My notifications, messages or information feel scattered",
        "scenario_key": None,
        "default_feasibility": 90.0,
        "feasibility_note": "Foundational permission dashboard, audit log, and memory kill-switch (core trust enabler).",
        "required_permissions": [],
    },
}

QUALITATIVE_THEMES: dict[str, tuple[str, ...]] = {
    "Search, photos & files": ("photo", "gallery", "screenshot", "receipt", "file", "find", "search", "note"),
    "Planning, tasks & reminders": ("plan", "remind", "calendar", "schedule", "task", "follow-up", "alarm", "morning", "meeting"),
    "Documents & PDFs": ("document", "pdf", "summary", "summarize", "contract", "bill", "form", "read", "invoice"),
    "Expenses & finances": ("expense", "spend", "money", "budget", "subscription", "upi", "bank", "finance", "track"),
    "Voice & hands-free": ("voice", "speak", "talk", "hands-free", "dictate", "call"),
    "Workflow automation": ("automate", "app", "switch", "repeat", "workflow", "shortcut", "routine"),
    "Messages & notifications": ("message", "whatsapp", "email", "notification", "reply", "chat", "spam", "inbox"),
    "Privacy & offline control": ("privacy", "offline", "local", "cloud", "data", "permission", "safe", "secure", "trust"),
}


def _parse_iso_date(iso_str: str) -> date:
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc).date()


def _norm_source(source: Optional[str]) -> str:
    return (source or "direct").strip().lower() or "direct"


def _pct(count: int, total: int) -> float:
    return round((count / total) * 100.0, 1) if total > 0 else 0.0


def _distribution(counts: Counter, total: int, ordered_labels: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    if ordered_labels:
        for lbl in ordered_labels:
            c = counts.get(lbl, 0)
            items.append({"label": lbl, "count": c, "pct": _pct(c, total)})
            seen.add(lbl)
    for lbl, c in counts.most_common():
        if lbl not in seen:
            items.append({"label": lbl, "count": c, "pct": _pct(c, total)})
    return items


def _safe_float_list(values: list[Any]) -> list[float]:
    out: list[float] = []
    for v in values:
        if v is None or v == "":
            continue
        try:
            out.append(float(v))
        except (TypeError, ValueError):
            continue
    return out


def build_admin_summary(
    *,
    responses: list[dict[str, Any]],
    events: list[dict[str, Any]],
    beta_meta: list[dict[str, Any]],
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    role: Optional[str] = None,
    phone_os: Optional[str] = None,
    utm_source: Optional[str] = None,
) -> dict[str, Any]:
    # Collect filter options from unfiltered data
    all_dates = [_parse_iso_date(r["submitted_at"]) for r in responses]
    all_sources = sorted(
        {_norm_source(r.get("utm_source")) for r in responses}
        | {_norm_source(e.get("utm_source")) for e in events}
        | {_norm_source(b.get("source")) for b in beta_meta}
    )
    filter_options = {
        "roles": list(ROLES),
        "phone_os": list(PHONE_OS_OPTIONS),
        "utm_sources": all_sources,
        "min_date": min(all_dates).isoformat() if all_dates else None,
        "max_date": max(all_dates).isoformat() if all_dates else None,
    }

    # Filter responses
    filtered_responses: list[dict[str, Any]] = []
    for r in responses:
        d = _parse_iso_date(r["submitted_at"])
        if start_date and d < start_date:
            continue
        if end_date and d > end_date:
            continue
        ans = r["answers"]
        if role and ans.get("role") != role:
            continue
        if phone_os and ans.get("phone_os") != phone_os:
            continue
        if utm_source and _norm_source(r.get("utm_source")) != utm_source.strip().lower():
            continue
        filtered_responses.append(r)

    # Filter events (by date & utm_source; note stage events prior to completion lack role/os)
    filtered_events: list[dict[str, Any]] = []
    for e in events:
        d = _parse_iso_date(e["event_timestamp"])
        if start_date and d < start_date:
            continue
        if end_date and d > end_date:
            continue
        if utm_source and _norm_source(e.get("utm_source")) != utm_source.strip().lower():
            continue
        filtered_events.append(e)

    # Filter beta metadata (by date & source)
    filtered_beta: list[dict[str, Any]] = []
    for b in beta_meta:
        d = _parse_iso_date(b["created_at"])
        if start_date and d < start_date:
            continue
        if end_date and d > end_date:
            continue
        if utm_source and _norm_source(b.get("source")) != utm_source.strip().lower():
            continue
        filtered_beta.append(b)

    n_responses = len(filtered_responses)
    n_beta = len(filtered_beta)

    # --- A. Campaign Overview & Stage Funnel ---
    started_ids = {e["respondent_id"] for e in filtered_events if e["event_name"] == "survey_started"}
    submitted_event_ids = {e["respondent_id"] for e in filtered_events if e["event_name"] == "survey_submitted"}
    response_ids = {r["respondent_id"] for r in filtered_responses}
    # If responses arrived directly via API without a browser start event, ensure starts >= completions when unfiltered by role/OS
    demographic_filter_active = bool(role or phone_os)
    total_starts = len(started_ids) if demographic_filter_active else len(started_ids | response_ids)

    stage_viewed_sets: dict[int, set[str]] = {s: set() for s in range(1, 8)}
    stage_completed_sets: dict[int, set[str]] = {s: set() for s in range(1, 8)}
    for e in filtered_events:
        st = e.get("survey_stage")
        if st in stage_viewed_sets:
            if e["event_name"] == "stage_viewed":
                stage_viewed_sets[st].add(e["respondent_id"])
            elif e["event_name"] == "stage_completed":
                stage_completed_sets[st].add(e["respondent_id"])

    stage_funnel: list[dict[str, Any]] = []
    for st in range(1, 8):
        viewed = len(stage_viewed_sets[st])
        completed = len(stage_completed_sets[st])
        drop_off = max(0, viewed - completed)
        stage_funnel.append(
            {
                "stage": st,
                "name": STAGE_NAMES[st],
                "viewed": viewed,
                "completed": completed,
                "drop_off_count": drop_off,
                "drop_off_pct": _pct(drop_off, viewed),
                "completion_from_start_pct": _pct(completed, total_starts),
            }
        )

    durations = [
        r["duration_seconds"]
        for r in filtered_responses
        if isinstance(r.get("duration_seconds"), (int, float)) and r["duration_seconds"] >= 0
    ]
    avg_duration = round(sum(durations) / len(durations), 1) if durations else None
    median_duration = round(float(statistics.median(durations)), 1) if durations else None

    overview = {
        "total_starts": total_starts,
        "completed_responses": n_responses,
        "completion_rate_pct": _pct(n_responses, total_starts) if not demographic_filter_active else None,
        "completion_rate_note": (
            "Funnel completion rate is calculated across all starts (demographic filters apply to completed responses only)."
            if demographic_filter_active
            else None
        ),
        "avg_duration_seconds": avg_duration,
        "median_duration_seconds": median_duration,
        "duration_sample_size": len(durations),
        "beta_signups": n_beta,
        "beta_conversion_pct": _pct(n_beta, n_responses),
        "error_events": sum(1 for e in filtered_events if e["event_name"] == "survey_error"),
        "stage_funnel": stage_funnel,
    }

    # --- B. Demographics ---
    role_counts = Counter(r["answers"].get("role") for r in filtered_responses if r["answers"].get("role"))
    os_counts = Counter(r["answers"].get("phone_os") for r in filtered_responses if r["answers"].get("phone_os"))
    use_counts = Counter(r["answers"].get("phone_use") for r in filtered_responses if r["answers"].get("phone_use"))
    demographics = {
        "sample_size": n_responses,
        "roles": _distribution(role_counts, n_responses, ROLES),
        "phone_os": _distribution(os_counts, n_responses, PHONE_OS_OPTIONS),
        "phone_use": _distribution(use_counts, n_responses, PHONE_USE_OPTIONS),
    }

    # --- C. Problem Discovery ---
    pain_counts: Counter = Counter()
    pain_by_role: dict[str, Counter] = defaultdict(Counter)
    freq_counts: Counter = Counter()
    workarounds: list[dict[str, Any]] = []

    for r in filtered_responses:
        ans = r["answers"]
        r_role = ans.get("role", "Unknown")
        for p in ans.get("pain_points") or []:
            pain_counts[p] += 1
            pain_by_role[r_role][p] += 1
        if ans.get("pain_frequency"):
            freq_counts[ans["pain_frequency"]] += 1
        if ans.get("workaround"):
            workarounds.append(
                {
                    "role": r_role,
                    "phone_os": ans.get("phone_os", ""),
                    "pain_frequency": ans.get("pain_frequency", ""),
                    "workaround": ans["workaround"],
                    "submitted_date": _parse_iso_date(r["submitted_at"]).isoformat(),
                }
            )

    problem_discovery = {
        "sample_size": n_responses,
        "pain_points": _distribution(pain_counts, n_responses, PAIN_POINTS),
        "pain_frequency": _distribution(freq_counts, n_responses, PAIN_FREQUENCIES),
        "pain_by_role": {
            r_role: {
                "sample_size": role_counts[r_role],
                "items": _distribution(cnt, role_counts[r_role]),
            }
            for r_role, cnt in pain_by_role.items()
        },
        "workarounds": workarounds[:100],
    }

    # --- D. Feature Demand ---
    feature_counts: Counter = Counter()
    feature_by_role: dict[str, Counter] = defaultdict(Counter)
    feature_high_pain_counts: Counter = Counter()

    for r in filtered_responses:
        ans = r["answers"]
        r_role = ans.get("role", "Unknown")
        is_high_pain = ans.get("pain_frequency") in {"Almost every day", "Several times a day"}
        for feat in ans.get("top_features") or []:
            feature_counts[feat] += 1
            feature_by_role[r_role][feat] += 1
            if is_high_pain:
                feature_high_pain_counts[feat] += 1

    scenario_stats: dict[str, dict[str, Any]] = {}
    for key, label in SCENARIO_LABELS.items():
        vals = _safe_float_list([r["answers"].get(key) for r in filtered_responses])
        dist = Counter(int(v) for v in vals)
        scenario_stats[key] = {
            "label": label,
            "mean": round(sum(vals) / len(vals), 2) if vals else None,
            "median": round(float(statistics.median(vals)), 2) if vals else None,
            "sample_size": len(vals),
            "distribution": {str(i): dist.get(i, 0) for i in range(1, 6)},
        }

    feature_vs_pain: list[dict[str, Any]] = []
    for feat in TOP_FEATURES:
        sel_count = feature_counts.get(feat, 0)
        spec = FEATURE_PRIORITIZATION_SPEC[feat]
        mapped_pain = spec["pain_point"]
        pain_respondents = [
            r for r in filtered_responses if mapped_pain in (r["answers"].get("pain_points") or [])
        ]
        daily_pain_count = sum(
            1
            for r in pain_respondents
            if r["answers"].get("pain_frequency") in {"Almost every day", "Several times a day"}
        )
        feature_vs_pain.append(
            {
                "feature": feat,
                "top3_selections": sel_count,
                "top3_pct": _pct(sel_count, n_responses),
                "high_freq_selector_pct": _pct(feature_high_pain_counts.get(feat, 0), sel_count),
                "mapped_pain_point": mapped_pain,
                "mapped_pain_mentions": len(pain_respondents),
                "mapped_pain_daily_pct": _pct(daily_pain_count, len(pain_respondents)),
            }
        )

    feature_demand = {
        "sample_size": n_responses,
        "top_features": sorted(
            _distribution(feature_counts, n_responses, TOP_FEATURES),
            key=lambda x: x["count"],
            reverse=True,
        ),
        "top_features_by_role": {
            r_role: {
                "sample_size": role_counts[r_role],
                "items": sorted(_distribution(cnt, role_counts[r_role]), key=lambda x: x["count"], reverse=True),
            }
            for r_role, cnt in feature_by_role.items()
        },
        "scenarios": scenario_stats,
        "feature_vs_pain": sorted(feature_vs_pain, key=lambda x: x["top3_selections"], reverse=True),
    }

    # --- E. Privacy & Trust ---
    proc_counts = Counter(
        r["answers"].get("processing_pref") for r in filtered_responses if r["answers"].get("processing_pref")
    )
    perm_counts: Counter = Counter()
    for r in filtered_responses:
        for perm in r["answers"].get("permission_concerns") or []:
            perm_counts[perm] += 1
    control_counts = Counter(
        r["answers"].get("trust_control") for r in filtered_responses if r["answers"].get("trust_control")
    )
    pa_vals = _safe_float_list([r["answers"].get("privacy_adoption") for r in filtered_responses])
    pa_dist = Counter(int(v) for v in pa_vals)
    on_device_only_count = proc_counts.get("Only on my device", 0)

    privacy_trust = {
        "sample_size": n_responses,
        "processing_pref": _distribution(proc_counts, n_responses, PROCESSING_PREFS),
        "on_device_only_pct": _pct(on_device_only_count, n_responses),
        "permission_concerns": sorted(
            _distribution(perm_counts, n_responses, PERMISSION_CONCERNS),
            key=lambda x: x["count"],
            reverse=True,
        ),
        "trust_control": sorted(
            _distribution(control_counts, n_responses, TRUST_CONTROLS),
            key=lambda x: x["count"],
            reverse=True,
        ),
        "privacy_adoption": {
            "mean": round(sum(pa_vals) / len(pa_vals), 2) if pa_vals else None,
            "median": round(float(statistics.median(pa_vals)), 2) if pa_vals else None,
            "sample_size": len(pa_vals),
            "distribution": {str(i): pa_dist.get(i, 0) for i in range(1, 6)},
        },
    }

    # --- F. Prototype Interest ---
    interest_counts = Counter(
        r["answers"].get("beta_interest") for r in filtered_responses if r["answers"].get("beta_interest")
    )
    prototype_interest = {
        "sample_size": n_responses,
        "beta_interest": _distribution(interest_counts, n_responses, BETA_INTEREST_OPTIONS),
        "beta_signups": n_beta,
        "beta_conversion_pct": _pct(n_beta, n_responses),
    }

    # --- G. Campaign Performance (by utm_source) ---
    starts_by_src: dict[str, set[str]] = defaultdict(set)
    for e in filtered_events:
        if e["event_name"] == "survey_started":
            starts_by_src[_norm_source(e.get("utm_source"))].add(e["respondent_id"])

    comp_by_src: dict[str, set[str]] = defaultdict(set)
    for r in filtered_responses:
        src = _norm_source(r.get("utm_source"))
        comp_by_src[src].add(r["respondent_id"])
        if not demographic_filter_active:
            starts_by_src[src].add(r["respondent_id"])

    beta_by_src: Counter = Counter(_norm_source(b.get("source")) for b in filtered_beta)

    campaign_sources = sorted(set(starts_by_src.keys()) | set(comp_by_src.keys()) | set(beta_by_src.keys()))
    campaign_performance: list[dict[str, Any]] = []
    for src in campaign_sources:
        st_count = len(starts_by_src[src])
        co_count = len(comp_by_src[src])
        be_count = beta_by_src[src]
        drop_count = max(0, st_count - co_count)
        campaign_performance.append(
            {
                "source": src,
                "starts": st_count,
                "completions": co_count,
                "completion_rate_pct": _pct(co_count, st_count),
                "drop_off_pct": _pct(drop_count, st_count),
                "beta_signups": be_count,
                "beta_conversion_pct": _pct(be_count, co_count),
            }
        )
    campaign_performance.sort(key=lambda x: (x["completions"], x["starts"]), reverse=True)

    # --- H. Qualitative Feedback ---
    qualitative_entries: list[dict[str, Any]] = []
    theme_hits: dict[str, list[str]] = {t: [] for t in QUALITATIVE_THEMES}

    for r in filtered_responses:
        ans = r["answers"]
        mw = ans.get("magic_wand")
        li = ans.get("last_incident")
        ae = ans.get("anything_else")
        if mw or li or ae:
            qualitative_entries.append(
                {
                    "submitted_date": _parse_iso_date(r["submitted_at"]).isoformat(),
                    "role": ans.get("role", ""),
                    "phone_os": ans.get("phone_os", ""),
                    "utm_source": _norm_source(r.get("utm_source")),
                    "magic_wand": mw or "",
                    "last_incident": li or "",
                    "anything_else": ae or "",
                }
            )
            combined_lower = f"{mw or ''} {li or ''} {ae or ''}".lower()
            for theme, keywords in QUALITATIVE_THEMES.items():
                if any(kw in combined_lower for kw in keywords):
                    quote = (mw or li or ae or "").strip()
                    if quote:
                        theme_hits[theme].append(quote[:220])

    themes_summary = sorted(
        [
            {
                "theme": theme,
                "mentions": len(quotes),
                "sample_quotes": quotes[:3],
            }
            for theme, quotes in theme_hits.items()
            if quotes
        ],
        key=lambda x: x["mentions"],
        reverse=True,
    )

    qualitative_feedback = {
        "total_with_text": len(qualitative_entries),
        "magic_wand_count": sum(1 for e in qualitative_entries if e["magic_wand"]),
        "last_incident_count": sum(1 for e in qualitative_entries if e["last_incident"]),
        "anything_else_count": sum(1 for e in qualitative_entries if e["anything_else"]),
        "themes": themes_summary,
        "entries": qualitative_entries[:150],
    }

    # --- MVP Prioritization Engine ---
    # Heuristic:
    # Priority Score = 0.25 * Feature Priority
    #                + 0.20 * Problem Frequency
    #                + 0.20 * Scenario Usefulness
    #                + 0.15 * Adoption Intent
    #                + 0.20 * Implementation Feasibility
    # Privacy acceptance is reported as a SEPARATE constraint gate, never averaged into the score.
    all_scenario_means = [
        s["mean"] for s in scenario_stats.values() if s["mean"] is not None
    ]
    overall_scenario_norm = (
        round(((sum(all_scenario_means) / len(all_scenario_means)) - 1.0) / 4.0 * 100.0, 1)
        if all_scenario_means
        else 50.0
    )

    all_freq_weights = [
        PAIN_FREQUENCY_WEIGHTS[r["answers"]["pain_frequency"]]
        for r in filtered_responses
        if r["answers"].get("pain_frequency") in PAIN_FREQUENCY_WEIGHTS
    ]
    overall_freq_score = round(sum(all_freq_weights) / len(all_freq_weights), 1) if all_freq_weights else 0.0

    def _adoption_intent_for(rows: list[dict[str, Any]]) -> float:
        if not rows:
            return 0.0
        scores: list[float] = []
        for r in rows:
            ans = r["answers"]
            pa = ans.get("privacy_adoption")
            bi = ans.get("beta_interest")
            pa_norm = ((float(pa) - 1.0) / 4.0 * 100.0) if pa is not None else 50.0
            bi_norm = BETA_INTEREST_WEIGHTS.get(bi, 50.0)
            scores.append(0.5 * pa_norm + 0.5 * bi_norm)
        return round(sum(scores) / len(scores), 1)

    overall_adoption_score = _adoption_intent_for(filtered_responses)

    mvp_items: list[dict[str, Any]] = []
    for feat in TOP_FEATURES:
        spec = FEATURE_PRIORITIZATION_SPEC[feat]
        sel_rows = [r for r in filtered_responses if feat in (r["answers"].get("top_features") or [])]
        sel_count = len(sel_rows)

        # 1. Feature Priority (0-100): % of respondents equipping this feature in Top 3
        fp_score = _pct(sel_count, n_responses)

        # 2. Problem Frequency (0-100): weighted frequency among respondents who reported the mapped pain
        mapped_pain = spec["pain_point"]
        pain_rows = [r for r in filtered_responses if mapped_pain in (r["answers"].get("pain_points") or [])]
        if pain_rows:
            pf_vals = [
                PAIN_FREQUENCY_WEIGHTS[r["answers"]["pain_frequency"]]
                for r in pain_rows
                if r["answers"].get("pain_frequency") in PAIN_FREQUENCY_WEIGHTS
            ]
            pf_score = round(sum(pf_vals) / len(pf_vals), 1) if pf_vals else overall_freq_score
            pf_source = "Observed (mapped pain respondents)"
        else:
            pf_score = overall_freq_score if n_responses > 0 else 0.0
            pf_source = "Fallback (no respondents selected mapped pain yet)"

        # 3. Scenario Usefulness (0-100): (mean - 1) / 4 * 100
        sc_key = spec["scenario_key"]
        if sc_key and scenario_stats[sc_key]["mean"] is not None:
            su_score = round(((scenario_stats[sc_key]["mean"] - 1.0) / 4.0) * 100.0, 1)
            su_measured = True
            su_n = scenario_stats[sc_key]["sample_size"]
            su_source = f"Observed (Level 3: {scenario_stats[sc_key]['label']})"
        else:
            su_score = overall_scenario_norm if n_responses > 0 else 50.0
            su_measured = False
            su_n = 0
            su_source = "Assumption (no dedicated Level 3 scenario; baseline average used)"

        # 4. Adoption Intent (0-100): average of privacy_adoption & beta_interest among feature selectors
        if sel_rows:
            ai_score = _adoption_intent_for(sel_rows)
            ai_n = len(sel_rows)
            ai_source = "Observed (respondents who selected this feature)"
        else:
            ai_score = overall_adoption_score
            ai_n = n_responses
            ai_source = "Fallback (overall respondent average)"

        # 5. Implementation Feasibility (0-100): documented engineering assumption
        if_score = float(spec["default_feasibility"])

        priority_score = round(
            0.25 * fp_score
            + 0.20 * pf_score
            + 0.20 * su_score
            + 0.15 * ai_score
            + 0.20 * if_score,
            1,
        )

        # Separate Privacy Constraint Gate (NOT compensated by high priority score)
        req_perms = spec["required_permissions"]
        if req_perms and n_responses > 0:
            concerned_count = sum(
                1
                for r in filtered_responses
                if any(p in (r["answers"].get("permission_concerns") or []) for p in req_perms)
            )
            perm_concern_pct = _pct(concerned_count, n_responses)
        else:
            concerned_count = 0
            perm_concern_pct = 0.0

        on_device_pct = _pct(on_device_only_count, n_responses)
        if not req_perms:
            gate_level = "Trust Enabler (Low Risk)"
            gate_guidance = "Reduces permission anxiety; prioritize alongside any MVP capability."
        elif perm_concern_pct >= 50.0 or on_device_pct >= 50.0:
            gate_level = "Strict On-Device & Explicit Opt-In Gate"
            gate_guidance = (
                "High privacy sensitivity: must execute locally on-device with transparent audit logs "
                "and instant disable switch before launch."
            )
        elif perm_concern_pct >= 25.0:
            gate_level = "Explicit Consent & Scoped Access Gate"
            gate_guidance = "Require just-in-time scoped permissions and user-inspectable memory."
        else:
            gate_level = "Standard Transparent Permission Gate"
            gate_guidance = "Explain why permission is requested and allow full revocation."

        mvp_items.append(
            {
                "feature": feat,
                "priority_score": priority_score,
                "feature_priority_score": fp_score,
                "feature_selections": sel_count,
                "problem_frequency_score": pf_score,
                "problem_sample_size": len(pain_rows),
                "problem_source": pf_source,
                "mapped_pain_point": mapped_pain,
                "scenario_usefulness_score": su_score,
                "scenario_measured": su_measured,
                "scenario_sample_size": su_n,
                "scenario_source": su_source,
                "adoption_intent_score": ai_score,
                "adoption_sample_size": ai_n,
                "adoption_source": ai_source,
                "implementation_feasibility_score": if_score,
                "feasibility_note": spec["feasibility_note"],
                "privacy_constraint": {
                    "required_permissions": req_perms,
                    "concerned_respondents": concerned_count,
                    "permission_concern_pct": perm_concern_pct,
                    "on_device_only_pct": on_device_pct,
                    "gate_level": gate_level,
                    "guidance": gate_guidance,
                },
            }
        )

    mvp_items.sort(key=lambda x: x["priority_score"], reverse=True)

    # Sample-size warnings
    warnings: list[str] = []
    if n_responses == 0:
        warnings.append("No completed responses match the current filters yet.")
    elif n_responses < 10:
        warnings.append(
            f"Very small sample size (n = {n_responses}). Treat percentages and rankings strictly as early directional signals, not market proof."
        )
    elif n_responses < 30:
        warnings.append(
            f"Small sample size (n = {n_responses}). Segment breakdowns below n = 10 have wide uncertainty; continue recruiting before finalizing MVP scope."
        )
    if demographic_filter_active:
        warnings.append(
            "Demographic filter active: campaign overview starts/drop-off reflect all visitors matching the date/source filter because abandoned sessions have no completed demographic profile."
        )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "applied_filters": {
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
            "role": role,
            "phone_os": phone_os,
            "utm_source": utm_source,
        },
        "filter_options": filter_options,
        "sample_warnings": warnings,
        "overview": overview,
        "demographics": demographics,
        "problem_discovery": problem_discovery,
        "feature_demand": feature_demand,
        "privacy_trust": privacy_trust,
        "prototype_interest": prototype_interest,
        "campaign_performance": campaign_performance,
        "qualitative_feedback": qualitative_feedback,
        "mvp_prioritization": {
            "formula": (
                "Priority Score = 0.25*Feature Priority + 0.20*Problem Frequency + "
                "0.20*Scenario Usefulness + 0.15*Adoption Intent + 0.20*Implementation Feasibility"
            ),
            "normalization_notes": {
                "Feature Priority (25%)": "Observed % of respondents who included the feature in their Top 3 loadout (0–100).",
                "Problem Frequency (20%)": "Observed weighted pain frequency (Less than weekly=25, 1–3x/wk=50, Almost daily=75, Several/day=100) among respondents reporting the mapped pain point.",
                "Scenario Usefulness (20%)": "Observed Level 3 rating mapped linearly from 1–5 to 0–100 via (mean - 1) / 4 * 100. Features without a dedicated Level 3 scenario use the overall scenario average and are explicitly flagged as assumptions.",
                "Adoption Intent (15%)": "Observed 50/50 blend of normalized Level 6 privacy_adoption (0–100) and Level 7 beta_interest (Yes=100, Maybe=60, Not now=25, No=0) among respondents who selected the feature.",
                "Implementation Feasibility (20%)": "Documented engineering assumption (0–100) for offline smartphone execution; adjustable in the dashboard.",
                "Privacy Constraint (Separate Gate)": "Evaluated independently from Priority Score. High demand never overrides high permission sensitivity or on-device requirements.",
            },
            "items": mvp_items,
        },
    }
