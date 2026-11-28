"""Instagram publishing contract only; publishing is not implemented in Phase 1."""

from typing import Protocol

from news_sphere.interfaces.models import PublishRequest, PublishResult


class InstagramPublisher(Protocol):
    def publish(self, request: PublishRequest) -> PublishResult:
        """Publish approved media. Implement only in a later authorized phase."""
        ...
