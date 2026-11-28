"""Curated RSS endpoints and publisher metadata.

The weights are editorial ranking inputs, not probabilities that a publisher is
correct. Multiple feeds from one publisher share a publisher_id and count once
for corroboration.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class RSSSource:
    source_id: str
    publisher_id: str
    name: str
    feed_url: str
    publisher_url: str
    region: str
    source_kind: Literal["primary", "editorial"]
    credibility_weight: float
    topics: tuple[str, ...]
    allowed_domains: tuple[str, ...]
    usage_note: str = ""
    enabled: bool = True

    def __post_init__(self) -> None:
        if not self.feed_url.startswith("https://"):
            raise ValueError(f"RSS feed must use HTTPS: {self.source_id}")
        if not 0.0 <= self.credibility_weight <= 1.0:
            raise ValueError(f"credibility_weight must be between 0 and 1: {self.source_id}")
        if not self.allowed_domains:
            raise ValueError(f"At least one publisher domain is required: {self.source_id}")


DEFAULT_SOURCES: tuple[RSSSource, ...] = (
    RSSSource(
        source_id="pib_en_press_releases",
        publisher_id="press_information_bureau",
        name="Press Information Bureau (India)",
        feed_url="https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=17",
        publisher_url="https://pib.gov.in/",
        region="India",
        source_kind="primary",
        credibility_weight=0.86,
        topics=("india", "government", "policy"),
        allowed_domains=("pib.gov.in",),
        usage_note="Official government releases; authoritative for what the government says, not independent validation of its claims.",
    ),
    RSSSource(
        source_id="rbi_press_releases",
        publisher_id="reserve_bank_of_india",
        name="Reserve Bank of India",
        feed_url="https://rbi.org.in/pressreleases_rss.xml",
        publisher_url="https://www.rbi.org.in/",
        region="India",
        source_kind="primary",
        credibility_weight=0.88,
        topics=("india", "economy", "finance", "policy"),
        allowed_domains=("rbi.org.in",),
        usage_note="Official central-bank releases; primary for RBI statements and actions.",
    ),
    RSSSource(
        source_id="indian_express_india",
        publisher_id="indian_express",
        name="The Indian Express",
        feed_url="https://indianexpress.com/section/india/feed/",
        publisher_url="https://indianexpress.com/",
        region="India",
        source_kind="editorial",
        credibility_weight=0.82,
        topics=("india", "politics", "society"),
        allowed_domains=("indianexpress.com",),
        usage_note="Publisher states its RSS feeds are for personal, non-commercial use; obtain permission before commercial use or republication.",
    ),
    RSSSource(
        source_id="indian_express_world",
        publisher_id="indian_express",
        name="The Indian Express",
        feed_url="https://indianexpress.com/section/world/feed/",
        publisher_url="https://indianexpress.com/",
        region="International",
        source_kind="editorial",
        credibility_weight=0.82,
        topics=("world", "politics", "society"),
        allowed_domains=("indianexpress.com",),
        usage_note="Same publisher as the India feed and therefore not an independent corroborator; RSS terms restrict use to personal, non-commercial purposes.",
    ),
    RSSSource(
        source_id="bbc_world",
        publisher_id="bbc_news",
        name="BBC News",
        feed_url="https://feeds.bbci.co.uk/news/world/rss.xml",
        publisher_url="https://www.bbc.com/news",
        region="International",
        source_kind="editorial",
        credibility_weight=0.84,
        topics=("world", "politics", "science", "society"),
        allowed_domains=("bbc.co.uk", "bbc.com"),
        usage_note="Use headlines and links for discovery; check BBC feed and content terms before reproducing feed text.",
    ),
    RSSSource(
        source_id="guardian_world",
        publisher_id="the_guardian",
        name="The Guardian",
        feed_url="https://www.theguardian.com/world/rss",
        publisher_url="https://www.theguardian.com/",
        region="International",
        source_kind="editorial",
        credibility_weight=0.82,
        topics=("world", "politics", "climate", "society"),
        allowed_domains=("theguardian.com",),
        usage_note="The Guardian describes RSS for personal, non-commercial use; confirm permission before commercial use or republication.",
    ),
)
