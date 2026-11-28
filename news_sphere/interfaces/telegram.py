"""Telegram review boundary; no bot polling or sending in Phase 1."""

from typing import Protocol

from news_sphere.interfaces.models import ApprovalDecision, DraftContent, GeneratedAsset


class ReviewGateway(Protocol):
    def send_preview(self, draft_id: str, draft: DraftContent, assets: tuple[GeneratedAsset, ...]) -> None:
        """Send a preview with approve/reject controls to authorized reviewers."""
        ...

    def receive_decision(self) -> ApprovalDecision:
        """Receive and authenticate one reviewer decision."""
        ...
