"""Gemini drafting boundary for source-grounded news content."""

from typing import Protocol

from news_sphere.content.models import GeneratedContent
from news_sphere.interfaces.models import NewsStory


class ContentDrafter(Protocol):
    def generate(self, story: NewsStory) -> GeneratedContent:
        """Create source-grounded content from one eligible RSS story."""
        ...
