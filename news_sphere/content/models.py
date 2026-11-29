"""Schemas and application models for source-grounded editorial copy."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictSchemaModel(BaseModel):
    """Strict local validation without emitting unsupported JSON Schema keywords."""

    model_config = ConfigDict(frozen=True)

    @model_validator(mode="before")
    @classmethod
    def reject_unknown_fields(cls, value):
        if isinstance(value, dict):
            unknown = set(value) - set(cls.model_fields)
            if unknown:
                raise ValueError(f"Unexpected fields: {', '.join(sorted(unknown))}")
        return value


class EvidenceQuote(StrictSchemaModel):
    source_url: str = Field(description="URL of one allowed RSS source")
    quote: str = Field(description="Verbatim quote copied from that source's title or RSS summary")


class GroundedClaim(StrictSchemaModel):
    claim_id: str = Field(description="Short unique identifier used by copy and slide fields")
    statement: str = Field(description="One factual statement supported by the attached evidence")
    evidence: list[EvidenceQuote] = Field(description="One or more exact supporting RSS excerpts")


class CarouselSlideCopy(StrictSchemaModel):
    index: int = Field(description="Slide number from 1 through 5")
    label: str = Field(description="Short section label")
    headline: str = Field(description="Concise slide headline")
    body: str = Field(description="Short supporting copy for this slide")
    claim_ids: list[str] = Field(description="Grounded claim IDs that support the slide copy")


class StructuredNewsCopy(StrictSchemaModel):
    """Required structured response from Gemini."""

    headline: str = Field(description="Accurate English news headline")
    headline_claim_ids: list[str]
    summary: str = Field(description="Concise, source-grounded English summary")
    summary_claim_ids: list[str]
    caption: str = Field(description="Editorial English caption; source credits are appended in code")
    caption_claim_ids: list[str]
    single_image_deck: str = Field(description="A short secondary line for the single-image design")
    single_image_claim_ids: list[str]
    claims: list[GroundedClaim]
    carousel_slides: list[CarouselSlideCopy]


@dataclass(frozen=True)
class GeneratedContent:
    story_id: str
    generated_at: datetime
    model: str
    headline: str
    summary: str
    caption: str
    single_image_deck: str
    headline_claim_ids: tuple[str, ...]
    summary_claim_ids: tuple[str, ...]
    caption_claim_ids: tuple[str, ...]
    single_image_claim_ids: tuple[str, ...]
    claims: tuple[GroundedClaim, ...]
    carousel_slides: tuple[CarouselSlideCopy, ...]
    source_urls: tuple[str, ...]
    source_names: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "story_id": self.story_id,
            "generated_at": self.generated_at.isoformat(),
            "model": self.model,
            "headline": self.headline,
            "summary": self.summary,
            "caption": self.caption,
            "single_image_deck": self.single_image_deck,
            "headline_claim_ids": list(self.headline_claim_ids),
            "summary_claim_ids": list(self.summary_claim_ids),
            "caption_claim_ids": list(self.caption_claim_ids),
            "single_image_claim_ids": list(self.single_image_claim_ids),
            "claims": [claim.model_dump(mode="json") for claim in self.claims],
            "carousel_slides": [slide.model_dump(mode="json") for slide in self.carousel_slides],
            "source_urls": list(self.source_urls),
            "source_names": list(self.source_names),
        }
