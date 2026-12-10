#!/usr/bin/env python3
"""Generate the Phase 3 n8n workflow JSON files.

Run: python3 n8n/build_workflows.py  (from the repo root)
Writes:
  n8n/workflows/whatsapp-guardian-main.json
  n8n/workflows/sub-notify.json
"""

import json
import uuid

import os as _os
OUT = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "workflows")


def node(name, ntype, version, pos, params, **kw):
    d = {
        "id": str(uuid.uuid4()),
        "name": name,
        "type": ntype,
        "typeVersion": version,
        "position": list(pos),
        "parameters": params,
    }
    d.update(kw)
    return d


def conn(*targets):
    """One output: list of {node, type, index}."""
    return [{"node": t, "type": "main", "index": 0} for t in targets]


# ---------------------------------------------------------------- main workflow
nodes = [
    node("Webhook", "n8n-nodes-base.webhook", 2, [0, 0], {
        "httpMethod": "POST",
        "path": "whatsapp-guardian",
        # "responseNode": the workflow answers through its Respond to
        # Webhook nodes (one per branch, each with its own status code).
        # "onReceived" would answer immediately and reject the Respond
        # nodes as unused.
        "responseMode": "responseNode",
        "options": {},
    }, webhookId=str(uuid.uuid4())),
    node("Validate Payload", "n8n-nodes-base.code", 2, [220, 0], {
        "jsCode": (
            "// The Webhook node wraps the posted JSON under `body`;\n"
            "// a manual/test run may pass it flat. Accept both.\n"
            "const raw = $input.first().json;\n"
            "const b = raw.body || raw;\n"
            "const hasText = typeof b.text === 'string' && b.text.trim().length > 0;\n"
            "const hasAttachment = !!b.attachment;\n"
            "const valid = typeof b.message_id === 'string' && b.message_id.length > 0\n"
            "  && (hasText || hasAttachment);\n"
            "return [{ json: {\n"
            "  valid,\n"
            "  error: valid ? '' : 'message_id and text or attachment are required',\n"
            "  message_id: b.message_id || '',\n"
            "  sender: b.sender || 'unknown',\n"
            "  text: b.text || '',\n"
            "  content_type: b.content_type || 'text',\n"
            "  attachment: b.attachment || null,\n"
            "  source: b.source || 'simulator',\n"
            "  timestamp: b.timestamp || new Date().toISOString(),\n"
            "} }];"
        ),
    }),
    node("Is Valid", "n8n-nodes-base.if", 2, [440, 0], {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
            "conditions": [{"id": "valid", "leftValue": "={{ $json.valid }}",
                            "rightValue": True, "operator": {"type": "boolean", "operation": "true"}}],
            "combinator": "and",
        },
    }),
    node("Invalid Response", "n8n-nodes-base.set", 3.4, [440, 220], {
        "assignments": {"assignments": [
            {"id": "a1", "name": "status", "type": "string", "value": "rejected"},
            {"id": "a2", "name": "verdict", "type": "string", "value": "unknown"},
            {"id": "a3", "name": "reason", "type": "string", "value": "={{ $json.error }}"},
        ]},
        "options": {},
    }),
    node("Respond Invalid", "n8n-nodes-base.respondToWebhook", 1.4, [660, 220], {
        "respondWith": "json",
        "responseBody": "={{ JSON.stringify({ status: $json.status, verdict: $json.verdict, reason: $json.reason }) }}",
        "responseCode": 400,
        "options": {},
    }),
    node("Dedup Check", "n8n-nodes-base.httpRequest", 4.2, [660, 0], {
        "method": "GET",
        "url": "= {{$env.BACKEND_URL}}/messages/{{$json.message_id}}",
        "sendBody": False,
        "options": {
            "response": {"response": {"fullResponse": True, "responseFormat": "json"}},
            "timeout": 10000,
        },
        "onError": "continueRegularOutput",
    }, notes="Set BACKEND_URL in n8n env (local: http://localhost:8000, Docker: http://backend:8000) — see docs/N8N.md."),
    node("Is Duplicate", "n8n-nodes-base.if", 2, [880, 0], {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
            "conditions": [{"id": "dup", "leftValue": "={{ $json.body.exists }}",
                            "rightValue": True, "operator": {"type": "boolean", "operation": "true"}}],
            "combinator": "and",
        },
    }),
    node("Duplicate Response", "n8n-nodes-base.set", 3.4, [880, 220], {
        "assignments": {"assignments": [
            {"id": "a1", "name": "status", "type": "string", "value": "duplicate"},
            {"id": "a2", "name": "verdict", "type": "string", "value": "={{ $json.body.analysis.verdict || 'unknown' }}"},
            {"id": "a3", "name": "message_id", "type": "string", "value": "={{ $json.body.message_id }}"},
        ]},
        "options": {},
    }),
    node("Respond Duplicate", "n8n-nodes-base.respondToWebhook", 1.4, [1100, 220], {
        "respondWith": "json",
        "responseBody": "={{ JSON.stringify({ status: $json.status, verdict: $json.verdict, message_id: $json.message_id }) }}",
        "responseCode": 200,
        "options": {},
    }),
    node("Identify Type", "n8n-nodes-base.code", 2, [1100, 0], {
        "jsCode": (
            "// The Dedup Check returns a full HTTP response, so the\n"
            "// original message fields are restored from Validate Payload.\n"
            "const item = $('Validate Payload').first().json;\n"
            "const att = item.attachment;\n"
            "let type = item.content_type || 'text';\n"
            "if (att && att.mime_type) {\n"
            "  const m = att.mime_type;\n"
            "  if (m.startsWith('image/')) type = 'image';\n"
            "  else if (m === 'application/pdf') type = 'pdf';\n"
            "  else if (m.startsWith('video/')) type = 'video';\n"
            "  else type = 'document';\n"
            "}\n"
            "return [{ json: { ...item, content_type: type } }];"
        ),
    }),
    node("Extract Content", "n8n-nodes-base.code", 2, [1320, 0], {
        "jsCode": (
            "const item = $input.first().json;\n"
            "return [{ json: {\n"
            "  message_id: item.message_id,\n"
            "  sender: item.sender,\n"
            "  text: item.text || '',\n"
            "  content_type: item.content_type,\n"
            "  source: item.source,\n"
            "  attachment_ref: item.attachment ? (item.attachment.url || item.attachment.path || '') : '',\n"
            "} }];"
        ),
    }),
    node("Analyse Message", "n8n-nodes-base.httpRequest", 4.2, [1540, 0], {
        "method": "POST",
        "url": "= {{$env.BACKEND_URL}}/analyse",
        "sendBody": True,
        "specifyBody": "json",
        "jsonBody": "= {{ JSON.stringify({ message_id: $json.message_id, sender: $json.sender, text: $json.text, source: $json.source }) }}",
        "options": {
            "response": {"response": {"fullResponse": True, "responseFormat": "json"}},
            "timeout": 30000,
        },
        "onError": "continueRegularOutput",
        "retryOnFail": True,
        "maxTries": 3,
        "waitBetweenTries": 2000,
    }, notes="Retries 3 times on failure. If the backend is still down, the flow routes to Unknown / manual review — never to Safe."),
    node("Analysis OK", "n8n-nodes-base.if", 2, [1760, 0], {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
            "conditions": [
                {"id": "ok", "leftValue": "={{ $json.statusCode }}", "rightValue": 200,
                 "operator": {"type": "number", "operation": "equals"}},
                {"id": "verdict", "leftValue": "={{ $json.body.verdict }}", "rightValue": "",
                 "operator": {"type": "string", "operation": "notEmpty"}},
            ],
            "combinator": "and",
        },
    }),
    node("Analysis Failed", "n8n-nodes-base.set", 3.4, [1760, 220], {
        "assignments": {"assignments": [
            {"id": "a1", "name": "verdict", "type": "string", "value": "unknown"},
            {"id": "a2", "name": "risk_level", "type": "string", "value": "unknown"},
            {"id": "a3", "name": "reason", "type": "string", "value": "analysis service unavailable or returned an error"},
            {"id": "a4", "name": "message_id", "type": "string", "value": "={{ $('Extract Content').first().json.message_id }}"},
            {"id": "a5", "name": "sender", "type": "string", "value": "={{ $('Extract Content').first().json.sender }}"},
            {"id": "a6", "name": "content_type", "type": "string", "value": "={{ $('Extract Content').first().json.content_type }}"},
            {"id": "a7", "name": "source", "type": "string", "value": "={{ $('Extract Content').first().json.source }}"},
        ]},
        "options": {},
    }),
    node("Route by Verdict", "n8n-nodes-base.switch", 3.2, [1980, 0], {
        "mode": "rules",
        "rules": {"values": [
            {"outputKey": "safe", "renameOutput": True, "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"}, "conditions": [{"id": "safe", "leftValue": "={{ $json.body.verdict }}", "rightValue": "safe", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}},
            {"outputKey": "suspicious", "renameOutput": True, "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"}, "conditions": [{"id": "suspicious", "leftValue": "={{ $json.body.verdict }}", "rightValue": "suspicious", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}},
            {"outputKey": "malicious", "renameOutput": True, "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"}, "conditions": [{"id": "malicious", "leftValue": "={{ $json.body.verdict }}", "rightValue": "malicious", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}},
            {"outputKey": "unknown", "renameOutput": True, "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"}, "conditions": [{"id": "unknown", "leftValue": "={{ $json.body.verdict }}", "rightValue": "unknown", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}}
        ]},
        "options": {"fallbackOutput": "extra"},
    }),
    # -- branch stores (POST /ingest) -------------------------------------
    node("Store Safe", "n8n-nodes-base.httpRequest", 4.2, [2200, -220], {
        "method": "POST", "url": "= {{$env.BACKEND_URL}}/ingest",
        "sendBody": True, "specifyBody": "json",
        "jsonBody": "= {{ JSON.stringify({ message_id: $json.body.metadata.message_id, sender: $json.body.metadata.sender, content_type: $json.body.content_type, text: $json.body.extracted_text, source: $json.body.metadata.source, risk_score: $json.body.risk_score, risk_level: $json.body.risk_level, verdict: $json.body.verdict, quarantined: false, status: $json.body.status, explanation: $json.body.explanation }) }}",
        "options": {"timeout": 10000}, "onError": "continueRegularOutput",
    }),
    node("Store Suspicious", "n8n-nodes-base.httpRequest", 4.2, [2200, 0], {
        "method": "POST", "url": "= {{$env.BACKEND_URL}}/ingest",
        "sendBody": True, "specifyBody": "json",
        "jsonBody": "= {{ JSON.stringify({ message_id: $json.body.metadata.message_id, sender: $json.body.metadata.sender, content_type: $json.body.content_type, text: $json.body.extracted_text, source: $json.body.metadata.source, risk_score: $json.body.risk_score, risk_level: $json.body.risk_level, verdict: $json.body.verdict, quarantined: false, status: $json.body.status, explanation: $json.body.explanation }) }}",
        "options": {"timeout": 10000}, "onError": "continueRegularOutput",
    }),
    node("Store Malicious", "n8n-nodes-base.httpRequest", 4.2, [2200, 220], {
        "method": "POST", "url": "= {{$env.BACKEND_URL}}/ingest",
        "sendBody": True, "specifyBody": "json",
        "jsonBody": "= {{ JSON.stringify({ message_id: $json.body.metadata.message_id, sender: $json.body.metadata.sender, content_type: $json.body.content_type, text: $json.body.extracted_text, source: $json.body.metadata.source, risk_score: $json.body.risk_score, risk_level: $json.body.risk_level, verdict: $json.body.verdict, quarantined: true, status: $json.body.status, explanation: $json.body.explanation }) }}",
        "options": {"timeout": 10000}, "onError": "continueRegularOutput",
    }),
    node("Store Unknown", "n8n-nodes-base.httpRequest", 4.2, [2200, 440], {
        "method": "POST", "url": "= {{$env.BACKEND_URL}}/ingest",
        "sendBody": True, "specifyBody": "json",
        "jsonBody": "= {{ JSON.stringify({ message_id: $json.body.metadata.message_id, sender: $json.body.metadata.sender, content_type: $json.body.content_type, text: $json.body.extracted_text, source: $json.body.metadata.source, risk_score: $json.body.risk_score, risk_level: $json.body.risk_level, verdict: \"unknown\", quarantined: false, status: $json.body.status, explanation: $json.body.explanation }) }}",
        "options": {"timeout": 10000}, "onError": "continueRegularOutput",
    }),
    # Failed-analysis ingest: literal null score, fields come from the
    # "Analysis Failed" Set node (top level, no .body wrapper).
    node("Store Failed", "n8n-nodes-base.httpRequest", 4.2, [1980, 440], {
        "method": "POST", "url": "= {{$env.BACKEND_URL}}/ingest",
        "sendBody": True, "specifyBody": "json",
        "jsonBody": "= {{ JSON.stringify({ message_id: $json.message_id, sender: $json.sender, content_type: $json.content_type, text: '', source: $json.source, risk_score: null, risk_level: 'unknown', verdict: 'unknown', quarantined: false, status: 'failed', explanation: $json.reason }) }}",
        "options": {"timeout": 10000}, "onError": "continueRegularOutput",
    }),
    # -- branch notifications / responses ----------------------------------
    node("Prepare Warning", "n8n-nodes-base.set", 3.4, [2420, 0], {
        "assignments": {"assignments": [
            {"id": "a1", "name": "severity", "type": "string", "value": "warning"},
            {"id": "a2", "name": "message_id", "type": "string", "value": "={{ $('Route by Verdict').first().json.body.metadata.message_id }}"},
            {"id": "a3", "name": "risk_score", "type": "number", "value": "={{ $('Route by Verdict').first().json.body.risk_score }}"},
            {"id": "a4", "name": "risk_level", "type": "string", "value": "={{ $('Route by Verdict').first().json.body.risk_level }}"},
            {"id": "a5", "name": "verdict", "type": "string", "value": "suspicious"},
            {"id": "a6", "name": "action", "type": "string", "value": "user_review_required"},
            {"id": "a7", "name": "explanation", "type": "string", "value": "={{ $('Route by Verdict').first().json.body.explanation }}"},
        ]},
        "options": {},
    }),
    # Execute Workflow v1.1 wants workflowId as a resource-locator object,
    # and the Notify trigger accepts all data, so the prepared alert item
    # is passed through as-is (no workflowInputs).
    node("Warn User", "n8n-nodes-base.executeWorkflow", 1.1, [2640, 0], {
        "source": "database",
        "workflowId": {"__rl": True, "value": "", "mode": "id", "cachedResultName": ""},
    }, notes="After importing, point this node at the 'WhatsApp Guardian — Notify' sub-workflow (its id is assigned by n8n on import)."),
    node("Prepare Alert", "n8n-nodes-base.set", 3.4, [2420, 220], {
        "assignments": {"assignments": [
            {"id": "a1", "name": "severity", "type": "string", "value": "critical"},
            {"id": "a2", "name": "message_id", "type": "string", "value": "={{ $('Route by Verdict').first().json.body.metadata.message_id }}"},
            {"id": "a3", "name": "risk_score", "type": "number", "value": "={{ $('Route by Verdict').first().json.body.risk_score }}"},
            {"id": "a4", "name": "risk_level", "type": "string", "value": "={{ $('Route by Verdict').first().json.body.risk_level }}"},
            {"id": "a5", "name": "verdict", "type": "string", "value": "malicious"},
            {"id": "a6", "name": "action", "type": "string", "value": "quarantined"},
            {"id": "a7", "name": "explanation", "type": "string", "value": "={{ $('Route by Verdict').first().json.body.explanation }}"},
        ]},
        "options": {},
    }),
    node("Alert Critical", "n8n-nodes-base.executeWorkflow", 1.1, [2640, 220], {
        "source": "database",
        "workflowId": {"__rl": True, "value": "", "mode": "id", "cachedResultName": ""},
    }, notes="After importing, point this node at the 'WhatsApp Guardian — Notify' sub-workflow (its id is assigned by n8n on import)."),
    node("Prepare Review", "n8n-nodes-base.set", 3.4, [2420, 440], {
        "assignments": {"assignments": [
            {"id": "a1", "name": "severity", "type": "string", "value": "high"},
            {"id": "a2", "name": "message_id", "type": "string", "value": "={{ $('Analysis Failed').first().json.message_id }}"},
            {"id": "a3", "name": "risk_score", "type": "number", "value": 0},
            {"id": "a4", "name": "risk_level", "type": "string", "value": "unknown"},
            {"id": "a5", "name": "verdict", "type": "string", "value": "unknown"},
            {"id": "a6", "name": "action", "type": "string", "value": "manual_review"},
            {"id": "a7", "name": "explanation", "type": "string", "value": "={{ $('Analysis Failed').first().json.reason }}"},
        ]},
        "options": {},
    }),
    node("Manual Review", "n8n-nodes-base.executeWorkflow", 1.1, [2640, 440], {
        "source": "database",
        "workflowId": {"__rl": True, "value": "", "mode": "id", "cachedResultName": ""},
    }, notes="After importing, point this node at the 'WhatsApp Guardian — Notify' sub-workflow (its id is assigned by n8n on import)."),
    node("Respond Safe", "n8n-nodes-base.respondToWebhook", 1.4, [2860, -220], {
        "respondWith": "json",
        "responseBody": "= {{ JSON.stringify({ status: 'ok', verdict: 'safe', action: 'allowed' }) }}",
        "responseCode": 200, "options": {},
    }),
    node("Respond Suspicious", "n8n-nodes-base.respondToWebhook", 1.4, [2860, 0], {
        "respondWith": "json",
        "responseBody": "= {{ JSON.stringify({ status: 'warning', verdict: 'suspicious', action: 'user_review_required' }) }}",
        "responseCode": 202, "options": {},
    }),
    node("Respond Malicious", "n8n-nodes-base.respondToWebhook", 1.4, [2860, 220], {
        "respondWith": "json",
        "responseBody": "= {{ JSON.stringify({ status: 'quarantined', verdict: 'malicious', action: 'blocked' }) }}",
        "responseCode": 200, "options": {},
    }),
    node("Respond Unknown", "n8n-nodes-base.respondToWebhook", 1.4, [2860, 440], {
        "respondWith": "json",
        "responseBody": "= {{ JSON.stringify({ status: 'manual_review', verdict: 'unknown', action: 'manual_review' }) }}",
        "responseCode": 202, "options": {},
    }),
]

