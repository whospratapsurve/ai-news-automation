"""Exact URL de-duplication and conservative cross-publisher story clustering."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime, timezone

from news_sphere.interfaces.models import NewsItem

_TOKEN = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    "a an and are as at be been by for from has have in is its of on or says said that the their this to was were will with after amid over latest live news update reports report".split()
)
MIN_SHARED_TOKENS = 2
MIN_OVERLAP_RATIO = 0.5


def informative_tokens(text: str) -> frozenset[str]:
    return frozenset(token for token in _TOKEN.findall(text.lower()) if len(token) > 2 and token not in _STOPWORDS)


def titles_match(first: NewsItem, second: NewsItem) -> bool:
    left = informative_tokens(first.title)
    right = informative_tokens(second.title)
    if not left or not right:
        return False
    shared = len(left & right)
    return shared >= MIN_SHARED_TOKENS and shared / min(len(left), len(right)) >= MIN_OVERLAP_RATIO


def deduplicate_urls(articles: Sequence[NewsItem]) -> tuple[NewsItem, ...]:
    """Keep one normalized article record per canonical URL."""
    by_url: dict[str, NewsItem] = {}
    for article in articles:
        previous = by_url.get(article.url)
        if previous is None or _article_preference(article) > _article_preference(previous):
            by_url[article.url] = article
    return tuple(sorted(by_url.values(), key=_article_sort_key, reverse=True))


def cluster_stories(articles: Sequence[NewsItem]) -> tuple[tuple[NewsItem, ...], ...]:
    """Greedily group close headline matches against cluster leads (no chaining)."""
    clusters: list[list[NewsItem]] = []
    for article in deduplicate_urls(articles):
        for cluster in clusters:
            if titles_match(article, cluster[0]):
                cluster.append(article)
                break
        else:
            clusters.append([article])
    return tuple(tuple(cluster) for cluster in clusters)


def _article_preference(article: NewsItem) -> tuple[float, float, int]:
    timestamp = article.published_at
    if timestamp is not None:
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        published = timestamp.timestamp()
    else:
        published = 0.0
    return (article.credibility_weight, published, len(article.summary))


def _article_sort_key(article: NewsItem) -> tuple[float, float, str]:
    timestamp = article.published_at
    if timestamp is not None:
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        published = timestamp.timestamp()
    else:
        published = 0.0
    return (published, article.credibility_weight, article.url)
