"""
L5 — Benchmark Router

Triggers deterministic workload replay across caching policies.
"""

from __future__ import annotations

from fastapi import APIRouter

from src.api.schemas import BenchmarkRequest, BenchmarkResponseSchema
from src.benchmark.runner import run_benchmark

router = APIRouter(tags=["Benchmark"])


@router.post("/benchmark", response_model=BenchmarkResponseSchema)
def trigger_benchmark(payload: BenchmarkRequest) -> BenchmarkResponseSchema:
    """Run deterministic workload benchmarks across caching policies."""
    results = run_benchmark(workload=payload.workload, iterations=payload.iterations)
    return BenchmarkResponseSchema(
        status="completed",
        message=f"Benchmark '{payload.workload}' completed successfully.",
        results=results,
    )
