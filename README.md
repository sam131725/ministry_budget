# Ministry Budget

**Ask India's Union Budget a question in plain language and see exactly how the answer was found.**

An agentic AI application that combines Text-to-SQL, hybrid RAG and Graph RAG, orchestrated with LangGraph.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-1C3C3C)
![LangChain](https://img.shields.io/badge/Framework-LangChain-1C3C3C?logo=langchain&logoColor=white)
![Gemini](https://img.shields.io/badge/LLM-Gemini%20%7C%20Claude-8E75B2)
![MySQL](https://img.shields.io/badge/SQL-MySQL%20%7C%20SQLite-4479A1?logo=mysql&logoColor=white)
![Chroma](https://img.shields.io/badge/Vector%20DB-Chroma-FF6B35)
![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B?logo=streamlit&logoColor=white)

---

## Highlights

| Feature | What it does |
|---|---|
| **Multi-agent orchestration** | An orchestrator picks the right tools and delegates data questions to a SQL agent |
| **Text-to-SQL** | Writes SQL, reads errors, retries, and runs with read-only access |
| **Hybrid RAG** | Meaning search (Chroma) and keyword search (FTS5), merged by reciprocal rank fusion |
| **Graph RAG** | Follows ministry → department → account head → speech passage |
| **Guardrails** | Input filtering, rate limits, safe SQL, link stripping and figure checks |
| **Charts and graph explorer** | Ministry allocations, spending over time and an interactive knowledge graph |
| **Live progress** | Shows each agent step as it runs and suggests follow-up questions |
| **Transparent answers** | The UI shows the sources searched; set `SHOW_SQL=1` to see the SQL too |

## Try asking

- *What is the total 2026-27 allocation for the Ministry of Defence, by department?*
- *Which three ministries have the largest allocation?*
- *What did the Budget Speech say about semiconductors?*
- *Health ministry ke departments aur unke sabse bade kharche kya hain?*
- *Compare military spending as % of GDP for India, China and the US.*

## Architecture

```mermaid
flowchart TD
    U([User]) --> UI[Streamlit UI / CLI]
    UI --> IG[Input guardrails]
    IG --> O{{Orchestrator agent}}
    O --> SA[Text-to-SQL agent]
    O --> HS[Hybrid search]
    O --> GR[Graph RAG]
    O --> WS[Web search]
    SA --> DB[(MySQL or SQLite)]
    HS --> VDB[(Chroma + FTS5)]
    GR --> KG[(NetworkX graph)]
    O --> OG[Output guardrails]
    OG --> UI
```

Each agent is a LangGraph `StateGraph`: the model decides, a tool node executes, and the loop continues
until there is an answer or the step limit is reached.

## Tech stack

| Layer | Technology |
|---|---|
| Orchestration | LangGraph |
| LLM integration | LangChain (`langchain-google-genai`, `langchain-anthropic`) |
| Models | Gemini `3.5-flash-lite` with automatic backups, or Claude |
| Structured data | MySQL 8.4, with SQLite as a zero-setup default |
| Vector database | Chroma with local `all-MiniLM-L6-v2` embeddings |
| Knowledge graph | NetworkX |
| Interface | Streamlit, plus a terminal chat |
| Packaging | Docker |

## Data

| Source | Contents |
|---|---|
| [indiabudget.gov.in](https://www.indiabudget.gov.in) | 102 Demands for Grants: 2024-25 actuals, 2025-26 estimates, 2026-27 budget |
| Budget at a Glance | Receipts, expenditure and deficits |
| Budget Speech 2026-27 | Searchable passages with page numbers |
| [World Bank](https://data.worldbank.org) | Eight fiscal indicators across countries |

The test suite checks that parsed line items add up to the published total of every demand (within ₹1 crore).

## Quick start

**Requirements:** Python 3.12, [uv](https://docs.astral.sh/uv/), and a Gemini or Claude API key.

```bash
git clone https://github.com/sam131725/ministry_budget.git
cd ministry_budget
uv venv --python 3.12
source .venv/bin/activate
uv pip install -r requirements.txt

echo 'GOOGLE_API_KEY=your-key' > .env
python -m ministry_budget.ingest     # downloads the data and builds the indexes
streamlit run app.py                 # or: python -m ministry_budget
```

To use Claude, set `ANTHROPIC_API_KEY` and `BUDGET_PROVIDER=anthropic`.

## Configuration

Set these in `.env` (never commit it).

| Variable | Purpose | Default |
|---|---|---|
| `GOOGLE_API_KEY` | Gemini access | none |
| `BUDGET_PROVIDER` | `gemini` or `anthropic` | `gemini` if a Google key is set |
| `BUDGET_MODEL` | Main model | `gemini-3.5-flash-lite` / `claude-opus-5-6` |
| `BUDGET_BACKUP_MODELS` | Gemini models tried if the main one fails | `gemini-3.1-flash-lite,gemini-2.5-flash` |
| `BUDGET_EFFORT` | Claude reasoning effort | `medium` |
| `SHOW_SQL` | Set to `1` to show SQL in the UI | off |
| `APP_PASSWORD` | Shared login password | none |
| `MAX_REQUESTS_PER_DAY` | Daily question cap | `200` |
| `MYSQL_HOST` | Turns on MySQL | none (SQLite) |

### MySQL (optional)

```ini
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=ministry_budget
MYSQL_USER=budget_reader          # grant SELECT only
MYSQL_PASSWORD=...
MYSQL_LOAD_USER=budget_loader     # used only to load data
MYSQL_LOAD_PASSWORD=...
MYSQL_SSL=1                       # for hosted services; MYSQL_SSL_CA=path verifies the certificate
```

Create the database and both users, run the ingest step, then `python -m ministry_budget.mysql` to copy
the tables. Vector and keyword search stay local.

## Security and guardrails

- **SQL:** a single read statement, 5-second timeout, 200-row cap; on MySQL, a `SELECT`-only account
- **Input:** length limit, basic prompt-injection filter, per-minute and per-day limits
- **Output:** images and unsourced links removed, unverified figures flagged
- **Access:** local by default; deployments stay locked until `APP_PASSWORD` is set
- **Audit:** questions and steps are logged to `data/audit.log`

These are rule-based protections that lower risk. They do not remove it. See [SECURITY.md](SECURITY.md)
for the principles followed, the OWASP LLM Top 10 mapping and known advisories.

## Testing and accuracy

```bash
python -m unittest -v     # 12 tests, no API key needed (run ingest first)
python -m evals.run       # 30 questions with answers taken from the database
```

**Latest run** (`gemini-3.5-flash-lite`): **21 of 21 answered questions correct**. The other 9 did not run
because the API usage limit was reached. The questions are simple figure lookups; they do not measure
cross-country comparisons, document questions or Graph RAG.

## Deployment

```bash
docker build -t ministry-budget .
docker run -p 8501:8501 -e GOOGLE_API_KEY -e APP_PASSWORD ministry-budget
```

On Render, Railway or Cloud Run: create a web service from the `Dockerfile`, add `GOOGLE_API_KEY` and
`APP_PASSWORD` as secrets, and allow at least 1 GB of memory. The image uses SQLite unless the `MYSQL_*`
variables point to a hosted database. The Docker build has not been tested yet.

## Project structure

```
ministry_budget/
├── app.py                 # web UI
├── ministry_budget/
│   ├── agents.py          # LangGraph orchestrator and SQL agent
│   ├── ingest.py          # download and parse official data
│   ├── db.py              # safe SQL execution and keyword search
│   ├── mysql.py           # MySQL backend and loader
│   ├── vectors.py         # Chroma and hybrid search
│   ├── graph_rag.py       # knowledge graph
│   ├── guardrails.py      # input and output checks
│   ├── views.py           # charts, graph picture, follow-ups
│   └── config.py          # settings
├── tests/                 # data, agent and guardrail tests
├── evals/                 # accuracy test
└── Dockerfile
```

## Limitations

- Union government only; no state budgets
- Other countries have World Bank indicators only, which lag by one or more years
- Documents cover the Budget Speech unless you add PDFs to `data/docs`
- Graph links to speech passages come from name matching, so they are approximate
- Gemini web search needs Google Search quota on the key

## Roadmap

- [ ] Harder evaluation questions, including comparisons and documents
- [ ] Verifier agent for every figure
- [ ] Ministry-level data for more countries
- [ ] Per-user accounts

---

<sub>Figures come from public sources. Check important numbers against the official documents.</sub>
