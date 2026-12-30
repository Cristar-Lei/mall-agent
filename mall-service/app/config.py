from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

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


@lru_cache
def get_settings() -> Settings:
    return Settings()

