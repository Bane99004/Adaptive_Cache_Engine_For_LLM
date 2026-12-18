"""
L3 — Tools Package

Exports the two real tools:
- get_weather  (Exact match | TTL = 300s)
- scrape_web   (Semantic match | TTL = 600s)
"""

from src.cache import CacheManager, set_default_cache_manager

cache = set_default_cache_manager(
    CacheManager(
        policy="ADAPTIVE",
        initial_policy="lru",
        capacity=64,
        embedding_model="gemini-embedding-2",
        openai_embedding_model="text-embedding-3-small",
    )
)

from src.tools.weather import get_weather
from src.tools.webscrape import scrape_web

TOOLS = [get_weather, scrape_web]

__all__ = ["cache", "get_weather", "scrape_web", "TOOLS"]
