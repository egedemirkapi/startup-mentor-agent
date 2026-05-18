"""Quick sanity check that the Intel Pipeline DB is readable + populated."""
import os
import sqlite3
import sys
from pathlib import Path

p = Path(os.getenv("INTEL_DB_PATH",
                   r"C:\Users\egede\ai-intel-pipeline\data\items.db"))
print(f"path: {p}")
print(f"exists: {p.exists()}")
if not p.exists():
    sys.exit("Intel Pipeline DB not found.")

conn = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
cur = conn.execute("SELECT COUNT(*) FROM item")
print(f"total items: {cur.fetchone()[0]}")
cur = conn.execute("SELECT COUNT(*) FROM item WHERE ai_relevance >= 0.6")
print(f"eligible items (ai_relevance >= 0.6): {cur.fetchone()[0]}")
cur = conn.execute(
    "SELECT MIN(published_at), MAX(published_at) FROM item "
    "WHERE ai_relevance >= 0.6"
)
print(f"eligible window: {cur.fetchone()}")
conn.close()
