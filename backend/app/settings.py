"""Environment settings (secrets, endpoints, model names) and YAML rule config (scoring, test flow).

Rule values that the client may change (penalties, thresholds, pass marks) live in config/*.yaml, never in code.
"""
import os
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
REPO_DIR = BASE_DIR.parent
CONFIG_DIR = BASE_DIR / "config"


# OpenAI models that were retired, and what to use instead.
RETIRED_OPENAI_MODELS = {"gpt-5-mini": "gpt-5.4-mini", "gpt-5-nano": "gpt-5.4-nano"}


class Settings(BaseSettings):
    # Repo-root .env first, backend/.env may override (both optional).
    model_config = SettingsConfigDict(env_file=(REPO_DIR / ".env", BASE_DIR / ".env"), extra="ignore")

    environment: str = "development"  # development | test | production
    app_url: str = "http://localhost:3000"
    secret_key: str = "dev-secret-change-me"
    cookie_secure: bool = False
    session_hours: int = 12
    app_timezone: str = "Australia/Sydney"  # business time zone: manual access ends at midnight here
    enrolment_invite_hours: int = 72  # "set your password" link for manually enrolled students
    demo_password: str = "demo-pass-2026"  # demo accounts from `python -m app.demo_data`; set your own on a server
    password_hash_iterations: int = 310_000
    cors_origins: str = ""  # extra origins allowed to POST (comma-separated); APP_URL is always allowed

    admin_email: str = ""
    admin_password: str = ""
    admin_first_name: str = "Admin"
    admin_last_name: str = "User"

    database_url: str = "postgresql+psycopg://ccl:ccl@localhost:5433/ccl"
    test_database_url: str = "postgresql+psycopg://ccl:ccl@localhost:5433/ccl_test"

    storage_backend: str = "s3"  # s3 | local | db (files in Postgres: hosts without a disk, e.g. Vercel)
    # Serverless hosts (Vercel): run migrations + seed when the app starts, and run queued jobs in short bursts
    # (POST /api/jobs/tick from the site, GET /api/cron/jobs from the scheduler) instead of a worker process.
    auto_migrate: bool = False
    jobs_tick_seconds: int = 30
    cron_secret: str = ""
    local_storage_dir: Path = BASE_DIR / "data" / "storage"
    s3_endpoint_url: str = ""
    s3_region: str = "ap-southeast-2"
    s3_bucket: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    media_download_max_mb: int = 50
    resource_max_mb: int = 50  # learning hub file uploads (ebooks, audio); see deploy/Caddyfile
    content_image_max_mb: int = 4  # course and resource cover images
    scratch_dir: Path = BASE_DIR / "data" / "tmp"

    stt_provider: str = "auto"  # groq | openai | assemblyai | mock | auto
    stt_backup_provider: str = "auto"  # tried when the main one fails: assemblyai | openai | groq | none | auto
    assemblyai_api_key: str = ""
    assemblyai_speech_model: str = ""  # empty = AssemblyAI's default for the language
    assemblyai_timeout_seconds: int = 180
    assemblyai_poll_seconds: float = 2.0
    groq_api_key: str = ""
    stt_model: str = "whisper-large-v3-turbo"
    stt_fallback_model: str = "whisper-large-v3"
    openai_stt_model: str = "whisper-1"  # the only OpenAI model that returns word timestamps
    openai_stt_fallback_model: str = ""

    evaluator_provider: str = "auto"  # gemini | anthropic | openai | mock | auto
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash-lite"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    openai_api_key: str = ""
    openai_model: str = "gpt-5.4-mini"

    @field_validator("openai_model")
    @classmethod
    def _replace_retired_openai_model(cls, v: str) -> str:
        """A server .env may still name a model OpenAI has since retired (calls then fail with 404)."""
        return RETIRED_OPENAI_MODELS.get(v.strip(), v.strip())

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_self_study: str = ""
    stripe_price_coaching: str = ""
    stripe_checkout_mode: str = "subscription"  # subscription | payment

    email_provider: str = "console"  # console | smtp | resend
    email_from: str = "Benchmark Education <no-reply@example.com>"
    email_reply_to: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = True
    resend_api_key: str = ""

    # Content protection
    signed_url_ttl_seconds: int = 300
    media_requests_per_minute: int = 120
    key_fetches_per_grant: int = 3

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def resolved_stt(self) -> str:
        if self.stt_provider != "auto":
            return self.stt_provider
        if self.groq_api_key:
            return "groq"
        if self.openai_api_key:
            return "openai"
        if self.assemblyai_api_key:
            return "assemblyai"
        return "mock"

    @property
    def resolved_stt_backup(self) -> str:
        """Backup speech-to-text when the main provider fails. "none" means no backup."""
        if self.resolved_stt == "mock":
            return "none"
        if self.stt_backup_provider != "auto":
            return self.stt_backup_provider
        if self.assemblyai_api_key and self.resolved_stt != "assemblyai":
            return "assemblyai"
        return "none"

    @property
    def resolved_evaluator(self) -> str:
        if self.evaluator_provider != "auto":
            return self.evaluator_provider
        if self.gemini_api_key:
            return "gemini"
        if self.anthropic_api_key:
            return "anthropic"
        if self.openai_api_key:
            return "openai"
        return "mock"


# Vercel: the code folder is read-only (only /tmp is writable) and a request body cannot exceed 4.5 MB.
SERVERLESS_SCRATCH_DIR = Path("/tmp/ccl-scratch")
SERVERLESS_MAX_UPLOAD_MB = 4


def apply_serverless_defaults(s: Settings, env: dict | None = None) -> None:
    """Values the operator set explicitly (env vars) always win."""
    env = os.environ if env is None else env
    if not env.get("VERCEL"):
        return
    if "scratch_dir" not in s.model_fields_set:
        s.scratch_dir = SERVERLESS_SCRATCH_DIR
    if "resource_max_mb" not in s.model_fields_set:
        s.resource_max_mb = min(s.resource_max_mb, SERVERLESS_MAX_UPLOAD_MB)
    if "content_image_max_mb" not in s.model_fields_set:
        s.content_image_max_mb = min(s.content_image_max_mb, SERVERLESS_MAX_UPLOAD_MB)


def _normalise_db_url(url: str) -> str:
    for prefix in ("postgres://", "postgresql://", "postgresql+psycopg2://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    apply_serverless_defaults(s)
    s.database_url = _normalise_db_url(s.database_url)
    s.test_database_url = _normalise_db_url(s.test_database_url)
    if s.is_production:
        if s.secret_key == "dev-secret-change-me" or len(s.secret_key) < 32:
            raise RuntimeError("SECRET_KEY must be set to a long random value in production")
        s.cookie_secure = True  # session cookies only over HTTPS
    return s


def _load_yaml(name: str) -> dict:
    return yaml.safe_load((CONFIG_DIR / name).read_text(encoding="utf-8"))


@lru_cache
def ccl_config() -> dict:
    """Test flow rules: segment timing, recording window, repeats, mock test shape."""
    return _load_yaml("ccl.yaml")


@lru_cache
def feedback_config() -> dict:
    """Wording of the per-criterion summaries on the results page."""
    return _load_yaml("feedback.yaml")


@lru_cache
def scoring_config() -> dict:
    """Scoring rules from docs/SCORING_BRIEF.md: penalties, thresholds, pass marks."""
    return _load_yaml("scoring.yaml")
