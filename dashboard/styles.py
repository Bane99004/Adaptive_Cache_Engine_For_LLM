"""
L7 — Dashboard Visual Styles & HTML Helpers

Provides modern dark-first glassmorphism CSS, status pills, and card helpers
for the Streamlit dashboard.
"""

from __future__ import annotations

import html

import streamlit as st

_CUSTOM_CSS = """
<style>
/* Hide default Streamlit chrome clutter */
#MainMenu {visibility: hidden;}
footer {visibility: hidden;}

/* Subtle top spacing */
.block-container {
    padding-top: 1.5rem;
    padding-bottom: 3rem;
    max-width: 1240px;
}

/* Hero header banner */
.acm-hero {
    background: linear-gradient(135deg, rgba(99, 102, 241, 0.16) 0%, rgba(168, 85, 247, 0.10) 50%, rgba(34, 211, 238, 0.10) 100%);
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 16px;
    padding: 1.25rem 1.5rem;
    margin-bottom: 1rem;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    flex-wrap: wrap;
}
.acm-hero-title {
    font-size: 1.65rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    margin: 0;
    line-height: 1.2;
}
.acm-hero-sub {
    font-size: 0.9rem;
    opacity: 0.78;
    margin-top: 0.3rem;
}

/* Status & match pills */
.acm-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    padding: 0.24rem 0.65rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
    letter-spacing: 0.01em;
    border: 1px solid transparent;
    white-space: nowrap;
}
.acm-pill-online {
    background: rgba(16, 185, 129, 0.14);
    color: #34d399;
    border-color: rgba(16, 185, 129, 0.35);
}
.acm-pill-offline {
    background: rgba(244, 63, 94, 0.14);
    color: #fb7185;
    border-color: rgba(244, 63, 94, 0.35);
}
.acm-pill-exact {
    background: rgba(16, 185, 129, 0.15);
    color: #34d399;
    border-color: rgba(16, 185, 129, 0.35);
}
.acm-pill-semantic {
    background: rgba(168, 85, 247, 0.16);
    color: #c084fc;
    border-color: rgba(168, 85, 247, 0.38);
}
.acm-pill-miss {
    background: rgba(244, 63, 94, 0.15);
    color: #fb7185;
    border-color: rgba(244, 63, 94, 0.35);
}
.acm-pill-neutral {
    background: rgba(148, 163, 184, 0.14);
    color: #cbd5e1;
    border-color: rgba(148, 163, 184, 0.28);
}

/* KPI Metric Cards */
.acm-kpi-card {
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 14px;
    padding: 0.95rem 1.1rem;
    transition: border-color 0.2s ease, transform 0.2s ease;
}
.acm-kpi-card:hover {
    border-color: rgba(99, 102, 241, 0.45);
}
.acm-kpi-label {
    font-size: 0.78rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    opacity: 0.68;
    margin-bottom: 0.35rem;
}
.acm-kpi-value {
    font-size: 1.55rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.15;
}
.acm-kpi-sub {
    font-size: 0.78rem;
    opacity: 0.68;
    margin-top: 0.3rem;
}

/* Progress bar inside cards */
.acm-bar-track {
    width: 100%;
    height: 6px;
    background: rgba(148, 163, 184, 0.16);
    border-radius: 999px;
    overflow: hidden;
    margin-top: 0.55rem;
}
.acm-bar-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #6366f1, #22d3ee);
}

/* Tool telemetry strip inside chat responses */
.acm-tool-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 0.55rem;
    margin-top: 0.65rem;
    padding-top: 0.65rem;
    border-top: 1px solid rgba(148, 163, 184, 0.15);
    align-items: center;
}
.acm-tool-chip {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(148, 163, 184, 0.2);
    border-radius: 10px;
    padding: 0.32rem 0.65rem;
    font-size: 0.8rem;
}
.acm-tool-name {
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    font-weight: 600;
    font-size: 0.78rem;
}

/* Sidebar policy cards */
.acm-policy-card {
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 12px;
    padding: 0.75rem 0.85rem;
    margin-bottom: 0.65rem;
}
.acm-policy-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 0.35rem;
}
.acm-policy-meta {
    font-size: 0.78rem;
    opacity: 0.78;
    line-height: 1.45;
}
</style>
"""


def inject_modern_styles() -> None:
    """Inject custom CSS into the Streamlit page."""
    st.markdown(_CUSTOM_CSS, unsafe_allow_html=True)


def render_hero_header(title: str, subtitle: str, api_online: bool, version: str = "?") -> None:
    """Render a sleek hero header with a live API status pill."""
    pill_cls = "acm-pill-online" if api_online else "acm-pill-offline"
    pill_text = f"● API Online · v{html.escape(str(version))}" if api_online else "● API Offline"
    st.markdown(
        f"""
        <div class="acm-hero">
            <div>
                <div class="acm-hero-title">{html.escape(title)}</div>
                <div class="acm-hero-sub">{html.escape(subtitle)}</div>
            </div>
            <span class="acm-pill {pill_cls}">{pill_text}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str,
    sub: str = "",
    progress_pct: float | None = None,
) -> None:
    """Render a modern KPI card with optional progress bar."""
    sub_html = f'<div class="acm-kpi-sub">{html.escape(sub)}</div>' if sub else ""
    bar_html = ""
    if progress_pct is not None:
        clamped = max(0.0, min(100.0, float(progress_pct)))
        bar_html = (
            '<div class="acm-bar-track">'
            f'<div class="acm-bar-fill" style="width: {clamped:.1f}%;"></div>'
            "</div>"
        )
    st.markdown(
        f"""
        <div class="acm-kpi-card">
            <div class="acm-kpi-label">{html.escape(label)}</div>
            <div class="acm-kpi-value">{html.escape(value)}</div>
            {sub_html}
            {bar_html}
        </div>
        """,
        unsafe_allow_html=True,
    )
