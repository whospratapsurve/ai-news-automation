"""Freshness policy for RSS articles."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Sequence

from news_sphere.interfaces.models import NewsItem

FUTURE_TOLERANCE = timedelta(hours=2)


@dataclass(frozen=True)
class FreshnessResult:
    accepted: tuple[NewsItem, ...]
    rejected: tuple[tuple[NewsItem, str], ...]


def filter_fresh(articles: Sequence[NewsItem], *, now: datetime, max_age_hours: int) -> FreshnessResult:
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)
    cutoff = now - timedelta(hours=max_age_hours)
    accepted: list[NewsItem] = []
    rejected: list[tuple[NewsItem, str]] = []
    for article in articles:
        if article.published_at is None:
            rejected.append((article, "missing_publication_date"))
            continue
        published = article.published_at
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        published = published.astimezone(timezone.utc)
        if published > now + FUTURE_TOLERANCE:
            rejected.append((article, "publication_date_in_future"))
        elif published < cutoff:
            rejected.append((article, "stale"))
        else:
            accepted.append(article)
    return FreshnessResult(tuple(accepted), tuple(rejected))
