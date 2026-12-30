from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

SERVICE_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = SERVICE_ROOT.parent
DEFAULT_CONFIG_PATH = SERVICE_ROOT / "config" / "agent.yaml"
ENV_PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


class ServiceConfig(BaseModel):
    name: str = "agent-service"
    version: str = "0.2.0"
    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"


class AgentIdentityConfig(BaseModel):
    name: str = "智选 Agent"
    instructions_file: str = "prompts/shopping_agent.md"


class ModelConfig(BaseModel):
    provider: str = "deepseek"
    name: str = "deepseek-chat"
    base_url: str = "https://api.deepseek.com"
    api_key: str | None = None
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_tokens: int = Field(default=1200, ge=64, le=32768)
    timeout_seconds: float = Field(default=45, gt=0, le=300)


class RuntimeConfig(BaseModel):
    mall_service_url: str = "http://127.0.0.1:8002"
    mall_timeout_seconds: float = Field(default=12, gt=0, le=120)
    history_db_path: str = "data/conversations.sqlite3"
    max_history_items: int = Field(default=64, ge=4, le=500)
    max_turns: int = Field(default=8, ge=1, le=30)


class Settings(BaseModel):
    service: ServiceConfig = Field(default_factory=ServiceConfig)
    agent: AgentIdentityConfig = Field(default_factory=AgentIdentityConfig)
    model: ModelConfig = Field(default_factory=ModelConfig)
    runtime: RuntimeConfig = Field(default_factory=RuntimeConfig)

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

    def resolve_history_db_path(self) -> Path | str:
        value = self.runtime.history_db_path.strip()
        if value == ":memory:":
            return value
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = SERVICE_ROOT / path
        return path

    def resolve_prompt_path(self) -> Path:
        path = Path(self.agent.instructions_file).expanduser()
        if not path.is_absolute():
            path = SERVICE_ROOT / path
        path = path.resolve()
        if path.suffix.lower() != ".md":
            raise ValueError("Agent instructions_file must reference a Markdown (.md) file")
        return path


def _load_env_files() -> None:
    # Local runs and tests may start from either the repository root or the
    # service directory. Existing process variables always win.
    for candidate in (REPOSITORY_ROOT / ".env", SERVICE_ROOT / ".env"):
        if candidate.is_file():
            load_dotenv(candidate, override=False)


def _expand_environment(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _expand_environment(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_expand_environment(item) for item in value]
    if not isinstance(value, str):
        return value

    def replace(match: re.Match[str]) -> str:
        name, default = match.group(1), match.group(2)
        return os.environ.get(name, default or "")

    return ENV_PLACEHOLDER.sub(replace, value)


def _apply_runtime_overrides(settings: Settings) -> Settings:
    service_env = os.environ.get("APP_ENV")
    log_level = os.environ.get("LOG_LEVEL")
    cors_origins = os.environ.get("CORS_ORIGINS")
    mall_service_url = os.environ.get("MALL_SERVICE_URL")
    history_db_path = os.environ.get("AGENT_HISTORY_DB_PATH")
    api_key = os.environ.get("DEEPSEEK_API_KEY")

    if service_env:
        settings.service.app_env = service_env
    if log_level:
        settings.service.log_level = log_level
    if cors_origins:
        settings.service.cors_origins = cors_origins
    if mall_service_url:
        settings.runtime.mall_service_url = mall_service_url
    if history_db_path:
        settings.runtime.history_db_path = history_db_path
    if api_key:
        settings.model.api_key = api_key
    return settings


def load_settings(config_path: str | Path | None = None) -> Settings:
    _load_env_files()
    configured_path = config_path or os.environ.get("AGENT_CONFIG_FILE")
    path = Path(configured_path).expanduser() if configured_path else DEFAULT_CONFIG_PATH
    if not path.is_absolute():
        path = (SERVICE_ROOT / path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Agent YAML configuration not found: {path}")

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    settings = Settings.model_validate(_expand_environment(raw))
    return _apply_runtime_overrides(settings)


@lru_cache
def get_settings() -> Settings:
    return load_settings()

