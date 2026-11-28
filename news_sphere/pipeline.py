"""Top-level orchestration placeholder for the staged automation pipeline."""

from __future__ import annotations

import logging

from news_sphere.config import Settings

logger = logging.getLogger(__name__)


def run_pipeline(settings: Settings, *, dry_run: bool = False) -> int:
    """Run the Phase 1 startup path; integrations are added in later phases."""
    logger.info(
        "Pipeline startup validated",
        extra={"event": "pipeline_ready", "fields": {"dry_run": dry_run}},
    )
    logger.info(
        "External integrations are not active in Phase 1",
        extra={"event": "integrations_inactive", "fields": settings.integration_status()},
    )
    return 0
