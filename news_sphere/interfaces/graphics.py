"""Pillow image rendering boundary for generated news content."""

from typing import Protocol

from news_sphere.content.models import GeneratedContent
from news_sphere.design.profiles import DesignProfile
from news_sphere.interfaces.models import GeneratedAsset, NewsStory


class GraphicsRenderer(Protocol):
    def render_single(self, content: GeneratedContent, story: NewsStory, profile: DesignProfile) -> GeneratedAsset:
        """Render one Instagram-ready image."""
        ...

    def render_carousel(self, content: GeneratedContent, story: NewsStory, profile: DesignProfile) -> tuple[GeneratedAsset, ...]:
        """Render a five-image carousel in slide order."""
        ...
