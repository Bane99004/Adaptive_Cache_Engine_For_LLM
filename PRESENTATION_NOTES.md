# Adaptive Cache Engine for LLM Agents — Presentation (PPT) Notes

> Slide-by-slide speaker notes, DSA breakdown, architecture diagram, and repeatable benchmark metrics for the **Adaptive Cache Management** presentation.

---

## Slide 1: Introduction & Problem Statement

- **Project Title:** Adaptive Cache Engine for LLM Tool-Calling Agents (Trip Planner Demo)
- **The Problem with LLM Tool Calls:**
  - Modern LLM agents call external tools (APIs, web scrapers, databases) on every user prompt.
  - These calls add high network latency (300ms–2000ms+), consume external API quotas, and repeat the same or paraphrased work across users.
- **Why Standard Caching Isn't Enough for LLM Agents:**
  1. **Workload patterns change:** Traffic shifts between repeated popular queries, one-off scan bursts, and sudden trend shifts — no single static eviction policy (`LRU` or `LFU`) stays optimal.
  2. **Queries are phrased differently:** Users ask `"Tokyo travel guide"` and `"top attractions in Tokyo"` — exact-key caching misses semantically identical requests.
- **Our Solution:** A layered **Adaptive Cache Engine** with:
  - Dynamic **LRU ↔ LFU switching** using shadow simulators (`AdaptiveCache`)
  - **Plug-and-play `@adaptive_cache` decorator** supporting both **Exact** and **Semantic** matching (`google-genai` embeddings)
  - Real **Gemini 2.5 Flash Trip Planner Agent** + **FastAPI** + **Streamlit Live Dashboard**

---

## Slide 2: Why Adaptive Caching? (The Core Motivation)

No single static eviction policy handles all traffic shapes:

| Policy | How It Evicts | When It Wins | When It Fails |
| :--- | :--- | :--- | :--- |
| **LRU** (Least Recently Used) | Evicts oldest untouched key | Sudden **trend shifts** (new hot topics replace stale ones immediately) | **Scan bursts** (a batch of one-off queries flushes out popular keys) |
| **LFU** (Least Frequently Used) | Evicts lowest access count | **Popular cities + scan bursts** (high-frequency items survive bursts) | **Trend shifts** (clings to stale high-frequency items, evicting new ones) |
| **ADAPTIVE** (Ours) | Runs lightweight `LRU` + `LFU` shadow simulators and switches dynamically | **All workloads** — switches `LRU → LFU` during scans and `LFU → LRU` on trend shifts | Minimal window evaluation overhead |

### Key Bullet Points for PPT
- **Fixed LRU fails during one-off scan bursts** — a burst of unique queries pushes popular cities out of the cache.
- **Fixed LFU fails during trend shifts** — stale high-frequency items pollute the cache and immediately evict newly trending items.
- **ADAPTIVE detects shifts via shadow simulators**, dynamically switches **`LRU → LFU`** and **`LFU → LRU`**, and **beats or matches the best single policy overall**.

---

## Slide 3: System Architecture (L0–L7 Layered Design)

```text
+-----------------------------------------------------------------------+
| L7: Streamlit Dashboard (dashboard/)                                  |
|     Trip Planner Chat | Live Stats & Shadow Rates | Benchmark Charts  |
+-----------------------------------+-----------------------------------+
                                    | HTTP (httpx)
                                    v
+-----------------------------------------------------------------------+
| L5: FastAPI REST API (api.py -> src/api/)                             |
|     POST /chat | GET /stats | PUT /config | DELETE /cache | /benchmark|
+-----------------+-----------------------------------+-----------------+
                  |                                   |
                  v                                   v
+----------------------------------+  +---------------------------------+
| L4: Gemini Trip Planner Agent    |  | L6: Deterministic Benchmark     |
|     (src/agent/agent.py)         |  |     (src/benchmark/)            |
|     Gemini 2.5 Flash tool loop   |  |     scan_burst, trend_shift,    |
|     (User Prompt -> Tools -> Out)|  |     mixed_adaptive workloads    |
+-----------------+----------------+  +---------------+-----------------+
                  |                                   |
                  v                                   |
+----------------------------------+                  |
| L3: Real Tools (src/tools/)      |                  |
|  - get_weather  (Exact, TTL=300s)|                  |
|  - scrape_web (Semantic,TTL=600s)|                  |
+-----------------+----------------+                  |
                  | @adaptive_cache                   |
                  v                                   v
+-----------------------------------------------------------------------+
| L2: Cache Decorator, Manager & Semantic Engine (src/cache/)           |
|  - decorator.py: @functools.wraps transparent function wrapper        |
|  - manager.py:   canonical keys, TTL, Exact -> Semantic lookup        |
|  - semantic.py:  google-genai (gemini-embedding-001) + NumPy cosine   |
+-----------------------------------+-----------------------------------+
                                    | get / peek / put / keys / size
                                    v
+-----------------------------------------------------------------------+
| L1: Pure Cache Data Structures (src/cache/)                           |
|  - BaseCache (ABC): uniform contract (get, peek, put, keys, size)     |
|  - LRUCache:  HashMap + Doubly Linked List                            |
|  - LFUCache:  Value Map + Frequency Buckets (OrderedDict)             |
|  - AdaptiveCache: 1 Real Cache + LRU/LFU Shadows + Sliding Windows    |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| L0: Shared Configuration & Models (src/config/, src/models/)          |
|     CacheConfig, CachePolicy, MatchMode, CacheResult                  |
+-----------------------------------------------------------------------+
```

