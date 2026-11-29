"""Fail-closed validation of Gemini copy against the stored RSS evidence."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from news_sphere.content.models import CarouselSlideCopy, GeneratedContent, StructuredNewsCopy
from news_sphere.interfaces.models import NewsStory

_TOKEN = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_NUMBER = re.compile(r"(?<![a-z])\d[\d,.]*(?:%|\b)", re.IGNORECASE)
_STOPWORDS = frozenset(
    "a an and are as at be been both but by describe described for from had has have in into is it its of on or publishers report reports reported says said source sources the their there this to was were will with".split()
)


class ContentValidationError(ValueError):
    """Generated copy did not pass source and structure checks."""


def validate_generated_copy(
    response: StructuredNewsCopy,
    story: NewsStory,
    *,
    model: str,
    generated_at: datetime | None = None,
) -> GeneratedContent:
    if not story.eligible or story.verification_status != "corroborated":
        raise ContentValidationError("Only corroborated, eligible stories can be drafted")
    if len({article.publisher_id for article in story.articles if article.publisher_id}) < 2:
        raise ContentValidationError("Story is missing two distinct publisher sources")
    if len(response.carousel_slides) != 5:
        raise ContentValidationError("Carousel output must contain exactly five slides")
    if [slide.index for slide in response.carousel_slides] != [1, 2, 3, 4, 5]:
        raise ContentValidationError("Carousel slide indexes must be ordered from 1 to 5")
    if not response.claims:
        raise ContentValidationError("Generated copy must include supporting claims")

    claim_by_id = {claim.claim_id: claim for claim in response.claims}
    if len(claim_by_id) != len(response.claims) or any(not claim_id.strip() for claim_id in claim_by_id):
        raise ContentValidationError("Claim IDs must be unique and non-empty")
    allowed_sources = {article.url: article for article in story.articles}
    source_text = {
        article.url: _normalize(article.title + " " + article.summary)
        for article in story.articles
    }
    for claim in response.claims:
        if not claim.statement.strip() or not claim.evidence:
            raise ContentValidationError("Every claim needs text and at least one evidence quote")
        claim_tokens = _content_tokens(claim.statement)
        if len(claim_tokens) < 3:
            raise ContentValidationError("Supporting claims must be specific, complete statements")
        for evidence in claim.evidence:
            if evidence.source_url not in allowed_sources:
                raise ContentValidationError("Gemini cited a source URL outside this verified story")
            quote = _normalize(evidence.quote)
            if not quote or quote not in source_text[evidence.source_url]:
                raise ContentValidationError("An evidence quote does not match stored RSS source text")
            evidence_tokens = _content_tokens(evidence.quote)
            overlap = len(claim_tokens & evidence_tokens) / len(claim_tokens)
            if overlap < 0.5:
                raise ContentValidationError("A claim does not sufficiently match its quoted RSS evidence")
            claim_numbers = set(_NUMBER.findall(claim.statement))
            evidence_numbers = set(_NUMBER.findall(evidence.quote))
            if not claim_numbers.issubset(evidence_numbers):
                raise ContentValidationError("A claim contains a number absent from its source quote")

    # The model's final recap card is replaced with a validated claim. This keeps
    # the five-slide format while preventing an unsupported closing takeaway.
    recap_claim = response.claims[0]
    carousel_slides = tuple(response.carousel_slides[:4]) + (
        CarouselSlideCopy(
            index=5,
            label="VERIFIED FACT",
            headline="Key fact",
            body=recap_claim.statement,
            claim_ids=[recap_claim.claim_id],
        ),
    )

    copy_units: list[tuple[str, str, list[str]]] = [
        ("headline", response.headline, response.headline_claim_ids),
        ("summary", response.summary, response.summary_claim_ids),
        ("caption", response.caption, response.caption_claim_ids),
        ("single_image_deck", response.single_image_deck, response.single_image_claim_ids),
    ]
    copy_units.extend(
        (f"carousel_slide_{slide.index}", f"{slide.headline} {slide.body}", slide.claim_ids)
        for slide in carousel_slides
    )
    for block_name, text, claim_ids in copy_units:
        if not text.strip() or not claim_ids:
            raise ContentValidationError(f"Copy block {block_name} must cite at least one supporting claim")
        missing = set(claim_ids) - set(claim_by_id)
        if missing:
            raise ContentValidationError(f"Copy block {block_name} references an unknown claim ID")
        supported = " ".join(claim_by_id[claim_id].statement for claim_id in claim_ids)
        copy_tokens = _content_tokens(text)
        supported_tokens = _content_tokens(supported)
        if copy_tokens and len(copy_tokens & supported_tokens) / len(copy_tokens) < 0.6:
            raise ContentValidationError(f"Copy block {block_name} contains details missing from its cited claims")
        unsupported_numbers = set(_NUMBER.findall(text)) - set(_NUMBER.findall(supported))
        if unsupported_numbers:
            raise ContentValidationError(
                f"Copy block {block_name} contains numbers without cited claims: {', '.join(sorted(unsupported_numbers))}"
            )

    source_urls = tuple(dict.fromkeys(article.url for article in story.articles))
    source_names = tuple(dict.fromkeys(article.source_name for article in story.articles))
    credit_lines = "\n".join(f"{name}: {url}" for name, url in _sources_for_credit(story))
    caption = f"{response.caption.strip()}\n\nSources:\n{credit_lines}"
    if len(caption) > 2200:
        raise ContentValidationError("Caption with source credits exceeds the safe length limit")
    return GeneratedContent(
        story_id=story.story_id,
        generated_at=generated_at or datetime.now(timezone.utc),
        model=model,
        headline=response.headline.strip(),
        summary=response.summary.strip(),
        caption=caption,
        single_image_deck=response.single_image_deck.strip(),
        headline_claim_ids=tuple(response.headline_claim_ids),
        summary_claim_ids=tuple(response.summary_claim_ids),
        caption_claim_ids=tuple(response.caption_claim_ids),
        single_image_claim_ids=tuple(response.single_image_claim_ids),
        claims=tuple(response.claims),
        carousel_slides=carousel_slides,
        source_urls=source_urls,
        source_names=source_names,
    )


def _sources_for_credit(story: NewsStory) -> tuple[tuple[str, str], ...]:
    distinct: dict[str, tuple[str, str]] = {}
    for article in story.articles:
        key = article.publisher_id or article.source_name
        distinct.setdefault(key, (article.source_name, article.url))
    return tuple(distinct.values())


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def _content_tokens(value: str) -> set[str]:
    return {
        _stem(token.casefold())
        for token in _TOKEN.findall(value)
        if len(token) > 2 and token.casefold() not in _STOPWORDS
    }


def _stem(token: str) -> str:
    if len(token) > 6 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 6 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 5 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token
