"""Download official budget data and build the SQLite database.

    python -m ministry_budget.ingest
"""
import os
import re
import sqlite3

import openpyxl
import requests
from pypdf import PdfReader

from . import mysql, vectors
from .config import DB_PATH, DOCS, INDIA_BUDGET, MYSQL_HOST, RAW

INDIA_FILES = {
    RAW / "allsbe.xlsx": "eb/allsbe.xlsx",
    RAW / "alldg.xlsx": "eb/alldg.xlsx",
    RAW / "budget_at_a_glance.xlsx": "Budget_at_Glance/budget_at_a_glance.xlsx",
    DOCS / "budget_speech.pdf": "budget_speech.pdf",
}

# code: (name, unit)
WORLD_INDICATORS = {
    "NY.GDP.MKTP.CD": ("GDP", "current US$"),
    "GC.XPN.TOTL.GD.ZS": ("Central government expense", "% of GDP"),
    "GC.REV.XGRT.GD.ZS": ("Central government revenue excluding grants", "% of GDP"),
    "GC.NLD.TOTL.GD.ZS": ("Central government net lending/borrowing (negative = deficit)", "% of GDP"),
    "GC.DOD.TOTL.GD.ZS": ("Central government debt", "% of GDP"),
    "MS.MIL.XPND.GD.ZS": ("Military expenditure", "% of GDP"),
    "SE.XPD.TOTL.GD.ZS": ("Government expenditure on education", "% of GDP"),
    "SH.XPD.GHED.GD.ZS": ("Government health expenditure", "% of GDP"),
}

SCHEMA = """
CREATE TABLE india_ministry_allocation(
  demand_no INTEGER, ministry TEXT, department TEXT,
  revenue_cr REAL, capital_cr REAL, total_cr REAL);
CREATE TABLE india_head_expenditure(
  demand_no INTEGER, section TEXT, major_head TEXT, head_name TEXT, entry_type TEXT,
  fiscal_year TEXT, estimate_type TEXT, amount_cr REAL);
CREATE TABLE india_summary(item TEXT, fiscal_year TEXT, estimate_type TEXT, amount_cr REAL);
CREATE TABLE world_indicator(
  country_code TEXT, country TEXT, indicator_code TEXT, indicator TEXT, unit TEXT,
  year INTEGER, value REAL);
CREATE VIRTUAL TABLE doc_chunks USING fts5(source, page UNINDEXED, text, tokenize='porter unicode61');
"""

# Column order in the Demands for Grants sheets
PERIODS = [("2024-25", "actual"), ("2025-26", "budget_estimate"),
           ("2025-26", "revised_estimate"), ("2026-27", "budget_estimate")]


def clean(value):
    return re.sub(r"\s+", " ", str(value or "").replace("\xa0", " ")).strip()


def number(value):
    if isinstance(value, (int, float)):
        return float(value)
    return 0.0 if clean(value) in ("...", "") else None


def download():
    for path, remote in INDIA_FILES.items():
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        response = requests.get(INDIA_BUDGET + remote, timeout=180)
        response.raise_for_status()
        path.write_bytes(response.content)


def load_allocations(db):
    sheet = openpyxl.load_workbook(RAW / "allsbe.xlsx", read_only=True, data_only=True).worksheets[0]
    ministry = None
    for row in sheet.iter_rows(values_only=True):
        cells = list(row) + [None] * 10
        heading, serial, department = clean(cells[2]), clean(cells[2]), clean(cells[3])
        match = re.fullmatch(r"(\d+)\.", serial)
        if match and department:
            db.execute("INSERT INTO india_ministry_allocation VALUES(?,?,?,?,?,?)",
                       (int(match[1]), ministry, department,
                        number(cells[6]), number(cells[7]), number(cells[9])))
        elif heading and isinstance(cells[9], (int, float)):
            ministry = heading


