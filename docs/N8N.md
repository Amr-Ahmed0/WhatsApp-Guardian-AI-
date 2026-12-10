# n8n workflow — Phase 3

## What it is

Two importable workflows in `n8n/workflows/`:

- **`whatsapp-guardian-main.json`** — "WhatsApp Guardian — Main", 27 nodes.
- **`sub-notify.json`** — "WhatsApp Guardian — Notify", a reusable
  sub-workflow called by the main workflow for warnings, critical
  alerts and manual-review requests.

## Flow (main workflow)

```
Webhook POST /whatsapp-guardian
  -> Validate Payload            (message_id + text or attachment required)
  -> Is Valid?  no  -> Respond 400 (rejected, verdict unknown)
  -> Dedup Check  GET /messages/{message_id}
  -> Is Duplicate?  yes -> Respond 200 (duplicate, stored verdict)
  -> Identify Type  (text / image / pdf / video / document from MIME)
  -> Extract Content
  -> Analyse Message  POST /analyse   (3 retries, 2s apart)
  -> Analysis OK?  no  -> Store Failed -> Manual Review -> Respond 202
  -> Route by Verdict (Switch: safe / suspicious / malicious / unknown + fallback)
       safe       -> Store Safe       -> Respond 200 {allowed}
       suspicious -> Store Suspicious -> Warn User (sub-workflow) -> Respond 202 {user_review_required}
       malicious  -> Store Malicious  -> Alert Critical (sub-workflow) -> Respond 200 {quarantined, blocked}
       unknown    -> Store Unknown    -> Respond 202 {manual_review}
```

Every store step is `POST /ingest`, which is idempotent by
`message_id` — re-deliveries and retries never double-count a message.
Unknown content (including an analysis-service failure) is never
routed to Safe.

## Backend endpoints the workflow uses

- `GET /messages/{message_id}` — dedup check (`exists`, last analysis).
- `POST /analyse` — Phase 1-2 analysis (ML, risk, verdict, explanation).
- `POST /ingest` — record the routing decision, `verdict` and
  `quarantined` flag (malicious ⇒ quarantined).

## Setup

1. Start the backend (`docker compose up backend`, or locally
   `uvicorn app.main:app --app-dir backend --port 8000`).
2. Start n8n (`docker compose up n8n`, http://localhost:5678).
3. In n8n, set the environment variable `BACKEND_URL`:
   - local n8n: `http://localhost:8000`
   - n8n in Docker Compose: `http://backend:8000` (already set in
     `docker-compose.yml`).
   Also set `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` — n8n 2.x blocks
   `$env` access in expressions by default, and the workflow reads
   the backend address from `$env.BACKEND_URL`. This is already set
   in `docker-compose.yml`.
4. Import **both** workflow files (Workflows → Import from File),
   then activate the main workflow.
5. **Link the sub-workflow:** n8n assigns workflow ids on import, so
   open the main workflow and point the three Execute Workflow nodes
   ("Warn User", "Alert Critical", "Manual Review") at
   "WhatsApp Guardian — Notify". Until you do, those nodes cannot run.
6. The webhook URL is shown on the Webhook node, e.g.
   `http://localhost:5678/webhook/whatsapp-guardian`.

## Test payloads

```bash
# safe
curl -X POST http://localhost:5678/webhook/whatsapp-guardian \
  -H 'Content-Type: application/json' \
  -d '{"message_id":"t1","sender":"+201000000001","text":"Hi, can we meet tomorrow at 10am?","source":"simulator"}'

# malicious
curl -X POST http://localhost:5678/webhook/whatsapp-guardian \
  -H 'Content-Type: application/json' \
  -d '{"message_id":"t2","sender":"+201000000003","text":"Hello, this is your bank support team. Your account will be closed today. Pay now and send your password urgently. http://192.168.1.10/login","source":"simulator"}'

# duplicate: send t2 again — expect {"status":"duplicate",...}
# invalid: send {} — expect HTTP 400 {"status":"rejected",...}
```

Without a running n8n, the same routing can be verified with the
simulator (same decision table, same endpoints):

```bash
python scripts/simulate_n8n.py --backend http://localhost:8000 --scenario all
```

## Notifications — honest scope

Phase 4: the Notify sub-workflow calls `POST /alerts` on the
backend, which owns Telegram delivery and records whether it
really went out. With `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`
set, the alert is sent and `delivered: true`; without them (or if
Telegram rejects it) the alert is recorded as log-only with
`delivered: false` and an error — never claimed sent. See
[docs/DASHBOARD.md](DASHBOARD.md) for the Telegram setup.

## Limitations

- Live n8n check (10 Dec 2026, n8n 2.50.8): both workflows imported
  and published, webhook `whatsapp-guardian` registered, and all five
  webhook scenarios verified live against the real backend:
  safe → `allowed`, suspicious → `user_review_required`,
  malicious → `quarantined`, duplicate → `duplicate`,
  invalid → HTTP 400 `rejected`. Stored rows confirm the routing
  (malicious 90 Critical quarantined, safe 5 Low, suspicious 46
  Suspicious), and the Notify sub-workflow ran for the warning and
  critical alerts (Phase 4: via `POST /alerts`; log-only here
  because no Telegram token was configured).
- The Webhook node uses `responseMode: responseNode`, so the workflow
  answers through its Respond to Webhook nodes (one per branch).
  The Validate node accepts the payload both flat and under `body`
  (the Webhook node wraps posted JSON under `body`).
- Local-run notes (this machine only; Docker Compose is unaffected):
  `BACKEND_URL` must be `http://127.0.0.1:8000`, not `localhost`,
  because n8n's HTTP client resolves `localhost` to `::1` and the
  backend listens on IPv4 only. Start n8n with
  `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` and without the machine's
  proxy variables, or its HTTP nodes cannot reach the local backend.
  After importing, link the three Execute Workflow nodes to the
  Notify sub-workflow: they store `workflowId` as a resource-locator
  object, and the alert payload is prepared by a Set node before
  each of them (the Notify trigger accepts all data).
- File attachments: the workflow forwards `attachment.url`/`path` as a
  reference only. Downloading an attachment and calling
  `POST /analyse/file` is not wired yet — that is part of Phase 5
  (WhatsApp integration).
- The three Execute Workflow nodes need manual linking after import
  (see step 5).
