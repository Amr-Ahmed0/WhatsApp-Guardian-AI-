# Training data — Phase 2

## sms_spam_collection.tsv (5,574 messages)

Public dataset: UCI SMS Spam Collection
(https://archive.ics.uci.edu/dataset/228/sms+spam+collection).
Format: `label<TAB>text`, labels `ham` (4,827) / `spam` (747).
Used to train the text classifier. English only — the ML text
model does not cover Arabic; Arabic messages rely on the Phase 1
rule indicators and the risk engine.

## urls.csv (240 rows, balanced)

Curated in this repo, NOT a public dataset. 120 safe URLs (well-known
domains, normal paths) and 120 phishing-pattern URLs (IP hosts,
shorteners, login/verify domains, `@` trick, punycode, suspicious
TLDs, long URLs). It was generated from the Phase 1 indicator
patterns, so its 1.00 test accuracy reflects how distinct those
patterns are — not real-world phishing detection performance.
Do not cite it as a real-world result.
