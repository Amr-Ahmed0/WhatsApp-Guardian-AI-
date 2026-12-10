"""ML inference — loads saved models, or trains in-memory if absent.

Models are .joblib files produced by `python -m ml.train`. They are
gitignored (binary), so a fresh checkout trains in-memory from the
same data files instead of failing or faking a prediction. If the
data files are also absent, predictions return None honestly.
"""

from pathlib import Path

_cache: dict = {}


def _models_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "ml" / "models"


def _load_or_train(kind: str):
    if kind in _cache:
        return _cache[kind]
    import joblib

    path = _models_dir() / f"{kind}_model.joblib"
    model = None
    if path.exists():
        try:
            model = joblib.load(path)
        except Exception:
            model = None
    if model is None:
        try:
            import sys

            backend = Path(__file__).resolve().parent.parent
            if str(backend) not in sys.path:
                sys.path.insert(0, str(backend))
            from ml.train import train_text, train_url

            model, _metrics = train_text() if kind == "text" else train_url()
        except Exception:
            model = None
    _cache[kind] = model
    return model


def predict_text(text: str) -> dict | None:
    """Return {"label": "spam"|"ham", "proba_spam": float} or None."""
    if not text or not text.strip():
        return None
    model = _load_or_train("text")
    if model is None:
        return None
    try:
        proba = float(model.predict_proba([text])[0][1])
        return {"label": "spam" if proba >= 0.5 else "ham", "proba_spam": round(proba, 4)}
    except Exception:
        return None


def predict_url(url: str) -> dict | None:
    """Return {"label": "phishing"|"safe", "proba_phishing": float} or None."""
    if not url:
        return None
    model = _load_or_train("url")
    if model is None:
        return None
    try:
        import sys

        backend = Path(__file__).resolve().parent.parent
        if str(backend) not in sys.path:
            sys.path.insert(0, str(backend))
        from ml.features import url_features

        proba = float(model.predict_proba([url_features(url)])[0][1])
        return {"label": "phishing" if proba >= 0.5 else "safe", "proba_phishing": round(proba, 4)}
    except Exception:
        return None


def model_info() -> dict:
    return {
        "text_model": "loaded" if _load_or_train("text") is not None else "unavailable",
        "url_model": "loaded" if _load_or_train("url") is not None else "unavailable",
    }
