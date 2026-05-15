from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Always load `.env` from the `backend/` folder (not the process CWD).
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ENV_FILE = _BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "BA OS API"
    debug: bool = False

    # MySQL async DSN: mysql+aiomysql://user:pass@host:3306/dbname
    database_url: str = "mysql+aiomysql://root:@127.0.0.1:3306/ba_agent"

    # Chroma persistent store (RAG knowledge base); relative to CWD or absolute path
    chroma_persist_directory: str = "data/chroma"
    knowledge_collection: str = "ba_knowledge"
    # When false, retrieval uses the same curated corpus with lexical ranking (stable on all OS).
    chroma_enabled: bool = False
    # Chroma embeddings: `bag_hash` is portable (no ONNX). Use `onnx` only if onnxruntime works on your machine.
    chroma_embedding_backend: str = "bag_hash"
    chroma_embedding_dim: int = 384

    # Create tables on startup (disable in production if using migrations)
    database_init_on_startup: bool = True

    # If no users exist, create one so POST /projects works without prior registration.
    bootstrap_default_user: bool = True
    bootstrap_user_email: str = "dev@localhost"
    bootstrap_user_password: str = "devpassword123"

    # Local requirement uploads (MVP disk storage)
    upload_storage_dir: str = "data/uploads"
    max_upload_mb: int = 25

    redis_url: str = "redis://127.0.0.1:6379/0"
    celery_broker_url: str | None = None
    celery_result_backend: str | None = None

    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24

    # S3 / MinIO (Phase 2)
    s3_endpoint_url: str | None = None
    s3_bucket: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None

    # LLM keys (optional)
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    google_api_key: str | None = None
    openrouter_api_key: str | None = None
    langsmith_api_key: str | None = None
    langsmith_project: str | None = None

    # Groq (OpenAI-compatible chat at https://api.groq.com/openai/v1 )
    groq_api_key: str | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    # When false, Groq HTTP calls ignore HTTP_PROXY/HTTPS_PROXY/ALL_PROXY (fixes some Windows errno 11001 cases).
    groq_http_trust_env: bool = True
    # Override with GROQ_MODEL; default is a widely available Groq chat model
    groq_model: str = "llama-3.3-70b-versatile"
    # Optional: lighter model for Excel JSON extraction (often higher TPM; reduces back-to-back 70B load).
    # Example: llama-3.1-8b-instant
    groq_excel_model: str | None = None
    # Long-form SOW generation
    groq_sow_max_tokens: int = 8192
    # Retries when Groq returns 429 / TPM rate limits (waits for Retry-After or "try again in Ns").
    groq_rate_limit_max_retries: int = 8
    # Brief pause after the big SOW completion before the Excel extraction call (same-minute TPM relief).
    groq_post_sow_cooldown_seconds: float = 4.0

    # EU-style SOW / milestone Excel templates (relative to backend root)
    excel_template_dir: str = "data/excel_templates"
    sow_scope_template_filename: str = "eu_solar_platform_scope_template.xlsx"
    milestone_template_filename: str = "eu_solar_milestone_template.xlsx"


def get_settings() -> Settings:
    """Fresh load each call so `backend/.env` edits apply without restarting (dev-friendly)."""
    return Settings()
