"""
L6 — Benchmark Layer

Exports:
- Workloads: get_workload, generate_scan_burst_workload, generate_trend_shift_workload, generate_mixed_adaptive_workload
- Runner: run_benchmark
- Results: BenchmarkRunResult, BenchmarkSuiteResult
"""

from src.benchmark.results import BenchmarkRunResult, BenchmarkSuiteResult
from src.benchmark.runner import run_benchmark
from src.benchmark.workloads import (
    benchmark_embed_text,
    generate_mixed_adaptive_workload,
    generate_scan_burst_workload,
    generate_trend_shift_workload,
    get_workload,
)

__all__ = [
    "run_benchmark",
    "get_workload",
    "benchmark_embed_text",
    "generate_scan_burst_workload",
    "generate_trend_shift_workload",
    "generate_mixed_adaptive_workload",
    "BenchmarkRunResult",
    "BenchmarkSuiteResult",
]
