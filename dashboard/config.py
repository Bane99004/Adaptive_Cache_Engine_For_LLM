"""
L7 — Dashboard Configuration
"""

from __future__ import annotations

API_BASE_URL: str = "http://localhost:8000"

PAGE_TITLE: str = "Adaptive Cache Management"
PAGE_ICON: str = "⚡"
PAGE_LAYOUT: str = "wide"

WORKLOAD_OPTIONS: list[str] = ["all", "hot_keys", "sequential_scan", "phase_change"]

DEFAULT_ITERATIONS: int = 200
MAX_ITERATIONS: int = 5000
REQUEST_TIMEOUT: float = 30.0
