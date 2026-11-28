"""Shared data contracts used by service interfaces."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal


@dataclass(frozen=True)
class NewsItem:
    title: str
    url: str
    source_name: str
    published_at: datetime | None = None
    summary: str = ""


@dataclass(frozen=True)
class DraftContent:
    headline: str
    caption: str
    slides: tuple[str, ...]
    source_urls: tuple[str, ...]


@dataclass(frozen=True)
class GeneratedAsset:
    path: str
    media_type: Literal["image/png", "image/jpeg"]
    alt_text: str


@dataclass(frozen=True)
class ApprovalDecision:
    draft_id: str
    decision: Literal["approved", "rejected"]
    reviewer_id: str
    decided_at: datetime
    reason: str | None = None


@dataclass(frozen=True)
class PublishRequest:
    draft_id: str
    caption: str
    assets: tuple[GeneratedAsset, ...]


@dataclass(frozen=True)
class PublishResult:
    draft_id: str
    platform_media_id: str
    published_at: datetime
