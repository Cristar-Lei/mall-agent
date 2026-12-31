from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

SERVICE_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPOSITORY_ROOT / "config" / "config.yaml"


class ServiceConfig(BaseModel):
    name: str = "agent-service"
    version: str = "0.2.0"
    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"


class AgentIdentityConfig(BaseModel):
    name: str = "恩静"
    instructions_file: str = "prompts/shopping_agent.md"
    welcome_instructions_file: str = "prompts/welcome_agent.md"


class ModelConfig(BaseModel):
    provider: str = "openai-compatible"
    name: str = ""
    base_url: str = ""
    api_key: str | None = None
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_tokens: int = Field(default=1200, ge=64, le=32768)
    timeout_seconds: float = Field(default=45, gt=0, le=300)


class RuntimeConfig(BaseModel):
    mall_service_url: str = "http://127.0.0.1:8002"
    mall_timeout_seconds: float = Field(default=12, gt=0, le=120)
    max_history_items: int = Field(default=64, ge=4, le=500)
    max_turns: int = Field(default=8, ge=1, le=30)


class SessionCacheConfig(BaseModel):
    redis_url: str = "redis://session-cache:6379/0"
    key_prefix: str = "my-mall:agent"
    timeout_seconds: float = Field(default=2, gt=0, le=30)
    welcome_ttl_seconds: int = Field(default=86400, ge=600, le=2592000)


class SessionArchiveConfig(BaseModel):
    mongodb_url: str = "mongodb://session-archive:27017"
    database: str = "my_mall_agent"
    timeout_seconds: float = Field(default=5, gt=0, le=30)
    replica_set_name: str = "rs0"
    legacy_sqlite_path: str = "/legacy-data/conversations.sqlite3"


class Settings(BaseModel):
    service: ServiceConfig = Field(default_factory=ServiceConfig)
    agent: AgentIdentityConfig = Field(default_factory=AgentIdentityConfig)
    model: ModelConfig = Field(default_factory=ModelConfig)
    runtime: RuntimeConfig = Field(default_factory=RuntimeConfig)
    session_cache: SessionCacheConfig = Field(default_factory=SessionCacheConfig)
    session_archive: SessionArchiveConfig = Field(
        default_factory=SessionArchiveConfig
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.service.cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def model_configured(self) -> bool:
        return bool(
            self.model.api_key
            and self.model.api_key.strip()
            and self.model.base_url.strip()
            and self.model.name.strip()
        )

    def resolve_prompt_path(self) -> Path:
        return self._resolve_markdown(self.agent.instructions_file)

    def resolve_legacy_sqlite_path(self) -> Path | None:
        value = self.session_archive.legacy_sqlite_path.strip()
        if not value:
            return None
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = SERVICE_ROOT / path
        return path.resolve()

    def resolve_welcome_prompt_path(self) -> Path:
        return self._resolve_markdown(self.agent.welcome_instructions_file)

    @staticmethod
    def _resolve_markdown(filename: str) -> Path:
        path = Path(filename).expanduser()
        if not path.is_absolute():
            path = SERVICE_ROOT / path
        path = path.resolve()
        if path.suffix.lower() != ".md":
            raise ValueError("Agent prompt files must reference Markdown (.md) files")
        return path


def load_settings(config_path: str | Path | None = None) -> Settings:
    path = Path(config_path).expanduser() if config_path else DEFAULT_CONFIG_PATH
    if not path.is_absolute():
        path = (REPOSITORY_ROOT / path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Agent YAML configuration not found: {path}")

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return Settings.model_validate(raw)


@lru_cache
def get_settings() -> Settings:
    return load_settings()

