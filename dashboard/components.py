"""
L7 — Dashboard UI Components

Reusable rendering functions for the Streamlit dashboard.
Separated from main app logic per repository rules.
"""

from __future__ import annotations

import html
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from dashboard.styles import render_kpi_card

_POLICY_ORDER = ["NONE", "LRU", "LFU", "ADAPTIVE"]
_POLICY_COLORS = ["#64748b", "#3b82f6", "#f59e0b", "#10b981"]


def _pill_html(hit: bool, match_type: str, similarity: float = 0.0) -> str:
    if hit and match_type == "semantic":
        pct = f" · {similarity * 100:.0f}%" if similarity > 0 else ""
        return f'<span class="acm-pill acm-pill-semantic">✦ Semantic HIT{pct}</span>'
    if hit:
        return '<span class="acm-pill acm-pill-exact">● Exact HIT</span>'
    return '<span class="acm-pill acm-pill-miss">○ Cache MISS</span>'


def render_chat_message(response: dict[str, Any]) -> None:
    """
    Display a single chat response with modern tool telemetry pills and latency.
    """
    hit = response.get("hit", False)
    tool = response.get("tool")
    latency = response.get("latency_ms", 0.0)
    tool_calls = response.get("tool_calls") or []

    with st.chat_message("assistant"):
        st.markdown(response.get("answer", ""))

        chips: list[str] = []
        if tool_calls:
            for call in tool_calls:
                fn = html.escape(str(call.get("tool", "tool")))
                pill = _pill_html(
                    call.get("hit", False),
                    call.get("match_type", "miss"),
                    call.get("similarity", 0.0),
                )
                chips.append(
                    f'<div class="acm-tool-chip"><span class="acm-tool-name">{fn}</span>{pill}</div>'
                )
        elif tool:
            match_type = response.get("match_type", "exact" if hit else "miss")
            pill = _pill_html(hit, match_type)
            chips.append(
                f'<div class="acm-tool-chip"><span class="acm-tool-name">{html.escape(str(tool))}</span>{pill}</div>'
            )

        if chips or latency:
            latency_pill = f'<span class="acm-pill acm-pill-neutral">⚡ {latency:.1f} ms</span>'
            st.markdown(
                f'<div class="acm-tool-strip">{"".join(chips)}{latency_pill}</div>',
                unsafe_allow_html=True,
            )


