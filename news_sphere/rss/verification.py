"""Conservative, explainable story-level corroboration checks.

This compares RSS headlines and summaries from different publishers. It is a
screening gate, not a semantic fact-checker; ambiguous or contradictory cases
are withheld for human review.
"""

from __future__ import annotations

from collections.abc import Sequence
import re

from news_sphere.interfaces.models import NewsItem

IMPORTANT_TERMS = frozenset(
    "attack killed death dead injured earthquake cyclone flood wildfire epidemic outbreak election vote court ruling arrest arrested resign resignation war ceasefire missile nuclear inflation interest rate budget strike protest emergency recall crash disaster vaccine disease parliament prime minister president minister police explosion".split()
)
UNCONFIRMED_TERMS = frozenset(
    "rumor rumour unverified unconfirmed unsubstantiated allegedly purportedly hoax viral claim fake claim false misleading debunked".split()
)
NEGATION_TERMS = frozenset(
    "not no never denies denied deny rejects rejected reject refutes refuted false cancelled canceled suspended halted".split()
)
ACTION_OPPOSITES = (
    (frozenset("approve approves approved accept accepts accepted pass passes passed".split()), frozenset("reject rejects rejected fail fails failed".split())),
    (frozenset("increase increases increased rise rises rose grow grows grew".split()), frozenset("decrease decreases decreased fall falls fell drop drops dropped".split())),
    (frozenset("allow allows allowed win wins won".split()), frozenset("ban bans banned prohibit prohibits prohibited lose loses lost".split())),
    (frozenset("resume resumes resumed continue continues continued".split()), frozenset("suspend suspends suspended cancel cancels cancelled canceled".split())),
)


def is_important(articles: Sequence[NewsItem]) -> bool:
    text = " ".join(f"{article.title} {article.summary}" for article in articles).lower()
    return bool(set(re.findall(r"[a-z0-9]+", text)) & IMPORTANT_TERMS)


def has_unconfirmed_language(articles: Sequence[NewsItem]) -> bool:
    text = " ".join(f"{article.title} {article.summary}" for article in articles).lower()
    return bool(set(re.findall(r"[a-z0-9]+", text)) & UNCONFIRMED_TERMS)


def has_conflicting_framing(articles: Sequence[NewsItem]) -> bool:
    """Flag clusters where publisher framing differs on explicit negation terms."""
    framed: dict[str, set[bool]] = {}
    for article in articles:
        tokens = set(re.findall(r"[a-z0-9]+", f"{article.title} {article.summary}".lower()))
        framed.setdefault(article.publisher_id or article.source_name, set()).add(bool(tokens & NEGATION_TERMS))
    has_qualified_and_unqualified = any(len(flags) > 1 for flags in framed.values()) or (
        any(True in flags for flags in framed.values()) and any(False in flags for flags in framed.values())
    )
    if has_qualified_and_unqualified:
        return True

    title_flags: dict[str, set[tuple[int, str]]] = {}
    for article in articles:
        tokens = set(re.findall(r"[a-z0-9]+", article.title.lower()))
        publisher = article.publisher_id or article.source_name
        flags = title_flags.setdefault(publisher, set())
        for index, (positive, negative) in enumerate(ACTION_OPPOSITES):
            if tokens & positive:
                flags.add((index, "positive"))
            if tokens & negative:
                flags.add((index, "negative"))
    publishers = list(title_flags)
    for first_index, first in enumerate(publishers):
        for second in publishers[first_index + 1 :]:
            first_flags, second_flags = title_flags[first], title_flags[second]
            for index, _pair in enumerate(ACTION_OPPOSITES):
                first_positive = (index, "positive") in first_flags
                first_negative = (index, "negative") in first_flags
                second_positive = (index, "positive") in second_flags
                second_negative = (index, "negative") in second_flags
                if (first_positive and second_negative and not first_negative and not second_positive) or (
                    first_negative and second_positive and not first_positive and not second_negative
                ):
                    return True
    return False


def assess_verification(articles: Sequence[NewsItem]) -> tuple[str, str, int, bool]:
    publisher_ids = {article.publisher_id for article in articles if article.publisher_id}
    count = len(publisher_ids)
    important = is_important(articles)
    if has_conflicting_framing(articles):
        return "conflict_candidate", "Sources use conflicting or qualified framing; human review required.", count, important
    if has_unconfirmed_language(articles):
        return "unsupported", "At least one source labels the claim as unconfirmed, alleged, a rumor, or a hoax.", count, important
    if count < 2:
        return "unsupported", "Fewer than two distinct publishers corroborate this story.", count, important
    return "corroborated", "Similar headline coverage found from at least two distinct publishers.", count, important
