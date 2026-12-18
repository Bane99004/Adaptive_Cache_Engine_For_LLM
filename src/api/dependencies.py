"""
L5 — API Dependencies
"""

from __future__ import annotations

from src.agent import Agent
from src.cache.manager import (
    CacheManager,
    get_default_cache_manager,
    reset_default_cache_manager,
)
from src.config.cache_config import default_config

_AGENT: Agent | None = None


def get_cache_manager() -> CacheManager:
    """Provide the application-wide CacheManager singleton."""
    return get_default_cache_manager(default_config())


def get_agent() -> Agent:
    """Provide the application-wide Agent singleton."""
    global _AGENT
    if _AGENT is None:
        _AGENT = Agent()
    return _AGENT


def reset_dependencies() -> None:
    """Reset singletons for test isolation."""
    global _AGENT
    _AGENT = None
    reset_default_cache_manager()
