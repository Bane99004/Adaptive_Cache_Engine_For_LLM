"""
L1 & L2 — Cache Layer Exports
"""

from adaptive_cache.adaptive import AdaptiveCache
from adaptive_cache.base import BaseCache
from adaptive_cache.config import CacheConfig, CachePolicy, MatchMode, default_config
from adaptive_cache.decorator import adaptive_cache
from adaptive_cache.lfu import LFUCache
from adaptive_cache.lru import LRUCache
from adaptive_cache.manager import (
    CacheManager,
    get_default_cache_manager,
    reset_default_cache_manager,
    set_default_cache_manager,
)
from adaptive_cache.metrics import CacheMetrics
from adaptive_cache.models import CacheResult
from adaptive_cache.semantic import SemanticMatcher

__all__ = [
    "BaseCache",
    "LRUCache",
    "LFUCache",
    "AdaptiveCache",
    "CacheMetrics",
    "CacheManager",
    "CacheConfig",
    "CachePolicy",
    "MatchMode",
    "CacheResult",
    "default_config",
    "SemanticMatcher",
    "adaptive_cache",
    "get_default_cache_manager",
    "reset_default_cache_manager",
    "set_default_cache_manager",
]
