"""Image rendering boundary; concrete layouts are planned for Phase 3."""

from typing import Protocol

from news_sphere.interfaces.models import DraftContent, GeneratedAsset


class GraphicsRenderer(Protocol):
    def render_single(self, draft: DraftContent) -> GeneratedAsset:
        """Render one Instagram-ready image."""
        ...

    def render_carousel(self, draft: DraftContent) -> tuple[GeneratedAsset, ...]:
        """Render a five-image carousel in slide order."""
        ...
