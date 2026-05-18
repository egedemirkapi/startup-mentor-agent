"""Cross-run pattern memory.

After each pipeline run, every killed idea contributes a "pattern" to the
memory store. Next run's hypothesis stage reads these and is instructed
not to propose anything matching. Patterns are deduplicated by their summary
key — repeated kills increment occurrence_count.
"""
import logging
import re
from datetime import datetime, timezone

from sqlmodel import Session, select

from mentor.db.models import Idea, PatternMemory

logger = logging.getLogger(__name__)

# Stopwords to ignore when generating pattern keys.
_STOPWORDS = {
    "a", "an", "the", "for", "of", "to", "in", "on", "at", "by", "and", "or",
    "with", "from", "is", "are", "be", "as", "that", "this", "it", "we", "ai",
    "platform", "tool", "system", "solution", "service",
}


def _pattern_key(title: str) -> str:
    """Cheap, deterministic pattern signature from an idea title."""
    words = re.findall(r"[a-zA-Z]+", (title or "").lower())
    words = [w for w in words if w not in _STOPWORDS and len(w) > 2]
    return " ".join(sorted(set(words))[:6])


def record_kills(engine, run_id: int) -> int:
    """Walk this run's killed ideas and upsert them into PatternMemory.

    Returns number of new pattern rows created.
    """
    now = datetime.now(timezone.utc)
    created = 0

    with Session(engine) as s:
        killed = s.exec(
            select(Idea)
            .where(Idea.run_id == run_id)
            .where(
                (Idea.saturation_killed == True)  # noqa: E712
                | (Idea.deathtest_killed == True)  # noqa: E712
                | (Idea.b2b_killed == True)  # noqa: E712
            )
        ).all()

        for idea in killed:
            key = _pattern_key(idea.problem or "")
            if not key:
                continue
            existing = s.exec(
                select(PatternMemory).where(PatternMemory.pattern_summary == key)
            ).first()

            if idea.saturation_killed:
                gate = "saturation"
            elif idea.deathtest_killed:
                gate = "frontier_lab"
            else:
                gate = "b2b"

            if existing:
                existing.occurrence_count += 1
                existing.last_seen_run_id = run_id
                existing.updated_at = now
                s.add(existing)
            else:
                s.add(PatternMemory(
                    pattern_summary=key,
                    killed_at_gate=gate,
                    kill_reason=(idea.kill_reason or "")[:280],
                    first_seen_run_id=run_id,
                    last_seen_run_id=run_id,
                    occurrence_count=1,
                    created_at=now,
                    updated_at=now,
                ))
                created += 1
        s.commit()

    logger.info(f"Pattern memory: {created} new patterns from run {run_id}")
    return created


def load_dead_patterns(engine, limit: int = 50) -> list[dict]:
    """Return the most-frequently-killed patterns for use in the next prompt."""
    with Session(engine) as s:
        rows = s.exec(
            select(PatternMemory)
            .order_by(PatternMemory.occurrence_count.desc())
            .limit(limit)
        ).all()
    return [
        {
            "pattern_summary": r.pattern_summary,
            "killed_at_gate": r.killed_at_gate,
            "kill_reason": r.kill_reason,
            "occurrence_count": r.occurrence_count,
        }
        for r in rows
    ]