### Runtime Flow (Trip Planner Demo)
1. User enters a city (e.g. `"Plan a trip to Tokyo"`).
2. Gemini selects **two tools** in parallel/sequence:
   - `get_weather("Tokyo")` → **Exact Match** (`TTL = 300s`, Open-Meteo live API)
   - `scrape_web("Tokyo travel guide")` → **Semantic Match** (`TTL = 600s`, Wikipedia live scrape)
3. `@adaptive_cache` intercepts each tool call:
   - On **Exact Hit** or **Semantic Hit** (`cosine >= threshold`): returns cached result in `< 1 ms` (skips HTTP/scraping).
   - On **Miss**: executes real API/scraper once, stores `_CacheEntry(value, expires_at, args, embedding)` in memory.
4. Gemini combines live weather + scraped city info into a practical trip plan.

---

## Slide 4: Data Structures & Algorithms Used (DSA Deep Dive)

| Component | Data Structures Used | Time Complexity | Key Design Highlight |
| :--- | :--- | :--- | :--- |
| **LRU Cache** (`lru.py`, `dll.py`) | `dict[str, Node]` (**Hash Map**) + **Doubly Linked List** (`head`/`tail` sentinels) | `get`: **O(1)**<br>`put`: **O(1)**<br>`peek`: **O(1)** | `head.next` is always the least-recently-used node; `tail.prev` is most-recently-used. Unlinking/moving nodes requires no traversal. |
| **LFU Cache** (`lfu.py`) | Value Hash Map + Frequency Hash Map + **`OrderedDict` buckets** per frequency + `_min_freq` pointer | `get`: **O(1)** amortized<br>`put`: **O(1)** amortized<br>`peek`: **O(1)** | `_freq_buckets[freq]` keeps insertion order (`popitem(last=False)` breaks ties using FIFO); `_min_freq` finds eviction target in O(1). |
| **Adaptive Cache** (`adaptive.py`) | 1 `_real_cache` + 2 **key-only shadow caches** (`_PRESENT = True`) + 2 **`collections.deque(maxlen=W)`** sliding windows + `_key_meta` map | Normal ops: **O(1)**<br>Policy switch: **O(C log C)** (once per `W` ops, `C` = capacity) | **Shared Storage + Reconstruction**: Shadows store only `True` (no 3x memory overhead, strict `capacity` fairness). On switch, snapshots entries, sorts by `last_access`, refills via non-metric `_restore()` preserving `freq`. |
| **TTL & Metadata** (`manager.py`) | `_CacheEntry` storing `(value, expires_at, args, embedding)` | Expiration check: **O(1)** | Co-locates embedding with raw value inside L1, so **eviction automatically frees embeddings** (zero memory leaks). |
| **Semantic Lookup** (`semantic.py`, `manager.py`) | Dense float vector (`gemini-embedding-001`) + **NumPy dot-product cosine similarity** | **O(K · D)** over `K` keys of that tool (`D` = embedding dim) | Uses `peek()` during candidate scan so scanning never mutates LRU/LFU order, shadow windows, or hit/miss stats. |

---

## Slide 5: Dual Matching Strategy (`Exact` vs `Semantic`) via Decorator

- **Why a Python Decorator (`@adaptive_cache` using `@functools.wraps`)?**
  - Keeps tool functions (`get_weather`, `scrape_web`) 100% clean business logic.
  - Preserves `__name__`, `__doc__`, and parameter type hints so `google-genai` automatically extracts Gemini tool schemas.
  - Allows **per-function policy & TTL overrides** inside one **shared cache pool**:
    - `@adaptive_cache(ttl=300.0, match_mode="exact")` → **`get_weather(city)`** (exact city name match, 5 min TTL)
    - `@adaptive_cache(ttl=600.0, match_mode="semantic", similarity_threshold=0.85)` → **`scrape_web(query_or_url)`** (semantic paraphrase match, 10 min TTL)

