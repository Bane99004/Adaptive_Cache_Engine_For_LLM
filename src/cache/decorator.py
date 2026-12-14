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

from src.cache.manager import CacheManager, get_default_cache_manager
from src.config.cache_config import CacheConfig, CachePolicy, MatchMode, default_config


def _args_to_dict(func: Callable, args: tuple, kwargs: dict[str, Any]) -> dict[str, Any]:
    bound = inspect.signature(func).bind(*args, **kwargs)
    bound.apply_defaults()
    return dict(bound.arguments)


class _CachedFunction:
    """Callable wrapper returned by @adaptive_cache."""

    def __init__(
        self,
        func: Callable,
        manager: CacheManager | None = None,
        shared: bool = True,
        ttl: float | None = None,
        match_mode: MatchMode | None = None,
        similarity_threshold: float | None = None,
        config: CacheConfig | None = None,
    ) -> None:
        self.func = func
        self._custom_manager = manager
        self._shared = shared
        self._ttl = ttl
        self._match_mode = match_mode
        self._similarity_threshold = similarity_threshold
        self._config = config
        self._isolated_manager = (
            CacheManager(config or default_config()) if (not shared and manager is None) else None
        )

        self._last_hit = False
        self._last_match_type = "miss"
        self._last_similarity = 0.0
        self._last_latency_ms = 0.0
        self._func_exact_hits = 0
        self._func_semantic_hits = 0
        self._func_misses = 0

        functools.update_wrapper(self, func)

    @property
    def cache_manager(self) -> CacheManager:
        if self._custom_manager is not None:
            return self._custom_manager
        if self._shared:
            return get_default_cache_manager(self._config)
        return self._isolated_manager  # type: ignore[return-value]

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        mgr = self.cache_manager
        args_dict = _args_to_dict(self.func, args, kwargs)
        start = time.perf_counter()

        res = mgr.lookup(
            self.func.__name__,
            args_dict,
            match_mode=self._match_mode,
            similarity_threshold=self._similarity_threshold,
        )
        if res.hit:
            if res.match_type == "semantic":
                self._func_semantic_hits += 1
            else:
                self._func_exact_hits += 1
            self._last_hit = True
            self._last_match_type = res.match_type
            self._last_similarity = res.similarity
            self._last_latency_ms = (time.perf_counter() - start) * 1000.0
            return res.value

        self._func_misses += 1
        value = self.func(*args, **kwargs)
        mgr.store(self.func.__name__, args_dict, value, ttl_seconds=self._ttl, match_mode=self._match_mode)

        self._last_hit = False
        self._last_match_type = "miss"
        self._last_similarity = 0.0
        self._last_latency_ms = (time.perf_counter() - start) * 1000.0
        return value

    def cache_stats(self) -> dict[str, Any]:
        return self.cache_manager.stats()

    def function_stats(self) -> dict[str, Any]:
        mgr = self.cache_manager
        hits = self._func_exact_hits + self._func_semantic_hits
        total = hits + self._func_misses
        prefix = f"{self.func.__name__}:"
        cached_entries = (
            sum(1 for k in mgr._cache.keys() if k.startswith(prefix)) if mgr._cache is not None else 0
        )
        return {
            "function": self.func.__name__,
            "ttl_seconds": self._ttl,
            "match_mode": (self._match_mode or mgr.config.match_mode).value,
            "similarity_threshold": (
                self._similarity_threshold
                if self._similarity_threshold is not None
                else mgr.config.similarity_threshold
            ),
            "hits": hits,
            "exact_hits": self._func_exact_hits,
            "semantic_hits": self._func_semantic_hits,
            "misses": self._func_misses,
            "total": total,
            "hit_rate": round(hits / total, 4) if total > 0 else 0.0,
            "cached_entries": cached_entries,
        }

    def reset_stats(self) -> None:
        self._func_exact_hits = 0
        self._func_semantic_hits = 0
        self._func_misses = 0

    def cache_clear(self) -> None:
        self.cache_manager.clear()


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
            resolved_mode = match_mode if isinstance(match_mode, MatchMode) else MatchMode(str(match_mode).strip().lower())
        except ValueError as exc:
            raise ValueError(f"Unsupported match_mode '{match_mode}'. Expected 'exact' or 'semantic'.") from exc

    if similarity_threshold is not None and not 0.0 <= float(similarity_threshold) <= 1.0:
        raise ValueError(f"similarity_threshold must be between 0.0 and 1.0, got {similarity_threshold}")

    base = default_config()
    cfg = CacheConfig(
        capacity=capacity if capacity is not None else base.capacity,
        policy=CachePolicy(policy.upper()) if policy is not None else base.policy,
        ttl_seconds=ttl if ttl is not None else base.ttl_seconds,
        match_mode=resolved_mode or base.match_mode,
        similarity_threshold=float(similarity_threshold) if similarity_threshold is not None else base.similarity_threshold,
    )

    def decorator(func: Callable) -> _CachedFunction:
        return _CachedFunction(
            func=func,
            manager=manager,
            shared=shared,
            ttl=ttl,
            match_mode=resolved_mode,
            similarity_threshold=similarity_threshold,
            config=cfg,
        )

    return decorator
