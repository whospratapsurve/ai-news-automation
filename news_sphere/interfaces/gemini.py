"""Gemini drafting boundary; no API calls are made in Phase 1."""

from typing import Protocol, Sequence

from news_sphere.interfaces.models import DraftContent, NewsItem


class ContentDrafter(Protocol):
    def draft(self, items: Sequence[NewsItem]) -> list[DraftContent]:
        """Create source-grounded content drafts from verified stories."""
        ...
