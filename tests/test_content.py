from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from news_sphere.content.generator import GeminiContentGenerator
from news_sphere.content.models import StructuredNewsCopy
from news_sphere.content.validator import ContentValidationError, validate_generated_copy
from news_sphere.interfaces.models import NewsItem, NewsStory


def make_story(*, eligible=True):
    published = datetime(2026, 11, 29, 6, 0, tzinfo=timezone.utc)
    first = NewsItem(
        title="India approves solar energy plan worth 12 billion rupees",
        url="https://publisher-a.example/news/solar-plan",
        source_name="Publisher A",
        published_at=published,
        summary="The programme will fund 4,000 homes across three districts.",
        publisher_id="publisher_a",
        categories=("india", "economy"),
    )
    second = NewsItem(
        title="India clears solar energy plan worth 12 billion rupees",
        url="https://publisher-b.example/news/solar-plan",
        source_name="Publisher B",
        published_at=published,
        summary="Officials say the programme will fund 4,000 homes.",
        publisher_id="publisher_b",
        categories=("india", "economy"),
    )
    return NewsStory(
        story_id="solar1234567890abcdef",
        articles=(first, second),
        verification_status="corroborated" if eligible else "unsupported",
        verification_reason="two distinct publishers",
        is_important=True,
        independent_publishers=2,
        credibility_score=0.82,
        relevance_score=0.75,
        recency_score=0.9,
        rank_score=0.83,
        eligible=eligible,
        is_new=True,
    )


def make_response():
    source_url = "https://publisher-a.example/news/solar-plan"
    source_url_b = "https://publisher-b.example/news/solar-plan"
    claims = [
        {
            "claim_id": "plan",
            "statement": "India approved a solar energy plan worth 12 billion rupees.",
            "evidence": [{"source_url": source_url, "quote": "India approves solar energy plan worth 12 billion rupees"}],
        },
        {
            "claim_id": "homes",
            "statement": "The programme will fund 4,000 homes across three districts.",
            "evidence": [{"source_url": source_url, "quote": "The programme will fund 4,000 homes across three districts."}],
        },
    ]
    slides = [
        {"index": 1, "label": "THE PLAN", "headline": "India approves solar energy plan", "body": "The plan is worth 12 billion rupees.", "claim_ids": ["plan"]},
        {"index": 2, "label": "THE SCALE", "headline": "4,000 homes", "body": "The programme will fund homes across three districts.", "claim_ids": ["homes"]},
        {"index": 3, "label": "THE VALUE", "headline": "12 billion rupees", "body": "Solar energy plan approved.", "claim_ids": ["plan"]},
        {"index": 4, "label": "THE PLAN", "headline": "Solar energy plan", "body": "India approves the plan worth 12 billion rupees.", "claim_ids": ["plan"]},
        {"index": 5, "label": "IN CONTEXT", "headline": "Programme will fund 4,000 homes", "body": "The programme will fund homes across three districts.", "claim_ids": ["homes"]},
    ]
    return StructuredNewsCopy.model_validate(
        {
            "headline": "India approves solar energy plan worth 12 billion rupees",
            "headline_claim_ids": ["plan"],
            "summary": "The programme will fund 4,000 homes across three districts.",
            "summary_claim_ids": ["homes"],
            "caption": "India approves a solar energy plan worth 12 billion rupees. The programme will fund 4,000 homes across three districts.",
            "caption_claim_ids": ["plan", "homes"],
            "single_image_deck": "The programme will fund 4,000 homes.",
            "single_image_claim_ids": ["homes"],
            "claims": claims,
            "carousel_slides": slides,
        }
    )


def test_copy_validator_accepts_exact_source_quotes_and_appends_credits():
    story = make_story()
    content = validate_generated_copy(make_response(), story, model="test-model")

    assert content.story_id == story.story_id
    assert len(content.carousel_slides) == 5
    assert "Sources:" in content.caption
    assert "Publisher A:" in content.caption
    assert set(content.source_urls) == {article.url for article in story.articles}


def test_copy_validator_rejects_noneligible_story_and_unsupported_quote():
    with pytest.raises(ContentValidationError, match="eligible"):
        validate_generated_copy(make_response(), make_story(eligible=False), model="test-model")

    data = make_response().model_dump()
    data["claims"][0]["evidence"][0]["quote"] = "The moon is made of glass."
    with pytest.raises(ContentValidationError, match="does not match"):
        validate_generated_copy(StructuredNewsCopy.model_validate(data), make_story(), model="test-model")


def test_copy_validator_rejects_missing_slide_claim_support():
    data = make_response().model_dump()
    data["carousel_slides"][3]["claim_ids"] = []
    with pytest.raises(ContentValidationError, match="cite at least one"):
        validate_generated_copy(StructuredNewsCopy.model_validate(data), make_story(), model="test-model")


def test_gemini_adapter_uses_structured_output_without_a_real_api_key():
    class FakeModels:
        def __init__(self):
            self.call = None

        def generate_content(self, *, model, contents, config):
            self.call = (model, contents, config)
            return SimpleNamespace(text=make_response().model_dump_json())

    fake_models = FakeModels()
    generator = GeminiContentGenerator(
        api_key=None,
        model="test-model",
        client=SimpleNamespace(models=fake_models),
    )
    content = generator.generate(make_story())

    assert content.model == "test-model"
    assert fake_models.call[0] == "test-model"
    assert "rss_excerpt" in fake_models.call[1]
    assert fake_models.call[2].response_mime_type == "application/json"
    assert fake_models.call[2].response_schema is StructuredNewsCopy


def test_gemini_adapter_requires_environment_key_when_no_client_is_injected():
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        GeminiContentGenerator(api_key=None)
