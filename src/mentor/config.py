"""Config loader. Reads config/config.yaml + env vars."""
import os
from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class Config:
    hypothesis_model: str
    deathtest_model: str
    strategy_model: str
    search_model: str
    window_days: int
    ai_relevance_threshold: float
    funded_kill_threshold: int
    email_to: str
    weekly_cron: str
    daily_cron: str
    intel_db: Path
    mentor_db: Path
    output_dir: Path

    @classmethod
    def load(cls, path: Path = Path("config/config.yaml")) -> "Config":
        with path.open(encoding="utf-8") as f:
            raw = yaml.safe_load(f)
        return cls(
            hypothesis_model=raw["llm"]["hypothesis_model"],
            deathtest_model=raw["llm"]["deathtest_model"],
            strategy_model=raw["llm"]["strategy_model"],
            search_model=raw["llm"].get("search_model", raw["llm"]["deathtest_model"]),
            window_days=raw["ingest"]["window_days"],
            ai_relevance_threshold=raw["ingest"]["ai_relevance_threshold"],
            funded_kill_threshold=raw["saturation"]["funded_competitor_kill_threshold"],
            email_to=os.getenv("EMAIL_TO", raw["delivery"]["email_to"]),
            weekly_cron=raw["delivery"]["weekly_cron"],
            daily_cron=raw["delivery"]["daily_cron"],
            intel_db=Path(os.getenv("INTEL_DB_PATH", raw["paths"]["intel_db"])),
            mentor_db=Path(raw["paths"]["mentor_db"]),
            output_dir=Path(raw["paths"]["output_dir"]),
        )