connections = {
    "Webhook": {"main": [conn("Validate Payload")]},
    "Validate Payload": {"main": [conn("Is Valid")]},
    "Is Valid": {"main": [conn("Dedup Check"), conn("Invalid Response")]},
    "Invalid Response": {"main": [conn("Respond Invalid")]},
    "Dedup Check": {"main": [conn("Is Duplicate")]},
    "Is Duplicate": {"main": [conn("Duplicate Response"), conn("Identify Type")]},
    "Duplicate Response": {"main": [conn("Respond Duplicate")]},
    "Identify Type": {"main": [conn("Extract Content")]},
    "Extract Content": {"main": [conn("Analyse Message")]},
    "Analyse Message": {"main": [conn("Analysis OK")]},
    "Analysis OK": {"main": [conn("Route by Verdict"), conn("Analysis Failed")]},
    "Analysis Failed": {"main": [conn("Store Failed")]},
    "Store Failed": {"main": [conn("Prepare Review")]},
    "Route by Verdict": {"main": [
        conn("Store Safe"), conn("Store Suspicious"), conn("Store Malicious"),
        conn("Store Unknown"), conn("Store Unknown")]},
    "Store Safe": {"main": [conn("Respond Safe")]},
    "Store Suspicious": {"main": [conn("Prepare Warning")]},
    "Prepare Warning": {"main": [conn("Warn User")]},
    "Warn User": {"main": [conn("Respond Suspicious")]},
    "Store Malicious": {"main": [conn("Prepare Alert")]},
    "Prepare Alert": {"main": [conn("Alert Critical")]},
    "Alert Critical": {"main": [conn("Respond Malicious")]},
    "Store Unknown": {"main": [conn("Respond Unknown")]},
    "Prepare Review": {"main": [conn("Manual Review")]},
    "Manual Review": {"main": [conn("Respond Unknown")]},
}

