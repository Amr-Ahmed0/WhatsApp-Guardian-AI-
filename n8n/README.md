# n8n — Phase 3

n8n runs via `docker-compose.yml` (http://localhost:5678, basic auth
from `.env`). `BACKEND_URL` is set in the compose file
(`http://backend:8000` inside Docker; use `http://localhost:8000`
for a local n8n).

## Workflows

- `workflows/whatsapp-guardian-main.json` — the main workflow:
  webhook → validate → dedup → analyse (FastAPI) → route by verdict
  (safe / suspicious / malicious / unknown) → store + respond.
- `workflows/sub-notify.json` — reusable Notify sub-workflow
  (log-only alerts in Phase 3; Telegram is Phase 4).

Import both files in n8n, then point the three Execute Workflow
nodes in the main workflow at "WhatsApp Guardian — Notify"
(n8n assigns ids on import). Full setup, test payloads and
limitations: [docs/N8N.md](../docs/N8N.md).

End-to-end check without n8n:
`python scripts/simulate_n8n.py --backend http://localhost:8000 --scenario all`
