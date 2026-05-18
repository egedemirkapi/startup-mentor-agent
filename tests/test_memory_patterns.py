from datetime import datetime, timezone
from pathlib import Path

from sqlmodel import Session

from mentor.db.models import Idea, MentorRun
from mentor.db.session import get_engine, init_db
from mentor.memory.patterns import _pattern_key, load_dead_patterns, record_kills


def test_pattern_key_normalises():
    a = _pattern_key("AI tool for SOX audit evidence")
    b = _pattern_key("SOX evidence audit AI for tool")
    assert a == b  # token-set agnostic


def test_record_kills_creates_and_increments(tmp_path: Path):
    engine = get_engine(tmp_path / "mentor.db")
    init_db(engine)
    now = datetime.now(timezone.utc)

    with Session(engine) as s:
        run = MentorRun(started_at=now, intel_window_start=now, intel_window_end=now)
        s.add(run)
        s.commit()
        s.refresh(run)
        run_id = run.id

        # Two ideas with identical problem text — collapse to one pattern.
        s.add(Idea(
            run_id=run_id, problem="SOX audit evidence",
            icp="VP Compliance", current_solutions="manual", why_now="LLMs",
            framework_lens="Moore", wedge="banks",
            saturation_killed=True, kill_reason="too many funded competitors",
            created_at=now,
        ))
        s.add(Idea(
            run_id=run_id, problem="SOX audit evidence",
            icp="VP Compliance", current_solutions="manual", why_now="LLMs",
            framework_lens="Moore", wedge="banks",
            deathtest_killed=True, kill_reason="too generic, OpenAI ships",
            created_at=now,
        ))
        # Third with different problem — distinct pattern.
        s.add(Idea(
            run_id=run_id, problem="HIPAA records reconciliation",
            icp="VP Compliance", current_solutions="manual", why_now="LLMs",
            framework_lens="Moore", wedge="hospitals",
            b2b_killed=True, kill_reason="not really enterprise",
            created_at=now,
        ))
        s.commit()

    n = record_kills(engine, run_id)
    # 2 distinct patterns created (SOX collapses to 1, HIPAA separate)
    assert n == 2

    patterns = sorted(load_dead_patterns(engine),
                      key=lambda p: p["occurrence_count"], reverse=True)
    assert len(patterns) == 2
    # The SOX pattern was hit twice
    assert patterns[0]["occurrence_count"] == 2
    assert patterns[1]["occurrence_count"] == 1


def test_record_kills_skips_survivors(tmp_path: Path):
    engine = get_engine(tmp_path / "mentor.db")
    init_db(engine)
    now = datetime.now(timezone.utc)
    with Session(engine) as s:
        run = MentorRun(started_at=now, intel_window_start=now, intel_window_end=now)
        s.add(run); s.commit(); s.refresh(run)
        run_id = run.id
        s.add(Idea(
            run_id=run_id, problem="alive idea", icp="x", current_solutions="x",
            why_now="x", framework_lens="x", wedge="x", created_at=now,
        ))
        s.commit()
    assert record_kills(engine, run_id) == 0
    assert load_dead_patterns(engine) == []
