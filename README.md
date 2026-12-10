# WhatsApp Guardian AI

AI-powered cybersecurity automation that receives WhatsApp-style messages,
analyses text, URLs, images, videos, PDFs and documents, scores the risk,
routes the result through n8n, alerts on Telegram, and records everything
in a dashboard.

> **Status — Phase 3.** The n8n automation workflow is implemented:
> importable main + Notify sub-workflow (`n8n/workflows/`), with
> webhook → validate → dedup → FastAPI analysis → route by verdict
> (safe / suspicious / malicious / unknown) → store + respond, plus
> `GET /messages/{id}` and idempotent `POST /ingest` in the backend.
> See [docs/N8N.md](docs/N8N.md). The dashboard and alerts (Phase 4),
> WhatsApp integration (Phase 5) and end-to-end testing (Phase 6) are
> **not** implemented yet.

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full design,
the 9 layers, the data flow diagram, and the decisions made in Phase 0.

In short:

```
Simulator / WhatsApp adapter (Phase 5)
  -> n8n webhook (Phase 3)
  -> FastAPI security backend (Phases 1-2)
  -> PostgreSQL audit history
  -> Telegram alert + Dashboard (Phase 4)
```

## Quick start (local, no Docker needed)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
uvicorn app.main:app --app-dir backend --reload --port 8000
```

Then open <http://localhost:8000/health> — it must return
`{"status": "ok", ...}`.

Full instructions: [docs/INSTALLATION.md](docs/INSTALLATION.md).

## With Docker (PostgreSQL + n8n + backend)

```bash
cp .env.example .env
docker compose up --build
```

- Backend: <http://localhost:8000/health>
- n8n: <http://localhost:5678>
- PostgreSQL: `localhost:5432`

## Tests

```bash
python -m pytest backend/tests -v
```

## Project layout

```
backend/            FastAPI app (app/main.py, config.py, database.py, models.py)
backend/app/analyzers/  text, URL, image, PDF, video, document analyzers
backend/tests/      pytest tests (health + analyzers + /analyse API)
n8n/                n8n notes — workflow JSON arrives in Phase 3
dashboard/          placeholder — dashboard arrives in Phase 4
docs/               ARCHITECTURE.md, INSTALLATION.md
docker-compose.yml  postgres + n8n + backend
.env.example        all environment variables, no real secrets
```

## Safety rules

- Never execute suspicious files or open potentially malicious content directly.
- Never upload private user files to external threat-intelligence
  services without explicit consent.
- Missing API keys and unavailable external services must be handled
  gracefully, never by faking a result.
- Unknown / unscanned content is never classified as safe.
