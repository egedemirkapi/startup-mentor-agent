"""Test the read-only adapter against a synthetic Intel Pipeline DB."""
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mentor.ingest.reader import fetch_enriched_items


def _build_fake_intel_db(path: Path) -> None:
    """Create a minimal items.db that mimics ai-intel-pipeline's schema."""
    conn = sqlite3.connect(path)
    conn.execute("""
        CREATE TABLE item (
            id INTEGER PRIMARY KEY,
            source TEXT,
            url TEXT UNIQUE,
            url_hash TEXT UNIQUE,
            title TEXT,
            body TEXT,
            author TEXT,
            published_at TEXT,
            collected_at TEXT,
            classification TEXT,
            entities_json TEXT,
            pre_score INTEGER,
            ai_relevance REAL,
            skip_reason TEXT,
            sent_in_digest_at TEXT,
            raw_json TEXT
        )
    """)
    now = datetime.now(timezone.utc)
    rows = [
        (1, "hn", "https://x.com/1", "h1", "Anthropic launches Claude 5", "body1", "alice",
         now.isoformat(), now.isoformat(),
         "launch", '{"companies": ["Anthropic"]}', 9, 0.95, None, None, None),
        (2, "hn", "https://x.com/2", "h2", "Sourdough recipe", "body2", "bob",
         now.isoformat(), now.isoformat(),
         "other", "{}", 1, 0.05, "not AI", None, None),
        (3, "google_news", "https://x.com/3", "h3", "OpenAI funding round", "body3", "carol",
         now.isoformat(), now.isoformat(),
         "funding", '{"companies": ["OpenAI"]}', 8, 0.9, None, None, None),
        (4, "hn", "https://x.com/4", "h4", "Old stale story", "body4", "dave",
         (now - timedelta(days=30)).isoformat(), (now - timedelta(days=30)).isoformat(),
         "launch", '{"companies": ["Old"]}', 5, 0.8, None, None, None),
        (5, "hn", "https://x.com/5", "h5", "Not yet enriched", "body5", "eve",
         now.isoformat(), now.isoformat(),
         None, None, None, None, None, None, None),
    ]
    conn.executemany(
        "INSERT INTO item VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows
    )
    conn.commit()
    conn.close()


def test_fetch_filters_by_window_and_relevance(tmp_path: Path):
    db = tmp_path / "items.db"
    _build_fake_intel_db(db)
    now = datetime.now(timezone.utc)

    items = fetch_enriched_items(
        db, window_start=now - timedelta(days=7), window_end=now + timedelta(hours=1),
        ai_relevance_threshold=0.6,
    )
    ids = sorted(i.id for i in items)
    # 1 (relevance 0.95) and 3 (0.9) pass. 2 (0.05 below threshold).
    # 4 (out of window). 5 (not enriched, classification NULL).
    assert ids == [1, 3]
    assert items[0].entities == {"companies": ["Anthropic"]} or items[1].entities == {"companies": ["Anthropic"]}


def test_fetch_raises_if_missing(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        fetch_enriched_items(
            tmp_path / "nope.db",
            window_start=datetime.now(timezone.utc),
            window_end=datetime.now(timezone.utc),
        )


def test_readonly_blocks_writes(tmp_path: Path):
    """Defence-in-depth: the read-only URI must reject INSERTs."""
    db = tmp_path / "items.db"
    _build_fake_intel_db(db)
    uri = f"file:{db.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute(
                "INSERT INTO item (id, source, url, url_hash, title, published_at, collected_at) "
                "VALUES (999, 'x', 'https://attack', 'h', 't', '2026-01-01', '2026-01-01')"
            )
    finally:
        conn.close()
