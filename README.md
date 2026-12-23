# Ministry Budget

Ask questions about government budgets. Built with LangGraph (orchestration) and LangChain
(model and tools). An orchestrator agent decides which source to use:

```
question -> orchestrator
              |- text-to-SQL agent -> SQLite (India Union Budget 2026-27, World Bank)
              |- hybrid search     -> Chroma vectors + SQLite keywords over the Budget Speech (and data/docs PDFs)
              |- graph RAG         -> NetworkX graph: ministry, department, account head, speech passage
              `- web search        -> anything newer
```

## Run

```bash
uv venv --python 3.12 && uv pip install -r requirements.txt
source .venv/bin/activate
python -m ministry_budget.ingest   # downloads data, builds data/budget.db
python -m unittest -v              # no API key needed
echo 'GOOGLE_API_KEY=...' > .env   # Gemini; or for Claude: ant auth login / ANTHROPIC_API_KEY
streamlit run app.py               # or: python -m ministry_budget
```

ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart

Settings: `BUDGET_MODEL` (e.g. `claude-haiku-5-5` for cheap testing), `BUDGET_EFFORT`. `BUDGET_PROVIDER` is `gemini` or
`anthropic`. API use is billed by whichever provider you use.

## Deploy

The image builds its own data. Keys are passed at run time and are never part of the image.

```bash
docker build -t ministry-budget .
docker run -p 8501:8501 -e GOOGLE_API_KEY -e APP_PASSWORD ministry-budget
```

On a host such as Render, Railway or Google Cloud Run: push this folder to a private Git
repository, create a web service from the Dockerfile, and set `GOOGLE_API_KEY` and `APP_PASSWORD`
as secrets. Give it at least 1 GB of memory. The audit log and rate limits reset on redeploy.

## Accuracy

`python -m evals.run` asks 30 questions whose answers are read from the database.

## MySQL

Without `MYSQL_HOST`, SQL runs on the local SQLite file. With it, the text-to-SQL agent uses MySQL;
vector search (Chroma) and keyword search stay local.

```
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=ministry_budget
MYSQL_USER=budget_reader          # GRANT SELECT only
MYSQL_PASSWORD=...
MYSQL_LOAD_USER=budget_loader     # used only to load data
MYSQL_LOAD_PASSWORD=...
MYSQL_SSL=1                       # hosted services; MYSQL_SSL_CA=path to verify the certificate
```

`python -m ministry_budget.mysql` copies the tables into MySQL. For a deployed app, run it once
from your machine against the hosted database, then give the server only the reader account.

## Guardrails

Question length and rate limits, a basic prompt-injection filter, read-only and size-limited SQL,
removal of images and unsourced links, a warning on figures no tool returned, an audit log in
`data/audit.log`, and a UI that listens on localhost only. These are rules, not guarantees, and
there is no user login yet.

## Limits

- Gemini web search needs Google Search quota on the key; without it the answer says so.
- India: Union government only, no state budgets.
- World data is from the World Bank and lags by one to several years (India central debt stops at 2018).
- Documents are the Budget Speech only unless you add PDFs. Graph links to passages use name matching.
- To move to a new budget year, update `PERIODS` and `BUDGET_YEAR`, delete `data/`, re-run ingest.
