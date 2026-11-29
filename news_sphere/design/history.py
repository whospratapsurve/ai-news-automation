"""Persistent design history, profile variety, and feedback inputs."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Sequence

from news_sphere.design.profiles import DESIGN_PROFILES, DesignProfile


class DesignHistoryStore:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)
        if str(database_path) != ":memory:":
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(database_path))
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.executescript(
            """CREATE TABLE IF NOT EXISTS generated_stories (
                story_id TEXT PRIMARY KEY,
                content_path TEXT NOT NULL,
                model TEXT NOT NULL,
                source_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS designs (
                design_id INTEGER PRIMARY KEY AUTOINCREMENT,
                story_id TEXT NOT NULL,
                variant TEXT NOT NULL,
                profile_id TEXT NOT NULL,
                palette_id TEXT NOT NULL,
                layout_id TEXT NOT NULL,
                typography TEXT NOT NULL,
                output_path TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_designs_created_at ON designs(created_at);
            CREATE TABLE IF NOT EXISTS design_feedback (
                feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
                design_id INTEGER NOT NULL REFERENCES designs(design_id) ON DELETE CASCADE,
                rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );"""
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "DesignHistoryStore":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if exc_type is None:
            self.connection.commit()
        else:
            self.connection.rollback()
        self.close()

    def was_generated(self, story_id: str) -> bool:
        return self.connection.execute("SELECT 1 FROM generated_stories WHERE story_id=?", (story_id,)).fetchone() is not None

    def record_generation(self, *, story_id: str, content_path: str, model: str, source_hash: str, created_at: datetime) -> None:
        self.connection.execute(
            """INSERT INTO generated_stories(story_id, content_path, model, source_hash, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(story_id) DO UPDATE SET content_path=excluded.content_path,
                model=excluded.model, source_hash=excluded.source_hash, created_at=excluded.created_at""",
            (story_id, content_path, model, source_hash, _utc(created_at)),
        )

    def choose_profile(
        self,
        *,
        story_id: str,
        variant: str,
        profiles: Sequence[DesignProfile] = DESIGN_PROFILES,
        now: datetime | None = None,
    ) -> DesignProfile:
        if not profiles:
            raise ValueError("At least one design profile is required")
        now = now or datetime.now(timezone.utc)
        cutoff = _utc(now - timedelta(days=30))
        rows = self.connection.execute(
            """SELECT d.palette_id, d.layout_id, d.typography, COUNT(DISTINCT d.design_id) AS uses,
                      AVG(f.rating) AS average_rating
               FROM designs d LEFT JOIN design_feedback f ON f.design_id=d.design_id
               WHERE d.created_at >= ? GROUP BY d.palette_id, d.layout_id, d.typography""",
            (cutoff,),
        ).fetchall()
        stats = {
            (row["palette_id"], row["layout_id"], row["typography"]): (row["uses"], row["average_rating"])
            for row in rows
        }
        palette_counts: dict[str, int] = {}
        layout_counts: dict[str, int] = {}
        for (palette_id, layout_id, _typography), (uses, _rating) in stats.items():
            palette_counts[palette_id] = palette_counts.get(palette_id, 0) + uses
            layout_counts[layout_id] = layout_counts.get(layout_id, 0) + uses

        scored: list[tuple[float, str, DesignProfile]] = []
        for profile in profiles:
            uses, average_rating = stats.get(
                (profile.palette.palette_id, profile.layout_id, profile.typography), (0, None)
            )
            score = uses * 3 + palette_counts.get(profile.palette.palette_id, 0) * 0.25 + layout_counts.get(profile.layout_id, 0) * 0.25
            if average_rating is not None:
                score += max(0.0, 3.5 - average_rating) * 2.5
                score -= max(0.0, average_rating - 4.0) * 0.1
            tie_breaker = hashlib.sha256(f"{story_id}:{variant}:{profile.profile_id}".encode()).hexdigest()
            scored.append((score, tie_breaker, profile))
        return min(scored, key=lambda entry: (entry[0], entry[1]))[2]

    def record_design(
        self,
        *,
        story_id: str,
        variant: str,
        profile: DesignProfile,
        output_path: str,
        created_at: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """INSERT INTO designs(story_id, variant, profile_id, palette_id, layout_id, typography, output_path, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                story_id,
                variant,
                profile.profile_id,
                profile.palette.palette_id,
                profile.layout_id,
                profile.typography,
                output_path,
                _utc(created_at),
            ),
        )
        return int(cursor.lastrowid)

    def record_feedback(self, *, story_id: str, variant: str, rating: int, note: str = "", created_at: datetime | None = None) -> None:
        if not 1 <= rating <= 5:
            raise ValueError("rating must be between 1 and 5")
        row = self.connection.execute(
            "SELECT design_id FROM designs WHERE story_id=? AND variant=? ORDER BY created_at DESC, design_id DESC LIMIT 1",
            (story_id, variant),
        ).fetchone()
        if row is None:
            raise LookupError("No saved design matches this story and variant")
        self.connection.execute(
            "INSERT INTO design_feedback(design_id, rating, note, created_at) VALUES (?, ?, ?, ?)",
            (row["design_id"], rating, note[:500], _utc(created_at or datetime.now(timezone.utc))),
        )


def _utc(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()
