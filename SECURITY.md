# Security

## Principles

| Principle | How this project applies it |
|---|---|
| **Least privilege** | The AI queries through a read-only connection; on MySQL a `SELECT`-only account. It has no tool that writes, sends or deletes |
| **Defence in depth** | SQL is limited by a statement check or authorizer, account permissions, a 5-second timeout and a 200-row cap |
| **Treat input and output as untrusted** | Questions are filtered; answers lose images, raw HTML and unsourced links |
| **Fail closed** | A deployment with no `APP_PASSWORD` stays locked; tool calls from cut-off or refused replies are not run |
| **Secrets outside the code** | Keys live in `.env` or host secrets, excluded from Git and the Docker image |
| **Minimise exposure** | Listens on localhost by default; the container runs as a non-root user; Chroma runs embedded, with no server |
| **Accountability** | Questions, steps and timings are written to `data/audit.log` |

## OWASP Top 10 for LLM applications (2025)

| Risk | Status | Notes |
|---|---|---|
| LLM01 Prompt injection | Partial | Pattern filter and read-only tools; rewording or a hostile web page can still steer answers |
| LLM02 Sensitive information disclosure | Partial | Only public data is stored; key-shaped strings are redacted |
| LLM03 Supply chain | Partial | Versions locked in `requirements.lock`; downloads are not checksum-verified |
| LLM04 Data and model poisoning | Partial | Official sources; anything added to `data/docs` is trusted |
| LLM05 Improper output handling | Addressed | Output is cleaned; SQL runs with restricted rights |
| LLM06 Excessive agency | Addressed | Read-only tools and step limits |
| LLM07 System prompt leakage | Partial | Basic filter; prompts hold no secrets |
| LLM08 Vector and embedding weaknesses | Low exposure | One public collection, no per-user data |
| LLM09 Misinformation | Partial | Sources shown and large unsupported figures flagged; small figures are not checked |
| LLM10 Unbounded consumption | Partial | Length, step, per-minute and daily limits for the whole app, not per user |

## Known dependency advisories

Checked with `pip-audit`. Some advisories have no fixed release:

- **chromadb 1.5.9**: the advisories concern code injection and access control in Chroma used as a server.
  This app uses the embedded client and exposes no Chroma endpoint. Do not run it as a public server.
- **orjson 3.13.0** and **pillow 13.0.0**: used indirectly by libraries. The app accepts no file or image
  uploads. Upgrade when fixed releases appear.
- **cryptography**: the lock file (Linux deployments) uses a newer release; Intel Macs have no build of it yet.

Re-check with `uvx pip-audit -r requirements.lock --no-deps --disable-pip`.

## Not yet covered

Per-user accounts, per-user limits, encryption of the audit log, and an independent security test.
