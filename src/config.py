from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # API Keys
    finnhub_api_key: str = ""
    fred_api_key: str = ""
    eia_api_key: str = ""

    # Server
    database_url: str = "sqlite+aiosqlite:///./finance_tracker.db"
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "info"

    # Scheduler
    snapshot_cron: str = "0 30 6 * * 1-5"
    timezone: str = "America/New_York"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
