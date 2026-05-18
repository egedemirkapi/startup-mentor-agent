"""Claude's built-in web_search tool wrapper.

Replaces the Tavily integration. Same hallucination firewall: we collect the
set of URLs that the web_search tool *actually returned*, and any URL the
model puts in its JSON output that isn't in that set gets stripped.

Anthropic web_search docs: https://docs.anthropic.com/en/docs/build-with-claude/tool-use/web-search
"""
import json
import logging
from dataclasses import dataclass

from mentor.util import strip_markdown_fences

logger = logging.getLogger(__name__)

# Pin the tool version so we know what we're depending on.
WEB_SEARCH_TOOL = {
    "type": "web_search_20250305",
    "name": "web_search",
}


@dataclass
class SearchEvidence:
    """A real URL returned by the web_search tool (validated by Anthropic)."""
    title: str
    url: str


def _extract_search_urls(response) -> set[str]:
    """Walk response content for every URL the web_search tool actually returned."""
    urls: set[str] = set()
    for block in getattr(response, "content", []) or []:
        bt = getattr(block, "type", None)
        if bt != "web_search_tool_result":
            continue
        content = getattr(block, "content", None) or []
        if not isinstance(content, list):
            continue
        for item in content:
            url = getattr(item, "url", None)
            if url is None and isinstance(item, dict):
                url = item.get("url")
            if url:
                urls.add(url)
    return urls


def _extract_text(response) -> str:
    """Concatenate all model text blocks (the JSON output we asked for lives here)."""
    parts: list[str] = []
    for block in getattr(response, "content", []) or []:
        if getattr(block, "type", None) == "text":
            parts.append(getattr(block, "text", "") or "")
    return "".join(parts)


async def search_and_characterize(
    instruction: str,
    output_schema_description: str,
    *,
    client,
    model: str,
    max_searches: int = 3,
    max_tokens: int = 4096,
) -> tuple[dict, set[str]]:
    """Run Claude with web_search; return (parsed_json, set_of_real_urls).

    Caller is responsible for filtering parsed JSON against `real_urls` —
    that's the hallucination gate. We deliberately don't filter here so the
    caller can log strip events and decide its own dedup logic.
    """
    prompt = f"""{instruction}

Use the web_search tool to find real information. After searching, return JSON only matching this schema:

{output_schema_description}

Rules:
- Every URL you cite MUST come from a web_search result you actually saw. Do not invent URLs.
- If you cannot find enough information, return an empty list — do not guess.
- Output ONLY the JSON object. No commentary, no markdown fences."""

    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        tools=[{**WEB_SEARCH_TOOL, "max_uses": max_searches}],
        messages=[{"role": "user", "content": prompt}],
    )

    real_urls = _extract_search_urls(resp)
    raw_text = _extract_text(resp)
    cleaned = strip_markdown_fences(raw_text)

    if not cleaned:
        logger.warning("search_and_characterize: model returned no text output")
        return {}, real_urls

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as e:
        logger.error(
            f"search_and_characterize JSON parse failed: {e}\nRaw: {raw_text[:500]}"
        )
        return {}, real_urls

    if not isinstance(parsed, dict):
        logger.error(f"search_and_characterize: expected dict, got {type(parsed)}")
        return {}, real_urls

    return parsed, real_urls
