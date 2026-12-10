"""Application settings.

All values come from the environment (see .env.example). Missing
optional keys are handled gracefully — the app never fakes a result
because a key is absent.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "whatsapp-guardian-ai"
    app_version: str = "0.1.0"
    # Local default is SQLite so Phase 0 works without Docker/PostgreSQL.
    # Docker Compose overrides this with PostgreSQL.
    database_url: str = "sqlite:///./guardian.db"

    # Phase 1 — analysis limits (all configurable, all enforced).
    max_file_size_mb: int = 10
    analysis_timeout_seconds: int = 30
    frame_interval_seconds: int = 5
    max_video_frames: int = 10
    temp_dir: str = "/tmp/guardian-uploads"

    # Optional, used in later phases only. Empty means "not configured".
    n8n_webhook_url: str = ""
    virustotal_api_key: str = ""
    urlhaus_api_key: str = ""
    google_safe_browsing_api_key: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = ""


settings = Settings()
