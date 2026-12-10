# Installation & Running — Phase 0

## Prerequisites

- Python 3.12+
- (Optional, for the full stack) Docker + Docker Compose
- Git
- Tesseract OCR (for image / video-frame OCR). Docker installs it
  automatically. Locally: `sudo apt install tesseract-ocr` (Ubuntu)
  or `brew install tesseract` (macOS). Without it, OCR is reported
  as unavailable — never faked.

No API keys are needed for Phase 1.

## 1. Clone

```bash
git clone https://github.com/Amr-Ahmed0/WhatsApp-Guardian-AI-.git
cd WhatsApp-Guardian-AI-
```

## 2. Local run (no Docker)

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
cp .env.example .env
uvicorn app.main:app --app-dir backend --reload --port 8000
```

Verify:

```bash
curl http://localhost:8000/health
# {"status":"ok","service":"whatsapp-guardian-ai","version":"0.1.0","database":"ok"}
```

`database` is `ok` with the default SQLite file, `unavailable` if
the configured database cannot be reached. The app itself still
answers — the field reports the truth instead of faking it.

## 3. Full stack with Docker

```bash
cp .env.example .env
docker compose up --build
```

- Backend: http://localhost:8000/health
- n8n: http://localhost:5678 (user/password from `.env`)
- PostgreSQL: localhost:5432

Stop with `docker compose down`. Add `-v` to also remove data volumes.

## 4. Tests

```bash
python -m pytest backend/tests -v
```

Phase 0 tests cover the root and health endpoints only, using a
temporary SQLite database. They need no Docker and no network.

## 5. Configuration

Copy `.env.example` to `.env` and edit it. Every variable is
documented there. In Phase 0 all threat-intelligence, LLM, Telegram
and WhatsApp keys are optional and empty by default.

## Troubleshooting

- `ModuleNotFoundError: app` — run uvicorn with `--app-dir backend`
  from the repo root, as above.
- `database: unavailable` on `/health` — check `DATABASE_URL` in
  `.env`; the SQLite default works without any database server.
- `docker: command not found` — install Docker Desktop / Docker
  Engine first, or use the local run in step 2.