def render_stats_panel(stats: dict[str, Any]) -> None:
    """
    Display live cache statistics separated into:
    1. General Cache (Shared Pool KPIs & Shadow Simulators)
    2. Per-Function Cache Breakdown
    """
    hit_rate_pct = stats.get("hit_rate", 0.0) * 100
    hits = stats.get("hits", 0)
    misses = stats.get("misses", 0)
    exact_hits = stats.get("exact_hits", 0)
    semantic_hits = stats.get("semantic_hits", 0)
    size = stats.get("size", 0)
    capacity = stats.get("capacity", 0)
    cap_pct = (size / capacity * 100) if capacity else 0.0

    st.markdown("#### 🌐 General Cache (Shared Pool)")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card(
            "Overall Hit Rate",
            f"{hit_rate_pct:.1f}%",
            f"{hits} hits / {hits + misses} total calls",
            progress_pct=hit_rate_pct,
        )
    with c2:
        render_kpi_card(
            "Hits vs Misses",
            f"{hits} / {misses}",
            "Served from cache vs executed",
        )
    with c3:
        render_kpi_card(
            "Exact / Semantic",
            f"{exact_hits} / {semantic_hits}",
            "L1 key match vs L2 embedding match",
        )
    with c4:
        render_kpi_card(
            "Pool Utilization",
            f"{size} / {capacity}",
            f"{cap_pct:.0f}% capacity used",
            progress_pct=cap_pct,
        )

    st.write("")
    c5, c6, c7, c8 = st.columns(4)
    with c5:
        render_kpi_card("Configured Policy", str(stats.get("policy", "N/A")))
    with c6:
        render_kpi_card("Active Sub-Policy", str(stats.get("active_policy", "N/A")))
    with c7:
        render_kpi_card("Default Match Mode", str(stats.get("match_mode", "exact")).upper())
    with c8:
        switches = stats.get("switch_history_count")
        render_kpi_card("Policy Switches", str(switches if switches is not None else 0))

    shadow = stats.get("shadow_stats")
    if shadow:
        st.write("")
        st.markdown("#### 🪞 Shadow Simulator Window Rates")
        lru_rate = shadow.get("lru_window_hit_rate", 0.0) * 100
        lfu_rate = shadow.get("lfu_window_hit_rate", 0.0) * 100
        s1, s2 = st.columns(2)
        with s1:
            render_kpi_card("LRU Shadow Hit Rate", f"{lru_rate:.1f}%", progress_pct=lru_rate)
        with s2:
            render_kpi_card("LFU Shadow Hit Rate", f"{lfu_rate:.1f}%", progress_pct=lfu_rate)

    st.divider()

    st.markdown("#### 🎯 Per-Function Cache & Match Mode Breakdown")
    st.caption("Each decorated tool defines its own match mode and TTL via `@adaptive_cache`.")

    functions_data = stats.get("functions", {})
    if not functions_data:
        st.info("No decorated functions tracked yet. Run a prompt in Chat to populate telemetry.")
        return

    table_rows = []
    for fn_name, fn_info in functions_data.items():
        ttl_val = fn_info.get("ttl_seconds")
        ttl_str = (
            "∞ Permanent (0s)"
            if (ttl_val == 0 or ttl_val == 0.0)
            else (f"{ttl_val}s" if ttl_val is not None else "Default")
        )
        table_rows.append({
            "Function": fn_name,
            "Match Mode": str(fn_info.get("match_mode", "exact")).upper(),
            "Threshold": fn_info.get("similarity_threshold"),
            "Configured TTL": ttl_str,
            "Exact Hits": fn_info.get("exact_hits", 0),
            "Semantic Hits": fn_info.get("semantic_hits", 0),
            "Misses": fn_info.get("misses", 0),
            "Total Calls": fn_info.get("total", 0),
            "Hit Rate (%)": round(fn_info.get("hit_rate", 0.0) * 100, 1),
            "Cached Entries": fn_info.get("cached_entries", 0),
        })

    st.dataframe(
        pd.DataFrame(table_rows),
        width="stretch",
        hide_index=True,
        column_config={
            "Hit Rate (%)": st.column_config.ProgressColumn(
                "Hit Rate (%)",
                min_value=0,
                max_value=100,
                format="%.1f%%",
            ),
            "Threshold": st.column_config.NumberColumn("Threshold", format="%.2f"),
        },
    )


def _format_switch_path(switch_history: list[dict[str, Any]]) -> str:
    if not switch_history:
        return "—"
    return ", ".join(
        f"{s.get('from', '?').upper()} → {s.get('to', '?').upper()} (@{s.get('at_operation', '?')})"
        for s in switch_history
    )


def render_benchmark_summary(runs: list[dict[str, Any]]) -> None:
    """Display top-line KPI summary cards for benchmark runs."""
    if not runs:
        return
    adaptive_runs = [r for r in runs if r.get("policy") == "ADAPTIVE"]
    best_adaptive_hr = max((r["hit_rate"] * 100 for r in adaptive_runs), default=0.0)
    peak_speedup = max((r["speedup_vs_none"] for r in runs), default=1.0)
    total_switches = sum(len(r.get("switch_history") or []) for r in adaptive_runs)
    total_reqs = sum(r.get("total_requests", 0) for r in runs)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card(
            "Best Adaptive Hit Rate",
            f"{best_adaptive_hr:.1f}%",
            "Peak across tested workloads",
            progress_pct=best_adaptive_hr,
        )
    with k2:
        render_kpi_card("Peak Speedup", f"{peak_speedup:.2f}x", "Relative to uncached NONE")
    with k3:
        render_kpi_card("Adaptive Switches", str(total_switches), "Dynamic LRU ↔ LFU transitions")
    with k4:
        render_kpi_card("Total Replayed Calls", f"{total_reqs:,}", f"Across {len(runs)} policy runs")


def render_benchmark_table(runs: list[dict[str, Any]]) -> None:
    """Display benchmark results as a formatted table with progress bars."""
    if not runs:
        st.info("No benchmark results to display.")
        return

    records = [
        {
            "Policy": r["policy"],
            "Workload": r["workload"],
            "Requests": r["total_requests"],
            "Exact Hits": r.get("exact_hits", 0),
            "Semantic Hits": r.get("semantic_hits", 0),
            "Misses": r["misses"],
            "Hit Rate (%)": round(r["hit_rate"] * 100, 1),
            "Policy Switches": len(r.get("switch_history") or []),
            "Switch Path": _format_switch_path(r.get("switch_history") or []),
            "Speedup": f"{round(r['speedup_vs_none'], 2)}x",
        }
        for r in runs
    ]
    df = pd.DataFrame(records)
    st.dataframe(
        df,
        width="stretch",
        hide_index=True,
        column_config={
            "Hit Rate (%)": st.column_config.ProgressColumn(
                "Hit Rate (%)",
                min_value=0,
                max_value=100,
                format="%.1f%%",
            ),
        },
    )


