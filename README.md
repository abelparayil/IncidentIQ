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
| Background jobs (RQ + Redis) with live progress | Working locally and in Docker Compose with the mock AI |
| Evaluation | 12 cases, run live: see [evals/RESULTS.md](evals/RESULTS.md) |
| Docker Compose | Working with Redis and a worker service, tested with the mock AI |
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
  S -->|investigation id| Q[(Redis queue)]
  Q --> W[RQ worker]
  W --> G[LangGraph workflow]
  W -->|progress and result| DB
  G --> T[Two read-only search tools]
  T --> DB
  G -->|choose searches, write report| M[Gemini chat]
  T -->|embed query| E[Gemini embeddings]
```

An investigation runs in the background. The API saves it as `queued`, puts only its id on the queue and
replies at once. The worker claims it, records each step and saves the outcome, and the browser asks for the
record every second until it is finished. The database is the source of truth: a run still running after
10 minutes (worker killed), or still queued after 2 hours (Redis data lost, or no worker), is marked `failed`. Jobs are not retried automatically,
because every run uses AI quota.

## Quick start with Docker

```bash
cp -n .env.example .env                      # mock AI by default; -n keeps an existing .env
docker compose up --build -d --wait          # then open http://127.0.0.1:8080
docker compose down                          # stop; add -v to also delete the data
```

This runs PostgreSQL, Redis, the app container (gunicorn serves the API and the built React app) and a worker
container from the same image. On
startup the app applies migrations and adds demo data, including three example reports saved from live Gemini
runs (so they name Gemini even in mock mode). The database is separate from the development setup below. Tested
with the mock AI on one Intel Mac with Docker Desktop.

## Free hosting (Render and Neon)

`render.yaml` describes one free Render web service built from the same `Dockerfile`, plus a free Key Value
(Redis-compatible) store. Render's free plan has no worker service, so `start.sh` runs the worker inside the web
container. The database is a free Neon project. Render asks for three values, which are never stored in this repository:

| Value | Where it comes from |
|---|---|
| `DATABASE_URL` | Neon's connection string, with connection pooling off |
| `GOOGLE_API_KEY` | Google AI Studio, on the free tier |
| `DEMO_ACCESS_CODE` | At least 16 letters and digits, for example from `openssl rand -hex 16` |

Share `https://<your-service>.onrender.com/#code=<DEMO_ACCESS_CODE>`. The API refuses requests without the
code, and on Render the app will not start without one. Browsers do not send the part after `#` to the
server, so the code stays out of request logs. Anyone with the link can read and add data.

`DAILY_INVESTIGATION_LIMIT` (30 in `render.yaml`) caps runs in any 24 hours, to protect the AI quota. A
free service sleeps when idle.

The single container was run locally with Render's free limits (512 MB, 0.1 CPU), a new database, the mock AI
and five queued investigations. All five completed:

| | Plain mock | Gemini libraries also loaded |
|---|---|---|
| Peak memory | 232 MB | 364 MB |
| Time until healthy | 81 s | 116 s |

The second column loads the Gemini client libraries in each process without calling the API. Memory and
startup time with live Gemini calls have not been measured, although the
hosted demo does deploy from this `render.yaml`.

## Backend setup

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/). The database needs no Docker: development uses
PostgreSQL 16 binaries installed inside the project's virtual environment. Running investigations also needs
Redis, shown below with Docker.

```bash
cp -n .env.example .env
cd backend
uv sync                                      # install locked dependencies
uv run python scripts/dev_db.py start        # PostgreSQL on 127.0.0.1:5433 (stop | status)
uv run flask --app app db upgrade            # apply migrations
uv run flask --app app seed                  # synthetic demo data; safe to repeat
uv run flask --app app run --debug --port 5001
```

Investigations also need Redis and the worker. With Docker available:

```bash
docker run --rm -d -p 127.0.0.1:6379:6379 redis:7-alpine
uv run python worker.py                      # in a second terminal, from backend/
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

Through the API, which queues the run, replies `202` with `"status": "queued"`, and saves the result:

```bash
curl -X POST http://127.0.0.1:5001/api/investigations -H 'Content-Type: application/json' \
  -d '{"error_log": "SqlException: Execution Timeout Expired.", "service": "OrderService"}'
curl http://127.0.0.1:5001/api/investigations        # history; add /<id> for status and the report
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
cd backend
uv run python -m evaluation run my-run      # each case 5 times; saved in ../evals/runs/my-run/
uv run python -m evaluation label my-run    # grade a sample of the reports by hand
uv run python -m evaluation summary my-run  # scores, time and tokens as Markdown
```

The database must hold exactly the seed data, indexed with the same `AI_PROVIDER`. If yours has anything else
in it, create an empty database, set `DATABASE_URL` to it in this terminal, then run
`uv run flask --app app db upgrade` and `uv run flask --app app seed`. A sample of 30 reports is graded by
default; add `--size 60` to grade all of them. Each result is saved as it
finishes. If the quota runs out the run stops, and the same command continues it later.

## Limitations

- A learning prototype, not production software: no user accounts or monitoring. The access code
  is shared, not per person.
- Reports are suggestions. Citations are checked to be real, not to support the claim.
- Vector search always returns its nearest chunks, even when nothing relevant is stored.
- One worker runs one investigation at a time, so others wait in the queue.
- The Gemini free tier was unreliable in testing: one run lost 7 of 10 cases to provider errors.
- Azure OpenAI is not integrated. There are no automated frontend tests.
