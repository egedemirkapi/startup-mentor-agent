"""Entry point. `python -m mentor` starts the scheduler.

Use `python -m mentor --once` to run a single pipeline cycle immediately
(useful for verification and first-time test).
"""
import argparse
import asyncio
import logging
import os
import sys

from dotenv import load_dotenv

from mentor.config import Config
from mentor.scheduler import _run_once, schedule


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="mentor")
    parser.add_argument("--once", action="store_true",
                        help="Run the pipeline a single time and exit")
    parser.add_argument("--config", default="config/config.yaml")
    args = parser.parse_args()

    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    cfg = Config.load(args.config)

    if args.once:
        asyncio.run(_run_once(cfg))
        return

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    scheduler = schedule(cfg)
    scheduler.start()
    logging.getLogger("mentor").info(
        f"Scheduler started. daily='{cfg.daily_cron}' weekly='{cfg.weekly_cron}'"
    )
    try:
        loop.run_forever()
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()
        sys.exit(0)


if __name__ == "__main__":
    main()
