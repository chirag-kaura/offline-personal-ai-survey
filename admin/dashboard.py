"""Private Founder Analytics & MVP Prioritization Dashboard (Streamlit).

Connects exclusively to the token-protected FastAPI admin endpoints.
Never displays beta email addresses in general analytics views.
"""

from __future__ import annotations

import os
from datetime import date
from typing import Any, Optional

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

st.set_page_config(
    page_title="Personal AI — Research Control Room",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _get_default_api_url() -> str:
    env_url = os.getenv("API_BASE_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")
    try:
        secret_url = str(st.secrets.get("API_BASE_URL", "")).strip()
        if secret_url:
            return secret_url.rstrip("/")
    except Exception:
        pass
    return "http://localhost:8000"


def _get_default_survey_url() -> str:
    env_url = os.getenv("SURVEY_PUBLIC_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")
    try:
        secret_url = str(st.secrets.get("SURVEY_PUBLIC_URL", "")).strip()
        if secret_url:
            return secret_url.rstrip("/")
    except Exception:
        pass
    return "https://your-survey-site.netlify.app"


def _fetch_summary(api_url: str, token: str, params: dict[str, str]) -> dict[str, Any]:
    resp = requests.get(
        f"{api_url.rstrip('/')}/api/admin/summary",
        headers={"X-Admin-Token": token},
        params=params,
        timeout=30,
    )
    if resp.status_code == 401:
        raise PermissionError("Unauthorized: verify your ADMIN_TOKEN.")
    resp.raise_for_status()
    return resp.json()


def _fetch_csv(api_url: str, token: str, params: dict[str, str]) -> bytes:
    resp = requests.get(
        f"{api_url.rstrip('/')}/api/admin/export/responses.csv",
        headers={"X-Admin-Token": token},
        params=params,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.content


def _fetch_beta_signups(api_url: str, token: str, params: dict[str, str]) -> dict[str, Any]:
    beta_params = {k: v for k, v in params.items() if k in {"start_date", "end_date", "utm_source"}}
    resp = requests.get(
        f"{api_url.rstrip('/')}/api/admin/beta-signups",
        headers={"X-Admin-Token": token},
        params=beta_params,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def _fetch_beta_csv(api_url: str, token: str, params: dict[str, str]) -> bytes:
    beta_params = {k: v for k, v in params.items() if k in {"start_date", "end_date", "utm_source"}}
    resp = requests.get(
        f"{api_url.rstrip('/')}/api/admin/export/beta-signups.csv",
        headers={"X-Admin-Token": token},
        params=beta_params,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.content


def _delete_beta_email(api_url: str, token: str, email: str) -> dict[str, Any]:
    resp = requests.delete(
        f"{api_url.rstrip('/')}/api/admin/beta-signups",
        headers={"X-Admin-Token": token},
        params={"email": email},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def _fmt_duration(seconds: Optional[float]) -> str:
    if seconds is None:
        return "—"
    sec = int(round(seconds))
    mins, rem = divmod(sec, 60)
    return f"{mins}m {rem:02d}s" if mins else f"{rem}s"


def _dist_df(items: list[dict[str, Any]], label_col: str) -> pd.DataFrame:
    if not items:
        return pd.DataFrame(columns=[label_col, "Responses (n)", "Share (%)"])
    return pd.DataFrame(
        [
            {
                label_col: x["label"],
                "Responses (n)": x["count"],
                "Share (%)": x["pct"],
            }
            for x in items
        ]
    )


# --- Authentication Gate ---
st.title("📊 Offline Personal AI — Research Control Room")
st.caption(
    "Private founder analytics dashboard. Observed convenience-sample survey responses guide hypothesis "
    "validation and do not constitute statistical proof of market demand."
)

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False
if "api_url" not in st.session_state:
    st.session_state.api_url = _get_default_api_url()
if "admin_token" not in st.session_state:
    st.session_state.admin_token = ""

if not st.session_state.authenticated:
    st.info("Sign in with the private backend API URL and your `ADMIN_TOKEN` to access research analytics.")
    with st.form("admin_login"):
        api_input = st.text_input("Backend API Base URL", value=st.session_state.api_url)
        token_input = st.text_input("Admin Token", type="password", placeholder="Enter server ADMIN_TOKEN")
        submitted = st.form_submit_button("Unlock Dashboard", type="primary")
        if submitted:
            if not token_input.strip():
                st.error("Please enter your ADMIN_TOKEN.")
            else:
                try:
                    data = _fetch_summary(api_input.strip(), token_input.strip(), {})
                    st.session_state.api_url = api_input.strip().rstrip("/")
                    st.session_state.admin_token = token_input.strip()
                    st.session_state.authenticated = True
                    st.session_state.initial_summary = data
                    st.rerun()
                except PermissionError as exc:
                    st.error(str(exc))
                except Exception as exc:
                    st.error(f"Could not connect to API: {exc}")
    st.stop()


# --- Authenticated Sidebar & Filters ---
api_url: str = st.session_state.api_url
admin_token: str = st.session_state.admin_token

with st.sidebar:
    st.header("Controls & Filters")
    st.caption(f"Connected API: `{api_url}`")
    col_r, col_l = st.columns(2)
    if col_r.button("🔄 Refresh", use_container_width=True):
        st.session_state.pop("initial_summary", None)
        st.rerun()
    if col_l.button("🔒 Lock", use_container_width=True):
        st.session_state.authenticated = False
        st.session_state.admin_token = ""
        st.session_state.pop("initial_summary", None)
        st.rerun()

    st.divider()

    # Load base options first
    try:
        base_data = st.session_state.get("initial_summary") or _fetch_summary(api_url, admin_token, {})
        st.session_state.initial_summary = base_data
    except Exception as exc:
        st.error(f"Failed loading analytics: {exc}")
        st.stop()

    opts = base_data["filter_options"]
    use_date_filter = st.checkbox("Filter by date range", value=False)
    start_date_val: Optional[date] = None
    end_date_val: Optional[date] = None
    if use_date_filter:
        default_start = date.fromisoformat(opts["min_date"]) if opts.get("min_date") else date.today()
        default_end = date.fromisoformat(opts["max_date"]) if opts.get("max_date") else date.today()
        date_range = st.date_input("Submission date range (UTC)", value=(default_start, default_end))
        if isinstance(date_range, tuple) and len(date_range) == 2:
            start_date_val, end_date_val = date_range
        elif isinstance(date_range, date):
            start_date_val = end_date_val = date_range

    selected_role = st.selectbox("User category", options=["All"] + opts["roles"])
    selected_os = st.selectbox("Operating system", options=["All"] + opts["phone_os"])
    selected_source = st.selectbox("Campaign source (UTM)", options=["All"] + opts["utm_sources"])

    query_params: dict[str, str] = {}
    if start_date_val:
        query_params["start_date"] = start_date_val.isoformat()
    if end_date_val:
        query_params["end_date"] = end_date_val.isoformat()
    if selected_role != "All":
        query_params["role"] = selected_role
    if selected_os != "All":
        query_params["phone_os"] = selected_os
    if selected_source != "All":
        query_params["utm_source"] = selected_source

    st.divider()
    st.subheader("Authorized CSV Export")
    st.caption("Exports anonymized survey answers matching active filters. Beta emails are never included.")
    try:
        csv_bytes = _fetch_csv(api_url, admin_token, query_params)
        st.download_button(
            label="⬇️ Download Anonymized CSV",
            data=csv_bytes,
            file_name="offline_ai_survey_anonymized.csv",
            mime="text/csv",
            use_container_width=True,
        )
    except Exception as exc:
        st.warning(f"CSV export unavailable: {exc}")


# Fetch filtered summary
try:
    summary = _fetch_summary(api_url, admin_token, query_params) if query_params else base_data
except Exception as exc:
    st.error(f"Error applying filters: {exc}")
    st.stop()

# Sample-size warnings
for warn in summary.get("sample_warnings", []):
    st.warning(f"⚠️ **Interpretation Guardrail:** {warn}")

ov = summary["overview"]
demo = summary["demographics"]
prob = summary["problem_discovery"]
feat = summary["feature_demand"]
priv = summary["privacy_trust"]
proto = summary["prototype_interest"]
camp = summary["campaign_performance"]
qual = summary["qualitative_feedback"]
mvp = summary["mvp_prioritization"]

tabs = st.tabs(
    [
        "A. Overview & Funnel",
        "B–C. Demographics & Problems",
        "D. Feature Demand",
        "E–F. Privacy & Prototype",
        "G. Campaign Performance",
        "H. Qualitative Feedback",
        "🎯 MVP Prioritization Engine",
        "📬 Beta Testers (Private)",
    ]
)

# =====================================================================
# TAB 1: SECTION A — CAMPAIGN OVERVIEW & FUNNEL
# =====================================================================
with tabs[0]:
    st.subheader("A. Campaign Overview")
    r1c1, r1c2, r1c3 = st.columns(3)
    r1c1.metric("Total Survey Starts", ov["total_starts"])
    r1c2.metric("Completed Responses", ov["completed_responses"])
    comp_rate = (
        f"{ov['completion_rate_pct']:.1f}% (n={ov['completed_responses']}/{ov['total_starts']})"
        if ov["completion_rate_pct"] is not None
        else "Filtered"
    )
    r1c3.metric("Completion Rate", comp_rate)

    r2c1, r2c2, r2c3 = st.columns(3)
    r2c1.metric(
        "Avg Completion Time",
        _fmt_duration(ov["avg_duration_seconds"]),
        help=f"Median: {_fmt_duration(ov['median_duration_seconds'])} (n={ov['duration_sample_size']})",
    )
    r2c2.metric("Optional Beta Signups", ov["beta_signups"])
    r2c3.metric(
        "Beta Conversion",
        f"{ov['beta_conversion_pct']:.1f}% (n={ov['beta_signups']}/{ov['completed_responses']})"
        if ov["completed_responses"]
        else "—",
    )

    if ov.get("completion_rate_note"):
        st.info(ov["completion_rate_note"])

    st.markdown("#### Stage-wise Progression & Drop-off (Levels 1–7)")
    funnel_df = pd.DataFrame(ov["stage_funnel"])
    if not funnel_df.empty and funnel_df["viewed"].sum() > 0:
        fig_f = px.bar(
            funnel_df,
            x="name",
            y=["viewed", "completed"],
            barmode="group",
            labels={"name": "Survey Stage", "value": "Unique Anonymous Respondents", "variable": "Metric"},
            title="Respondents Viewing vs. Completing Each Level",
        )
        fig_f.update_layout(xaxis_tickangle=-20, height=360)
        st.plotly_chart(fig_f, use_container_width=True)
        display_funnel = funnel_df.rename(
            columns={
                "stage": "Level",
                "name": "Stage Name",
                "viewed": "Viewed (n)",
                "completed": "Completed (n)",
                "drop_off_count": "Dropped Off (n)",
                "drop_off_pct": "Stage Drop-off (%)",
                "completion_from_start_pct": "Cumul. Completion (%)",
            }
        )
        st.dataframe(display_funnel, use_container_width=True, hide_index=True)
    else:
        st.info("Stage-wise drop-off metrics will populate as respondents progress through Levels 1–7.")

    st.caption(f"Recorded client/API error events in period: {ov['error_events']}")


# =====================================================================
# TAB 2: SECTIONS B & C — DEMOGRAPHICS & PROBLEM DISCOVERY
# =====================================================================
with tabs[1]:
    st.subheader(f"B. Respondent Demographics (n = {demo['sample_size']})")
    d1, d2, d3 = st.columns(3)
    with d1:
        st.markdown("**User Category (Role)**")
        df_role = _dist_df(demo["roles"], "Role")
        st.dataframe(df_role, use_container_width=True, hide_index=True)
    with d2:
        st.markdown("**Smartphone OS**")
        df_os = _dist_df(demo["phone_os"], "OS")
        st.dataframe(df_os, use_container_width=True, hide_index=True)
    with d3:
        st.markdown("**Phone Usage Frequency**")
        df_use = _dist_df(demo["phone_use"], "Usage")
        st.dataframe(df_use, use_container_width=True, hide_index=True)

    st.divider()
    st.subheader(f"C. Problem Discovery (n = {prob['sample_size']})")
    p1, p2 = st.columns([3, 2])
    with p1:
        st.markdown("**Most Frequent Recent Frustrations (Last 7 Days)**")
        df_pain = _dist_df(prob["pain_points"], "Frustration").sort_values("Responses (n)", ascending=False)
        if demo["sample_size"] > 0:
            fig_pain = px.bar(
                df_pain.sort_values("Responses (n)", ascending=True),
                x="Responses (n)",
                y="Frustration",
                orientation="h",
                text="Share (%)",
            )
            fig_pain.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig_pain.update_layout(height=360, yaxis_title="")
            st.plotly_chart(fig_pain, use_container_width=True)
        st.dataframe(df_pain, use_container_width=True, hide_index=True)
    with p2:
        st.markdown("**Problem Frequency**")
        df_freq = _dist_df(prob["pain_frequency"], "Frequency")
        st.dataframe(df_freq, use_container_width=True, hide_index=True)

    st.markdown("#### Frustrations Segmented by User Category")
    if prob["pain_by_role"]:
        role_choice = st.selectbox("Inspect role segment (Problems)", options=list(prob["pain_by_role"].keys()))
        seg = prob["pain_by_role"][role_choice]
        if seg["sample_size"] < 10:
            st.warning(f"Small segment warning: `{role_choice}` has only n = {seg['sample_size']} responses.")
        st.dataframe(_dist_df(seg["items"], f"Frustration ({role_choice}, n={seg['sample_size']})"), use_container_width=True, hide_index=True)
    else:
        st.info("No segmented problem data available yet.")

    st.markdown("#### Current Workarounds (Anonymized)")
    if prob["workarounds"]:
        st.dataframe(pd.DataFrame(prob["workarounds"]), use_container_width=True, hide_index=True)
    else:
        st.info("No optional workaround notes submitted yet.")


# =====================================================================
# TAB 3: SECTION D — FEATURE DEMAND
# =====================================================================
with tabs[2]:
    st.subheader(f"D. Feature Demand & Scenario Usefulness (n = {feat['sample_size']})")
    f1, f2 = st.columns([3, 2])
    with f1:
        st.markdown("**Forced Top-3 Capability Selections (Level 4 Loadout)**")
        df_top = _dist_df(feat["top_features"], "Capability")
        if feat["sample_size"] > 0:
            fig_feat = px.bar(
                df_top.sort_values("Responses (n)", ascending=True),
                x="Responses (n)",
                y="Capability",
                orientation="h",
                text="Share (%)",
            )
            fig_feat.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig_feat.update_layout(height=380, yaxis_title="")
            st.plotly_chart(fig_feat, use_container_width=True)
        st.dataframe(df_top, use_container_width=True, hide_index=True)

    with f2:
        st.markdown("**Level 3 Scenario Usefulness (1–5 Scale)**")
        sc_rows = []
        for sc in feat["scenarios"].values():
            sc_rows.append(
                {
                    "Scenario": sc["label"],
                    "Mean (1–5)": sc["mean"] if sc["mean"] is not None else "—",
                    "Median": sc["median"] if sc["median"] is not None else "—",
                    "n": sc["sample_size"],
                }
            )
        st.dataframe(pd.DataFrame(sc_rows), use_container_width=True, hide_index=True)

    st.markdown("#### Feature Demand vs. Actual Pain Frequency")
    st.caption(
        "Compare Top-3 clicks against how often respondents actually experience the underlying pain. "
        "High clicks with low daily pain may indicate novelty rather than an urgent MVP need."
    )
    fvp_df = pd.DataFrame(feat["feature_vs_pain"])
    if not fvp_df.empty:
        st.dataframe(
            fvp_df.rename(
                columns={
                    "feature": "Capability",
                    "top3_selections": "Top-3 Picks (n)",
                    "top3_pct": "Top-3 Share (%)",
                    "high_freq_selector_pct": "Selectors w/ Daily Pain (%)",
                    "mapped_pain_point": "Mapped Pain Point",
                    "mapped_pain_mentions": "Mapped Pain Mentions (n)",
                    "mapped_pain_daily_pct": "Mapped Pain Daily+ (%)",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )

    st.markdown("#### Top-3 Feature Demand by User Category")
    if feat["top_features_by_role"]:
        f_role = st.selectbox("Inspect role segment (Features)", options=list(feat["top_features_by_role"].keys()))
        f_seg = feat["top_features_by_role"][f_role]
        if f_seg["sample_size"] < 10:
            st.warning(f"Small segment warning: `{f_role}` has only n = {f_seg['sample_size']} responses.")
        st.dataframe(_dist_df(f_seg["items"], f"Capability ({f_role}, n={f_seg['sample_size']})"), use_container_width=True, hide_index=True)


# =====================================================================
# TAB 4: SECTIONS E & F — PRIVACY, TRUST & PROTOTYPE INTEREST
# =====================================================================
with tabs[3]:
    st.subheader(f"E. Privacy & Trust Boundaries (n = {priv['sample_size']})")
    e1, e2 = st.columns(2)
    with e1:
        st.markdown("**Preferred Data Processing Location**")
        st.dataframe(_dist_df(priv["processing_pref"], "Preference"), use_container_width=True, hide_index=True)
        st.markdown("**Most Important Privacy Control**")
        st.dataframe(_dist_df(priv["trust_control"], "Control"), use_container_width=True, hide_index=True)
    with e2:
        st.markdown("**Permissions Causing Caution (Multi-select)**")
        df_perm = _dist_df(priv["permission_concerns"], "Permission")
        if priv["sample_size"] > 0:
            fig_perm = px.bar(
                df_perm.sort_values("Responses (n)", ascending=True),
                x="Responses (n)",
                y="Permission",
                orientation="h",
                text="Share (%)",
            )
            fig_perm.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig_perm.update_layout(height=340, yaxis_title="")
            st.plotly_chart(fig_perm, use_container_width=True)
        st.dataframe(df_perm, use_container_width=True, hide_index=True)

    pa = priv["privacy_adoption"]
    st.metric(
        "Offline Privacy-Driven Adoption Likelihood (1–5)",
        f"{pa['mean']} / 5" if pa["mean"] is not None else "—",
        help=f"Median: {pa['median']} · Sample size: n = {pa['sample_size']}",
    )

    st.divider()
    st.subheader(f"F. Prototype Interest & Optional Beta Conversion (n = {proto['sample_size']})")
    pr1, pr2 = st.columns([2, 1])
    with pr1:
        st.dataframe(_dist_df(proto["beta_interest"], "Prototype Interest"), use_container_width=True, hide_index=True)
    with pr2:
        st.metric("Separate Beta Tester Signups", proto["beta_signups"])
        st.metric(
            "Beta Signup / Completed Survey",
            f"{proto['beta_conversion_pct']:.1f}%" if proto["sample_size"] else "—",
        )
        st.info(
            "Privacy safeguard: Beta tester emails are kept separate from analytics and live in the dedicated "
            "**📬 Beta Testers (Private)** tab."
        )


# =====================================================================
# TAB 5: SECTION G — CAMPAIGN PERFORMANCE
# =====================================================================
with tabs[4]:
    st.subheader("G. Campaign Performance by UTM Source")
    if camp:
        df_camp = pd.DataFrame(camp)
        st.dataframe(
            df_camp.rename(
                columns={
                    "source": "UTM Source",
                    "starts": "Starts (n)",
                    "completions": "Completions (n)",
                    "completion_rate_pct": "Completion Rate (%)",
                    "drop_off_pct": "Drop-off (%)",
                    "beta_signups": "Beta Signups (n)",
                    "beta_conversion_pct": "Beta Conversion (%)",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )
        fig_camp = px.bar(
            df_camp,
            x="source",
            y=["starts", "completions", "beta_signups"],
            barmode="group",
            labels={"source": "Campaign Source", "value": "Count", "variable": "Metric"},
            title="Starts, Completions, and Beta Signups by Campaign Source",
        )
        st.plotly_chart(fig_camp, use_container_width=True)
    else:
        st.info("No campaign attribution data recorded yet.")

    st.divider()
    st.markdown("#### Campaign Share Links (UTM Builder)")
    base_survey_url = st.text_input("Public Survey URL", value=_get_default_survey_url())
    campaign_name = st.text_input("Campaign tag (`utm_campaign`)", value="launch")
    clean_base = base_survey_url.rstrip("/")
    st.code(
        f"LinkedIn:  {clean_base}/?utm_source=linkedin&utm_medium=social&utm_campaign={campaign_name}\n"
        f"Instagram: {clean_base}/?utm_source=instagram&utm_medium=reel&utm_campaign={campaign_name}\n"
        f"WhatsApp:  {clean_base}/?utm_source=whatsapp&utm_medium=community&utm_campaign={campaign_name}",
        language="text",
    )


# =====================================================================
# TAB 6: SECTION H — QUALITATIVE FEEDBACK
# =====================================================================
with tabs[5]:
    st.subheader("H. Qualitative Feedback & Magic-Wand Insights")
    q1, q2, q3 = st.columns(3)
    q1.metric("Magic-Wand Ideas", qual["magic_wand_count"])
    q2.metric("Recent Real Incidents", qual["last_incident_count"])
    q3.metric("Additional Feedback Notes", qual["anything_else_count"])

    st.markdown("#### Emerging Themes (Deterministic Keyword Clustering)")
    if qual["themes"]:
        for t in qual["themes"]:
            with st.expander(f"{t['theme']} — {t['mentions']} mention(s)"):
                for quote in t["sample_quotes"]:
                    st.markdown(f"> “{quote}”")
    else:
        st.info("Themes will appear once respondents enter optional magic-wand or feedback responses.")

    st.markdown("#### Anonymized Verbatim Explorer")
    search_txt = st.text_input("Search qualitative text", placeholder="e.g. receipt, reminder, privacy, PDF…")
    entries = qual["entries"]
    if search_txt.strip():
        needle = search_txt.strip().lower()
        entries = [
            e
            for e in entries
            if needle in f"{e['magic_wand']} {e['last_incident']} {e['anything_else']}".lower()
        ]
    if entries:
        st.dataframe(
            pd.DataFrame(entries).rename(
                columns={
                    "submitted_date": "Date",
                    "role": "Role",
                    "phone_os": "OS",
                    "utm_source": "Source",
                    "magic_wand": "Magic-Wand Superpower",
                    "last_incident": "Recent Incident",
                    "anything_else": "Other Feedback",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No matching qualitative responses.")


# =====================================================================
# TAB 7: SECTION 9 — MVP PRIORITIZATION ENGINE
# =====================================================================
with tabs[6]:
    st.subheader("🎯 Transparent MVP Prioritization Engine")
    st.markdown(
        f"**Formula (Calculated Metric):** `{mvp['formula']}`\n\n"
        "**Critical Rule:** Privacy acceptance is treated as a **separate, non-compensable product constraint**. "
        "A high Priority Score never overrides high permission anxiety or on-device requirements."
    )

    with st.expander("Methodology: Observed Responses vs. Calculated Metrics vs. Assumptions", expanded=False):
        for k, v in mvp["normalization_notes"].items():
            st.markdown(f"- **{k}:** {v}")

    st.markdown("#### Adjust Engineering Feasibility Assumptions (0–100)")
    st.caption(
        "Feasibility scores are engineering assumptions (not survey data). Adjust them below to test ranking "
        "sensitivity while keeping all observed survey inputs untouched."
    )

    items = mvp["items"]
    feasibility_overrides: dict[str, float] = {}
    cols = st.columns(3)
    for idx, item in enumerate(items):
        with cols[idx % 3]:
            feasibility_overrides[item["feature"]] = float(
                st.slider(
                    item["feature"],
                    min_value=0,
                    max_value=100,
                    value=int(round(item["implementation_feasibility_score"])),
                    key=f"feas_{idx}",
                    help=item["feasibility_note"],
                )
            )

    recalculated = []
    for item in items:
        feas = feasibility_overrides[item["feature"]]
        score = round(
            0.25 * item["feature_priority_score"]
            + 0.20 * item["problem_frequency_score"]
            + 0.20 * item["scenario_usefulness_score"]
            + 0.15 * item["adoption_intent_score"]
            + 0.20 * feas,
            1,
        )
        pc = item["privacy_constraint"]
        recalculated.append(
            {
                "Capability": item["feature"],
                "Calculated Priority Score": score,
                "Observed: Top-3 % (n)": f"{item['feature_priority_score']:.1f}% (n={item['feature_selections']})",
                "Observed: Pain Freq (0–100)": f"{item['problem_frequency_score']:.1f} (n={item['problem_sample_size']})",
                "Scenario Usefulness (0–100)": (
                    f"{item['scenario_usefulness_score']:.1f} [Observed, n={item['scenario_sample_size']}]"
                    if item["scenario_measured"]
                    else f"{item['scenario_usefulness_score']:.1f} [Assumption]"
                ),
                "Observed: Adoption (0–100)": f"{item['adoption_intent_score']:.1f} (n={item['adoption_sample_size']})",
                "Assumption: Feasibility": feas,
                "SEPARATE Privacy Constraint Gate": pc["gate_level"],
                "Observed: Permission Caution %": f"{pc['permission_concern_pct']:.1f}% (n={pc['concerned_respondents']})",
            }
        )

    df_mvp = pd.DataFrame(recalculated).sort_values("Calculated Priority Score", ascending=False)
    st.dataframe(df_mvp, use_container_width=True, hide_index=True)

    if ov["completed_responses"] > 0:
        fig_mvp = px.bar(
            df_mvp.sort_values("Calculated Priority Score", ascending=True),
            x="Calculated Priority Score",
            y="Capability",
            color="SEPARATE Privacy Constraint Gate",
            orientation="h",
            title="MVP Priority Score vs. Independent Privacy Constraint Gate",
        )
        fig_mvp.update_layout(
            height=480,
            yaxis_title="",
            yaxis=dict(automargin=True),
            margin=dict(l=20, r=20, t=55, b=110),
            legend=dict(
                title_text="Privacy Gate",
                orientation="h",
                yanchor="top",
                y=-0.18,
                xanchor="left",
                x=0,
            ),
        )
        st.plotly_chart(fig_mvp, use_container_width=True)

    st.markdown("#### Suggested Decisions (Tentative — Review Sample Size)")
    if ov["completed_responses"] < 15:
        st.info(
            f"**Suggested Decision [Low Sample n = {ov['completed_responses']}]:** Do not lock MVP scope yet. "
            "Collect at least 30–50 responses across target channels (LinkedIn, Instagram, WhatsApp) and run "
            "5–10 qualitative interviews before committing engineering effort."
        )
    else:
        top3 = df_mvp.head(3)["Capability"].tolist()
        st.success(
            f"**Suggested Directional MVP Shortlist (n = {ov['completed_responses']}):** "
            f"1) **{top3[0]}**, 2) **{top3[1]}**, 3) **{top3[2]}**. "
            "Validate each candidate against its independent Privacy Constraint Gate before prototyping."
        )


# =====================================================================
# TAB 8: DEDICATED PRIVATE BETA TESTER EMAIL LIST
# =====================================================================
with tabs[7]:
    st.subheader("📬 Opted-In Beta Testers (Private Contact List)")
    st.info(
        "🔒 **Privacy Boundary:** This list comes from the separate `beta_signups` table and cannot be linked "
        "to any individual survey response. Only users who ticked explicit consent appear here. "
        "Do not include this screen in public reports."
    )

    reveal_emails = st.checkbox(
        "Reveal opted-in beta tester email addresses (unchecked by default for safe screen-sharing)",
        value=False,
    )

    if reveal_emails:
        try:
            beta_payload = _fetch_beta_signups(api_url, admin_token, query_params)
            signups = beta_payload.get("signups", [])
            st.metric("Opted-In Beta Testers Matching Filters", beta_payload.get("total", len(signups)))

            if signups:
                df_beta = pd.DataFrame(signups)[
                    ["email", "consent", "consent_timestamp", "source", "utm_campaign", "created_at"]
                ].rename(
                    columns={
                        "email": "Email Address",
                        "consent": "Explicit Consent",
                        "consent_timestamp": "Consent Timestamp (UTC)",
                        "source": "Source",
                        "utm_campaign": "Campaign",
                        "created_at": "Signed Up (UTC)",
                    }
                )
                st.dataframe(df_beta, use_container_width=True, hide_index=True)

                beta_csv_bytes = _fetch_beta_csv(api_url, admin_token, query_params)
                st.download_button(
                    label="⬇️ Download Beta Testers CSV (Private)",
                    data=beta_csv_bytes,
                    file_name="beta_testers_private.csv",
                    mime="text/csv",
                    type="primary",
                )

                with st.expander("Copy comma-separated email list (for BCC invite)"):
                    st.code(", ".join(s["email"] for s in signups), language="text")
            else:
                st.info("No opted-in beta tester signups match the current filters yet.")

            st.divider()
            st.markdown("#### Unsubscribe / Delete a Beta Tester Email")
            with st.form("delete_beta_form"):
                del_email = st.text_input("Email to permanently remove", placeholder="user@example.com")
                del_btn = st.form_submit_button("Remove Email from Beta List")
                if del_btn:
                    if not del_email.strip():
                        st.warning("Enter an email address to remove.")
                    else:
                        try:
                            res = _delete_beta_email(api_url, admin_token, del_email.strip())
                            if res.get("deleted", 0) > 0:
                                st.success(f"Removed `{del_email.strip().lower()}` from beta_signups.")
                                st.session_state.pop("initial_summary", None)
                                st.rerun()
                            else:
                                st.warning("That email was not found in beta_signups.")
                        except Exception as exc:
                            st.error(f"Could not delete email: {exc}")
        except Exception as exc:
            st.error(f"Could not load beta testers list: {exc}")
    else:
        st.metric("Total Opted-In Beta Testers (Hidden)", proto["beta_signups"])
        st.caption("Tick the box above to view or export the opted-in beta tester email list.")
