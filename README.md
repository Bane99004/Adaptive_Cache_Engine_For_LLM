# Adaptive Cache Engine

Self-tuning **LRU ↔ LFU** cache engine with **L1 Exact** and **L2 Semantic** matching for LLM agent tools and Python functions.

## Installation

```bash
pip install adaptive-cache-engine
```

## Quick Start

```python
from adaptive_cache import CacheManager

cache = CacheManager(
    policy="ADAPTIVE",          # "NONE", "LRU", "LFU", or "ADAPTIVE"
    initial_policy="lru",       # starting algorithm inside ADAPTIVE ("lru" or "lfu")
    capacity=64,
    api_key="YOUR_GEMINI_API_KEY",  # or set GOOGLE_API_KEY / OPENAI_API_KEY in env
    embedding_model="gemini-embedding-2",
)

@cache(ttl=300.0, match_mode="exact")
def get_weather(city: str) -> dict:
    ...

@cache(ttl=600.0, match_mode="semantic", similarity_threshold=0.79)
def scrape_web(query: str) -> dict:
    ...

# Inspect live stats
print(cache.stats())
```
