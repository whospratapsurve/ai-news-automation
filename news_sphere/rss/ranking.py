"""Transparent relevance, credibility, recency, and corroboration ranking."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from datetime import datetime, timezone

from news_sphere.interfaces.models import NewsItem, NewsStory
from news_sphere.rss.verification import assess_verification

_TOPIC_TERMS = {
    "public_policy": frozenset("government ministry parliament election court policy bill minister president prime".split()),
    "economy": frozenset("economy inflation rupee bank budget finance market jobs tax trade rbi".split()),
    "public_safety": frozenset("police attack killed death injured earthquake cyclone flood fire outbreak health hospital".split()),
    "science_technology": frozenset("science technology research space ai artificial intelligence cyber climate".split()),
}
_WORD = re.compile(r"[a-z0-9]+")


def rank_stories(
    clusters: Sequence[Sequence[NewsItem]],
    *,
    now: datetime,
    max_age_hours: int,
    known_urls: set[str] | frozenset[str] = frozenset(),
) -> tuple[NewsStory, ...]:
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)
    ranked: list[NewsStory] = []
    for cluster in clusters:
        if not cluster:
            continue
        articles = tuple(cluster)
        status, reason, independent_count, important = assess_verification(articles)
        publisher_weights: dict[str, float] = {}
        for article in articles:
            publisher_key = article.publisher_id or article.source_name
            publisher_weights[publisher_key] = max(publisher_weights.get(publisher_key, 0.0), article.credibility_weight)
        credibility = sum(publisher_weights.values()) / max(1, len(publisher_weights))
        text = " ".join(f"{article.title} {article.summary}" for article in articles).lower()
        tokens = set(_WORD.findall(text))
        topics_hit = sum(bool(tokens & terms) for terms in _TOPIC_TERMS.values())
        relevance = min(1.0, 0.45 + topics_hit * 0.11 + (0.12 if important else 0.0))
        published_values = [
            article.published_at.astimezone(timezone.utc) if article.published_at.tzinfo else article.published_at.replace(tzinfo=timezone.utc)
            for article in articles
            if article.published_at is not None
        ]
        newest = max(published_values) if published_values else now
        age_hours = max(0.0, (now - newest).total_seconds() / 3600.0)
        recency = max(0.0, min(1.0, 1.0 - age_hours / max_age_hours))
        corroboration = min(independent_count, 3) / 3.0
        rank_score = 0.35 * recency + 0.30 * credibility + 0.25 * corroboration + 0.10 * relevance
        urls = sorted(article.url for article in articles)
        story_id = hashlib.sha256("\n".join(urls).encode("utf-8")).hexdigest()[:20]
        ranked.append(
            NewsStory(
                story_id=story_id,
                articles=articles,
                verification_status=status,
                verification_reason=reason,
                is_important=important,
                independent_publishers=independent_count,
                credibility_score=round(credibility, 4),
                relevance_score=round(relevance, 4),
                recency_score=round(recency, 4),
                rank_score=round(rank_score, 4),
                eligible=status == "corroborated",
                is_new=any(article.url not in known_urls for article in articles),
            )
        )
    return tuple(sorted(ranked, key=lambda story: (story.rank_score, story.story_id), reverse=True))
