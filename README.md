# IncidentIQ

A learning and portfolio prototype: an incident investigation assistant that uses past
incidents and runbooks to suggest evidence-backed causes. Synthetic data only. It has no
user accounts: run it locally, or host it behind the shared access code described below.

## Status

| Area | Status |
|---|---|
| Incident API (Flask, PostgreSQL) | Working locally: health, create, list, detail |
| React incident screen | Working locally: list, expandable details, create form |
| Knowledge base screens | Working locally: add, list, original text and chunks |
| Investigate and History screens | Working locally: submit a log, read the report and its evidence, reopen saved runs |
| Document ingestion (chunk, embed, store) | Working locally with live Gemini embeddings or a labelled mock |
| Vector search (pgvector, cosine distance) | Working: used by every investigation, or directly from the command line |
| Incident search (keyword) | Working as a function used by reports |
| Grounded reports with checked citations | Working live with Gemini |
| LangGraph workflow with model-chosen searches | Working live with Gemini: two read-only tools, fixed steps, no loops |
| Saved investigations, including failed runs | Working |
| Evaluation | 10 cases plus 2 unseen ones, run live: see [evals/RESULTS.md](evals/RESULTS.md) |
| Docker Compose | Working locally: database and one app container |
| Hosted demo | Live at [incidentiq-s1z4.onrender.com](https://incidentiq-s1z4.onrender.com) on Render and Neon. Needs an access code, and takes about a minute to wake up when idle |

![Investigation report written with Gemini, with cited evidence](docs/screenshots/report.png)
![History screen](docs/screenshots/history.png)
![Incidents screen](docs/screenshots/incidents.png)
![Knowledge base screen, indexed with Gemini](docs/screenshots/knowledge-base.png)

## Architecture

```mermaid
flowchart LR
  UI[React] -->|JSON| API[Flask routes]
  API --> S[Services]
  S --> DB[(PostgreSQL + pgvector)]
  S --> G[LangGraph workflow]
  G --> T[Two read-only search tools]
  T --> DB
  G -->|choose searches, write report| M[Gemini chat]
  T -->|embed query| E[Gemini embeddings]
```

## Quick start with Docker

```bash
cp -n .env.example .env                      # mock AI by default; -n keeps an existing .env
docker compose up --build -d --wait          # then open http://127.0.0.1:8080
docker compose down                          # stop; add -v to also delete the data
```

This runs PostgreSQL and one app container, in which gunicorn serves the API and the built React app. On
startup it applies migrations and adds demo data, including three example reports saved from live Gemini
runs (so they name Gemini even in mock mode). The database is separate from the development setup below. Tested on one Intel Mac with Docker Desktop.

## Free hosting (Render and Neon)

`render.yaml` describes one free Render web service built from the same `Dockerfile`. The database is a
free Neon project. Render asks for three values, which are never stored in this repository:

| Value | Where it comes from |
|---|---|
| `DATABASE_URL` | Neon's connection string, with connection pooling off |
| `GOOGLE_API_KEY` | Google AI Studio, on the free tier |
| `DEMO_ACCESS_CODE` | At least 16 letters and digits, for example from `openssl rand -hex 16` |

Share `https://<your-service>.onrender.com/#code=<DEMO_ACCESS_CODE>`. The API refuses requests without the
code, and on Render the app will not start without one. Browsers do not send the part after `#` to the
server, so the code stays out of request logs. Anyone with the link can read and add data.

`DAILY_INVESTIGATION_LIMIT` (30 in `render.yaml`) caps runs in any 24 hours, to protect the AI quota. A
free service sleeps when idle: with Render's free CPU and memory limits applied locally, startup took about
a minute.

## Backend setup

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/). Docker is not needed: development uses
PostgreSQL 16 binaries installed inside the project's virtual environment.

```bash
cp -n .env.example .env
cd backend
uv sync                                      # install locked dependencies
uv run python scripts/dev_db.py start        # PostgreSQL on 127.0.0.1:5433 (stop | status)
uv run flask --app app db upgrade            # apply migrations
uv run flask --app app seed                  # synthetic demo data; safe to repeat
uv run flask --app app run --debug --port 5001
```

Try it: `curl http://127.0.0.1:5001/api/health`

### AI provider

`AI_PROVIDER` in `.env` selects one of:

- `mock` (default): offline word hashing and canned reports. It proves the plumbing only and is
  not real AI.
- `gemini`: `gemini-embedding-001` (768 dimensions) and `gemini-3.5-flash-lite`. Needs `GOOGLE_API_KEY` from Google AI Studio.
  Google may use free-tier content, so use synthetic text only.

Search never mixes vectors from different models. After switching provider, re-embed:

```bash
uv run flask --app app reindex
uv run flask --app app search "database query is too slow"
```

### Try a report

```bash
echo "System.Data.SqlClient.SqlException: Execution Timeout Expired." |
  uv run flask --app app investigate - --service OrderService
```

The model may only refer to evidence by id. The server rejects unknown ids and copies the excerpts
from the database. This shows that a citation is real, not that it proves the suggested cause.

Through the API, which also saves the result (allow up to about 2.5 minutes if Gemini is struggling):

```bash
curl -X POST http://127.0.0.1:5001/api/investigations -H 'Content-Type: application/json' \
  -d '{"error_log": "SqlException: Execution Timeout Expired.", "service": "OrderService"}'
curl http://127.0.0.1:5001/api/investigations        # history; add /<id> for the full report
```

```mermaid
flowchart LR
  A[Model chooses searches] --> B[Server checks and runs them]
  B -->|evidence| C[Model writes report, server checks citations]
  B -->|nothing found| D[Fixed insufficient-evidence report]
  C --> E[Save]
  D --> E
```

`result.trace` lists the searches that ran. `"fallback": true` means the model requested nothing
usable, so the server searched the runbooks itself.

## Frontend setup

Requires Node 22.12 or newer with npm (`nvm use` reads `frontend/.nvmrc`). With the API running:

```bash
cd frontend
npm ci
npm run dev          # http://127.0.0.1:5173, forwards /api to port 5001
npm run build        # strict type check and production build
```

## Backend checks (from `backend/`, with the database running)

```bash
export TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@127.0.0.1:5433/incidentiq_test
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
```

## Evaluation (uses live AI quota)

```bash
cd backend && uv run python ../evals/run.py my-run      # writes ../evals/runs/my-run.json
```

## Limitations

- A learning prototype, not production software: no user accounts or monitoring. The access code
  is shared, not per person.
- Reports are suggestions. Citations are checked to be real, not to support the claim.
- Vector search always returns its nearest chunks, even when nothing relevant is stored.
- An investigation holds its request open, for up to about 2.5 minutes if the AI provider is slow.
- The Gemini free tier was unreliable in testing: one run lost 7 of 10 cases to provider errors.
- Azure OpenAI is not integrated. There are no automated frontend tests.
