from datetime import datetime, timedelta, timezone
import json

from news_sphere.interfaces.models import NewsItem
from news_sphere.rss.collector import RSSCollection, RSSFeedCollector
from news_sphere.rss.dedup import cluster_stories, deduplicate_urls
from news_sphere.rss.freshness import filter_fresh
from news_sphere.rss.normalize import canonicalize_url
from news_sphere.rss.pipeline import collect_and_analyze
from news_sphere.rss.ranking import rank_stories
from news_sphere.rss.sources import RSSSource
from news_sphere.rss.storage import SQLiteNewsStore
from news_sphere.rss.sources import DEFAULT_SOURCES
from news_sphere.rss.verification import assess_verification

NOW = datetime(2026, 11, 29, 7, 0, tzinfo=timezone.utc)


def source(source_id="publisher_a", publisher_id="publisher_a", name="Publisher A", domain="example.com"):
    return RSSSource(
        source_id=source_id,
        publisher_id=publisher_id,
        name=name,
        feed_url=f"https://{domain}/feed.xml",
        publisher_url=f"https://{domain}/",
        region="India",
        source_kind="editorial",
        credibility_weight=0.8,
        topics=("india", "politics"),
        allowed_domains=(domain,),
    )


def article(
    publisher_id,
    title,
    *,
    url=None,
    age_hours=1,
    credibility=0.8,
    summary="",
):
    domain = f"{publisher_id}.example.com"
    return NewsItem(
        title=title,
        url=url or f"https://{domain}/story/{publisher_id}",
        source_name=publisher_id.title(),
        published_at=NOW - timedelta(hours=age_hours),
        summary=summary,
        publisher_id=publisher_id,
        feed_url=f"https://{domain}/feed.xml",
        publisher_url=f"https://{domain}/",
        credibility_weight=credibility,
        categories=("india", "politics"),
    )


def test_url_normalization_removes_tracking_and_rejects_unsafe_schemes():
    assert canonicalize_url("https://www.example.com/news/a?utm_source=x&id=4#section") == "https://example.com/news/a?id=4"
    assert canonicalize_url("javascript:alert(1)") is None
    assert canonicalize_url("https://user:password@example.com/story") is None


def test_default_feed_registry_has_indian_and_international_publishers():
    assert {item.region for item in DEFAULT_SOURCES} == {"India", "International"}
    assert all(item.feed_url.startswith("https://") and item.allowed_domains for item in DEFAULT_SOURCES)
    assert len({item.publisher_id for item in DEFAULT_SOURCES}) < len(DEFAULT_SOURCES)


def test_collector_normalizes_feed_metadata_and_skips_external_links():
    xml = b"""<?xml version='1.0' encoding='UTF-8'?>
    <rss version='2.0'><channel><title>Test</title>
      <item><title>India approves energy plan</title>
        <link>https://example.com/story/one?utm_source=feed</link>
        <description><![CDATA[<p>New <b>clean</b> energy plan.</p>]]></description>
        <pubDate>Sun, 29 Nov 2026 06:00:00 GMT</pubDate>
      </item>
      <item><title>External link</title><link>https://other.test/story</link></item>
    </channel></rss>"""
    result = RSSFeedCollector(fetcher=lambda _url: xml).collect([source()])
    assert result.fetched_sources == 1
    assert not result.failed_sources
    assert len(result.articles) == 1
    found = result.articles[0]
    assert found.url == "https://example.com/story/one"
    assert found.source_name == "Publisher A"
    assert found.publisher_id == "publisher_a"
    assert found.published_at == datetime(2026, 11, 29, 6, 0, tzinfo=timezone.utc)
    assert found.summary == "New clean energy plan."


def test_collector_keeps_other_feeds_when_one_source_fails():
    xml = b"<rss version='2.0'><channel><title>Empty</title></channel></rss>"
    src_a, src_b = source(), source("publisher_b", "publisher_b", "Publisher B", "other.example.com")

    def fetch(url):
        if url == src_a.feed_url:
            raise TimeoutError("network unavailable")
        return xml

    result = RSSFeedCollector(fetcher=fetch).collect([src_a, src_b])
    assert len(result.failed_sources) == 1
    assert result.failed_sources[0].source_id == "publisher_a"
    assert result.fetched_sources == 2


