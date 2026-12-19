"""
L2 — Cache Manager

Coordinates key generation, exact/semantic lookup, TTL checks, policy routing
(NONE, LRU, LFU, ADAPTIVE), and telemetry.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Callable

from adaptive_cache.adaptive import AdaptiveCache
from adaptive_cache.base import BaseCache
from adaptive_cache.lfu import LFUCache
from adaptive_cache.lru import LRUCache
from adaptive_cache.metrics import CacheMetrics
from adaptive_cache.semantic import SemanticMatcher
from adaptive_cache.config import CacheConfig, CachePolicy, MatchMode, default_config
from adaptive_cache.models import CacheResult


def _parse_mode(mode: MatchMode | str) -> MatchMode:
    if isinstance(mode, MatchMode):
        return mode
    try:
        return MatchMode(str(mode).strip().lower())
    except ValueError as exc:
        raise ValueError(f"Unsupported match_mode '{mode}'. Expected 'exact' or 'semantic'.") from exc


@dataclass
class _CacheEntry:
    """Stores a cached result alongside TTL, original args, and optional embedding."""

    value: Any
    expires_at: float | None = None
    args: dict[str, Any] | None = None
    embedding: list[float] | None = None

    def is_expired(self) -> bool:
        return self.expires_at is not None and time.time() > self.expires_at


class CacheManager:
    """L2 Cache Manager supporting exact and semantic lookups across eviction policies."""

    def __init__(
        self,
        config: CacheConfig | None = None,
        google_api_key: str | None = None,
        *,
        policy: str | CachePolicy | None = None,
        initial_policy: str | None = None,
        capacity: int | None = None,
        ttl_seconds: float | None = None,
        window_size: int | None = None,
        hit_rate_threshold: float | None = None,
        similarity_threshold: float | None = None,
        api_key: str | None = None,
        openai_api_key: str | None = None,
        embedding_model: str = "gemini-embedding-2",
        openai_embedding_model: str = "text-embedding-3-small",
    ) -> None:
        base = config if config is not None else default_config()
        resolved_policy = (
            policy
            if isinstance(policy, CachePolicy)
            else (CachePolicy(policy.upper()) if policy is not None else base.policy)
        )
        self._config = CacheConfig(
            capacity=capacity if capacity is not None else base.capacity,
            ttl_seconds=ttl_seconds if ttl_seconds is not None else base.ttl_seconds,
            window_size=window_size if window_size is not None else base.window_size,
            hit_rate_threshold=(
                hit_rate_threshold if hit_rate_threshold is not None else base.hit_rate_threshold
            ),
            tool_delay_seconds=base.tool_delay_seconds,
            policy=resolved_policy,
            initial_policy=initial_policy if initial_policy is not None else base.initial_policy,
            match_mode=base.match_mode,
            similarity_threshold=(
                similarity_threshold if similarity_threshold is not None else base.similarity_threshold
            ),
        )
        self._cache: BaseCache | None = None
        self._none_metrics = CacheMetrics()
        self._semantic = SemanticMatcher(
            api_key=api_key or google_api_key,
            model=embedding_model,
            openai_model=openai_embedding_model,
            openai_api_key=openai_api_key,
        )
        self._exact_hits = 0
        self._semantic_hits = 0
        self._init_cache()

    def __call__(
        self,
        ttl: float | None = None,
        match_mode: str | MatchMode | None = None,
        similarity_threshold: float | None = None,
    ) -> Callable:
        """Decorate a function so it caches using this CacheManager instance."""
        from adaptive_cache.decorator import adaptive_cache

        return adaptive_cache(
            ttl=ttl,
            match_mode=match_mode,
            similarity_threshold=similarity_threshold,
            manager=self,
        )

    def _init_cache(self) -> None:
        policy, cap = self._config.policy, self._config.capacity
        if policy == CachePolicy.NONE:
            self._cache = None
        elif policy == CachePolicy.LRU:
            self._cache = LRUCache(cap)
        elif policy == CachePolicy.LFU:
            self._cache = LFUCache(cap)
        elif policy == CachePolicy.ADAPTIVE:
            self._cache = AdaptiveCache(
                cap,
                window_size=self._config.window_size,
                switch_threshold=self._config.hit_rate_threshold,
                initial_policy=self._config.initial_policy,
            )
        else:
            raise ValueError(f"Unsupported cache policy: {policy}")

    @staticmethod
    def build_key(tool: str, args: dict[str, Any] | None = None) -> str:
        """Build a canonical cache key from tool name and sorted JSON args."""
        serialized = json.dumps(args or {}, sort_keys=True, default=str)
        return f"{tool}:{serialized}"

    def _find_semantic_match(
        self,
        tool: str,
        args: dict[str, Any],
        exact_key: str,
    ) -> tuple[str, Any, float] | None:
        if self._cache is None:
            return None

        prefix = f"{tool}:"
        candidates: list[tuple[str, _CacheEntry]] = []
        for k in self._cache.keys():
            if k == exact_key or not k.startswith(prefix):
                continue
            entry = self._cache.peek(k)
            if isinstance(entry, _CacheEntry) and not entry.is_expired() and entry.args is not None:
                candidates.append((k, entry))

        if not candidates:
            return None

        query_vec = self._semantic.embed(args)
        if query_vec is None:
            return None

        best: tuple[str, Any, float] | None = None
        for cand_key, entry in candidates:
            if entry.embedding is None:
                entry.embedding = self._semantic.embed(entry.args)
            sim = self._semantic.score(query_vec, entry.embedding)
            if best is None or sim > best[2]:
                best = (cand_key, entry.value, sim)
        return best

    def lookup(
        self,
        tool: str,
        args: dict[str, Any] | None = None,
        match_mode: MatchMode | str | None = None,
        similarity_threshold: float | None = None,
    ) -> CacheResult:
        """Look up a tool call using exact or semantic matching."""
        start = time.perf_counter()
        clean_args = args or {}
        exact_key = self.build_key(tool, clean_args)

        mode = _parse_mode(match_mode if match_mode is not None else self._config.match_mode)
        threshold = float(
            similarity_threshold if similarity_threshold is not None else self._config.similarity_threshold
        )
        if not 0.0 <= threshold <= 1.0:
            raise ValueError(f"similarity_threshold must be between 0.0 and 1.0, got {threshold}")

        def elapsed() -> float:
            return (time.perf_counter() - start) * 1000.0

        if self._config.policy == CachePolicy.NONE or self._cache is None:
            self._none_metrics.record_miss()
            return CacheResult(key=exact_key, value=None, hit=False, latency_ms=elapsed())

        # 1. Exact lookup
        peeked = self._cache.peek(exact_key)
        expired = isinstance(peeked, _CacheEntry) and peeked.is_expired()
        if peeked is not None and not expired:
            entry = self._cache.get(exact_key)
            val = entry.value if isinstance(entry, _CacheEntry) else entry
            self._exact_hits += 1
            return CacheResult(
                key=exact_key, value=val, hit=True, latency_ms=elapsed(),
                matched_key=exact_key, match_type="exact", similarity=1.0,
            )

        # 2. Semantic fallback
        best_sim = 0.0
        if mode == MatchMode.SEMANTIC:
            match = self._find_semantic_match(tool, clean_args, exact_key)
            if match is not None:
                matched_key, val, sim = match
                best_sim = round(sim, 4)
                if sim >= threshold:
                    self._cache.get(matched_key)
                    self._semantic_hits += 1
                    return CacheResult(
                        key=exact_key, value=val, hit=True, latency_ms=elapsed(),
                        matched_key=matched_key, match_type="semantic", similarity=best_sim,
                    )

        # 3. Miss
        if peeked is None:
            self._cache.get(exact_key)
        else:
            self._cache.metrics.record_miss()
        return CacheResult(
            key=exact_key, value=None, hit=False, latency_ms=elapsed(), similarity=best_sim
        )

    def store(
        self,
        tool: str,
        args: dict[str, Any] | None,
        value: Any,
        ttl_seconds: float | None = None,
        match_mode: MatchMode | str | None = None,
    ) -> None:
        """Store a tool result with TTL and optional semantic embedding."""
        if self._config.policy == CachePolicy.NONE or self._cache is None:
            return

        clean_args = args or {}
        mode = _parse_mode(match_mode if match_mode is not None else self._config.match_mode)
        ttl = ttl_seconds if ttl_seconds is not None else self._config.ttl_seconds
        expires_at = time.time() + ttl if ttl > 0 else None
        embedding = self._semantic.embed(clean_args) if mode == MatchMode.SEMANTIC else None

        key = self.build_key(tool, clean_args)
        self._cache.put(
            key,
            _CacheEntry(value=value, expires_at=expires_at, args=clean_args, embedding=embedding),
        )

    @property
    def config(self) -> CacheConfig:
        return self._config

    def update_config(self, new_config: CacheConfig) -> None:
        """Update configuration and reinitialize backend only if policy or capacity changes."""
        reinit = new_config.policy != self._config.policy or new_config.capacity != self._config.capacity
        self._config = new_config
        if reinit:
            self._init_cache()

    def clear(self) -> None:
        """Clear all cached entries and reset metrics."""
        if self._cache is not None:
            self._cache.clear()
        self._none_metrics.reset()
        self._exact_hits = 0
        self._semantic_hits = 0

    def stats(self) -> dict[str, Any]:
        """Export cache performance metrics and active configuration."""
        is_none = self._config.policy == CachePolicy.NONE or self._cache is None
        snap = self._none_metrics.snapshot() if is_none else self._cache.metrics.snapshot()
        policy_str = self._config.policy.value
        data: dict[str, Any] = {
            "policy": policy_str,
            "active_policy": "NONE" if is_none else getattr(self._cache, "active_policy", policy_str),
            "match_mode": self._config.match_mode.value,
            "similarity_threshold": self._config.similarity_threshold,
            "capacity": self._config.capacity,
            "size": 0 if is_none else self._cache.size(),
            "ttl_seconds": self._config.ttl_seconds,
            "hits": snap["hits"],
            "exact_hits": 0 if is_none else self._exact_hits,
            "semantic_hits": 0 if is_none else self._semantic_hits,
            "misses": snap["misses"],
            "evictions": snap["evictions"],
            "total": snap["total"],
            "hit_rate": snap["hit_rate"],
        }
        if isinstance(self._cache, AdaptiveCache):
            data["shadow_stats"] = self._cache.shadow_stats
            data["switch_history_count"] = len(self._cache._switch_history)
        return data


_DEFAULT_CACHE_MANAGER: CacheManager | None = None


def get_default_cache_manager(config: CacheConfig | None = None) -> CacheManager:
    """Get or create the shared application CacheManager."""
    global _DEFAULT_CACHE_MANAGER
    if _DEFAULT_CACHE_MANAGER is None:
        _DEFAULT_CACHE_MANAGER = CacheManager(config or default_config())
    return _DEFAULT_CACHE_MANAGER


def set_default_cache_manager(manager: CacheManager) -> CacheManager:
    """Register *manager* as the shared application CacheManager."""
    global _DEFAULT_CACHE_MANAGER
    _DEFAULT_CACHE_MANAGER = manager
    return manager


def reset_default_cache_manager() -> None:
    """Reset the shared application CacheManager."""
    global _DEFAULT_CACHE_MANAGER
    _DEFAULT_CACHE_MANAGER = None
