from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str = "sqlite:///./cinevora.db"
    allowed_origins: str = "http://localhost:3000"
    media_allowed_hosts: str = "upload.wikimedia.org"
    ffprobe_path: str = "ffprobe"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
