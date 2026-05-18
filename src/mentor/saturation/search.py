"""Find competitors for an idea using Claude's web_search tool.

This replaces the old Tavily-based saturation. Hallucination firewall:
  1. Claude must use its web_search tool to find real URLs.
  2. We extract the set of URLs the tool actually returned.
  3. Any competitor URL Claude outputs that isn't in that set is stripped
     and logged as a hallucination.
  4. Funding stage / amount come from Claude reading the actual pages.
     If a page doesn't state funding, the field is null (never guessed).
"""
import logging

from mentor.research.claude_search import search_and_characterize
from mentor.saturation.classify import (
    DENYLIST_DOMAINS,
    CompetitorRecord,
    domain_of,
)

logger = logging.getLogger(__name__)

_OUTPUT_SCHEMA = """{
  "competitors": [
    {
      "name": "Company name (string)",
      "url": "Homepage URL (must be from a search result)",
      "what_they_do": "One-sentence description of their product",
      "funding_stage": "Series A | Series B | Series C | Series D | Series E | Series F | Seed | null",
      "funding_amount": "$XM | $XB | null (only if explicitly stated in a search result)"
    }
  ]
}"""


def _build_instruction(idea: dict) -> str:
    title = idea.get("title", "")
    problem = idea.get("problem", "")
    icp = idea.get("icp", "")
    return f"""You are researching saturation for a startup idea. The founder needs to know whether
this market is already crowded with funded competitors.

Idea title: {title}
Problem solved: {problem}
Target customer (ICP): {icp}

Search the web to find every company that:
  - Already builds a competing product, OR
  - Solves a substantially similar problem for the same customer.

For each, note their funding stage (Series A, B, C, etc.) only if you find a search result
that EXPLICITLY states it. Do not guess. If unsure, return funding_stage: null.

Exclude pure news articles, listicles, aggregators (TechCrunch, Forbes, LinkedIn, Crunchbase, etc).
Focus on actual company homepages or product pages.
"""


async def find_competitors(
    idea: dict,
    *,
    client,
    model: str,
    citation_offset: int = 0,
    max_searches: int = 3,
) -> list[CompetitorRecord]:
    """Return deduped, citation-validated competitor records for one idea."""
    parsed, real_urls = await search_and_characterize(
        instruction=_build_instruction(idea),
        output_schema_description=_OUTPUT_SCHEMA,
        client=client,
        model=model,
        max_searches=max_searches,
    )

    raw_competitors = parsed.get("competitors", []) if isinstance(parsed, dict) else []
    if not isinstance(raw_competitors, list):
        return []

    seen_domains: set[str] = set()
    out: list[CompetitorRecord] = []
    counter = citation_offset
    stripped_hallucinations = 0
    for c in raw_competitors:
        if not isinstance(c, dict):
            continue
        url = (c.get("url") or "").strip()
        if not url:
            continue
        if url not in real_urls:
            stripped_hallucinations += 1
            continue
        d = domain_of(url)
        if not d or d in DENYLIST_DOMAINS or d in seen_domains:
            continue
        seen_domains.add(d)
        counter += 1

        stage = c.get("funding_stage")
        # Normalise common variants. "series a" -> "Series A", "seed" -> "Seed".
        if isinstance(stage, str):
            stage_norm = stage.strip()
            if stage_norm.lower().startswith("series "):
                stage_norm = "Series " + stage_norm.split(" ", 1)[1].upper()[:1]
            elif stage_norm.lower() == "seed":
                stage_norm = "Seed"
            else:
                stage_norm = stage_norm  # leave as-is (e.g. "Series E")
        else:
            stage_norm = None

        out.append(CompetitorRecord(
            citation_id=f"C{counter}",
            name=(c.get("name") or d)[:80],
            url=url,
            snippet=(c.get("what_they_do") or "")[:240],
            funding_stage=stage_norm,
            funding_amount=c.get("funding_amount"),
            source_query=idea.get("title", "")[:80],
            domain=d,
        ))

    if stripped_hallucinations:
        logger.warning(
            f"find_competitors: stripped {stripped_hallucinations} hallucinated competitor URLs "
            f"(not in web_search results) for idea '{idea.get('title')}'"
        )
    return out
