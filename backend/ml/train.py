"""Train Phase 2 classifiers and report real evaluation metrics.

Text model: UCI SMS Spam Collection (public, 5,574 messages:
4,827 ham / 747 spam), TF-IDF (1-2 grams) + LogisticRegression.
URL model: curated URLs in data/training/urls.csv (240 rows,
120 safe / 120 phishing, generated from the Phase 1 indicator
patterns — documented as curated, not a public dataset).

Both use a stratified 80/20 train/test split (random_state=42).
The test set is never used in training. Metrics are written to
backend/ml/models/*_metrics.json — report those numbers, not
estimates.

Usage: python -m ml.train   (from backend/)
Models are saved as .joblib and are gitignored; if they are absent
at runtime the app trains them in-memory from the same data files.
"""

import csv
import json
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.features import url_features

BASE = Path(__file__).resolve().parent.parent  # backend/
DATA = BASE.parent / "data" / "training"
MODELS = Path(__file__).resolve().parent / "models"


def _metrics(y_true, y_pred):
    cm = confusion_matrix(y_true, y_pred).tolist()
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "confusion_matrix": cm,
        "test_size": len(y_true),
    }


def train_text():
    texts, labels = [], []
    with open(DATA / "sms_spam_collection.tsv", encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) != 2:
                continue
            label, text = parts
            if text.strip():
                texts.append(text.strip())
                labels.append(1 if label == "spam" else 0)
    x_train, x_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.2, random_state=42, stratify=labels)
    model = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=5000, sublinear_tf=True)),
        ("clf", LogisticRegression(max_iter=1000, class_weight="balanced")),
    ])
    model.fit(x_train, y_train)
    metrics = _metrics(y_test, model.predict(x_test))
    metrics["train_size"] = len(x_train)
    metrics["dataset"] = "UCI SMS Spam Collection (5574 messages)"
    return model, metrics


def train_url():
    urls, labels = [], []
    with open(DATA / "urls.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            urls.append(row["url"])
            labels.append(1 if row["label"] == "phishing" else 0)
    X = [url_features(u) for u in urls]
    x_train, x_test, y_train, y_test = train_test_split(
        X, labels, test_size=0.2, random_state=42, stratify=labels)
    model = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(max_iter=1000, class_weight="balanced")),
    ])
    model.fit(x_train, y_train)
    metrics = _metrics(y_test, model.predict(x_test))
    metrics["train_size"] = len(x_train)
    metrics["dataset"] = "Curated URLs in data/training/urls.csv (240 rows)"
    return model, metrics


def main():
    import joblib

    MODELS.mkdir(parents=True, exist_ok=True)
    text_model, text_metrics = train_text()
    joblib.dump(text_model, MODELS / "text_model.joblib")
    (MODELS / "text_metrics.json").write_text(json.dumps(text_metrics, indent=2))
    print("TEXT", json.dumps(text_metrics))

    url_model, url_metrics = train_url()
    joblib.dump(url_model, MODELS / "url_model.joblib")
    (MODELS / "url_metrics.json").write_text(json.dumps(url_metrics, indent=2))
    print("URL", json.dumps(url_metrics))


if __name__ == "__main__":
    main()
