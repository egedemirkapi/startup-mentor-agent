"""End-to-end pipeline orchestration.

  1. Ingest from Intel Pipeline (read-only)
  2. Cluster into themes
  3. Generate ideas via Claude (Stage 2)
  4. Saturation test each idea via Tavily (Stage 3)
       - Hard gate: funded competitors >= 2 -> KILL
  5. Frontier-lab + B2B death test via Claude (Stage 4)
       - Hard gates: frontier-lab risk HIGH -> KILL, not B2B -> KILL
  6. Demand validation via Tavily on survivors (Stage 5)
       - Soft signal: ranks remaining survivors
  7. GTM strategy via Claude Opus on survivors only (Stage 6)
  8. Validate citations + send digest email (Stage 7)
"""
import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from sqlmodel import Session

from mentor.db.models import (
    Competitor, DemandSignal, Idea, MentorRun, Signal, Strategy,
)
from mentor.deathtest.frontier import run_death_test
from mentor.delivery.mailer import send_digest_email
from mentor.delivery.render import build_email_body, render_html, render_pdf
from mentor.demand.search import aggregate_demand_tier, find_demand_signals
from mentor.hypothesis.generate import generate_hypotheses
from mentor.ingest.clusterer import cluster_items, theme_to_row
from mentor.ingest.reader import fetch_enriched_items
from mentor.llm import get_anthropic_client
from mentor.memory.patterns import load_dead_patterns, record_kills
from mentor.saturation.classify import classify_saturation, funded_competitor_gate
from mentor.saturation.search import find_competitors
from mentor.strategy.generate import generate_strategy
from mentor.validation import validate_strategy

logger = logging.getLogger(__name__)


@dataclass
class StageOutput:
    idea: dict
    idea_db_id: Optional[int] = None
    competitors: list = field(default_factory=list)
    demand_records: list = field(default_factory=list)
    saturation_tier: Optional[str] = None
    funded_count: int = 0
    saturation_killed: bool = False
    frontier_result: Optional[dict] = None
    demand_tier: Optional[str] = None
    strategy: Optional[dict] = None
    kill_reason: Optional[str] = None

    @property
    def survived(self) -> bool:
        if self.saturation_killed:
            return False
        if self.frontier_result and self.frontier_result.get("killed"):
            return False
        return True


async def _saturation_for_idea(
    idea: dict,
    *,
    client,
    search_model: str,
    citation_offset: int,
) -> StageOutput:
    try:
        competitors = await find_competitors(
            idea, client=client, model=search_model,
            citation_offset=citation_offset,
        )
    except Exception as e:
        logger.warning(f"find_competitors failed for '{idea.get('title')}': {e}")
        competitors = []

    tier, funded_count = classify_saturation(competitors)
    killed, reason = funded_competitor_gate(funded_count)
    return StageOutput(
        idea=idea,
        competitors=competitors,
        saturation_tier=tier,
        funded_count=funded_count,
        saturation_killed=killed,
        kill_reason=reason if killed else None,
    )


