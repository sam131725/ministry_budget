"""Read-only access for model-written SQL, plus document search."""
import re
import sqlite3
import time

from .config import DB_PATH

MAX_ROWS = 200
TIMEOUT_SECONDS = 5
TABLES = ("india_ministry_allocation", "india_head_expenditure", "india_summary", "world_indicator")
ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}


def connect():
    if not DB_PATH.exists():
        raise FileNotFoundError("No database yet. Run: python -m ministry_budget.ingest")
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)


def run_sql(query):
    """Run one SELECT. Writes, ATTACH and PRAGMA are refused by the SQLite authorizer."""
    db = connect()
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)      # no giant strings or blobs
    db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 10_000)
    db.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in ALLOWED else sqlite3.SQLITE_DENY)
    deadline = time.monotonic() + TIMEOUT_SECONDS
    db.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
    try:
        cursor = db.execute(query)
        rows = cursor.fetchmany(MAX_ROWS + 1)
        return {"columns": [c[0] for c in cursor.description or []],
                "rows": rows[:MAX_ROWS], "truncated": len(rows) > MAX_ROWS}
    finally:
        db.close()


def schema_description():
    db = connect()
    parts = [db.execute("SELECT sql FROM sqlite_master WHERE name=?", (t,)).fetchone()[0] for t in TABLES]
    items = [r[0] for r in db.execute("SELECT DISTINCT item FROM india_summary")]
    indicators = [f"{r[0]} = {r[1]} ({r[2]})" for r in db.execute(
        "SELECT DISTINCT indicator_code, indicator, unit FROM world_indicator")]
    db.close()
    return "\n\n".join(parts + ["india_summary.item values: " + "; ".join(items),
                                "world_indicator codes:\n" + "\n".join(indicators)])


def all_passages():
    conn = connect()
    rows = conn.execute("SELECT rowid, source, page, text FROM doc_chunks ORDER BY rowid").fetchall()
    conn.close()
    return [{"id": i, "source": s, "page": p, "text": t} for i, s, p, t in rows]


def search_documents(query, limit=6):
    words = re.findall(r"\w+", query)
    if not words:
        return []
    match = " OR ".join(f'"{w}"' for w in words)
    db = connect()
    rows = db.execute("SELECT source, page, text FROM doc_chunks WHERE doc_chunks MATCH ? "
                      "ORDER BY bm25(doc_chunks) LIMIT ?", (match, limit)).fetchall()
    db.close()
    return [{"source": s, "page": p, "text": t} for s, p, t in rows]
