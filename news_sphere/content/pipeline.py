"""End-to-end copy generation and local graphics pipeline for eligible RSS stories."""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from news_sphere.content.generator import GeminiContentGenerator
from news_sphere.content.models import GeneratedContent
from news_sphere.design.history import DesignHistoryStore
from news_sphere.design.profiles import DesignProfile
from news_sphere.design.renderer import PillowGraphicsRenderer
from news_sphere.interfaces.models import GeneratedAsset, NewsStory
from news_sphere.rss.storage import SQLiteNewsStore

logger = logging.getLogger(__name__)


class ContentGenerator(Protocol):
    def generate(self, story: NewsStory) -> GeneratedContent: ...


class GraphicsRenderer(Protocol):
    def render_single(self, content: GeneratedContent, story: NewsStory, profile: DesignProfile) -> GeneratedAsset: ...
    def render_carousel(self, content: GeneratedContent, story: NewsStory, profile: DesignProfile) -> tuple[GeneratedAsset, ...]: ...


@dataclass(frozen=True)
class StoryGenerationResult:
    story_id: str
    content_path: str
    single_image: str
    carousel_images: tuple[str, ...]
    single_profile_id: str
    carousel_profile_id: str


@dataclass(frozen=True)
class GenerationFailure:
    story_id: str
    error_type: str
    http_status: int | None = None
    provider_status: str | None = None
    diagnostic: str | None = None


@dataclass(frozen=True)
class GenerationSummary:
    eligible_stories_found: int
    already_generated: int
    generated: tuple[StoryGenerationResult, ...]
    failed: tuple[GenerationFailure, ...]
    output_dir: str

    def to_dict(self) -> dict[str, object]:
        return {
            "eligible_stories_found": self.eligible_stories_found,
            "already_generated": self.already_generated,
            "generated_count": len(self.generated),
            "failed_count": len(self.failed),
            "output_dir": self.output_dir,
            "generated": [
                {
                    "story_id": result.story_id,
                    "content_path": result.content_path,
                    "single_image": result.single_image,
                    "carousel_images": list(result.carousel_images),
                    "single_profile_id": result.single_profile_id,
                    "carousel_profile_id": result.carousel_profile_id,
                }
                for result in self.generated
            ],
            "failed": [failure.__dict__ for failure in self.failed],
        }


def generate_eligible_content(
    *,
    rss_database_path: str | Path,
    history_database_path: str | Path,
    output_dir: str | Path,
    api_key: str | None,
    model: str,
    max_stories: int = 5,
    force: bool = False,
    generator: ContentGenerator | None = None,
    renderer: GraphicsRenderer | None = None,
    now: datetime | None = None,
) -> GenerationSummary:
    if not 1 <= max_stories <= 100:
        raise ValueError("max_stories must be between 1 and 100")
    now = now or datetime.now(timezone.utc)
    output_root = Path(output_dir)
    graphics = renderer or PillowGraphicsRenderer(output_dir=output_root)
    results: list[StoryGenerationResult] = []
    failures: list[GenerationFailure] = []
    already_generated = 0

    with SQLiteNewsStore(rss_database_path) as rss_store, DesignHistoryStore(history_database_path) as history:
        eligible = rss_store.load_eligible_stories(limit=500)
        pending: list[NewsStory] = []
        for story in eligible:
            if not force and history.was_generated(story.story_id):
                already_generated += 1
            else:
                pending.append(story)
        pending = pending[:max_stories]
        if not pending:
            return GenerationSummary(len(eligible), already_generated, (), (), str(output_root))

        content_generator = generator or GeminiContentGenerator(api_key=api_key, model=model)
        for story in pending:
            try:
                content = content_generator.generate(story)
                single_profile = history.choose_profile(story_id=story.story_id, variant="single", now=now)
                single_asset = graphics.render_single(content, story, single_profile)
                history.record_design(
                    story_id=story.story_id,
                    variant="single",
                    profile=single_profile,
                    output_path=single_asset.path,
                    created_at=now,
                )

                carousel_profile = history.choose_profile(story_id=story.story_id, variant="carousel", now=now)
                carousel_assets = graphics.render_carousel(content, story, carousel_profile)
                if len(carousel_assets) != 5:
                    raise ValueError("graphics renderer must return exactly five carousel assets")
                history.record_design(
                    story_id=story.story_id,
                    variant="carousel",
                    profile=carousel_profile,
                    output_path=json.dumps([asset.path for asset in carousel_assets]),
                    created_at=now,
                )

                story_dir = output_root / story.story_id
                story_dir.mkdir(parents=True, exist_ok=True)
                content_path = story_dir / "content.json"
                payload = content.to_dict()
                payload["designs"] = {
                    "single": {"profile_id": single_profile.profile_id, "image": single_asset.path},
                    "carousel": {"profile_id": carousel_profile.profile_id, "images": [asset.path for asset in carousel_assets]},
                }
                temporary_path = content_path.with_suffix(".json.tmp")
                temporary_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
                temporary_path.replace(content_path)
                history.record_generation(
                    story_id=story.story_id,
                    content_path=str(content_path),
                    model=content.model,
                    source_hash=_source_hash(story),
                    created_at=now,
                )
                results.append(
                    StoryGenerationResult(
                        story_id=story.story_id,
                        content_path=str(content_path),
                        single_image=single_asset.path,
                        carousel_images=tuple(asset.path for asset in carousel_assets),
                        single_profile_id=single_profile.profile_id,
                        carousel_profile_id=carousel_profile.profile_id,
                    )
                )
            except Exception as exc:
                failure = GenerationFailure(
                    story_id=story.story_id,
                    error_type=type(exc).__name__,
                    http_status=getattr(exc, "http_status", None),
                    provider_status=getattr(exc, "provider_status", None),
                    diagnostic=getattr(exc, "diagnostic", None),
                )
                failures.append(failure)
                logger.error(
                    "Story content generation failed",
                    extra={
                        "event": "story_content_generation_failed",
                        "fields": {
                            "story_id": story.story_id,
                            "error_type": failure.error_type,
                            "http_status": failure.http_status,
                            "provider_status": failure.provider_status,
                            "diagnostic": failure.diagnostic,
                        },
                    },
                )

    return GenerationSummary(len(eligible), already_generated, tuple(results), tuple(failures), str(output_root))


def _source_hash(story: NewsStory) -> str:
    material = "\n".join(
        f"{article.url}\n{article.title}\n{article.summary}" for article in sorted(story.articles, key=lambda item: item.url)
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()
