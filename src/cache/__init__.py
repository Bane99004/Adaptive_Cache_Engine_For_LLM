"""
L1 & L2 — Cache Layer Exports
"""

from src.cache.adaptive import AdaptiveCache
from src.cache.base import BaseCache
from src.cache.decorator import adaptive_cache
from src.cache.lfu import LFUCache
from src.cache.lru import LRUCache
from src.cache.manager import (
    CacheManager,
    get_default_cache_manager,
    reset_default_cache_manager,
    set_default_cache_manager,
)
from src.cache.metrics import CacheMetrics
from src.cache.semantic import SemanticMatcher

__all__ = [
    "BaseCache",
    "LRUCache",
    "LFUCache",
    "AdaptiveCache",
    "CacheMetrics",
    "CacheManager",
    "SemanticMatcher",
    "adaptive_cache",
    "get_default_cache_manager",
    "reset_default_cache_manager",
    "set_default_cache_manager",
]
