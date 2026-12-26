"""Application configuration loaded from environment variables."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime settings for the Twiggy Genie backend."""

    app_name: str = "Twiggy Genie API"
    app_version: str = "0.1.0"
    environment: str = "development"

    # Default to local SQLite; override with postgresql+psycopg://... in production.
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'twiggy_genie.db').as_posix()}"
    cors_origins: list[str] = ["http://localhost:5173"]

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24
    order_confirmation_ttl_minutes: int = 5
    order_simulator_step_seconds: float = 4.0
    mcp_server_url: str = "http://localhost:8001/mcp"
    dataset_dir: str = str(ROOT_DIR / "dataset")

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
