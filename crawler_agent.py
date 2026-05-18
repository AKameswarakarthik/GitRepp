"""
agents/crawler_agent.py
Crawls financial news from NewsAPI and Economic Times every minute.
"""

from datetime import datetime
from typing import Optional

from loguru import logger
from newsapi import NewsApiClient  # type: ignore

import config.settings as settings


class CrawlerAgent:
    """Fetches latest market news from multiple sources."""

    ET_MARKETS_URL = "https://economictimes.indiatimes.com/markets"
    NEWS_QUERY = "India stock market OR NSE OR BSE OR crypto INR"
    MAX_ARTICLES = 20

    def __init__(self) -> None:
        self._newsapi = NewsApiClient(api_key=settings.NEWS_API_KEY)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _fetch_newsapi(self) -> list[dict]:
        try:
            response = self._newsapi.get_everything(
                q=self.NEWS_QUERY,
                language="en",
                sort_by="publishedAt",
                page_size=self.MAX_ARTICLES,
            )
            articles = response.get("articles", [])
            return [
                {
                    "title": a.get("title", ""),
                    "description": a.get("description", ""),
                    "source": a.get("source", {}).get("name", "NewsAPI"),
                    "published_at": a.get("publishedAt", ""),
                    "url": a.get("url", ""),
                }
                for a in articles
                if a.get("title")
            ]
        except Exception as exc:
            logger.error(f"NewsAPI fetch failed: {exc}")
            return []

    def _fetch_economic_times(self) -> list[dict]:
        try:
            from crawl4ai import WebCrawler  # type: ignore

            crawler = WebCrawler()
            crawler.warmup()
            result = crawler.run(url=self.ET_MARKETS_URL)
            if not result.success:
                logger.warning("crawl4ai: ET Markets crawl returned no result.")
                return []

            # Extract headline-like lines from markdown output
            headlines = []
            for line in (result.markdown or "").splitlines():
                line = line.strip().lstrip("#").strip()
                if 20 < len(line) < 200 and not line.startswith("http"):
                    headlines.append(
                        {
                            "title": line,
                            "description": "",
                            "source": "Economic Times",
                            "published_at": datetime.utcnow().isoformat(),
                            "url": self.ET_MARKETS_URL,
                        }
                    )
                if len(headlines) >= 10:
                    break
            return headlines
        except Exception as exc:
            logger.error(f"Economic Times crawl failed: {exc}")
            return []

    @staticmethod
    def _deduplicate(articles: list[dict]) -> list[dict]:
        seen: set[str] = set()
        unique: list[dict] = []
        for a in articles:
            title = (a.get("title") or "").strip().lower()
            if title and title not in seen:
                seen.add(title)
                unique.append(a)
        return unique

    # ── Public API ────────────────────────────────────────────────────────────

    def crawl(self) -> list[dict]:
        """
        Crawl all sources and return a deduplicated list of news dicts.
        Never raises — returns empty list on any failure.
        """
        try:
            logger.info(f"[CrawlerAgent] Crawling news at {datetime.utcnow().isoformat()}Z")
            newsapi_items = self._fetch_newsapi()
            et_items = self._fetch_economic_times()
            combined = newsapi_items + et_items
            unique = self._deduplicate(combined)
            logger.info(f"[CrawlerAgent] Fetched {len(unique)} unique articles.")
            return unique
        except Exception as exc:
            logger.error(f"[CrawlerAgent] Unexpected error in crawl(): {exc}")
            return []