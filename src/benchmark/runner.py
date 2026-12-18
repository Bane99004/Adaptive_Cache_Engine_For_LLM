"""
L6 — Benchmark Runner

Replays deterministic Trip Planner tool workloads (`get_weather` + `scrape_web`)
across NONE, LRU, LFU, and ADAPTIVE policies using isolated CacheManager instances.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from src.benchmark.results import BenchmarkRunResult, BenchmarkSuiteResult
from src.benchmark.workloads import benchmark_embed_text, get_workload
from src.cache.adaptive import AdaptiveCache
from src.cache.manager import CacheManager
from src.config.cache_config import CacheConfig, CachePolicy, MatchMode

DEFAULT_BENCHMARK_POLICIES = [
    CachePolicy.NONE,
    CachePolicy.LRU,
    CachePolicy.LFU,
    CachePolicy.ADAPTIVE,
]


def _simulate_tool_output(tool: str, args: dict[str, Any], miss_delay_s: float) -> Any:
    if miss_delay_s > 0:
        time.sleep(miss_delay_s)
    if tool == "get_weather":
        return {"city": args.get("city", ""), "temperature_c": 22.0, "condition": "Clear sky"}
    return {"query": args.get("query_or_url", ""), "content": f"Travel guide for {args}"}

def run_benchmark(
    workload: str = "all",
    iterations: int = 200,
    policies: list[CachePolicy | str] | None = None,
    capacity: int = 4,
    window_size: int = 15,
    hit_rate_threshold: float = 0.05,
    similarity_threshold: float = 0.80,
    miss_delay_seconds: float = 0.002,
    seed: int = 42,
    output_dir: str | Path | None = "./",
) -> dict[str, Any]:
    """Replay Trip Planner tool workloads across policies and collect comparative metrics."""
    target_workloads = (
        ["scan_burst", "trend_shift", "mixed_adaptive"]
        if workload.lower() == "all"
        else [workload.lower()]
    )
    target_policies = (
        DEFAULT_BENCHMARK_POLICIES
        if policies is None
        else [p if isinstance(p, CachePolicy) else CachePolicy(p.upper()) for p in policies]
    )

    suite = BenchmarkSuiteResult()
    for wl_name in target_workloads:
        sequence = get_workload(wl_name, n=iterations, seed=seed)
        none_time_ms: float | None = None

        for pol in target_policies:
            cfg = CacheConfig(
                capacity=capacity,
                policy=pol,
                window_size=window_size,
                hit_rate_threshold=hit_rate_threshold,
                similarity_threshold=similarity_threshold,
                tool_delay_seconds=0.0,
            )
            cache_mgr = CacheManager(cfg)
            cache_mgr._semantic.embed = lambda a: benchmark_embed_text(next(iter(a.values())))

            latencies_ms: list[float] = []
            t_start = time.perf_counter()

            for tool, args in sequence:
                req_start = time.perf_counter()
                mode = MatchMode.SEMANTIC if tool == "scrape_web" else MatchMode.EXACT
                res = cache_mgr.lookup(
                    tool,
                    args,
                    match_mode=mode,
                    similarity_threshold=similarity_threshold,
                )
                if not res.hit:
                    val = _simulate_tool_output(tool, args, miss_delay_seconds)
                    cache_mgr.store(tool, args, val, match_mode=mode)
                latencies_ms.append((time.perf_counter() - req_start) * 1000.0)

            total_elapsed_ms = (time.perf_counter() - t_start) * 1000.0
            avg_latency_ms = sum(latencies_ms) / len(latencies_ms) if latencies_ms else 0.0
            stats = cache_mgr.stats()

            if pol == CachePolicy.NONE:
                none_time_ms = total_elapsed_ms
            speedup = (
                (none_time_ms / total_elapsed_ms)
                if (none_time_ms is not None and total_elapsed_ms > 0)
                else 1.0
            )

            switch_history = (
                list(cache_mgr._cache._switch_history)
                if isinstance(cache_mgr._cache, AdaptiveCache)
                else []
            )

            suite.runs.append(
                BenchmarkRunResult(
                    policy=pol.value,
                    workload=wl_name,
                    total_requests=iterations,
                    hits=stats["hits"],
                    misses=stats["misses"],
                    evictions=stats["evictions"],
                    hit_rate=stats["hit_rate"],
                    avg_latency_ms=avg_latency_ms,
                    total_time_ms=total_elapsed_ms,
                    speedup_vs_none=speedup,
                    exact_hits=stats["exact_hits"],
                    semantic_hits=stats["semantic_hits"],
                    switch_history=switch_history,
                    extra_stats={
                        "active_policy": stats.get("active_policy", pol.value),
                        "shadow_stats": stats.get("shadow_stats"),
                        "switch_history_count": len(switch_history),
                    },
                )
            )

    if output_dir is not None:
        out_path = Path(output_dir)
        suite.to_json(out_path / "benchmark_results.json")
        suite.to_csv(out_path / "benchmark_results.csv")

    return suite.to_dict()
