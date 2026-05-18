"""Stage 2: Generate startup hypotheses from clustered Intel signal.

The LLM here invents *ideas*, not facts. Hallucination guards apply to
factual claims downstream (Tavily-sourced competitors, demand evidence) —
ideas themselves are creative output and not gated for citations.
"""
import json
import logging
from pathlib import Path
from typing import Any

from mentor.ingest.clusterer import Theme
from mentor.util import strip_markdown_fences

logger = logging.getLogger(__name__)

PROMPT_PATH = Path("prompts/hypothesis.txt")


def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def _build_payload(
    themes: list[Theme],
    recent_launches: list[dict],
    dead_patterns: list[dict],
) -> str:
    return json.dumps({
        "themes": [
            {
                "name": t.name,
                "classification": t.classification,
                "entities": t.entities,
                "item_count": t.item_count,
                "sample_titles": t.sample_titles,
            }
            for t in themes
        ],
        "recent_launches": recent_launches,
        "dead_patterns": dead_patterns,
    })


async def generate_hypotheses(
    themes: list[Theme],
    recent_launches: list[dict],
    dead_patterns: list[dict],
    client,
    model: str,
    max_tokens: int = 8192,
) -> list[dict[str, Any]]:
    """Call Claude to generate startup hypotheses. Returns list of idea dicts.

    Empty list on parse failure (logged) — caller decides whether to retry
    or abort. We deliberately don't raise: one bad LLM run shouldn't crash
    the scheduled pipeline.
    """
    if not themes:
        logger.info("No themes to generate hypotheses from.")
        return []

    system_prompt = _load_prompt()
    user_msg = _build_payload(themes, recent_launches, dead_patterns)

    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system_prompt,
        messages=[{"role": "user", "content": user_msg}],
    )

    raw_text = resp.content[0].text
    cleaned = strip_markdown_fences(raw_text)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as e:
        logger.error(f"Hypothesis JSON parse failed: {e}\nRaw: {raw_text[:800]}")
        return []

    ideas = parsed.get("ideas", [])
    if not isinstance(ideas, list):
        logger.error(f"Hypothesis output had non-list 'ideas': {type(ideas)}")
        return []

    required = {"title", "problem", "icp", "current_solutions", "why_now",
                "framework_lens", "wedge"}
    valid = []
    for idea in ideas:
        if not isinstance(idea, dict):
            continue
        if not required.issubset(idea.keys()):
            logger.warning(f"Idea missing required fields: {set(idea.keys())}")
            continue
        valid.append(idea)
    return valid
