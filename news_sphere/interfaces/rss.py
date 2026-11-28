"""RSS collection boundary; concrete feed handling is planned for Phase 2."""

from typing import Protocol, Sequence

from news_sphere.interfaces.models import NewsItem


class NewsSource(Protocol):
    name: str
    feed_url: str


class RSSCollector(Protocol):
    def collect(self, sources: Sequence[NewsSource]) -> list[NewsItem]:
        """Fetch and normalize items from the configured feed sources."""
        ...
