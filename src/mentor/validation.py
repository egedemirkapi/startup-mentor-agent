"""Citation Validation Gate.

Mirrors the anti-hallucination gate in ai-intel-pipeline/analyst/digest.py:109-130.

Before the digest is sent, every [C##] and [D##] reference in any LLM-generated
text must point to a real Competitor or DemandSignal in the run. References
to citation_ids that don't exist are stripped and logged.
"""
import logging
import re
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Matches [C12], [D7], etc. (no nested brackets).
_CITATION_RE = re.compile(r"\[([CD]\d+)\]")


@dataclass
class ValidationReport:
    text: str
    stripped_citations: list[str]


def validate_citations(
    text: str,
    valid_competitor_ids: set[str],
    valid_demand_ids: set[str],
) -> ValidationReport:
    """Walk citations in `text` and strip any whose IDs don't exist in the run.

    Returns the cleaned text plus the list of stripped IDs (for logging /
    quality monitoring across runs).
    """
    stripped: list[str] = []

    def _repl(m: re.Match) -> str:
        cid = m.group(1)
        is_valid = (
            (cid.startswith("C") and cid in valid_competitor_ids)
            or (cid.startswith("D") and cid in valid_demand_ids)
        )
        if not is_valid:
            stripped.append(cid)
            return ""  # remove the bracketed reference entirely
        return m.group(0)

    cleaned = _CITATION_RE.sub(_repl, text)
    if stripped:
        logger.warning(
            f"Stripped {len(stripped)} hallucinated citations: {stripped[:10]}"
            f"{'...' if len(stripped) > 10 else ''}"
        )
    return ValidationReport(text=cleaned, stripped_citations=stripped)


def validate_strategy(
    strategy: dict,
    valid_competitor_ids: set[str],
    valid_demand_ids: set[str],
) -> tuple[dict, list[str]]:
    """Validate every string field in a strategy dict.

    Returns (cleaned_strategy, all_stripped_ids).
    """
    if not strategy:
        return strategy, []

    out: dict = {}
    all_stripped: list[str] = []
    for k, v in strategy.items():
        if isinstance(v, str):
            report = validate_citations(v, valid_competitor_ids, valid_demand_ids)
            out[k] = report.text
            all_stripped.extend(report.stripped_citations)
        else:
            out[k] = v
    return out, all_stripped
