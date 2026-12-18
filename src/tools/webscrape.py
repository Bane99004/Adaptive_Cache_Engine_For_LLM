"""
L3 — Webscrape Data Tool (Semantic Match | TTL = 600s)

Scrapes live webpage text from a URL or topic search using httpx + HTMLParser.
Decorated with @adaptive_cache(match_mode="semantic", ttl=600.0).
"""

from __future__ import annotations

from html.parser import HTMLParser
from typing import Any

import httpx

from src.tools import cache

_HEADERS = {"User-Agent": "AdaptiveCacheAgent/1.0"}


class _TextExtractor(HTMLParser):
    """Minimal HTML parser extracting page title and visible text."""

    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self._in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip = True
        elif tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip = False
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text:
            return
        if self._in_title:
            self.title_parts.append(text)
        elif not self._skip:
            self.text_parts.append(text)


def _resolve_url(query_or_url: str) -> str:
    target = query_or_url.strip()
    if target.startswith(("http://", "https://")):
        return target

    # Resolve city/topic query to a live Wikipedia article URL for scraping
    resp = httpx.get(
        "https://en.wikipedia.org/w/api.php",
        params={
            "action": "query",
            "list": "search",
            "srsearch": target,
            "srlimit": 1,
            "format": "json",
        },
        headers=_HEADERS,
        timeout=10.0,
    )
    resp.raise_for_status()
    results = resp.json().get("query", {}).get("search", [])
    if not results:
        raise ValueError(f"No webpage found for query: '{query_or_url}'")
    title = results[0]["title"].replace(" ", "_")
    return f"https://en.wikipedia.org/wiki/{title}"


@cache(ttl=600.0, match_mode="semantic", similarity_threshold=0.79)
def scrape_web(query_or_url: str) -> dict[str, Any]:
    """Scrape live text content from a URL or look up and scrape a webpage for a topic."""
    try:
        url = _resolve_url(query_or_url)
        resp = httpx.get(url, headers=_HEADERS, follow_redirects=True, timeout=10.0)
        resp.raise_for_status()
    except Exception as exc:
        return {"error": f"Failed to scrape '{query_or_url}': {exc}"}

    parser = _TextExtractor()
    parser.feed(resp.text)

    title = " ".join(parser.title_parts).strip() or url
    content = " ".join(parser.text_parts).strip()[:2000]
    return {"url": url, "title": title, "content": content}