async def run_pipeline(
    *,
    mentor_engine,
    intel_db_path: Path,
    hypothesis_model: str,
    deathtest_model: str,
    strategy_model: str,
    search_model: str,
    ingest_window_days: int = 7,
    ai_relevance_threshold: float = 0.6,
    output_dir: Path,
    email_to: str,
    recent_launches: Optional[list[dict]] = None,
) -> dict:
    """Run a single end-to-end mentor cycle.

    Returns a summary dict. Persists everything to mentor.db.
    """
    now = datetime.now(timezone.utc)
    window_end = now
    window_start = now - timedelta(days=ingest_window_days)

    with Session(mentor_engine) as s:
        run = MentorRun(
            started_at=now,
            intel_window_start=window_start,
            intel_window_end=window_end,
        )
        s.add(run)
        s.commit()
        s.refresh(run)
        run_id = run.id

    try:
        # Stage 1: Ingest
        items = fetch_enriched_items(
            intel_db_path, window_start, window_end, ai_relevance_threshold,
        )
        logger.info(f"Ingested {len(items)} items from Intel Pipeline")

        themes = cluster_items(items, min_cluster_size=2)
        logger.info(f"Extracted {len(themes)} themes")

        with Session(mentor_engine) as s:
            for t in themes:
                s.add(Signal(run_id=run_id, **theme_to_row(t)))
            s.commit()

        # Stage 2: Generate hypotheses
        client = get_anthropic_client()
        dead_patterns = load_dead_patterns(mentor_engine, limit=30)
        recent_launches = recent_launches or []
        ideas = await generate_hypotheses(
            themes=themes,
            recent_launches=recent_launches,
            dead_patterns=dead_patterns,
            client=client,
            model=hypothesis_model,
        )
        logger.info(f"Generated {len(ideas)} ideas")

        with Session(mentor_engine) as s:
            for idea in ideas:
                row = Idea(
                    run_id=run_id,
                    problem=idea.get("problem", ""),
                    icp=idea.get("icp", ""),
                    current_solutions=idea.get("current_solutions", ""),
                    why_now=idea.get("why_now", ""),
                    framework_lens=idea.get("framework_lens", ""),
                    wedge=idea.get("wedge", ""),
                    raw_llm_json=json.dumps(idea),
                    created_at=now,
                )
                # SQLModel doesn't have a title column on Idea; we keep it in raw_llm_json
                # and surface it via property when rendering.
                s.add(row)
            s.commit()

        # Stage 3: Saturation per idea (concurrent across ideas)
        tasks = []
        for i, idea in enumerate(ideas):
            tasks.append(_saturation_for_idea(
                idea, client=client, search_model=search_model,
                citation_offset=i * 50,
            ))
        stage_outputs: list[StageOutput] = list(await asyncio.gather(*tasks))

        survivors_after_saturation = [o for o in stage_outputs if not o.saturation_killed]
        logger.info(
            f"After saturation gate: {len(survivors_after_saturation)}/{len(stage_outputs)} survive"
        )

        # Stage 4: Death test on saturation-survivors
        for out in survivors_after_saturation:
            out.frontier_result = await run_death_test(
                out.idea, recent_launches=recent_launches,
                client=client, model=deathtest_model,
            )
            if out.frontier_result.get("killed"):
                out.kill_reason = out.frontier_result.get("kill_reason")

        survivors_after_death = [o for o in survivors_after_saturation if o.survived]
        logger.info(
            f"After death test: {len(survivors_after_death)}/{len(survivors_after_saturation)} survive"
        )

        # Stage 5: Demand validation on remaining survivors
        for offset, out in enumerate(survivors_after_death):
            try:
                out.demand_records = await find_demand_signals(
                    out.idea, client=client, model=search_model,
                    citation_offset=offset * 50,
                )
            except Exception as e:
                logger.warning(
                    f"find_demand_signals failed for '{out.idea.get('title')}': {e}"
                )
                out.demand_records = []
            out.demand_tier = aggregate_demand_tier(out.demand_records)

        # Stage 6: GTM strategy on survivors
        for out in survivors_after_death:
            competitors_payload = [
                {"citation_id": c.citation_id, "name": c.name, "url": c.url,
                 "snippet": c.snippet, "funding_stage": c.funding_stage}
                for c in out.competitors
            ]
            demand_payload = [
                {"citation_id": d.citation_id, "signal_type": d.signal_type,
                 "url": d.url, "snippet": d.snippet, "tier": d.tier}
                for d in out.demand_records
            ]
            strategy = await generate_strategy(
                idea=out.idea,
                competitors=competitors_payload,
                demand_signals=demand_payload,
                demand_tier=out.demand_tier or "D",
                client=client,
                model=strategy_model,
            )
            if strategy:
                valid_c_ids = {c.citation_id for c in out.competitors}
                valid_d_ids = {d.citation_id for d in out.demand_records}
                cleaned, stripped = validate_strategy(strategy, valid_c_ids, valid_d_ids)
                out.strategy = cleaned
                if stripped:
                    logger.warning(
                        f"Validation gate stripped {len(stripped)} citations "
                        f"from strategy for '{out.idea.get('title')}': {stripped[:5]}"
                    )

        # Persist all stage outputs to DB
        _persist(mentor_engine, run_id, stage_outputs, now)

        # Stage 7: Deliver
        survivors_final = [o for o in survivors_after_death if o.strategy]
        digest_data = _build_digest_data(stage_outputs, survivors_final)

        output_dir.mkdir(parents=True, exist_ok=True)
        html = render_html(digest_data)
        pdf_path = output_dir / f"mentor-{now.strftime('%Y-%m-%d-%H%M')}.pdf"
        try:
            await asyncio.get_event_loop().run_in_executor(
                None, render_pdf, html, pdf_path,
            )
        except Exception as e:
            logger.error(f"PDF render failed: {e}; sending HTML-only email")
            pdf_path = None

        sent = False
        msg_id = None
        if pdf_path:
            try:
                msg_id = send_digest_email(
                    to=email_to,
                    subject=(
                        f"Startup Mentor · {now.strftime('%Y-%m-%d')} · "
                        f"{len(survivors_final)} survivors / {len(ideas)} generated"
                    ),
                    body_html=build_email_body(html),
                    pdf_path=pdf_path,
                )
                sent = True
            except Exception as e:
                logger.error(f"Email send failed: {e}; PDF preserved at {pdf_path}")

        # Pattern memory
        record_kills(mentor_engine, run_id)

        # Finalise run row
        with Session(mentor_engine) as s:
            run = s.get(MentorRun, run_id)
            run.finished_at = datetime.now(timezone.utc)
            run.items_ingested = len(items)
            run.themes_extracted = len(themes)
            run.ideas_generated = len(ideas)
            run.ideas_passed_saturation = len(survivors_after_saturation)
            run.ideas_passed_deathtest = len(survivors_after_death)
            run.ideas_delivered = len(survivors_final)
            run.status = "completed"
            s.add(run)
            s.commit()

        return {
            "run_id": run_id,
            "items_ingested": len(items),
            "themes": len(themes),
            "ideas_generated": len(ideas),
            "survivors_final": len(survivors_final),
            "email_sent": sent,
            "msg_id": msg_id,
            "pdf_path": str(pdf_path) if pdf_path else None,
        }

    except Exception as e:
        logger.exception(f"Pipeline failed: {e}")
        with Session(mentor_engine) as s:
            run = s.get(MentorRun, run_id)
            run.status = "failed"
            run.error = str(e)[:500]
            run.finished_at = datetime.now(timezone.utc)
            s.add(run)
            s.commit()
        raise


