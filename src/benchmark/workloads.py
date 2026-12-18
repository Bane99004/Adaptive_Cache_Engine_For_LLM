"""
L6 — Adaptive LLM Tool Benchmark Workloads

Generates deterministic Trip Planner tool-call sequences (`get_weather` + `scrape_web`)
designed to exercise Exact matching, Semantic matching, and dynamic LRU <-> LFU
policy switching inside `AdaptiveCache` (at capacity=4, window_size=15).

Workloads:
1. `scan_burst`:     Popular cities + one-off scan bursts (LFU wins -> triggers LRU -> LFU).
2. `trend_shift`:    Summer destinations shift to Winter destinations (LRU wins -> triggers LFU -> LRU).
3. `mixed_adaptive`: Scan bursts followed by trend shift (triggers LRU -> LFU -> LRU).
"""

from __future__ import annotations

import math
import random
from typing import Any

# Popular cities & semantic paraphrases for `scrape_web`
_HOT_CITIES = [
    ("get_weather", {"city": "Tokyo"}),
    ("get_weather", {"city": "Paris"}),
    ("scrape_web", {"query_or_url": "Tokyo travel guide"}),
]

# Semantic paraphrases that match the canonical hot `scrape_web` entry (>= 0.85)
_PARAPHRASES = {
    "Tokyo travel guide": [
        "Tokyo travel guide",
        "top attractions in Tokyo",
        "things to do in Tokyo",
    ],
    "Goa travel guide": [
        "Goa travel guide",
        "Goa beaches and tourism",
    ],
}

_SCAN_CITIES = [
    "Oslo", "Lima", "Riga", "Baku", "Suva", "Tallinn", "Bern", "Cork",
    "Porto", "Fez", "Nara", "Ghent", "Split", "Cusco", "Valletta", "Bruges",
]

_SUMMER_CALLS = [
    ("get_weather", {"city": "Goa"}),
    ("get_weather", {"city": "Bali"}),
    ("get_weather", {"city": "Phuket"}),
    ("scrape_web", {"query_or_url": "Goa travel guide"}),
]

_WINTER_CALLS = [
    ("get_weather", {"city": "Zermatt"}),
    ("get_weather", {"city": "Aspen"}),
    ("get_weather", {"city": "Reykjavik"}),
    ("scrape_web", {"query_or_url": "Zermatt ski guide"}),
]


def _unit(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm > 0 else vec


# Deterministic 6D embeddings for offline semantic benchmark replay (no API quota used)
BENCHMARK_EMBEDDINGS: dict[str, list[float]] = {
    # Tokyo cluster (cosine ~0.95 between variants)
    "Tokyo travel guide": _unit([1.0, 0.1, 0.0, 0.0, 0.0, 0.0]),
    "top attractions in Tokyo": _unit([0.95, 0.31, 0.0, 0.0, 0.0, 0.0]),
    "things to do in Tokyo": _unit([0.93, 0.35, 0.0, 0.0, 0.0, 0.0]),
    # Goa cluster
    "Goa travel guide": _unit([0.0, 0.0, 1.0, 0.1, 0.0, 0.0]),
    "Goa beaches and tourism": _unit([0.0, 0.0, 0.94, 0.34, 0.0, 0.0]),
    # Winter cluster (orthogonal)
    "Zermatt ski guide": _unit([0.0, 0.0, 0.0, 0.0, 1.0, 0.1]),
}


def benchmark_embed_text(text: str) -> list[float] | None:
    """Return a deterministic embedding vector for benchmark `scrape_web` queries."""
    if text in BENCHMARK_EMBEDDINGS:
        return BENCHMARK_EMBEDDINGS[text]
    # Unique orthogonal-ish hash vector for one-off scan queries so they never false-hit
    seed = sum(ord(ch) * (i + 1) for i, ch in enumerate(text))
    return _unit([0.0, 0.0, 0.0, 0.0, math.sin(seed), math.cos(seed)])


def generate_scan_burst_workload(
    n: int = 100,
    seed: int = 42,
) -> list[tuple[str, dict[str, Any]]]:
    """
    Popular cities repeatedly accessed (exact + semantic) with one-off scan bursts.
    LFU protects hot cities across bursts; LRU flushes them.
    """
    rng = random.Random(seed)
    workload: list[tuple[str, dict[str, Any]]] = []
    scan_idx = 0

    while len(workload) < n:
        # Warm / reinforce the 3 popular items
        for _ in range(9):
            if len(workload) >= n:
                break
            tool, args = rng.choice(_HOT_CITIES)
            if tool == "scrape_web" and args["query_or_url"] in _PARAPHRASES:
                args = {"query_or_url": rng.choice(_PARAPHRASES[args["query_or_url"]])}
            workload.append((tool, dict(args)))

        # Burst of 5 unique one-off cities (> capacity 4) to flush LRU
        for _ in range(5):
            if len(workload) >= n:
                break
            city = f"{_SCAN_CITIES[scan_idx % len(_SCAN_CITIES)]}_{scan_idx}"
            scan_idx += 1
            workload.append(("get_weather", {"city": city}))

    return workload[:n]


def generate_trend_shift_workload(
    n: int = 100,
    seed: int = 42,
) -> list[tuple[str, dict[str, Any]]]:
    """
    First half queries Summer cities heavily; second half shifts completely to Winter cities.
    LFU clings to stale Summer cities; LRU adapts immediately.
    """
    rng = random.Random(seed)
    half = n // 2
    workload: list[tuple[str, dict[str, Any]]] = []

    for _ in range(half):
        tool, args = rng.choice(_SUMMER_CALLS)
        if tool == "scrape_web" and args["query_or_url"] in _PARAPHRASES:
            args = {"query_or_url": rng.choice(_PARAPHRASES[args["query_or_url"]])}
        workload.append((tool, dict(args)))

    for _ in range(n - half):
        tool, args = rng.choice(_WINTER_CALLS)
        workload.append((tool, dict(args)))

    return workload[:n]


def generate_mixed_adaptive_workload(
    n: int = 120,
    seed: int = 42,
) -> list[tuple[str, dict[str, Any]]]:
    """
    Phase 1: `scan_burst` (LFU wins -> switches LRU -> LFU).
    Phase 2: Winter shift (LRU wins -> switches LFU -> LRU).
    """
    rng = random.Random(seed)
    phase1_len = (n * 2) // 3
    phase2_len = n - phase1_len

    workload = generate_scan_burst_workload(n=phase1_len, seed=seed)
    for _ in range(phase2_len):
        tool, args = rng.choice(_WINTER_CALLS)
        workload.append((tool, dict(args)))

    return workload[:n]


WORKLOAD_GENERATORS = {
    "scan_burst": generate_scan_burst_workload,
    "trend_shift": generate_trend_shift_workload,
    "mixed_adaptive": generate_mixed_adaptive_workload,
}


def get_workload(
    name: str,
    n: int = 100,
    seed: int = 42,
    **kwargs: Any,
) -> list[tuple[str, dict[str, Any]]]:
    """Retrieve a generated Trip Planner tool workload sequence by name."""
    normalized = name.lower().strip()
    if normalized not in WORKLOAD_GENERATORS:
        raise ValueError(
            f"Unknown workload: '{name}'. Supported workloads: {list(WORKLOAD_GENERATORS.keys())}"
        )
    return WORKLOAD_GENERATORS[normalized](n=n, seed=seed, **kwargs)
