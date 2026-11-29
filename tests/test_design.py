import json
from datetime import datetime, timezone

from PIL import Image

from news_sphere.content.validator import validate_generated_copy
from news_sphere.design.history import DesignHistoryStore
from news_sphere.design.profiles import DESIGN_PROFILES
from news_sphere.design.renderer import CANVAS_SIZE, PillowGraphicsRenderer
from tests.test_content import make_response, make_story


def test_renderer_creates_single_and_five_slide_editorial_graphics(tmp_path):
    story = make_story()
    content = validate_generated_copy(make_response(), story, model="test-model")
    renderer = PillowGraphicsRenderer(output_dir=tmp_path / "renders")
    profile = DESIGN_PROFILES[0]

    single = renderer.render_single(content, story, profile)
    slides = renderer.render_carousel(content, story, profile)

    assert single.media_type == "image/png"
    assert len(slides) == 5
    for asset in (single, *slides):
        assert asset.alt_text
        with Image.open(asset.path) as image:
            assert image.size == CANVAS_SIZE
            assert image.mode == "RGB"
            assert len(image.getcolors(maxcolors=1_000_000) or []) > 50


def test_design_history_avoids_recent_repetition_and_uses_feedback(tmp_path):
    history_path = tmp_path / "design.sqlite3"
    now = datetime(2026, 11, 29, tzinfo=timezone.utc)
    with DesignHistoryStore(history_path) as history:
        selected = []
        for index in range(8):
            profile = history.choose_profile(story_id=f"story-{index}", variant="single", now=now)
            selected.append(profile.profile_id)
            history.record_design(
                story_id=f"story-{index}",
                variant="single",
                profile=profile,
                output_path=f"story-{index}.png",
                created_at=now,
            )
        assert len(set(selected)) == 8

        profile_a, profile_b = DESIGN_PROFILES[0], DESIGN_PROFILES[1]
        history.record_design(story_id="rated-story", variant="single", profile=profile_a, output_path="a.png", created_at=now)
        history.record_feedback(story_id="rated-story", variant="single", rating=1, note="Hard to read", created_at=now)
        next_profile = history.choose_profile(
            story_id="future-story",
            variant="single",
            profiles=(profile_a, profile_b),
            now=now,
        )
        assert next_profile.profile_id == profile_b.profile_id


def test_generation_pipeline_uses_only_eligible_rss_and_persists_assets(tmp_path):
    first = make_story()
    now = datetime(2026, 11, 29, 7, 0, tzinfo=timezone.utc)
    from news_sphere.rss.storage import SQLiteNewsStore

    with SQLiteNewsStore(tmp_path / "rss.sqlite3") as store:
        store.upsert_articles(first.articles, fetched_at=now)
        store.save_run(
            run_id="test-run",
            collected_at=now,
            max_age_hours=36,
            collection_article_count=2,
            fresh_article_count=2,
            rejected_counts={},
            failures=(),
            stories=(first,),
        )

    from news_sphere.content.pipeline import generate_eligible_content
    from news_sphere.content.validator import validate_generated_copy

    class FakeGenerator:
        calls = 0

        def generate(self, story):
            self.calls += 1
            return validate_generated_copy(make_response(), story, model="test-model", generated_at=now)

    fake = FakeGenerator()
    result = generate_eligible_content(
        rss_database_path=tmp_path / "rss.sqlite3",
        history_database_path=tmp_path / "design.sqlite3",
        output_dir=tmp_path / "output",
        api_key=None,
        model="test-model",
        max_stories=5,
        generator=fake,
        now=now,
    )

    assert len(result.generated) == 1
    generated = result.generated[0]
    assert len(generated.carousel_images) == 5
    assert (tmp_path / "output" / first.story_id / "content.json").exists()
    assert json.loads((tmp_path / "output" / first.story_id / "content.json").read_text(encoding="utf-8"))["story_id"] == first.story_id

    rerun = generate_eligible_content(
        rss_database_path=tmp_path / "rss.sqlite3",
        history_database_path=tmp_path / "design.sqlite3",
        output_dir=tmp_path / "output",
        api_key=None,
        model="test-model",
        generator=fake,
        now=now,
    )
    assert rerun.already_generated == 1
    assert rerun.generated == ()
    assert fake.calls == 1