main_wf = {
    "name": "WhatsApp Guardian — Main",
    "nodes": nodes,
    "connections": connections,
    "active": False,
    "settings": {"executionOrder": "v1", "timezone": "Africa/Cairo",
                 "saveDataErrorExecution": "all", "saveDataSuccessExecution": "all"},
    "pinData": {},
}

# ---------------------------------------------------------------- sub-workflow
# Phase 4: the sub-workflow no longer just logs. It sends the alert to
# the backend (POST /alerts), which owns Telegram delivery and records
# whether it really went out. If the backend is down or Telegram is
# not configured, the alert is still recorded as log-only — the main
# workflow never fails because of a notification.
sub_nodes = [
    node("Execute Workflow Trigger", "n8n-nodes-base.executeWorkflowTrigger", 1, [0, 0], {}),
    node("Build Alert", "n8n-nodes-base.code", 2, [220, 0], {
        "jsCode": (
            "const i = $input.first().json;\n"
            "return [{ json: {\n"
            "  severity: i.severity || 'info',\n"
            "  message_id: i.message_id || '',\n"
            "  risk_score: i.risk_score ?? null,\n"
            "  risk_level: i.risk_level || 'unknown',\n"
            "  verdict: i.verdict || 'unknown',\n"
            "  action: i.action || '',\n"
            "  explanation: i.explanation || '',\n"
            "} }];"
        ),
    }),
    node("Send Alert", "n8n-nodes-base.httpRequest", 4.2, [440, 0], {
        "method": "POST", "url": "= {{$env.BACKEND_URL}}/alerts",
        "sendBody": True, "specifyBody": "json",
        "jsonBody": "= {{ JSON.stringify({ message_id: $json.message_id, severity: $json.severity, risk_score: $json.risk_score, risk_level: $json.risk_level, verdict: $json.verdict, action: $json.action, explanation: $json.explanation }) }}",
        "options": {"timeout": 10000, "response": {"response": {"responseFormat": "json"}}},
        "onError": "continueRegularOutput",
        "retryOnFail": True, "maxTries": 2, "waitBetweenTries": 1000,
    }, notes="Calls the backend, which owns Telegram delivery. Requires $env.BACKEND_URL (see docs/N8N.md)."),
    node("Record Result", "n8n-nodes-base.code", 2, [660, 0], {
        "jsCode": (
            "const alert = $('Build Alert').first().json;\n"
            "const out = $input.first().json;\n"
            "let delivered = false, channel = 'log', error = null;\n"
            "if (out && out.body && typeof out.body === 'object') {\n"
            "  delivered = out.body.delivered === true;\n"
            "  channel = out.body.channel || 'log';\n"
            "  error = out.body.error || null;\n"
            "} else if (out && out.error) {\n"
            "  error = String(out.error);\n"
            "} else {\n"
            "  error = 'backend /alerts call failed';\n"
            "}\n"
            "return [{ json: {\n"
            "  severity: alert.severity,\n"
            "  message_id: alert.message_id,\n"
            "  risk_score: alert.risk_score,\n"
            "  risk_level: alert.risk_level,\n"
            "  verdict: alert.verdict,\n"
            "  action: alert.action,\n"
            "  explanation: alert.explanation,\n"
            "  channel, delivered, error,\n"
            "  created_at: new Date().toISOString(),\n"
            "} }];"
        ),
    }),
]

sub_wf = {
    "name": "WhatsApp Guardian — Notify",
    "nodes": sub_nodes,
    "connections": {
        "Execute Workflow Trigger": {"main": [conn("Build Alert")]},
        "Build Alert": {"main": [conn("Send Alert")]},
        "Send Alert": {"main": [conn("Record Result")]},
    },
    "active": False,
    "settings": {"executionOrder": "v1", "timezone": "Africa/Cairo"},
    "pinData": {},
}

import os
os.makedirs(OUT, exist_ok=True)
with open(f"{OUT}/whatsapp-guardian-main.json", "w") as f:
    json.dump(main_wf, f, indent=2, ensure_ascii=False)
with open(f"{OUT}/sub-notify.json", "w") as f:
    json.dump(sub_wf, f, indent=2, ensure_ascii=False)
print("main nodes:", len(nodes), "| sub nodes:", len(sub_nodes))
