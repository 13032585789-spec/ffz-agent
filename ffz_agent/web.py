"""Free web search (no API key) and page reading."""
from __future__ import annotations

import time
from dataclasses import dataclass

REGION_CODES = {"china": "cn-zh", "chinese": "cn-zh", "english": "wt-wt"}


@dataclass
class Hit:
    title: str
    url: str
    snippet: str
    query: str


class Web:
    def __init__(self, pause: float = 2.0):
        self.pause = pause

    def search(self, query: str, language: str = "English", n: int = 8) -> list[Hit]:
        from ddgs import DDGS

        region = REGION_CODES.get(language.lower(), "wt-wt")
        try:
            res = DDGS().text(query, region=region, max_results=n, backend="auto")
        except Exception as e:  # no results or a blocked backend
            print(f"  search failed for {query!r}: {e}")
            res = []
        time.sleep(self.pause)
        return [Hit(r.get("title", ""), r.get("href", ""), r.get("body", ""), query) for r in res if r.get("href")]

    def read(self, url: str, max_chars: int = 6000) -> str:
        import requests
        import trafilatura

        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (FFZ research bot; +https://leave-it-in-the-ground.org)"})
            r.raise_for_status()
            if not r.encoding or r.encoding.lower() == "iso-8859-1":
                r.encoding = r.apparent_encoding
            text = trafilatura.extract(r.text, url=url, include_comments=False, include_tables=True) or ""
        except Exception as e:
            print(f"  could not read {url}: {e}")
            return ""
        return text[:max_chars]


class FakeWeb:
    def __init__(self, hits: dict[str, list[Hit]], pages: dict[str, str]):
        self.hits, self.pages = hits, pages
        self.queries: list[str] = []

    def search(self, query, language="English", n=8):
        self.queries.append(query)
        return self.hits.get(query, [])

    def read(self, url, max_chars=6000):
        return self.pages.get(url, "")[:max_chars]
