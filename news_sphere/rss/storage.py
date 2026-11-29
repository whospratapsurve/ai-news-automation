"""SQLite storage for normalized articles, source metadata, and run assessments."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from news_sphere.interfaces.models import NewsItem, NewsStory
from news_sphere.interfaces.rss import FeedFailure


class SQLiteNewsStore:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)
        if str(database_path) != ":memory:":
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(database_path))
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self._create_schema()

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "SQLiteNewsStore":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if exc_type is None:
            self.connection.commit()
        else:
            self.connection.rollback()
        self.close()

    def known_urls(self) -> set[str]:
        rows = self.connection.execute("SELECT article_url FROM articles").fetchall()
        return {row["article_url"] for row in rows}

    def load_recent_articles(self, *, since: datetime) -> tuple[NewsItem, ...]:
        since = _as_utc(since)
        rows = self.connection.execute(
            "SELECT * FROM articles WHERE published_at >= ? ORDER BY published_at DESC",
            (since.isoformat(),),
        ).fetchall()
        return tuple(_item_from_row(row) for row in rows)

    def load_eligible_stories(self, *, limit: int = 500) -> tuple[NewsStory, ...]:
        """Hydrate recent eligible story assessments with their stored RSS evidence."""
        if limit < 1:
            return ()
        rows = self.connection.execute(
            """SELECT sa.* FROM story_assessments sa
               JOIN collection_runs cr ON cr.run_id=sa.run_id
               WHERE sa.eligible=1 AND sa.is_new=1 AND sa.verification_status='corroborated'
               ORDER BY cr.collected_at DESC, sa.rank_score DESC LIMIT ?""",
            (limit * 4,),
        ).fetchall()
        stories: list[NewsStory] = []
        seen_ids: set[str] = set()
        for row in rows:
            if row["story_id"] in seen_ids:
                continue
            evidence_rows = json.loads(row["sources_json"])
            articles = []
            for evidence in evidence_rows:
                stored = self.connection.execute(
                    "SELECT * FROM articles WHERE article_url=?", (evidence["url"],)
                ).fetchone()
                if stored is not None:
                    articles.append(_item_from_row(stored))
            publisher_count = len({article.publisher_id for article in articles if article.publisher_id})
            if len(articles) < 2 or publisher_count < 2:
                continue
            seen_ids.add(row["story_id"])
            stories.append(
                NewsStory(
                    story_id=row["story_id"],
                    articles=tuple(articles),
                    verification_status="corroborated",
                    verification_reason=row["verification_reason"],
                    is_important=bool(row["is_important"]),
                    independent_publishers=publisher_count,
                    credibility_score=row["credibility_score"],
                    relevance_score=row["relevance_score"],
                    recency_score=row["recency_score"],
                    rank_score=row["rank_score"],
                    eligible=True,
                    is_new=bool(row["is_new"]),
                )
            )
            if len(stories) >= limit:
                break
        return tuple(stories)

    def upsert_articles(self, articles: Sequence[NewsItem], *, fetched_at: datetime) -> None:
        fetched_at = _as_utc(fetched_at).isoformat()
        self.connection.executemany(
            """INSERT INTO articles (
                article_url, publisher_id, publisher_name, publisher_url, feed_url,
                source_kind, credibility_weight, published_at, fetched_at, title,
                summary, categories_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(article_url) DO UPDATE SET
                publisher_id=excluded.publisher_id,
                publisher_name=excluded.publisher_name,
                publisher_url=excluded.publisher_url,
                feed_url=excluded.feed_url,
                source_kind=excluded.source_kind,
                credibility_weight=excluded.credibility_weight,
                published_at=excluded.published_at,
                fetched_at=excluded.fetched_at,
                title=excluded.title,
                summary=excluded.summary,
                categories_json=excluded.categories_json""",
            [
                (
                    item.url,
                    item.publisher_id,
                    item.source_name,
                    item.publisher_url,
                    item.feed_url,
                    item.source_kind,
                    item.credibility_weight,
                    _as_utc(item.published_at).isoformat() if item.published_at else None,
                    fetched_at,
                    item.title,
                    item.summary,
                    json.dumps(item.categories, ensure_ascii=False),
                )
                for item in articles
            ],
        )

    def save_run(
        self,
        *,
        run_id: str,
        collected_at: datetime,
        max_age_hours: int,
        collection_article_count: int,
        fresh_article_count: int,
        rejected_counts: dict[str, int],
        failures: Sequence[FeedFailure],
        stories: Sequence[NewsStory],
    ) -> None:
        collected_at = _as_utc(collected_at).isoformat()
        self.connection.execute(
            """INSERT INTO collection_runs (
                run_id, collected_at, max_age_hours, collection_article_count,
                fresh_article_count, rejected_json, failures_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                run_id,
                collected_at,
                max_age_hours,
                collection_article_count,
                fresh_article_count,
                json.dumps(rejected_counts, ensure_ascii=False),
                json.dumps([failure.__dict__ for failure in failures], ensure_ascii=False),
            ),
        )
        self.connection.executemany(
            """INSERT INTO story_assessments (
                run_id, story_id, verification_status, verification_reason,
                is_important, independent_publishers, credibility_score,
                relevance_score, recency_score, rank_score, eligible, is_new,
                sources_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    run_id,
                    story.story_id,
                    story.verification_status,
                    story.verification_reason,
                    int(story.is_important),
                    story.independent_publishers,
                    story.credibility_score,
                    story.relevance_score,
                    story.recency_score,
                    story.rank_score,
                    int(story.eligible),
                    int(story.is_new),
                    json.dumps(
                        [
                            {
                                "url": article.url,
                                "publisher_id": article.publisher_id,
                                "publisher": article.source_name,
                                "published_at": _as_utc(article.published_at).isoformat() if article.published_at else None,
                                "title": article.title,
                            }
                            for article in story.articles
                        ],
                        ensure_ascii=False,
                    ),
                )
                for story in stories
            ],
        )

    def prune_articles(self, *, before: datetime) -> None:
        self.connection.execute("DELETE FROM articles WHERE published_at < ?", (_as_utc(before).isoformat(),))

    def _create_schema(self) -> None:
        self.connection.executescript(
            """CREATE TABLE IF NOT EXISTS articles (
                article_url TEXT PRIMARY KEY,
                publisher_id TEXT NOT NULL,
                publisher_name TEXT NOT NULL,
                publisher_url TEXT NOT NULL,
                feed_url TEXT NOT NULL,
                source_kind TEXT NOT NULL,
                credibility_weight REAL NOT NULL,
                published_at TEXT,
                fetched_at TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                categories_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_articles_published_at ON articles(published_at);
            CREATE TABLE IF NOT EXISTS collection_runs (
                run_id TEXT PRIMARY KEY,
                collected_at TEXT NOT NULL,
                max_age_hours INTEGER NOT NULL,
                collection_article_count INTEGER NOT NULL,
                fresh_article_count INTEGER NOT NULL,
                rejected_json TEXT NOT NULL,
                failures_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS story_assessments (
                run_id TEXT NOT NULL REFERENCES collection_runs(run_id) ON DELETE CASCADE,
                story_id TEXT NOT NULL,
                verification_status TEXT NOT NULL,
                verification_reason TEXT NOT NULL,
                is_important INTEGER NOT NULL,
                independent_publishers INTEGER NOT NULL,
                credibility_score REAL NOT NULL,
                relevance_score REAL NOT NULL,
                recency_score REAL NOT NULL,
                rank_score REAL NOT NULL,
                eligible INTEGER NOT NULL,
                is_new INTEGER NOT NULL,
                sources_json TEXT NOT NULL,
                PRIMARY KEY (run_id, story_id)
            );"""
        )
        self.connection.execute("PRAGMA foreign_keys=ON")


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _item_from_row(row: sqlite3.Row) -> NewsItem:
    published_at = datetime.fromisoformat(row["published_at"]) if row["published_at"] else None
    return NewsItem(
        title=row["title"],
        url=row["article_url"],
        source_name=row["publisher_name"],
        published_at=published_at,
        summary=row["summary"],
        publisher_id=row["publisher_id"],
        feed_url=row["feed_url"],
        publisher_url=row["publisher_url"],
        source_kind=row["source_kind"],
        credibility_weight=row["credibility_weight"],
        categories=tuple(json.loads(row["categories_json"])),
    )
