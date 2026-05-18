"""Read-only access to the AI Intel Pipeline's items.db.

We never write to that database — it's owned by the Intel Pipeline process.
SQLite's URI mode + mode=ro guarantees this at the driver level: any INSERT
or UPDATE will raise OperationalError.
"""
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


@dataclass
class IntelItem:
    """Subset of ai-intel-pipeline's Item that we care about."""
    id: int
    source: str
    url: str
    title: str
    body: Optional[str]
    published_at: datetime
    classification: Optional[str]
    entities: dict
    pre_score: Optional[int]
    ai_relevance: Optional[float]


def _connect_readonly(db_path: Path) -> sqlite3.Connection:
    if not db_path.exists():
        raise FileNotFoundError(
            f"Intel Pipeline DB not found at {db_path}. "
            f"Set INTEL_DB_PATH or ensure ai-intel-pipeline has run at least once."
        )
    uri = f"file:{db_path.as_posix()}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _parse_dt(raw: str) -> datetime:
    """SQLite stores ISO strings; parse defensively."""
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def fetch_enriched_items(
    db_path: Path,
    window_start: datetime,
    window_end: datetime,
    ai_relevance_threshold: float = 0.6,
) -> list[IntelItem]:
    """Pull enriched items from Intel Pipeline in [window_start, window_end].

    Only items with ai_relevance >= threshold are returned — we want signal,
    not noise. The Intel Pipeline already filters on relevance for its digest,
    but we re-filter here to stay decoupled from its threshold choice.
    """
    conn = _connect_readonly(db_path)
    try:
        conn.row_factory = sqlite3.Row
        cur = conn.execute(
            """
            SELECT id, source, url, title, body, published_at,
                   classification, entities_json, pre_score, ai_relevance
            FROM item
            WHERE published_at >= ?
              AND published_at <= ?
              AND ai_relevance >= ?
              AND classification IS NOT NULL
            ORDER BY published_at DESC
            """,
            (window_start.isoformat(), window_end.isoformat(), ai_relevance_threshold),
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items: list[IntelItem] = []
    for r in rows:
        try:
            entities = json.loads(r["entities_json"]) if r["entities_json"] else {}
        except json.JSONDecodeError:
            entities = {}
        items.append(IntelItem(
            id=r["id"],
            source=r["source"],
            url=r["url"],
            title=r["title"],
            body=r["body"],
            published_at=_parse_dt(r["published_at"]),
            classification=r["classification"],
            entities=entities,
            pre_score=r["pre_score"],
            ai_relevance=r["ai_relevance"],
        ))
    return items
