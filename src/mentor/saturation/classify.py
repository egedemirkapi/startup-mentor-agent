"""Saturation tier classification + funded-competitor hard gate.

Tavily-era regex parsers are gone — Claude characterizes funding now
(see saturation/search.py). This file only owns the tier+gate logic.
"""
import logging
from dataclasses import dataclass
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# Domains we always exclude from competitor counting (news/aggregators/listicles).
DENYLIST_DOMAINS = {
    "techcrunch.com", "venturebeat.com", "forbes.com", "bloomberg.com",
    "crunchbase.com", "linkedin.com", "twitter.com", "x.com", "reddit.com",
    "ycombinator.com", "wikipedia.org", "youtube.com", "medium.com",
    "substack.com", "github.com", "producthunt.com", "g2.com", "capterra.com",
    "gartner.com", "theverge.com", "wsj.com", "ft.com", "businessinsider.com",
}


@dataclass
class CompetitorRecord:
    citation_id: str
    name: str
    url: str
    snippet: str
    funding_stage: str | None
    funding_amount: str | None  # never guessed — null if Claude didn't see it
    source_query: str
    domain: str


def domain_of(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().lstrip("www.")
    except Exception:
        return ""


_FUNDED_STAGES = {
    "Series A", "Series B", "Series C", "Series D", "Series E", "Series F",
}


def classify_saturation(competitors: list[CompetitorRecord]) -> tuple[str, int]:
    """Return (tier, funded_count) for the given competitor set.

      SATURATED  : >=5 distinct competitor domains
      CROWDED    : 2-4
      GREEN      : 1
      TOO_EARLY  : 0
    """
    count = len(competitors)
    funded_count = sum(1 for c in competitors if c.funding_stage in _FUNDED_STAGES)

    if count >= 5:
        tier = "SATURATED"
    elif count >= 2:
        tier = "CROWDED"
    elif count == 1:
        tier = "GREEN"
    else:
        tier = "TOO_EARLY"
    return tier, funded_count


def funded_competitor_gate(funded_count: int, threshold: int = 2) -> tuple[bool, str]:
    """Hard gate per user policy: kill if funded_count >= threshold."""
    if funded_count >= threshold:
        return True, (
            f"Funded-competitor gate fired: {funded_count} competitors with "
            f"Series A+ funding (threshold {threshold}). "
            f"Per user policy: WE CAN'T CONTINUE IF THERE ARE FUNDED COMPETITORS."
        )
    return False, ""
