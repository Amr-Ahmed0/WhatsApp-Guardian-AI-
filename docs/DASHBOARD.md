# Phase 4 — Alerts and dashboard

## Telegram alerts

Telegram delivery is owned by the backend, not by n8n. The Notify
sub-workflow calls `POST /alerts`; the backend tries Telegram and
records whether it really went out.

- `POST /alerts` with `{message_id, severity, risk_score, risk_level,
  verdict, action, explanation}` returns
  `{channel, delivered, error}`.
  - `delivered: true` only when Telegram answers `{"ok": true}`.
  - No `TELEGRAM_BOT_TOKEN` or no `TELEGRAM_CHAT_ID` → `delivered:
    false`, `channel: "log"`, error names the missing setting. The
    alert is still stored in the `alerts` table.
  - Telegram rejects the message or the request fails → `delivered:
    false` with Telegram's error text.
- Which alerts are sent: the main workflow calls the Notify
  sub-workflow for suspicious (warning), malicious (critical) and
  analysis-failure (manual review). Safe messages produce no alert.

### Setting up Telegram (optional)

1. On Telegram, message `@BotFather`, send `/newbot`, follow the
   prompts, and copy the token.
2. Send any message to your new bot.
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser
   and read `"chat":{"id": ...}` — that number is your chat id.
4. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env` (local)
   or in the environment Docker Compose reads (see
   `docker-compose.yml`, backend service). Restart the backend.
5. Test: `curl -X POST http://localhost:8000/alerts -H
   'Content-Type: application/json' -d '{"message_id":"test-1",
   "severity":"critical","risk_score":90,"risk_level":"Critical",
   "verdict":"malicious","action":"quarantined"}'` — the response
   must say `delivered: true` and the message must arrive in
   Telegram. If it says `delivered: false`, read `error`.

## Dashboard

`GET /dashboard` serves a plain HTML page (no JavaScript, no
external assets) with, all computed from the database:

- totals: messages, quarantined, alerts delivered, alerts log-only;
- counts by verdict and by risk level;
- the quarantined list;
- the 20 most recent messages with their verdict, risk and
  quarantine flag.

Empty database → "no messages yet", not invented numbers.

## API used by the dashboard

- `GET /stats` — `{total_messages, by_verdict, by_risk_level,
  quarantined, alerts_total, alerts_delivered, alerts_log_only}`.
- `GET /messages?limit=20` (1–100) — recent messages, newest
  first, each with its latest analysis or `analysis: null`.

## Limitations

- The dashboard is read-only: it shows history, it does not let
  you change a verdict or un-quarantine a message (that is
  operational work for a later phase).
- No authentication on `/dashboard`, `/stats` or `/messages` yet.
  Do not expose the backend publicly without adding auth first.
- Alerts go to a single chat id. Per-user / per-team routing is
  not built yet.
