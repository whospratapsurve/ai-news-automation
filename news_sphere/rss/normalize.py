"""RSS entry normalization and conservative URL/text handling."""

from __future__ import annotations

from datetime import datetime, timezone
from html.parser import HTMLParser
from time import struct_time
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from news_sphere.interfaces.models import NewsItem
from news_sphere.rss.sources import RSSSource


_TRACKING_KEYS = {"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "ref_src"}
MAX_TITLE_LENGTH = 500
MAX_SUMMARY_LENGTH = 1_000


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.parts.append(data.strip())


def clean_html(value: str | None) -> str:
    if not value:
        return ""
    parser = _TextExtractor()
    try:
        parser.feed(value)
        parser.close()
    except Exception:
        return " ".join(value.split())
    return " ".join(" ".join(parser.parts).split())


def canonicalize_url(value: str, *, base_url: str = "") -> str | None:
    """Resolve relative links, reject unsafe URLs, and remove common trackers."""
    absolute = urljoin(base_url, value.strip()) if base_url else value.strip()
    try:
        parts = urlsplit(absolute)
        scheme = parts.scheme.lower()
        host = (parts.hostname or "").lower().rstrip(".")
        if scheme not in {"http", "https"} or not host or parts.username or parts.password:
            return None
        # Ignore default ports, retain non-standard ones if present.
        port = parts.port
        netloc = host if port is None or (scheme == "https" and port == 443) or (scheme == "http" and port == 80) else f"{host}:{port}"
        if netloc.startswith("www."):
            netloc = netloc[4:]
        query_items = []
        for key, val in parse_qsl(parts.query, keep_blank_values=True):
            low_key = key.lower()
            if low_key in _TRACKING_KEYS or low_key.startswith("utm_"):
                continue
            query_items.append((key, val))
        query_items.sort(key=lambda pair: (pair[0].lower(), pair[1]))
        path = parts.path or "/"
        return urlunsplit((scheme, netloc, path, urlencode(query_items, doseq=True), ""))
    except ValueError:
        return None


def publisher_domain_matches(article_url: str, source: RSSSource) -> bool:
    host = (urlsplit(article_url).hostname or "").lower().removeprefix("www.")
    return any(host == domain or host.endswith(f".{domain}") for domain in source.allowed_domains)


def parsed_date(value: struct_time | None) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime(*value[:6], tzinfo=timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def normalize_entry(entry: Any, source: RSSSource) -> NewsItem | None:
    title = clean_html(str(entry.get("title", "")))[:MAX_TITLE_LENGTH]
    link = str(entry.get("link", "")).strip()
    url = canonicalize_url(link, base_url=source.feed_url)
    if not title or not url or not publisher_domain_matches(url, source):
        return None

    summary = clean_html(str(entry.get("summary", "")))[:MAX_SUMMARY_LENGTH]
    if not summary:
        content = entry.get("content") or ()
        if content:
            summary = clean_html(str(content[0].get("value", "")))[:MAX_SUMMARY_LENGTH]

    published = parsed_date(entry.get("published_parsed"))
    if published is None:
        published = parsed_date(entry.get("updated_parsed"))

    entry_categories = entry.get("tags") or ()
    categories = tuple(
        dict.fromkeys(
            [*source.topics, *(clean_html(str(tag.get("term", ""))).lower() for tag in entry_categories if tag.get("term"))]
        )
    )
    return NewsItem(
        title=title,
        url=url,
        source_name=source.name,
        published_at=published,
        summary=summary,
        publisher_id=source.publisher_id,
        feed_url=source.feed_url,
        publisher_url=source.publisher_url,
        source_kind=source.source_kind,
        credibility_weight=source.credibility_weight,
        categories=categories,
    )