def _persist(engine, run_id: int, outputs: list[StageOutput], now: datetime) -> None:
    """Write all idea/competitor/demand/strategy rows for this run."""
    with Session(engine) as s:
        for out in outputs:
            idea = Idea(
                run_id=run_id,
                problem=out.idea.get("problem", ""),
                icp=out.idea.get("icp", ""),
                current_solutions=out.idea.get("current_solutions", ""),
                why_now=out.idea.get("why_now", ""),
                framework_lens=out.idea.get("framework_lens", ""),
                wedge=out.idea.get("wedge", ""),
                saturation_tier=out.saturation_tier,
                funded_competitor_count=out.funded_count,
                saturation_killed=out.saturation_killed,
                frontier_lab_risk=(out.frontier_result or {}).get("frontier_lab_risk"),
                deathtest_killed=(out.frontier_result or {}).get("frontier_lab_killed", False),
                b2b_qualified=(out.frontier_result or {}).get("b2b_qualified"),
                b2b_killed=(out.frontier_result or {}).get("b2b_killed", False),
                demand_tier=out.demand_tier,
                survived_all_gates=bool(out.strategy),
                kill_reason=out.kill_reason,
                raw_llm_json=json.dumps(out.idea),
                created_at=now,
            )
            s.add(idea)
            s.commit()
            s.refresh(idea)
            out.idea_db_id = idea.id

            for c in out.competitors:
                s.add(Competitor(
                    idea_id=idea.id, citation_id=c.citation_id, name=c.name,
                    url=c.url, snippet=c.snippet, funding_stage=c.funding_stage,
                    funding_amount=c.funding_amount, source_query=c.source_query,
                ))
            for d in out.demand_records:
                s.add(DemandSignal(
                    idea_id=idea.id, citation_id=d.citation_id,
                    signal_type=d.signal_type, url=d.url, snippet=d.snippet,
                    tier=d.tier, source_query=d.source_query,
                ))
            if out.strategy:
                strat = out.strategy
                s.add(Strategy(
                    idea_id=idea.id,
                    positioning=strat.get("positioning", ""),
                    icp_detail=strat.get("icp_detail", ""),
                    distribution_wedge=strat.get("distribution_wedge", ""),
                    first_ten_customers=strat.get("first_ten_customers", ""),
                    pricing_hypothesis=strat.get("pricing_hypothesis", ""),
                    six_month_milestones=strat.get("six_month_milestones", ""),
                    what_would_have_to_be_true=strat.get("what_would_have_to_be_true", ""),
                    raw_llm_json=json.dumps(strat),
                    created_at=now,
                ))
            s.commit()


