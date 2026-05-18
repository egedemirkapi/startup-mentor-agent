import re

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n(.*?)\n```\s*$", re.DOTALL)


def strip_markdown_fences(text: str) -> str:
    """Strip ```json ... ``` fences that Claude sometimes wraps responses in."""
    m = _FENCE_RE.match(text)
    return m.group(1) if m else text.strip()
