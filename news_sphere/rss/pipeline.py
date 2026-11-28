"""RSS collection, freshness filtering, corroboration, ranking, and persistence."""

from __future__ import annotations

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Sequence

from news_sphere.interfaces.models import NewsStory
from news_sphere.interfaces.rss import FeedFailure, RSSCollection
from news_sphere.rss.collector import RSSFeedCollector
from news_sphere.rss.dedup import cluster_stories
from news_sphere.rss.freshness import filter_fresh
from news_sphere.rss.ranking import rank_stories
from news_sphere.rss.sources import DEFAULT_SOURCES, RSSSource
from news_sphere.rss.storage import SQLiteNewsStore


@dataclass(frozen=True)
class CollectionSummary:
    run_id: str
    collected_at: datetime
    attempted_sources: int
    failed_sources: tuple[FeedFailure, ...]
    fetched_articles: int
    fresh_articles: int
    rejected_counts: dict[str, int]
    stories: tuple[NewsStory, ...]
    database_path: str

    @property
    def new_stories(self) -> tuple[NewsStory, ...]:
        return tuple(story for story in self.stories if story.is_new)

    @property
    def counts(self) -> dict[str, int]:
        return {
            "stories": len(self.stories),
            "new_stories": len(self.new_stories),
            "corroborated": sum(story.verification_status == "corroborated" for story in self.stories),
            "unsupported": sum(story.verification_status == "unsupported" for story in self.stories),
            "conflict_candidates": sum(story.verification_status == "conflict_candidate" for story in self.stories),
            "eligible_new": sum(story.eligible and story.is_new for story in self.stories),
        }

    def to_dict(self, *, limit: int = 20) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "collected_at": self.collected_at.isoformat(),
            "attempted_sources": self.attempted_sources,
            "failed_sources": [failure.__dict__ for failure in self.failed_sources],
            "fetched_articles": self.fetched_articles,
            "fresh_articles": self.fresh_articles,
            "rejected_counts": self.rejected_counts,
            "counts": self.counts,
            "database_path": self.database_path,
            "new_stories": [_story_dict(story) for story in self.new_stories[:limit]],
        }


def collect_and_analyze(
    *,
    database_path: str | Path = "data/news_sphere.sqlite3",
    max_age_hours: int = 36,
    now: datetime | None = None,
    sources: Sequence[RSSSource] = DEFAULT_SOURCES,
    collector: RSSFeedCollector | None = None,
) -> CollectionSummary:
    if max_age_hours < 1:
        raise ValueError("max_age_hours must be at least 1")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)
    collected: RSSCollection = (collector or RSSFeedCollector()).collect(sources)
    freshness = filter_fresh(collected.articles, now=now, max_age_hours=max_age_hours)
    rejected_counts = dict(Counter(reason for _, reason in freshness.rejected))
    run_id = uuid.uuid4().hex
    with SQLiteNewsStore(database_path) as store:
        cutoff = now - timedelta(hours=max_age_hours)
        store.prune_articles(before=now - timedelta(days=30))
        previously_known = store.known_urls()
        previous_articles = store.load_recent_articles(since=cutoff)
        article_by_url = {article.url: article for article in previous_articles}
        article_by_url.update({article.url: article for article in freshness.accepted})
        current_and_recent = tuple(article_by_url.values())
        stories = rank_stories(
            cluster_stories(current_and_recent),
            now=now,
            max_age_hours=max_age_hours,
            known_urls=previously_known,
        )
        store.upsert_articles(freshness.accepted, fetched_at=now)
        store.save_run(
            run_id=run_id,
            collected_at=now,
            max_age_hours=max_age_hours,
            collection_article_count=len(collected.articles),
            fresh_article_count=len(freshness.accepted),
            rejected_counts=rejected_counts,
            failures=collected.failed_sources,
            stories=stories,
        )
    return CollectionSummary(
        run_id=run_id,
        collected_at=now,
        attempted_sources=collected.fetched_sources,
        failed_sources=collected.failed_sources,
        fetched_articles=len(collected.articles),
        fresh_articles=len(freshness.accepted),
        rejected_counts=rejected_counts,
        stories=stories,
        database_path=str(database_path),
    )


def _story_dict(story: NewsStory) -> dict[str, object]:
    lead = story.articles[0]
    return {
        "story_id": story.story_id,
        "title": lead.title,
        "verification_status": story.verification_status,
        "verification_reason": story.verification_reason,
        "eligible": story.eligible,
        "important": story.is_important,
        "independent_publishers": story.independent_publishers,
        "rank_score": story.rank_score,
        "sources": [
            {
                "url": article.url,
                "publisher": article.source_name,
                "published_at": article.published_at.isoformat() if article.published_at else None,
            }
            for article in story.articles
        ],
    }
