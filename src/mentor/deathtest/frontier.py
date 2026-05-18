"""Stage 4: Frontier-Lab Death Test + B2B qualification.

Two HARD gates per user policy:
  1. If a frontier lab could ship this as a feature in 6 months -> KILL
  2. If the idea is not enterprise B2B -> KILL

The LLM produces a structured verdict; we treat its booleans as gates and
also apply a deterministic B2B regex sniff to catch obvious consumer/SMB
ideas that slip past the LLM.
"""
import json
import logging
import re
from pathlib import Path

from mentor.util import strip_markdown_fences

logger = logging.getLogger(__name__)

PROMPT_PATH = Path("prompts/deathtest.txt")

# Deterministic B2B sniff. If ICP/title/wedge contains any of these, we lean
# toward kill regardless of the LLM's verdict.
_CONSUMER_TELLS = re.compile(
    r"\b(consumer|prosumer|indie|creator|hobbyist|gamer|student|individual|"
    r"d2c|b2c|smb|small business|freelancer|side hustle|personal use|"
    r"app store|in-app purchase|micro-saas)\b",
    re.IGNORECASE,
)

_ENTERPRISE_TELLS = re.compile(
    r"\b(enterprise|fortune \d+|f500|f1000|cio|ciso|cfo|coo|vp of|head of|"
    r"director of|chief|procurement|fis|gxp|sox|sarbox|hipaa|soc 2|pci|gdpr|"
    r"public company|publicly traded|bank|insurance|healthcare system|"
    r"law firm|hospital network|government|gov\b|federal|defense|aerospace|"
    r"oil and gas|utilities|telco|carrier)\b",
    re.IGNORECASE,
)


def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def _b2b_sniff(idea: dict) -> bool | None:
    """Return True if clearly enterprise, False if clearly consumer/SMB, None if ambiguous."""
    haystack = " ".join([
        idea.get("icp", ""),
        idea.get("wedge", ""),
        idea.get("title", ""),
        idea.get("problem", ""),
    ])
    consumer = bool(_CONSUMER_TELLS.search(haystack))
    enterprise = bool(_ENTERPRISE_TELLS.search(haystack))
    if consumer and not enterprise:
        return False
    if enterprise and not consumer:
        return True
    return None  # ambiguous — defer to LLM


async def run_death_test(
    idea: dict,
    recent_launches: list[dict],
    client,
    model: str,
    max_tokens: int = 1024,
) -> dict:
    """Run both gates against one idea. Returns:

    {
      "frontier_lab_risk": "HIGH|MEDIUM|LOW",
      "frontier_lab_killed": bool,
      "frontier_lab_reasoning": str,
      "b2b_qualified": bool,
      "b2b_killed": bool,
      "b2b_reasoning": str,
      "killed": bool,           # any gate fired
      "kill_reason": str | None,
    }
    """
    system_prompt = _load_prompt()
    user_msg = json.dumps({"idea": idea, "recent_launches": recent_launches})

    sniff = _b2b_sniff(idea)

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
        logger.error(f"Death-test JSON parse failed: {e}\nRaw: {raw[:500]}")
        # Fail closed: if we can't parse, treat as unknown — but lean kill on missing data.
        return _fail_closed(idea, reason=f"parse_failed: {e}")

    risk = parsed.get("frontier_lab_risk", "MEDIUM")
    fl_killed = bool(parsed.get("frontier_lab_killed", risk == "HIGH"))
    fl_reasoning = parsed.get("frontier_lab_reasoning", "")
    b2b_qualified = bool(parsed.get("b2b_qualified", True))
    b2b_reasoning = parsed.get("b2b_reasoning", "")

    # Apply deterministic sniff as override: if regex says consumer, force kill.
    if sniff is False:
        b2b_qualified = False
        b2b_reasoning = (b2b_reasoning + " | regex sniff detected consumer/SMB language").strip(" |")
    elif sniff is True and not b2b_qualified:
        logger.info(f"Sniff says enterprise but LLM said no — keeping LLM verdict for idea '{idea.get('title')}'")

    b2b_killed = not b2b_qualified

    killed = fl_killed or b2b_killed
    if killed:
        reasons = []
        if fl_killed:
            reasons.append(f"frontier_lab ({risk}): {fl_reasoning}")
        if b2b_killed:
            reasons.append(f"b2b: {b2b_reasoning}")
        kill_reason = " || ".join(reasons)
    else:
        kill_reason = None

    return {
        "frontier_lab_risk": risk,
        "frontier_lab_killed": fl_killed,
        "frontier_lab_reasoning": fl_reasoning,
        "b2b_qualified": b2b_qualified,
        "b2b_killed": b2b_killed,
        "b2b_reasoning": b2b_reasoning,
        "killed": killed,
        "kill_reason": kill_reason,
    }


def _fail_closed(idea: dict, reason: str) -> dict:
    """When the LLM output is unparseable, we kill the idea rather than passing it.

    Lying-by-silence is worse than over-killing — the user wants a strict bias.
    """
    return {
        "frontier_lab_risk": "UNKNOWN",
        "frontier_lab_killed": True,
        "frontier_lab_reasoning": f"death-test output unparseable: {reason}",
        "b2b_qualified": False,
        "b2b_killed": True,
        "b2b_reasoning": "death-test output unparseable; failing closed",
        "killed": True,
        "kill_reason": f"death-test unparseable: {reason}",
    }
