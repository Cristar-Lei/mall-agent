from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import yaml
from pydantic import BaseModel, Field

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPOSITORY_ROOT / "config" / "config.yaml"


class MySQLConfig(BaseModel):
    host: str
    port: int = Field(ge=1, le=65535)
    database: str
    user: str
    password: str
    root_password: str


class Settings(BaseModel):
    app_env: str = "development"
    log_level: str = "INFO"
    service_name: str = "mall-service"
    version: str = "0.1.0"
    database_url: str = (
        "mysql+pymysql://mall:mall_dev_password@127.0.0.1:3306/"
        "my_mall?charset=utf8mb4"
    )
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    @property
    def database_dialect(self) -> str:
        return self.database_url.split(":", maxsplit=1)[0].replace("+pymysql", "")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


def load_settings(config_path: str | Path | None = None) -> Settings:
    path = Path(config_path).expanduser() if config_path else DEFAULT_CONFIG_PATH
    if not path.is_absolute():
        path = (REPOSITORY_ROOT / path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Mall YAML configuration not found: {path}")

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    mall_config = raw.get("mall")
    if not isinstance(mall_config, dict):
        raise ValueError("YAML configuration must contain a 'mall' mapping")
    mysql_config = MySQLConfig.model_validate(raw.get("mysql") or {})
    settings = Settings.model_validate(mall_config)
    settings.database_url = (
        f"mysql+pymysql://{quote(mysql_config.user, safe='')}:"
        f"{quote(mysql_config.password, safe='')}@{mysql_config.host}:"
        f"{mysql_config.port}/{quote(mysql_config.database, safe='')}?charset=utf8mb4"
    )
    return settings


@lru_cache
def get_settings() -> Settings:
    return load_settings()
