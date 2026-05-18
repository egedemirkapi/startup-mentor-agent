"""Stage 6: Generate a GTM playbook for one surviving idea.

Runs Opus only on survivors — typically 2-5 per run — to keep cost bounded.
All citation_id references in the output are validated downstream by the
Validation Gate (mentor/validation.py).
"""
import json
import logging
from pathlib import Path

from mentor.util import strip_markdown_fences

logger = logging.getLogger(__name__)

PROMPT_PATH = Path("prompts/strategy.txt")

REQUIRED_FIELDS = {
    "positioning", "icp_detail", "distribution_wedge", "first_ten_customers",
    "pricing_hypothesis", "six_month_milestones", "what_would_have_to_be_true",
    "key_risks", "verdict",
}

VALID_VERDICTS = {"GO", "GO_WITH_CAVEATS", "HOLD"}


def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def _build_payload(
    idea: dict,
    competitors: list[dict],
    demand_signals: list[dict],
    demand_tier: str,
) -> str:
    return json.dumps({
        "idea": idea,
        "competitors": competitors,
        "demand_signals": demand_signals,
        "demand_tier": demand_tier,
    })


async def generate_strategy(
    idea: dict,
    competitors: list[dict],
    demand_signals: list[dict],
    demand_tier: str,
    client,
    model: str,
    max_tokens: int = 4096,
) -> dict | None:
    """Generate GTM playbook. Returns dict or None if parse/schema fails."""
    system_prompt = _load_prompt()
    user_msg = _build_payload(idea, competitors, demand_signals, demand_tier)

    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system_prompt,
        messages=[{"role": "user", "content": user_msg}],
    )
    raw = resp.content[0].text
    cleaned = strip_markdown_fences(raw)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as e:
        logger.error(f"Strategy JSON parse failed for '{idea.get('title')}': {e}\nRaw: {raw[:500]}")
        return None

    if not isinstance(parsed, dict):
        logger.error(f"Strategy output not a dict: {type(parsed)}")
        return None

    missing = REQUIRED_FIELDS - parsed.keys()
    if missing:
        logger.warning(f"Strategy missing fields {missing} for '{idea.get('title')}'")
        return None

    verdict = parsed.get("verdict", "").upper()
    if verdict not in VALID_VERDICTS:
        logger.warning(f"Strategy verdict invalid: {verdict}")
        parsed["verdict"] = "HOLD"

    return parsed
