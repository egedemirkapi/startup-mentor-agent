"""Stage 5: Find demand evidence using Claude's web_search tool.

Replaces Tavily-based demand queries. Same hallucination firewall:
URLs must come from real search results, S/A/B/C/D strength is assigned
by Claude based on what it actually read in those pages.
"""
import logging
from dataclasses import dataclass
from urllib.parse import urlparse

from mentor.research.claude_search import search_and_characterize

logger = logging.getLogger(__name__)

VALID_SIGNAL_TYPES = {"job_post", "rfp", "complaint", "alternative_query", "review"}
VALID_TIERS = {"S", "A", "B", "C", "D"}


@dataclass
class DemandSignalRecord:
    citation_id: str
    signal_type: str
    url: str
    snippet: str
    tier: str  # S | A | B | C | D
    source_query: str
    domain: str


def _domain(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().lstrip("www.")
    except Exception:
        return ""


_OUTPUT_SCHEMA = """{
  "signals": [
    {
      "signal_type": "job_post | rfp | complaint | alternative_query | review",
      "url": "real URL from a search result",
      "evidence_snippet": "1-2 sentences showing what in this result indicates demand",
      "tier": "S | A | B | C | D",
      "tier_reason": "why this tier — short justification"
    }
  ]
}"""


def _build_instruction(idea: dict) -> str:
    title = idea.get("title", "")
    problem = idea.get("problem", "")
    icp = idea.get("icp", "")
    return f"""You are validating demand for a startup idea. The founder needs evidence that real
people would PAY for a solution today.

Idea title: {title}
Problem solved: {problem}
Target customer (ICP): {icp}

Search the web for evidence of real demand. Look for ALL FIVE of these signal types
(use one search per type when possible):

  1. job_post          : companies hiring for this exact role/skill
  2. rfp               : public RFPs, tenders, or "request for proposal" docs mentioning this
  3. complaint         : Reddit/HN/forum posts where someone says "we need X" or "tired of Y"
  4. alternative_query : "alternatives to [incumbent]" results
  5. review            : G2/Capterra/TrustRadius reviews mentioning unmet need

Assign each signal a tier (strength of evidence):
  S : Direct paid evidence (RFP, review explicitly saying "wish X existed", verified job post)
  A : Strong evidence (multiple high-quality complaints, named-buyer job post)
  B : Decent evidence (single complaint, alternatives queries with engagement)
  C : Weak/indirect
  D : Almost nothing

Do not invent results. If you cannot find evidence, return an empty list.
"""


async def find_demand_signals(
    idea: dict,
    *,
    client,
    model: str,
    citation_offset: int = 0,
    max_searches: int = 5,
) -> list[DemandSignalRecord]:
    parsed, real_urls = await search_and_characterize(
        instruction=_build_instruction(idea),
        output_schema_description=_OUTPUT_SCHEMA,
        client=client,
        model=model,
        max_searches=max_searches,
    )

    raw_signals = parsed.get("signals", []) if isinstance(parsed, dict) else []
    if not isinstance(raw_signals, list):
        return []

    seen_urls: set[str] = set()
    out: list[DemandSignalRecord] = []
    counter = citation_offset
    stripped = 0
    for s in raw_signals:
        if not isinstance(s, dict):
            continue
        url = (s.get("url") or "").strip()
        if not url or url in seen_urls:
            continue
        if url not in real_urls:
            stripped += 1
            continue
        seen_urls.add(url)

        sig_type = s.get("signal_type", "")
        if sig_type not in VALID_SIGNAL_TYPES:
            sig_type = "complaint"  # safe default

        tier = (s.get("tier") or "").upper().strip()
        if tier not in VALID_TIERS:
            tier = "C"

        counter += 1
        out.append(DemandSignalRecord(
            citation_id=f"D{counter}",
            signal_type=sig_type,
            url=url,
            snippet=(s.get("evidence_snippet") or "")[:300],
            tier=tier,
            source_query=idea.get("title", "")[:80],
            domain=_domain(url),
        ))

    if stripped:
        logger.warning(
            f"find_demand_signals: stripped {stripped} hallucinated URLs "
            f"for idea '{idea.get('title')}'"
        )
    return out


def aggregate_demand_tier(records: list[DemandSignalRecord]) -> str:
    """Roll up individual record tiers into a single idea-level tier."""
    if not records:
        return "D"
    counts = {"S": 0, "A": 0, "B": 0, "C": 0, "D": 0}
    for r in records:
        counts[r.tier] = counts.get(r.tier, 0) + 1

    if counts["S"] >= 1 and counts["S"] + counts["A"] >= 2:
        return "S"
    if counts["S"] + counts["A"] >= 2:
        return "A"
    if counts["S"] >= 1 or counts["A"] >= 1 or counts["B"] >= 2:
        return "B"
    if counts["B"] >= 1 or counts["C"] >= 2:
        return "C"
    return "D"
