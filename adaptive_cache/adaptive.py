"""
L1 — Adaptive Cache (Shared Storage + Shadow Simulators + Reconstruction)

Maintains a single active cache (LRU or LFU) alongside two lightweight
key-presence shadow caches. Every `window_size` lookups, compares shadow hit
rates and reconstructs the real cache if the alternative wins by `switch_threshold`.
"""

from __future__ import annotations
from collections import deque
from dataclasses import dataclass
from typing import Any
from adaptive_cache.base import BaseCache
from adaptive_cache.lfu import LFUCache
from adaptive_cache.lru import LRUCache
from adaptive_cache.metrics import CacheMetrics

_PRESENT = True

def _window_rate(window: deque[bool]) -> float:
    """Calculate hit rate (0.0 to 1.0) over a boolean sliding window."""
    return sum(window) / len(window) if window else 0.0

@dataclass
class _KeyMeta:
    freq: int = 1
    last_access: int = 0

class AdaptiveCache(BaseCache):
    """Self-tuning cache that switches dynamically between LRU and LFU."""

    def __init__(
        self,
        capacity: int,
        window_size: int = 200,
        switch_threshold: float = 0.05,
        initial_policy: str = "lru",
    ) -> None:
        """Initialize the real cache, LRU/LFU shadow simulators, and tracking windows."""
        super().__init__(capacity)
        self._window_size = window_size
        self._switch_threshold = switch_threshold

        init_pol = initial_policy.strip().lower()
        if init_pol not in ("lru", "lfu"):
            raise ValueError(f"initial_policy must be 'lru' or 'lfu', got '{initial_policy}'")

        self._active_policy = init_pol
        self._real_cache: BaseCache = (
            LRUCache(capacity) if init_pol == "lru" else LFUCache(capacity)
        )
        self._lru_shadow = LRUCache(capacity)
        self._lfu_shadow = LFUCache(capacity)

        self._lru_window: deque[bool] = deque(maxlen=window_size)
        self._lfu_window: deque[bool] = deque(maxlen=window_size)
        self._key_meta: dict[str, _KeyMeta] = {}
        self._access_counter = 0
        self._ops_since_eval = 0

        self.metrics = CacheMetrics()
        self._switch_history: list[dict[str, Any]] = []

    @property
    def active_policy(self) -> str:
        """Return the currently active eviction policy name ('LRU' or 'LFU')."""
        return self._active_policy.upper()

    @property
    def shadow_stats(self) -> dict[str, float]:
        """Return current sliding-window hit rates for both shadow simulators."""
        return {
            "lru_window_hit_rate": round(_window_rate(self._lru_window), 4),
            "lfu_window_hit_rate": round(_window_rate(self._lfu_window), 4),
        }

    def _touch(self, key: str, is_new: bool = False) -> None:
        """Update access frequency and recency timestamp metadata for *key*."""
        self._access_counter += 1
        if is_new or key not in self._key_meta:
            self._key_meta[key] = _KeyMeta(freq=1, last_access=self._access_counter)
        else:
            self._key_meta[key].freq += 1
            self._key_meta[key].last_access = self._access_counter

    def _evaluate(self) -> None:
        """Compare shadow hit rates and switch policy if the alternative beats the threshold."""
        lru_rate, lfu_rate = _window_rate(self._lru_window), _window_rate(self._lfu_window)
        target: str | None = None
        if self._active_policy == "lru" and lfu_rate - lru_rate >= self._switch_threshold:
            target = "lfu"
        elif self._active_policy == "lfu" and lru_rate - lfu_rate >= self._switch_threshold:
            target = "lru"

        if target is not None:
            self._switch_policy(target)
        self._ops_since_eval = 0

    def _switch_policy(self, target: str) -> None:
        """Rebuild the real cache using *target* policy while preserving entries and metadata."""
        old_policy = self._active_policy
        entries = [
            (k, v, self._key_meta.get(k, _KeyMeta()))
            for k, v in self._real_cache.items()  # type: ignore[attr-defined]
        ]
        entries.sort(key=lambda e: e[2].last_access)

        new_cache: LRUCache | LFUCache = (
            LRUCache(self._capacity) if target == "lru" else LFUCache(self._capacity)
        )
        for k, v, meta in entries:
            if target == "lfu":
                new_cache._restore(k, v, freq=meta.freq)  # type: ignore[call-arg]
            else:
                new_cache._restore(k, v)

        self._real_cache = new_cache
        self._active_policy = target

        self._switch_history.append({
            "from": old_policy,
            "to": target,
            "at_operation": self._access_counter,
            "lru_window_rate": _window_rate(self._lru_window),
            "lfu_window_rate": _window_rate(self._lfu_window),
        })

        # Rebase shadows to match current keys
        self._lru_shadow.clear()
        self._lfu_shadow.clear()
        self._lru_window.clear()
        self._lfu_window.clear()
        for k in self._real_cache.keys():
            self._lru_shadow.put(k, _PRESENT)
            self._lfu_shadow.put(k, _PRESENT)

    def peek(self, key: str) -> Any | None:
        """Return cached value for *key* without modifying shadows, order, or metrics."""
        return self._real_cache.peek(key)

    def get(self, key: str) -> Any | None:
        """Look up *key*, update both shadow windows, record metrics, and evaluate switching."""
        result = self._real_cache.get(key)
        self._lru_window.append(self._lru_shadow.get(key) is not None)
        self._lfu_window.append(self._lfu_shadow.get(key) is not None)

        if result is not None:
            self._touch(key)
            self.metrics.record_hit()
        else:
            self.metrics.record_miss()

        self._ops_since_eval += 1
        if self._ops_since_eval >= self._window_size:
            self._evaluate()
        return result

    def put(self, key: str, value: Any) -> str | None:
        """Insert *key* -> *value* into real cache and shadows, returning any evicted key."""
        is_new = key not in self._key_meta
        evicted = self._real_cache.put(key, value)
        self._lru_shadow.put(key, _PRESENT)
        self._lfu_shadow.put(key, _PRESENT)
        self._touch(key, is_new=is_new)

        if evicted is not None:
            self._key_meta.pop(evicted, None)
            self.metrics.record_eviction()
        return evicted

    def keys(self) -> list[str]:
        """Return all keys currently stored in the active real cache."""
        return self._real_cache.keys()

    def size(self) -> int:
        """Return the number of entries currently in the active real cache."""
        return self._real_cache.size()

    def clear(self) -> None:
        """Reset real cache, shadow simulators, sliding windows, metadata, and metrics."""
        self._real_cache.clear()
        self._lru_shadow.clear()
        self._lfu_shadow.clear()
        self._lru_window.clear()
        self._lfu_window.clear()
        self._key_meta.clear()
        self._access_counter = 0
        self._ops_since_eval = 0
        self.metrics.reset()
