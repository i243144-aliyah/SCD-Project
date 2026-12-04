"""Environment settings for shared clients and services."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, PositiveFloat, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    database_url: SecretStr | None = None
    redis_url: SecretStr | None = None
    store_verdict_ttl: Annotated[int, Field(ge=1, le=2_147_483_647)] = 86400
    store_retrieval_ttl: Annotated[int, Field(ge=1, le=2_147_483_647)] = 3600
    jwt_secret: SecretStr | None = None
    llm_provider: Literal["ollama", "openai_compat", "replay"] = "replay"
    ollama_base_url: str | None = None
    llm_model_agent: str = "qwen2.5:3b-instruct"
    llm_model_large: str = "qwen2.5:7b-instruct"
    llm_record_dir: Path | None = None
    api_base_url: str | None = None
    store_url: str | None = None
    orchestrator_url: str | None = None
    tools_url: str | None = None
    kb_url: str | None = None
    analyst_url: str | None = None
    ideation_url: str | None = None
    validators_url: str | None = None
    scorer_url: str | None = None
    verdict_url: str | None = None
    verdict_config_path: Path | None = None
    critic_url: str | None = None
    input_guard_enabled: bool = False
    agentops_url: str | None = None
    scouts_url: str | None = None
    github_token: SecretStr | None = None
    reddit_client_id: str | None = None
    reddit_client_secret: SecretStr | None = None
    producthunt_token: SecretStr | None = None
    http_user_agent: str | None = None
    tools_max_pages: Annotated[int, Field(ge=1)] = 40
    scout_data_dir: Path = Path("/data/raw")
    scout_max_pages: Annotated[int, Field(ge=1, le=40)] = 12
    scout_failure_threshold: Annotated[int, Field(ge=1, le=20)] = 3
    scout_circuit_cooldown_s: Annotated[int, Field(ge=1)] = 900
    git_sha: str = "unknown"
    cors_allowed_origins: str = ""

    llm_timeout_seconds: PositiveFloat = 180
    llm_replay_mode: Literal["record", "replay"] = "replay"
    llm_record_provider: Literal["ollama", "openai_compat"] = "ollama"
    openai_compat_base_url: str | None = None
    openai_compat_api_key: SecretStr | None = None
    llm_pricing_path: Path = Path("config/pricing.yaml")


def load_settings() -> Settings:
    return Settings()