---

## Slide 6: Repeatable Benchmark Proof & Metrics

### Test Setup
- **Workloads:** 3 deterministic Trip Planner sequences (`get_weather` + `scrape_web`), **`n = 200` requests**, **`capacity = 4`**, **`window_size = 15`**, **`hit_rate_threshold = 0.05`**, **`similarity_threshold = 0.80`**.
- **Policies Evaluated:** `NONE`, `LRU`, `LFU`, `ADAPTIVE`.

### Benchmark Results (`n = 200`)

| Workload | Policy | Hit Rate (%) | Exact Hits | Semantic Hits | Speedup vs NONE | Policy Switches |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **`scan_burst`** *(Popular cities + one-off bursts)* | `NONE` | 0.0% | 0 | 0 | 1.00x | — |
| | `LRU` | 44.5% | 64 | 25 | 1.78x | — |
| | `LFU` | **63.5%** | 93 | 34 | 2.74x | — |
| | **`ADAPTIVE`** | **61.5%** | 92 | 31 | **2.52x** | **`1` (`LRU → LFU @30`)** |
| **`trend_shift`** *(Summer cities → Winter shift)* | `NONE` | 0.0% | 0 | 0 | 1.00x | — |
| | `LRU` | **96.0%** | 182 | 10 | 21.62x | — |
| | `LFU` | 61.5% | 113 | 10 | 2.53x | — |
| | **`ADAPTIVE`** | **96.0%** | 182 | 10 | **21.33x** | **`0` (stays `LRU`)** |
| **`mixed_adaptive`** *(Scan bursts → Trend shift)* | `NONE` | 0.0% | 0 | 0 | 1.00x | — |
| | `LRU` | 62.0% | 108 | 16 | 2.54x | — |
| | `LFU` | 51.5% | 83 | 20 | 2.00x | — |
| | **`ADAPTIVE`** | **68.0%** | **118** | **18** | **3.01x** | **`2` (`LRU → LFU @30`, `LFU → LRU @149`)** |

### Chart-Ready Takeaways (What to Say While Showing Dashboard Charts)
1. **Chart 1 — `scan_burst`:** `LRU` drops to **44.5%** because one-off cities flush `Tokyo`/`Paris` out of cache. `ADAPTIVE` detects `LFU` winning in its shadow window at **op 30**, switches **`LRU → LFU`**, and climbs to **61.5%** (**+17pp over LRU**).
2. **Chart 2 — `trend_shift`:** `LFU` drops to **61.5%** because old Summer cities lock out new Winter cities. `ADAPTIVE` recognizes `LRU` is already optimal (**96.0%**, **21.3x speedup**).
3. **Chart 3 — `mixed_adaptive` (The Winning Proof):** Both static policies fail across the full run (`LRU`: 62.0%, `LFU`: 51.5%). **`ADAPTIVE` switches twice (`LRU → LFU` at op 30, then `LFU → LRU` at op 149)** and achieves the **highest overall hit rate (68.0%) and fastest speedup (3.01x)**.

---

## Slide 7: Viva Q&A Quick Reference

- **Q: Why do shadow caches store `True` instead of real values?**
  - *A:* Storing real values + embeddings in 3 caches would **triple RAM** and turn `capacity=4` into an unfair 8-to-12 item cache. Key-only shadows keep 1x memory and strict capacity fairness (same principle as ARC).
- **Q: Why did we add `peek()` alongside `get()`?**
  - *A:* `get()` mutates LRU order, LFU frequency, shadow windows, and hit/miss counters. `peek()` lets `CacheManager` check TTL expiration and scan semantic candidates without corrupting L1 state or double-counting metrics.
- **Q: Why use Exact matching for Weather and Semantic matching for Webscrape?**
  - *A:* Weather depends on an exact city parameter (`"Tokyo"` != `"Paris"`), whereas web queries vary in phrasing (`"Tokyo travel guide"` ≈ `"top attractions in Tokyo"`).
- **Q: Why is `ADAPTIVE` slightly behind `LFU` on `scan_burst` (61.5% vs 63.5%)?**
  - *A:* `ADAPTIVE` starts in `LRU` and pays a tiny 1-window (`15–30` ops) warm-up cost before switching to `LFU` — once switched, it tracks `LFU` directly.
