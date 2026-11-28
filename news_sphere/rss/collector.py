"""Bounded RSS fetching and per-feed error reporting."""

from __future__ import annotations

import logging
from typing import Callable, Sequence

import feedparser
import requests

from news_sphere.interfaces.models import NewsItem
from news_sphere.interfaces.rss import FeedFailure, RSSCollection
from news_sphere.rss.normalize import normalize_entry
from news_sphere.rss.sources import DEFAULT_SOURCES, RSSSource

logger = logging.getLogger(__name__)
MAX_FEED_BYTES = 3 * 1024 * 1024


Fetcher = Callable[[str], bytes]


class RSSFeedCollector:
    def __init__(self, *, timeout_seconds: float = 12.0, max_bytes: int = MAX_FEED_BYTES, fetcher: Fetcher | None = None):
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes
        self._fetcher = fetcher or self._fetch

    def collect(self, sources: Sequence[RSSSource] = DEFAULT_SOURCES) -> RSSCollection:
        articles: list[NewsItem] = []
        failures: list[FeedFailure] = []
        enabled_sources = [source for source in sources if source.enabled]
        for source in enabled_sources:
            try:
                payload = self._fetcher(source.feed_url)
                parsed = feedparser.parse(payload)
                if parsed.get("bozo") and not parsed.entries:
                    raise ValueError("invalid RSS or Atom document")
                for entry in parsed.entries:
                    normalized = normalize_entry(entry, source)
                    if normalized is not None:
                        articles.append(normalized)
            except Exception as exc:  # a failed publisher should not discard other feeds
                error = _safe_error(exc)
                failures.append(FeedFailure(source.source_id, source.name, error))
                logger.warning(
                    "RSS source could not be collected",
                    extra={"event": "rss_source_failed", "fields": {"source_id": source.source_id, "error": error}},
                )
        return RSSCollection(tuple(articles), tuple(failures), len(enabled_sources))

    def _fetch(self, url: str) -> bytes:
        with requests.get(url, timeout=self.timeout_seconds, stream=True, headers={"User-Agent": "NewsSphere247/0.1 RSS reader"}) as response:
            response.raise_for_status()
            content = bytearray()
            for chunk in response.iter_content(chunk_size=64 * 1024):
                content.extend(chunk)
                if len(content) > self.max_bytes:
                    raise ValueError("feed exceeds configured size limit")
            return bytes(content)


def _safe_error(exc: Exception) -> str:
    # Error messages from HTTP clients can include request URLs. Keep only a
    # generic exception summary so query strings or tokens never enter logs/db.
    if isinstance(exc, requests.HTTPError):
        response = exc.response
        return f"HTTP request failed (status {response.status_code if response is not None else 'unknown'})"
    if isinstance(exc, requests.Timeout):
        return "feed request timed out"
    if isinstance(exc, requests.RequestException):
        return "feed request failed"
    message = str(exc).splitlines()[0][:160]
    return message or exc.__class__.__name__
