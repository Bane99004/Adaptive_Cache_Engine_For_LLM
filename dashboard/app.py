"""
L7 — Streamlit Dashboard

Main application entry point for the Adaptive Cache Management dashboard.
Communicates exclusively with the L5 REST API — no direct imports from L0-L6.

Run with:
    .venv/bin/streamlit run dashboard/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root is in sys.path when executed via `streamlit run dashboard/app.py`
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

import streamlit as st

from dashboard.api_client import (
    clear_cache,
    get_health,
    get_stats,
    run_benchmark,
    send_chat,
)
from dashboard.components import (
    render_benchmark_charts,
    render_benchmark_summary,
    render_benchmark_table,
    render_chat_message,
    render_stats_panel,
)
from dashboard.config import (
    DEFAULT_ITERATIONS,
    MAX_ITERATIONS,
    PAGE_ICON,
    PAGE_LAYOUT,
    PAGE_TITLE,
    WORKLOAD_OPTIONS,
)
from dashboard.styles import inject_modern_styles, render_hero_header

# ── Page Configuration ──────────────────────────────────────────────────────

st.set_page_config(
    page_title=PAGE_TITLE,
    page_icon=PAGE_ICON,
    layout=PAGE_LAYOUT,
)
inject_modern_styles()

# ── Session State Initialization ────────────────────────────────────────────

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

if "benchmark_results" not in st.session_state:
    st.session_state.benchmark_results = None

# ── API Health Check ────────────────────────────────────────────────────────

api_online = False
api_version = "?"
try:
    health = get_health()
    api_online = True
    api_version = health.get("version", "?")
except Exception:
    api_online = False

# ── Sidebar: Configuration & Controls ──────────────────────────────────────

with st.sidebar:
    st.markdown(f"### {PAGE_ICON} Cache Control")

    if api_online:
        st.success(f"API Connected · v{api_version}")
    else:
        st.error("⚠️ API server unreachable.\n\nStart with:\n`uvicorn api:app --port 8000`")

    st.divider()
    st.markdown("#### 🎯 Tool Cache Policies")
    st.caption("Configured per function via `@adaptive_cache`:")

    st.markdown(
        """
        <div class="acm-policy-card">
            <div class="acm-policy-head">
                <strong><code>get_weather</code></strong>
                <span class="acm-pill acm-pill-exact">EXACT</span>
            </div>
            <div class="acm-policy-meta">
                • <strong>TTL:</strong> 300s (5 min)<br>
                • <strong>Scope:</strong> Live city weather
            </div>
        </div>
        <div class="acm-policy-card">
            <div class="acm-policy-head">
                <strong><code>scrape_web</code></strong>
                <span class="acm-pill acm-pill-semantic">SEMANTIC ≥ 0.79</span>
            </div>
            <div class="acm-policy-meta">
                • <strong>TTL:</strong> 600s (10 min)<br>
                • <strong>Scope:</strong> City attractions &amp; guides
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.divider()

    if st.button("🗑️ Clear Cache & Chat", width="stretch", type="secondary"):
        try:
            result = clear_cache()
            st.success(result.get("message", "Cache cleared."))
            st.session_state.chat_history = []
            st.rerun()
        except Exception as e:
            st.error(f"Clear failed: {e}")

# ── Main Content: Hero & View Switcher ──────────────────────────────────────

render_hero_header(
    title=f"{PAGE_ICON} {PAGE_TITLE}",
    subtitle="Self-Tuning LRU / LFU Cache Engine with L1 Exact & L2 Semantic Matching",
    api_online=api_online,
    version=api_version,
)

active_view = st.segmented_control(
    "View",
    ["💬 Chat", "📊 Live Stats", "🏁 Benchmark"],
    default="💬 Chat",
    label_visibility="collapsed",
)

# ── View 1: Chat ───────────────────────────────────────────────────────────

if active_view == "💬 Chat":
    selected_prompt: str | None = None

    if not st.session_state.chat_history:
        st.caption(
            "Ask the Trip Planner agent about any city — it combines **Weather Data** (Exact Cache) "
            "and **Webscrape Data** (Semantic Cache)."
        )
        p1, p2, p3 = st.columns(3)
        with p1:
            if st.button("🗼 Plan a trip to Tokyo", width="stretch"):
                selected_prompt = "Plan a trip to Tokyo"
        with p2:
            if st.button("🏖️ Plan a trip to Goa", width="stretch"):
                selected_prompt = "Plan a trip to Goa"
        with p3:
            if st.button("🥐 Visit Paris — weather & sights", width="stretch"):
                selected_prompt = "Visit Paris"

    for entry in st.session_state.chat_history:
        with st.chat_message("user"):
            st.write(entry["query"])
        render_chat_message(entry["response"])

    # Top-level st.chat_input stays pinned/fixed at the bottom of the screen
    typed_input = st.chat_input(
        "Enter a city to plan a trip (e.g. 'Plan a trip to Tokyo', 'Visit Paris')"
    )
    user_input = typed_input or selected_prompt

    if user_input:
        with st.chat_message("user"):
            st.write(user_input)

        try:
            with st.spinner("Planning trip & checking cache..."):
                response = send_chat(user_input)
            render_chat_message(response)
            st.session_state.chat_history.append({"query": user_input, "response": response})
        except Exception as e:
            st.error(f"Chat request failed: {e}")

# ── View 2: Live Stats ─────────────────────────────────────────────────────

elif active_view == "📊 Live Stats":
    head_l, head_r = st.columns([3, 1])
    with head_l:
        st.caption("Real-time cache performance telemetry, shadow simulator rates, and per-tool breakdown.")
    with head_r:
        st.button("🔄 Refresh Stats", width="stretch")

    try:
        stats = get_stats()
        render_stats_panel(stats)
    except Exception as e:
        st.error(f"Failed to fetch stats: {e}")

# ── View 3: Benchmark ──────────────────────────────────────────────────────

elif active_view == "🏁 Benchmark":
    st.caption("Replay deterministic workloads across NONE, LRU, LFU, and ADAPTIVE policies.")

    with st.container(border=True):
        col_wl, col_iter, col_run = st.columns([2, 2, 1])
        with col_wl:
            workload = st.selectbox("Workload Pattern", WORKLOAD_OPTIONS, index=0)
        with col_iter:
            iterations = st.slider(
                "Iterations",
                min_value=50,
                max_value=MAX_ITERATIONS,
                value=DEFAULT_ITERATIONS,
                step=50,
            )
        with col_run:
            st.write("")
            run_btn = st.button("▶️ Run Benchmark", width="stretch", type="primary")

    if run_btn:
        try:
            with st.spinner(f"Running '{workload}' benchmark ({iterations} iterations)..."):
                result = run_benchmark(workload=workload, iterations=iterations)
            st.session_state.benchmark_results = result
            st.success(result.get("message", "Benchmark complete."))
        except Exception as e:
            st.error(f"Benchmark failed: {e}")

    bench = st.session_state.benchmark_results
    if bench and bench.get("results"):
        runs = bench["results"].get("runs", [])
        if runs:
            render_benchmark_summary(runs)
            st.write("")
            st.markdown("### 📋 Results Table")
            render_benchmark_table(runs)
            st.write("")
            st.markdown("### 📊 Comparison Charts")
            render_benchmark_charts(runs)
