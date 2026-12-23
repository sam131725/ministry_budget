import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")             # API keys live here; the file is git-ignored
RAW = ROOT / "data" / "raw"
DOCS = ROOT / "data" / "docs"          # drop any budget PDF here and re-run ingest
DB_PATH = ROOT / "data" / "budget.db"

# "gemini" or "anthropic"; a Google key in .env selects Gemini
PROVIDER = os.getenv("BUDGET_PROVIDER") or ("gemini" if os.getenv("GOOGLE_API_KEY") else "anthropic")
MODEL = os.getenv("BUDGET_MODEL") or ("gemini-3.5-flash-lite" if PROVIDER == "gemini" else "claude-opus-5-6")
EFFORT = os.getenv("BUDGET_EFFORT", "medium")
# tried in order when the main Gemini model is busy or out of quota
BACKUP_MODELS = os.getenv("BUDGET_BACKUP_MODELS", "gemini-3.1-flash-lite,gemini-2.5-flash").split(",")
# Set MYSQL_HOST to answer SQL from MySQL; without it the local SQLite file is used
MYSQL_HOST = os.getenv("MYSQL_HOST")
BUDGET_YEAR = "2026-27"
INDIA_BUDGET = "https://www.indiabudget.gov.in/doc/"
