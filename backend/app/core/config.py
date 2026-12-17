from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str = "sqlite:///./cinevora.db"
    allowed_origins: str = "http://localhost:3000"
    media_allowed_hosts: str = "upload.wikimedia.org"
    ffprobe_path: str = "ffprobe"
    media_storage_dir: str = "media/verified"
    media_review_enabled: bool = False
    media_check_interval_seconds: int = 86400
    media_worker_poll_seconds: int = 30
    cookie_secure: bool = False
    frontend_url: str = "http://localhost:3000"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
