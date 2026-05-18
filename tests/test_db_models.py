from datetime import datetime, timezone
from pathlib import Path

from sqlmodel import Session, select

from mentor.db.models import Competitor, Idea, MentorRun
from mentor.db.session import get_engine, init_db


def test_init_db_creates_all_tables(tmp_path: Path):
    engine = get_engine(tmp_path / "mentor.db")
    init_db(engine)

    now = datetime.now(timezone.utc)
    with Session(engine) as s:
        run = MentorRun(
            started_at=now,
            intel_window_start=now,
            intel_window_end=now,
        )
        s.add(run)
        s.commit()
        s.refresh(run)

        idea = Idea(
            run_id=run.id,
            problem="X is broken",
            icp="CIO of mid-market SaaS",
            current_solutions="manual",
            why_now="LLMs cheap now",
            framework_lens="Andreessen — strong opinion",
            wedge="audit-mode SKU",
            created_at=now,
        )
        s.add(idea)
        s.commit()
        s.refresh(idea)

        comp = Competitor(
            idea_id=idea.id,
            citation_id="C1",
            name="Acme",
            url="https://acme.com",
            source_query="X broken solutions",
        )
        s.add(comp)
        s.commit()

        rows = s.exec(select(Competitor)).all()
        assert len(rows) == 1
        assert rows[0].url == "https://acme.com"
        assert rows[0].funding_amount is None  # never guessed
