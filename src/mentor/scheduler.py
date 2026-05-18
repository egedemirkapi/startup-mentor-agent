"""APScheduler wiring.

Two cron jobs:
  - Daily 6am UTC: full pipeline run (ingest, generate, gate, write to DB).
  - Sunday 9am UTC: delivery — re-renders the latest run as a digest email.

For v1 we collapse delivery into the daily run on Sundays; later we can
separate "compute" from "deliver" if needed.
"""
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from mentor.config import Config
from mentor.db.session import get_engine, init_db
from mentor.pipeline import run_pipeline

logger = logging.getLogger(__name__)


async def _run_once(cfg: Config) -> None:
    engine = get_engine(cfg.mentor_db)
    init_db(engine)
    await run_pipeline(
        mentor_engine=engine,
        intel_db_path=cfg.intel_db,
        hypothesis_model=cfg.hypothesis_model,
        deathtest_model=cfg.deathtest_model,
        strategy_model=cfg.strategy_model,
        search_model=cfg.search_model,
        ingest_window_days=cfg.window_days,
        ai_relevance_threshold=cfg.ai_relevance_threshold,
        output_dir=cfg.output_dir,
        email_to=cfg.email_to,
    )


def schedule(cfg: Config) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        _run_once, CronTrigger.from_crontab(cfg.daily_cron),
        args=[cfg], name="daily_mentor_run",
    )
    scheduler.add_job(
        _run_once, CronTrigger.from_crontab(cfg.weekly_cron),
        args=[cfg], name="weekly_mentor_digest",
    )
    return scheduler
