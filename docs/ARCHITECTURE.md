# Architecture — WhatsApp Guardian AI

## Overview

WhatsApp Guardian AI is an automation pipeline, not a single script.
A message comes in, n8n orchestrates it, the FastAPI backend analyses
it, a risk score decides the route, and the result is stored, alerted
on, and shown in a dashboard. A real WhatsApp integration is a
separate adapter (Phase 5) — the core engine never depends on it.

## The 9 layers

| # | Layer | Owner | Phase |
|---|-------|-------|-------|
| 1 | Message ingestion | n8n webhook / simulator / WhatsApp adapter | 3, 5 |
| 2 | Content extraction | FastAPI analysers (text, URL, image, PDF, video, docs) | 1 |
| 3 | Security analysis engine | FastAPI — deterministic rules + indicators | 1 |
| 4 | AI threat detection | scikit-learn classifiers + LLM explanation | 2 |
| 5 | Risk assessment | Central engine, score 0–100, Low / Suspicious / High / Critical | 2 |
| 6 | Automation orchestration | n8n workflows, retries, dedup, error branches | 3 |
| 7 | Notification system | Telegram bot (Phase 4) | 4 |
| 8 | Security dashboard | React/Next.js reading real backend records | 4 |
| 9 | Database & audit history | PostgreSQL, `messages` + `analyses` tables | 0 |

## Data flow

```mermaid
flowchart LR
    A[Simulator / WhatsApp adapter] --> B[n8n Webhook]
    B --> C[Validate + identify type]
    C --> D[FastAPI /analyse]
    D --> E[Content extraction]
    E --> F[Security rules + ML]
    F --> G[Risk score 0-100]
    G --> H{n8n routing}
    H -->|Low| I[Store + allow]
    H -->|Suspicious| J[Warn + user review]
    H -->|High / Critical| K[Alert + quarantine]
    H -->|Unknown| L[Manual review]
    D --> M[(PostgreSQL audit)]
    K --> N[Telegram alert]
    M --> O[Dashboard]
```

## Decisions made in Phase 0

1. **FastAPI + Python 3.12.** Matches the required stack; async-ready
   for file/URL work in Phase 1.
2. **PostgreSQL in Docker, SQLite locally.** The compose file runs
   PostgreSQL 16. Locally, without Docker, the backend defaults to
   SQLite (`sqlite:///./guardian.db`) so the health endpoint and tests
   run on this machine, which has no Docker or PostgreSQL installed.
   SQLAlchemy is the same in both cases; only `DATABASE_URL` changes.
3. **n8n with PostgreSQL as its own store** in compose, port 5678,
   basic auth from `.env`. No workflow JSON in Phase 0 — that is
   Phase 3, after the analysis API exists to call.
4. **Minimal audit tables now.** `messages` and `analyses` exist so
   later phases have a stable schema to extend. `risk_score` is
   nullable and `risk_level` defaults to `unknown` until Phases 1–2
   implement real scoring. Unknown is never treated as safe.
5. **No secrets in the repo.** All keys live in `.env` (gitignored);
   `.env.example` lists every variable with empty placeholders.
6. **Dashboard deferred, not faked.** `dashboard/` is a placeholder
   note only. A dashboard showing invented data would violate the
   project rules; it arrives in Phase 4 reading real records.

## Environment check (Phase 0, this machine)

- Python 3.12.3 — OK
- Node v24.22.1 — OK (dashboard later)
- Docker / Docker Compose — **not installed here**, so compose was
  written and reviewed but **not** run end-to-end on this machine.
  Run `docker compose up --build` on a machine with Docker to verify it.
- n8n — not installed locally; runs only via compose.
- PostgreSQL client — not installed locally; SQLite fallback used
  for Phase 0 tests.

## What Phase 0 does NOT do

No text/URL/image/PDF/video analysis, no ML, no risk score, no n8n
workflow, no Telegram alert, no dashboard, no WhatsApp connection.
Any claim otherwise would be false.
