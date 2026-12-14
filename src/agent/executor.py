"""
L4 — Tool Execution Engine

Runs registered L3 tools through L2 caching and returns (result, ToolTrace).
"""

from __future__ import annotations

import time
from typing import Any

from src.cache.manager import CacheManager, get_default_cache_manager
from src.models.cache_models import ToolTrace
from src.tools.registry import DEFAULT_REGISTRY, ToolRegistry


class ToolExecutor:
    """Dispatches tools with transparent caching (decorated or manager-backed)."""

    def __init__(
        self,
        cache_manager: CacheManager | None = None,
        registry: ToolRegistry | None = None,
    ) -> None:
        self.cache_manager = cache_manager if cache_manager is not None else get_default_cache_manager()
        self.registry = registry if registry is not None else DEFAULT_REGISTRY

    def run(self, tool: str, args: dict[str, Any] | None = None) -> tuple[Any, ToolTrace]:
        """Execute a tool with caching and return (result, ToolTrace)."""
        clean_args = args or {}
        start = time.perf_counter()
        func = self.registry.get(tool).func

        # Decorated tool handles its own lookup/store via @adaptive_cache
        if hasattr(func, "_last_hit"):
            result = self.registry.execute(tool, clean_args)
            hit = getattr(func, "_last_hit", False)
            match_type = getattr(func, "_last_match_type", "exact" if hit else "miss")
            similarity = getattr(func, "_last_similarity", 1.0 if hit else 0.0)
            latency = getattr(func, "_last_latency_ms", (time.perf_counter() - start) * 1000.0)
            return result, ToolTrace(
                tool_name=tool, args=clean_args, result=result,
                cache_hit=hit, latency_ms=latency, match_type=match_type, similarity=similarity,
            )

        # Undecorated tool fallback
        cached = self.cache_manager.lookup(tool, clean_args)
        if cached.hit:
            return cached.value, ToolTrace(
                tool_name=tool, args=clean_args, result=cached.value, cache_hit=True,
                latency_ms=(time.perf_counter() - start) * 1000.0,
                match_type=cached.match_type, similarity=cached.similarity,
            )

        result = self.registry.execute(tool, clean_args)
        self.cache_manager.store(tool, clean_args, result)
        return result, ToolTrace(
            tool_name=tool, args=clean_args, result=result, cache_hit=False,
            latency_ms=(time.perf_counter() - start) * 1000.0,
        )
