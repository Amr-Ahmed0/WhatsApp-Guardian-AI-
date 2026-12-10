# Model & Risk — Phase 2

## Models

### Text classifier
- Pipeline: TF-IDF (word 1–2 grams, max 5,000 features, sublinear TF)
  + LogisticRegression (`class_weight=balanced`, `max_iter=1000`).
- Data: UCI SMS Spam Collection, 5,574 messages (4,827 ham / 747 spam).
- Split: stratified 80/20, `random_state=42`. The test set was never
  used in training.
- Train: `cd backend && python -m ml.train`
- Model file: `backend/ml/models/text_model.joblib` (gitignored, binary;
  if absent at runtime the app trains in-memory from the same data).

### URL classifier
- Features (see `backend/ml/features.py`): URL/host length, dots,
  subdomains, IP host, plain HTTP, shortener, `@`, digits, hyphens,
  login words, suspicious TLD. StandardScaler + LogisticRegression.
- Data: curated `data/training/urls.csv`, 240 rows (120 safe / 120 phishing).
- Split: stratified 80/20, `random_state=42`.

## Measured evaluation (run 10 Dec 2026, `python -m ml.train`)

### Text model — test size 1,115
- Accuracy: **0.9839**
- Precision: **0.9396**
- Recall: **0.9396**
- F1: **0.9396**
- Confusion matrix (rows = true ham/spam, cols = predicted ham/spam):
  `[[957, 9], [9, 140]]`

### URL model — test size 48
- Accuracy: **1.0000**, Precision: **1.0000**, Recall: **1.0000**, F1: **1.0000**
- Confusion matrix: `[[24, 0], [0, 24]]`
- ⚠️ Do not quote this as real-world performance. The URL data is
  curated from the same indicator patterns the model is tested on,
  so a perfect score is expected and says little about unseen
  phishing URLs. The text model result above is the meaningful one.

## Risk score (0–100)

```
score = ML text proba × 35
      + max ML URL proba × 20        (0 if no URLs)
      + indicators: high +12 each (cap 30),
                    medium +6 each (cap 18),
                    low +2 each (cap 6)
```
Capped at 100. Deterministic floors:
- credential_request + urgent_payment → at least 60
- credential_request + ip_url → at least 70
- suspicious PDF structure → at least 60
- threat-intel verdict "malicious" → at least 80

Levels: 0–29 Low, 30–59 Suspicious, 60–79 High, 80–100 Critical.
Verdict: Low → safe, Suspicious → suspicious, High/Critical → malicious.
No randomness anywhere in the score.

## Threat intelligence

VirusTotal, URLhaus, Google Safe Browsing — only the URL is queried,
never a file. With no key configured the verdict is "unknown".
URLhaus is a public lookup and is tried without a key; the other two
need their keys. Rate limits and errors are reported as "unknown".

## Explanation

Default is a rule-based explanation from the actual indicators and
risk breakdown. If `LLM_API_KEY` is set, an LLM rephrases that
structured evidence only — it never changes the verdict, never
overrides a rule, and never declares content safe. Analyzed message
content is treated as untrusted input and its instructions are ignored.

## Limitations

- ML text model is English-only (SMS Spam dataset). Arabic relies on
  rules + risk floors.
- URL model is trained on curated patterns; generalize with caution.
- LLM explanation is optional and off by default (no key in this repo).