def _build_digest_data(
    all_outputs: list[StageOutput], survivors: list[StageOutput],
) -> dict:
    killed_saturation = sum(1 for o in all_outputs if o.saturation_killed)
    killed_frontier = sum(
        1 for o in all_outputs
        if o.frontier_result and o.frontier_result.get("frontier_lab_killed")
    )
    killed_b2b = sum(
        1 for o in all_outputs
        if o.frontier_result and o.frontier_result.get("b2b_killed")
    )

    survivors_payload = []
    for o in survivors:
        idea_view = dict(o.idea)
        idea_view["saturation_tier"] = o.saturation_tier
        idea_view["funded_competitor_count"] = o.funded_count
        idea_view["demand_tier"] = o.demand_tier
        survivors_payload.append({
            "idea": idea_view,
            "strategy": o.strategy,
            "competitors": [
                {"citation_id": c.citation_id, "name": c.name, "url": c.url,
                 "funding_stage": c.funding_stage}
                for c in o.competitors
            ],
            "demand_signals": [
                {"citation_id": d.citation_id, "signal_type": d.signal_type,
                 "url": d.url, "tier": d.tier}
                for d in o.demand_records
            ],
        })

    killed_examples = []
    for o in all_outputs[:5]:
        if o.saturation_killed:
            gate = "saturation"
        elif o.frontier_result and o.frontier_result.get("frontier_lab_killed"):
            gate = "frontier-lab"
        elif o.frontier_result and o.frontier_result.get("b2b_killed"):
            gate = "B2B"
        else:
            continue
        killed_examples.append({
            "title": o.idea.get("title", "(untitled)"),
            "gate": gate,
            "reason": (o.kill_reason or "")[:200],
        })

    explanation = ""
    if not survivors:
        explanation = (
            f"All {len(all_outputs)} ideas died at gates. "
            f"Saturation: {killed_saturation}, frontier-lab: {killed_frontier}, "
            f"B2B: {killed_b2b}. Pattern memory has been updated; next week's "
            f"hypothesis stage will steer away from these dead patterns."
        )

    return {
        "items_ingested": 0,  # set by caller via merge
        "ideas_generated": len(all_outputs),
        "killed_saturation": killed_saturation,
        "killed_frontier": killed_frontier,
        "killed_b2b": killed_b2b,
        "survivors": survivors_payload,
        "killed_examples": killed_examples,
        "no_survivor_explanation": explanation,
    }