def load_heads(db):
    book = openpyxl.load_workbook(RAW / "alldg.xlsx", read_only=True, data_only=True)
    for sheet in book.worksheets:
        demand = re.fullmatch(r"dg\s*(\d+)", sheet.title.strip(), re.I)
        if not demand:
            continue
        section, entry_type = None, "gross"
        for row in sheet.iter_rows(values_only=True):
            cells = [clean(c) if isinstance(c, str) else c for c in row]
            text = " ".join(c for c in cells if isinstance(c, str))
            if "do not include the recoveries" in text:
                entry_type = "recovery"
            if "net of the above recoveries" in text:
                break
            upper = text.upper()
            if "REVENUE SECTION" in upper and "TOTAL" not in upper:
                section = "revenue"
            elif "CAPITAL SECTION" in upper and "TOTAL" not in upper:
                section = "capital"
            for i, cell in enumerate(cells):
                code = str(int(cell)) if isinstance(cell, float) else str(cell or "").strip()
                amounts = [number(c) for c in cells[i + 1:i + 5]]
                if re.fullmatch(r"\d{4}", code) and len(amounts) == 4 and None not in amounts:
                    name = clean(cells[i - 1]) if i else ""
                    for (year, kind), amount in zip(PERIODS, amounts):
                        db.execute("INSERT INTO india_head_expenditure VALUES(?,?,?,?,?,?,?,?)",
                                   (int(demand[1]), section, code, name, entry_type, year, kind, amount))
                    break


def load_summary(db):
    book = openpyxl.load_workbook(RAW / "budget_at_a_glance.xlsx", read_only=True, data_only=True)
    for row in book["BAAG"].iter_rows(values_only=True):
        cells = list(row) + [None] * 9
        label, amounts = clean(cells[4]), cells[5:9]
        if label and all(isinstance(a, (int, float)) for a in amounts):
            item = re.sub(r"^\d+\.\s*", "", label)
            item = re.sub(r"\s*\(\d[\d+\-()]*\)$", "", item).strip()
            for (year, kind), amount in zip(PERIODS, amounts):
                db.execute("INSERT INTO india_summary VALUES(?,?,?,?)", (item, year, kind, float(amount)))


def load_world(db):
    for code, (name, unit) in WORLD_INDICATORS.items():
        url = f"https://api.worldbank.org/v2/country/all/indicator/{code}"
        response = requests.get(url, params={"format": "json", "per_page": 20000, "date": "2010:2026"},
                                timeout=180)
        response.raise_for_status()
        for r in response.json()[1]:
            if r["value"] is not None:
                db.execute("INSERT INTO world_indicator VALUES(?,?,?,?,?,?,?)",
                           (r["countryiso3code"], r["country"]["value"], code, name, unit,
                            int(r["date"]), r["value"]))


def load_documents(db, size=800, overlap=150):   # fits the embedding model's 256-token limit
    for pdf in sorted(DOCS.glob("*.pdf")):
        for page_number, page in enumerate(PdfReader(pdf).pages, 1):
            text = clean(page.extract_text())
            for start in range(0, len(text), size - overlap):
                db.execute("INSERT INTO doc_chunks VALUES(?,?,?)",
                           (pdf.name, page_number, text[start:start + size]))


def main():
    download()
    tmp = DB_PATH.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript(SCHEMA)
    for loader in (load_allocations, load_heads, load_summary, load_world, load_documents):
        loader(db)
        db.commit()
        print(f"done: {loader.__name__}")
    for table in ("india_ministry_allocation", "india_head_expenditure", "india_summary",
                  "world_indicator", "doc_chunks"):
        print(f"  {table}: {db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]} rows")
    db.close()
    tmp.replace(DB_PATH)
    print(f"  vector index: {vectors.build_index()} passages")
    if MYSQL_HOST and os.getenv("MYSQL_LOAD_USER"):
        print("loading MySQL")
        mysql.load()


if __name__ == "__main__":
    main()
