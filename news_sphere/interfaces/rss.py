"""RSS source and collector contracts used by Phase 2 adapters."""

from dataclasses import dataclass
from typing import Literal, Protocol, Sequence

from news_sphere.interfaces.models import NewsItem


class NewsSource(Protocol):
    source_id: str
    publisher_id: str
    name: str
    feed_url: str
    publisher_url: str
    region: str
    source_kind: Literal["primary", "editorial"]
    credibility_weight: float
    topics: tuple[str, ...]
    allowed_domains: tuple[str, ...]
    usage_note: str
    enabled: bool


@dataclass(frozen=True)
class FeedFailure:
    source_id: str
    publisher: str
    error: str


@dataclass(frozen=True)
class RSSCollection:
    articles: tuple[NewsItem, ...]
    failed_sources: tuple[FeedFailure, ...]
    fetched_sources: int


class RSSCollector(Protocol):
    def collect(self, sources: Sequence[NewsSource]) -> RSSCollection:
        """Fetch and normalize items from the configured feed sources."""
        ...
