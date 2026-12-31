"""Application settings, read from environment variables or backend/.env."""
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AXIOM API"
    environment: str = "development"

    database_url: str = "postgresql+psycopg://axiom_flow:axiom_flow_local_dev@localhost:5433/axiom_flow"

    # Auth
    secret_key: str = "dev-only-secret-change-me-before-deploying"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    refresh_cookie_name: str = "axiom_refresh"
    cookie_secure: bool = False

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


    # Advance students and archive classrooms after their linked academic term closes.
    classroom_term_progression_enabled: bool = True
    classroom_term_progression_interval_hours: int = 24

    # --- Module 5: analysis policy -------------------------------------------
    # These are policy numbers, not code: the attendance rule, the pass mark and the
    # default target. The analysis service reads them on every run.
    attendance_floor_percent: float = 75.0
    pass_percent: float = 40.0
    default_target_percent: float = 80.0

    # The reproducible classroom score formula. Stored weights are normalized
    # over assessments that have marks for the student.
    classification_baseline_weight: float = Field(default=0.20, ge=0)
    classification_mid1_weight: float = Field(default=0.40, ge=0)
    classification_mid2_weight: float = Field(default=0.40, ge=0)
    critical_percent: float = Field(default=50.0, ge=0, le=100)
    critical_quantile: float = Field(default=0.25, ge=0, le=1)

    # --- Module 6: planning engine -------------------------------------------
    # "auto" uses the configured provider chain then falls back to rules.
    # "rules" never calls a model; "llm" requires a configured provider.
    plan_engine: str = "auto"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = ""
    # auto tries NVIDIA NIM, a generic OpenAI-compatible API, then any live local
    # Ollama / LM Studio models. Local model IDs are discovered at runtime.
    llm_provider: str = "auto"
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_api_key: str = "ollama"
    lm_studio_base_url: str = "http://localhost:1234/v1"
    lm_studio_api_key: str = "lm-studio"
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_api_key: str = ""
    nvidia_model: str = "qwen/qwen4-35b-a3b"
    # Comma-separated free NVIDIA NIM endpoints tried in order when the primary
    # NVIDIA model is unavailable or fails. Override in backend/.env if needed.
    nvidia_fallback_models: str = (
        "nvidia/nemotron-3.5-super-vl-120b-a12b,"
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning,"
        "nvidia/nemotron-3-ultra-550b-a55b"
    )
    nvidia_embedding_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_embedding_model: str = "nvidia/nemotron-3.5-embed-8b"
    llm_timeout_seconds: int = 30
    llm_max_tokens: int = 1200
    # Optional local-model tuning for low-RAM machines. Local Ollama/LM Studio
    # requests use the longer timeout unless a caller passes an explicit one.
    # Set LOCAL_LLM_MAX_TOKENS above 0 to cap completion tokens for local models.
    local_llm_timeout_seconds: int = Field(default=120, ge=5, le=600)
    local_llm_max_tokens: int = Field(default=0, ge=0, le=16000)

    # --- Phase 4 & 8: agent runtime and demo safety --------------------------
    # off | deterministic | llm | auto. Deterministic runs the tool loop offline.
    agent_mode: str = "auto"
    agent_max_steps: int = Field(default=8, ge=1, le=20)
    agent_max_tool_calls: int = Field(default=6, ge=1, le=16)
    agent_wall_time_seconds: int = Field(default=25, ge=5, le=120)
    agent_max_tokens: int = Field(default=2400, ge=200, le=16000)
    demo_mode: bool = False

    # --- Phase 5: Real RAG and embeddings ----------------------------------
    rag_chunk_tokens: int = Field(default=700, ge=100, le=2000)
    rag_chunk_overlap: int = Field(default=100, ge=0, le=500)
    rag_top_k: int = Field(default=5, ge=1, le=20)
    rag_use_pgvector: bool = False
    embedding_base_url: str = ""
    embedding_model: str = "text-embedding-3-small"
    embedding_provider: str = "auto"  # auto | nvidia | api | ollama | lmstudio
    embedding_dim: int = Field(default=384, ge=64, le=3072)

    # --- Phase 6: Email adapter and APScheduler jobs -----------------------
    # off | outbox | smtp. outbox writes JSON envelopes locally for offline demos.
    email_mode: str = "outbox"
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    smtp_from: str = "noreply@axiom.local"
    scheduler_enabled: bool = True
    scheduler_daily_rollover_hour: int = Field(default=1, ge=0, le=23)
    scheduler_weekly_report_hour: int = Field(default=8, ge=0, le=23)
    scheduler_digest_hour: int = Field(default=18, ge=0, le=23)

    # --- Phase 7: Rate limiting & logging ----------------------------------
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = Field(default=60, ge=1, le=2000)
    rate_limit_agent_per_minute: int = Field(default=60, ge=1, le=2000)
    log_level: str = "INFO"

    # --- Modules 7 and 8: targets, weekly study plans, daily tasks -----------
    # How much study time a week the planner may spend, and the shape of a
    # session. These are policy, not code: a department that runs six-day weeks
    # or 60-minute periods changes them here.
    weekly_study_minutes: int = 360
    session_minutes: int = 40
    study_days_per_week: int = 6  # Monday to Saturday; Sunday is the rest day
    max_minutes_per_day: int = 120
    target_gpa_scale: float = 10.0

    @field_validator("database_url")
    @classmethod
    def use_psycopg(cls, url: str) -> str:
        """Select psycopg 3 for provider URLs that omit the SQLAlchemy driver."""
        scheme, separator, rest = url.partition("://")
        if separator and scheme in {"postgres", "postgresql"}:
            return f"postgresql+psycopg://{rest}"
        return url

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def is_testing(self) -> bool:
        return self.environment.lower() in {"test", "testing"}

    @property
    def sessions_per_day(self) -> int:
        return max(1, self.max_minutes_per_day // self.session_minutes)


INSECURE_SECRET_KEYS = {
    "",
    "dev-only-secret-change-me-before-deploying",
    "dev-insecure-change-me-in-env",
    "change-me",
    "secret",
}


def validate_runtime_security(cfg: Settings) -> None:
    """Refuse production boot when SECRET_KEY is default/weak."""
    if cfg.is_production:
        key = (cfg.secret_key or "").strip()
        if key in INSECURE_SECRET_KEYS or len(key) < 24:
            raise RuntimeError(
                "Refusing to start in production with a default or short SECRET_KEY."
            )


@lru_cache
def _base_settings() -> Settings:
    return Settings()


def get_settings() -> Settings:
    base = _base_settings()
    from app.services import runtime_modes

    overrides = runtime_modes.current_overrides(base)
    if not overrides:
        return base
    return base.model_copy(update=overrides)


get_settings.cache_clear = _base_settings.cache_clear
get_settings.cache_info = _base_settings.cache_info