def test_freshness_rejects_old_undated_and_future_articles():
    values = [
        article("a", "Fresh item", age_hours=4),
        NewsItem("Old item", "https://a.example.com/old", "A", NOW - timedelta(hours=40), publisher_id="a"),
        NewsItem("No date", "https://a.example.com/unknown", "A", publisher_id="a"),
        NewsItem("Future item", "https://a.example.com/future", "A", NOW + timedelta(hours=4), publisher_id="a"),
    ]
    result = filter_fresh(values, now=NOW, max_age_hours=36)
    assert [item.title for item in result.accepted] == ["Fresh item"]
    assert {reason for _, reason in result.rejected} == {
        "stale",
        "missing_publication_date",
        "publication_date_in_future",
    }


def test_exact_url_and_related_story_deduplication():
    first = article("publisher_a", "India government approves clean energy plan", url="https://news.example.com/item")
    same_url = article("publisher_b", "Different syndicated copy", url="https://news.example.com/item", credibility=0.9)
    related = article("publisher_b", "India government approves new clean energy plan", url="https://publisher_b.example.com/other")
    assert len(deduplicate_urls([first, same_url])) == 1
    grouped = cluster_stories([first, related])
    assert len(grouped) == 1
    assert len(grouped[0]) == 2


def test_verification_requires_independent_publishers_and_holds_qualifiers_or_disputes():
    first = article("publisher_a", "India government approves clean energy plan")
    same_publisher_second_feed = article("publisher_a", "India government approves clean energy plan today", url="https://a.example.com/another")
    independent = article("publisher_b", "India government approves new clean energy plan")
    assert assess_verification([first, same_publisher_second_feed])[0] == "unsupported"
    assert assess_verification([first, independent])[0] == "corroborated"

    rumor = article("publisher_b", "Rumor: India government approves new clean energy plan")
    assert assess_verification([first, rumor])[0] == "unsupported"
    misleading = article("publisher_b", "Misleading: India government approves new clean energy plan")
    assert assess_verification([first, misleading])[0] == "unsupported"
    opposite = article("publisher_b", "India government does not approve clean energy plan")
    assert assess_verification([first, opposite])[0] == "conflict_candidate"
    direct_opposite = article("publisher_b", "India government rejects clean energy plan")
    assert assess_verification([first, direct_opposite])[0] == "conflict_candidate"


def test_ranking_and_new_story_flag():
    first = article("publisher_a", "India government approves energy plan after election", age_hours=2, credibility=0.9)
    second = article("publisher_b", "India government approves new energy plan after election", age_hours=3, credibility=0.8)
    story = rank_stories(cluster_stories([first, second]), now=NOW, max_age_hours=36)[0]
    assert story.verification_status == "corroborated"
    assert story.eligible is True
    assert story.is_important is True
    assert story.independent_publishers == 2
    assert 0.0 < story.rank_score <= 1.0
    assert story.is_new is True
    known = rank_stories(cluster_stories([first, second]), now=NOW, max_age_hours=36, known_urls={first.url, second.url})[0]
    assert known.is_new is False


def test_pipeline_persists_sources_and_prevents_old_items_becoming_new(tmp_path):
    first = article("publisher_a", "India government approves energy plan after election")
    second = article("publisher_b", "India government approves new energy plan after election")

    class FakeCollector:
        def collect(self, sources):
            return RSSCollection((first, second), (), len(sources))

    db_path = tmp_path / "news.sqlite3"
    initial = collect_and_analyze(database_path=db_path, max_age_hours=36, now=NOW, sources=[source()], collector=FakeCollector())
    assert initial.counts["eligible_new"] == 1

    repeated = collect_and_analyze(database_path=db_path, max_age_hours=36, now=NOW + timedelta(hours=1), sources=[source()], collector=FakeCollector())
    assert repeated.counts["new_stories"] == 0

    with SQLiteNewsStore(db_path) as store:
        stored = store.load_recent_articles(since=NOW - timedelta(days=1))
        assert {item.publisher_id for item in stored} == {"publisher_a", "publisher_b"}
        assert all(item.published_at is not None and item.url.startswith("https://") for item in stored)
        run_count = store.connection.execute("SELECT COUNT(*) AS n FROM collection_runs").fetchone()["n"]
        assessment = store.connection.execute("SELECT sources_json FROM story_assessments ORDER BY rowid LIMIT 1").fetchone()
    assert run_count == 2
    saved_sources = json.loads(assessment["sources_json"])
    assert {item["publisher"] for item in saved_sources} == {"Publisher_A", "Publisher_B"}
    assert all(item["published_at"] for item in saved_sources)
