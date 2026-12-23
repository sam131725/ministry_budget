"""Read-only access for model-written SQL, plus document search."""
import re
import sqlite3
import time

import pymysql

from . import mysql
from .config import DB_PATH, MYSQL_HOST

DIALECT = "MySQL 8" if MYSQL_HOST else "SQLite"
SQLError = (sqlite3.Error, sqlite3.Warning, pymysql.Error)
MAX_ROWS = 200
TIMEOUT_SECONDS = 5
TABLES = ("india_ministry_allocation", "india_head_expenditure", "india_summary", "world_indicator")
ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}


def connect():
    if not DB_PATH.exists():
        raise FileNotFoundError("No database yet. Run: python -m ministry_budget.ingest")
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)


def _result(cursor):
    rows = cursor.fetchmany(MAX_ROWS + 1)
    return {"columns": [c[0] for c in cursor.description or []],
            "rows": [list(r) for r in rows[:MAX_ROWS]], "truncated": len(rows) > MAX_ROWS}


def _run_mysql(query):
    """Writes are refused by the server: the account only has SELECT."""
    if not re.match(r"\s*\(?\s*(select|with)\b", query, re.I) or len(query) > 10_000:
        raise sqlite3.DatabaseError("only a single SELECT statement is allowed")
    conn = mysql.connect(read_timeout=TIMEOUT_SECONDS + 5)
    with conn, conn.cursor() as cursor:
        cursor.execute(f"SET SESSION max_execution_time={TIMEOUT_SECONDS * 1000}")
        cursor.execute(query)
        return _result(cursor)


def run_sql(query):
    """Run one SELECT. Writes, ATTACH and PRAGMA are refused by the SQLite authorizer."""
    if MYSQL_HOST:
        return _run_mysql(query)
    db = connect()
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)      # no giant strings or blobs
    db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 10_000)
    db.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in ALLOWED else sqlite3.SQLITE_DENY)
    deadline = time.monotonic() + TIMEOUT_SECONDS
    db.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
    try:
        return _result(db.execute(query))
    finally:
        db.close()


def schema_description():
    db = connect()
    if MYSQL_HOST:
        parts = [f"CREATE TABLE {t} ({mysql.TABLES[t]})" for t in TABLES]
    else:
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