def render_benchmark_charts(runs: list[dict[str, Any]]) -> None:
    """Display color-coded Altair comparison charts per workload."""
    if not runs:
        return

    df = pd.DataFrame(runs)
    workloads = df["workload"].unique()

    for wl in workloads:
        wl_df = df[df["workload"] == wl].copy()
        wl_df["hit_rate_pct"] = (wl_df["hit_rate"] * 100).round(1)
        wl_df["speedup"] = wl_df["speedup_vs_none"].round(2)

        st.markdown(f"#### 📈 {wl.replace('_', ' ').title()}")

        col1, col2, col3 = st.columns(3)

        with col1:
            st.caption("**Hit Rate (%)**")
            hr_chart = (
                alt.Chart(wl_df)
                .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
                .encode(
                    x=alt.X("policy:N", sort=_POLICY_ORDER, title=None, axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("hit_rate_pct:Q", title="Hit Rate (%)", scale=alt.Scale(domain=[0, 100])),
                    color=alt.Color(
                        "policy:N",
                        scale=alt.Scale(domain=_POLICY_ORDER, range=_POLICY_COLORS),
                        legend=None,
                    ),
                    tooltip=[
                        alt.Tooltip("policy:N", title="Policy"),
                        alt.Tooltip("hit_rate_pct:Q", title="Hit Rate (%)", format=".1f"),
                    ],
                )
                .properties(height=250)
            )
            st.altair_chart(hr_chart, width="stretch")

        with col2:
            st.caption("**Speedup vs NONE**")
            sp_chart = (
                alt.Chart(wl_df)
                .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
                .encode(
                    x=alt.X("policy:N", sort=_POLICY_ORDER, title=None, axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("speedup:Q", title="Speedup (x)"),
                    color=alt.Color(
                        "policy:N",
                        scale=alt.Scale(domain=_POLICY_ORDER, range=_POLICY_COLORS),
                        legend=None,
                    ),
                    tooltip=[
                        alt.Tooltip("policy:N", title="Policy"),
                        alt.Tooltip("speedup:Q", title="Speedup", format=".2f"),
                    ],
                )
                .properties(height=250)
            )
            st.altair_chart(sp_chart, width="stretch")

        with col3:
            st.caption("**Exact vs Semantic vs Misses**")
            breakdown_rows = []
            for _, row in wl_df.iterrows():
                breakdown_rows.append({"policy": row["policy"], "Outcome": "Exact Hit", "Count": row.get("exact_hits", 0)})
                breakdown_rows.append({"policy": row["policy"], "Outcome": "Semantic Hit", "Count": row.get("semantic_hits", 0)})
                breakdown_rows.append({"policy": row["policy"], "Outcome": "Miss", "Count": row["misses"]})
            bd_df = pd.DataFrame(breakdown_rows)
            bd_chart = (
                alt.Chart(bd_df)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("policy:N", sort=_POLICY_ORDER, title=None, axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("Count:Q", title="Requests"),
                    color=alt.Color(
                        "Outcome:N",
                        scale=alt.Scale(
                            domain=["Exact Hit", "Semantic Hit", "Miss"],
                            range=["#10b981", "#a855f7", "#f43f5e"],
                        ),
                        legend=alt.Legend(orient="bottom", title=None),
                    ),
                    tooltip=["policy:N", "Outcome:N", "Count:Q"],
                )
                .properties(height=250)
            )
            st.altair_chart(bd_chart, width="stretch")

        adaptive_runs = [
            r for r in runs if r.get("workload") == wl and r.get("policy") == "ADAPTIVE"
        ]
        if adaptive_runs:
            history = adaptive_runs[0].get("switch_history") or []
            if history:
                st.info(f"🔄 **Adaptive Switches:** {_format_switch_path(history)}")
            else:
                st.caption("ℹ️ Adaptive kept `LRU` (already optimal for this workload).")

        st.divider()
