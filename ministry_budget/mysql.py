"""MySQL backend for the text-to-SQL tables.

    python -m ministry_budget.mysql      # copy the tables from data/budget.db into MySQL
"""
import os
import sqlite3

import pymysql

from .config import DB_PATH, MYSQL_HOST

TABLES = {
    "india_ministry_allocation": """
        demand_no INT PRIMARY KEY, ministry VARCHAR(255), department VARCHAR(255),
        revenue_cr DOUBLE, capital_cr DOUBLE, total_cr DOUBLE, INDEX (ministry)""",
    "india_head_expenditure": """
        demand_no INT, section VARCHAR(16), major_head CHAR(4), head_name VARCHAR(500),
        entry_type VARCHAR(16), fiscal_year CHAR(7), estimate_type VARCHAR(20), amount_cr DOUBLE,
        INDEX (demand_no), INDEX (fiscal_year, estimate_type)""",
    "india_summary": """
        item VARCHAR(255), fiscal_year CHAR(7), estimate_type VARCHAR(20), amount_cr DOUBLE""",
    "world_indicator": """
        country_code VARCHAR(8), country VARCHAR(255), indicator_code VARCHAR(40),
        indicator VARCHAR(255), unit VARCHAR(64), year INT, value DOUBLE,
        INDEX (indicator_code, country_code, year)""",
}


def connect(user_var="MYSQL_USER", password_var="MYSQL_PASSWORD", **options):
    if os.getenv("MYSQL_SSL"):             # required by most hosted MySQL services
        options["ssl"] = {"ca": os.getenv("MYSQL_SSL_CA")} if os.getenv("MYSQL_SSL_CA") else {}
        options["ssl_verify_cert"] = bool(os.getenv("MYSQL_SSL_CA"))
    return pymysql.connect(host=MYSQL_HOST, port=int(os.getenv("MYSQL_PORT", "3306")),
                           user=os.environ[user_var], password=os.environ[password_var],
                           database=os.getenv("MYSQL_DATABASE", "ministry_budget"),
                           charset="utf8mb4", connect_timeout=10, **options)


def load():
    """Uses the loader account; the app itself only ever gets the read-only one."""
    source = sqlite3.connect(DB_PATH)
    loader = "MYSQL_LOAD_USER" if os.getenv("MYSQL_LOAD_USER") else "MYSQL_USER"
    target = connect(loader, loader.replace("USER", "PASSWORD"))
    with target, target.cursor() as cursor:
        for table, columns in TABLES.items():
            cursor.execute(f"DROP TABLE IF EXISTS {table}")
            cursor.execute(f"CREATE TABLE {table} ({columns})")
            rows = source.execute(f"SELECT * FROM {table}").fetchall()
            marks = ",".join(["%s"] * len(rows[0]))
            cursor.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)
            print(f"  {table}: {len(rows)} rows")
        target.commit()
    source.close()


if __name__ == "__main__":
    if not MYSQL_HOST:
        raise SystemExit("Set MYSQL_HOST and the other MYSQL_ variables in .env first.")
    load()
