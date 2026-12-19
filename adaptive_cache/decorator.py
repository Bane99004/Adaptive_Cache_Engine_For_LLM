"""
Reusable Cache Decorator — @adaptive_cache

Wraps any Python function with the Adaptive Cache system (LRU, LFU, Adaptive,
TTL, and exact/semantic matching). Shares a unified CacheManager pool by default.
"""

from __future__ import annotations

import functools
import inspect
import time
from typing import Any, Callable

from adaptive_cache.manager import CacheManager, get_default_cache_manager
from adaptive_cache.config import CacheConfig, CachePolicy, MatchMode, default_config


def _args_to_dict(func: Callable, args: tuple, kwargs: dict[str, Any]) -> dict[str, Any]:
    bound = inspect.signature(func).bind(*args, **kwargs)
    bound.apply_defaults()
    return dict(bound.arguments)


def adaptive_cache(
    policy: str | None = None,
    capacity: int | None = None,
    ttl: float | None = None,
    match_mode: str | MatchMode | None = None,
    similarity_threshold: float | None = None,
    manager: CacheManager | None = None,
    shared: bool = True,
) -> Callable:
    """Decorator factory adding adaptive caching (exact or semantic) to any function."""
    resolved_mode: MatchMode | None = None
    if match_mode is not None:
        try:
            resolved_mode = (
                match_mode
                if isinstance(match_mode, MatchMode)
                else MatchMode(str(match_mode).strip().lower())
            )
        except ValueError as exc:
            raise ValueError(
                f"Unsupported match_mode '{match_mode}'. Expected 'exact' or 'semantic'."
            ) from exc

    if similarity_threshold is not None and not 0.0 <= float(similarity_threshold) <= 1.0:
        raise ValueError(
            f"similarity_threshold must be between 0.0 and 1.0, got {similarity_threshold}"
        )

    base = default_config()
    cfg = CacheConfig(
        capacity=capacity if capacity is not None else base.capacity,
        policy=CachePolicy(policy.upper()) if policy is not None else base.policy,
        ttl_seconds=ttl if ttl is not None else base.ttl_seconds,
        match_mode=resolved_mode or base.match_mode,
        similarity_threshold=(
            float(similarity_threshold)
            if similarity_threshold is not None
            else base.similarity_threshold
        ),
    )

    def decorator(func: Callable) -> Callable:
        isolated_manager = (
            CacheManager(cfg) if (not shared and manager is None) else None
        )
        state: dict[str, Any] = {
            "exact_hits": 0,
            "semantic_hits": 0,
            "misses": 0,
        }

        def get_manager() -> CacheManager:
            if manager is not None:
                return manager
            if shared:
                return get_default_cache_manager(cfg)
            return isolated_manager  # type: ignore[return-value]

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            mgr = get_manager()
            args_dict = _args_to_dict(func, args, kwargs)
            start = time.perf_counter()

            res = mgr.lookup(
                func.__name__,
                args_dict,
                match_mode=resolved_mode,
                similarity_threshold=similarity_threshold,
            )
            if res.hit:
                if res.match_type == "semantic":
                    state["semantic_hits"] += 1
                else:
                    state["exact_hits"] += 1
                wrapper._last_hit = True
                wrapper._last_match_type = res.match_type
                wrapper._last_similarity = res.similarity
                wrapper._last_latency_ms = (time.perf_counter() - start) * 1000.0
                return res.value

            state["misses"] += 1
            value = func(*args, **kwargs)
            mgr.store(
                func.__name__,
                args_dict,
                value,
                ttl_seconds=ttl,
                match_mode=resolved_mode,
            )

            wrapper._last_hit = False
            wrapper._last_match_type = "miss"
            wrapper._last_similarity = res.similarity
            wrapper._last_latency_ms = (time.perf_counter() - start) * 1000.0
            return value

        def function_stats() -> dict[str, Any]:
            mgr = get_manager()
            hits = state["exact_hits"] + state["semantic_hits"]
            total = hits + state["misses"]
            prefix = f"{func.__name__}:"
            cached_entries = (
                sum(1 for k in mgr._cache.keys() if k.startswith(prefix))
                if mgr._cache is not None
                else 0
            )
            return {
                "function": func.__name__,
                "ttl_seconds": ttl,
                "match_mode": (resolved_mode or mgr.config.match_mode).value,
                "similarity_threshold": (
                    similarity_threshold
                    if similarity_threshold is not None
                    else mgr.config.similarity_threshold
                ),
                "hits": hits,
                "exact_hits": state["exact_hits"],
                "semantic_hits": state["semantic_hits"],
                "misses": state["misses"],
                "total": total,
                "hit_rate": round(hits / total, 4) if total > 0 else 0.0,
                "cached_entries": cached_entries,
            }

        def reset_stats() -> None:
            state["exact_hits"] = 0
            state["semantic_hits"] = 0
            state["misses"] = 0

        def cache_stats() -> dict[str, Any]:
            return get_manager().stats()

        def cache_clear() -> None:
            get_manager().clear()

        wrapper.func = func  # type: ignore[attr-defined]
        wrapper._last_hit = False  # type: ignore[attr-defined]
        wrapper._last_match_type = "miss"  # type: ignore[attr-defined]
        wrapper._last_similarity = 0.0  # type: ignore[attr-defined]
        wrapper._last_latency_ms = 0.0  # type: ignore[attr-defined]
        wrapper.function_stats = function_stats  # type: ignore[attr-defined]
        wrapper.reset_stats = reset_stats  # type: ignore[attr-defined]
        wrapper.cache_stats = cache_stats  # type: ignore[attr-defined]
        wrapper.cache_clear = cache_clear  # type: ignore[attr-defined]
        return wrapper

    return decorator
