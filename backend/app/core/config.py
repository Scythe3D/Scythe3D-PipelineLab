from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _read_env_file() -> dict[str, str]:
    env_path = Path(".env")
    if not env_path.exists():
        return {}
    values: dict[str, str] = {}
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PIPELINELAB_", env_file=".env", extra="ignore")

    app_name: str = "PipelineLab API"
    app_version: str = "0.1.0"
    backend_host: str = "127.0.0.1"
    backend_port: int = 8010
    database_url: str = "sqlite:///./pipelinelab.db"
    data_directory: str = "./data"
    frontend_dist: Path = Path(__file__).resolve().parents[3] / "frontend" / "dist"
    max_upload_size_bytes: int = 50 * 1024 * 1024
    max_dataset_rows: int = 100_000
    max_dataset_columns: int = 500
    max_preview_rows: int = 100
    run_timeout_seconds: int = 300
    max_artifact_bytes: int = 50 * 1024 * 1024
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    log_level: str = "INFO"
    cookie_secure: bool = False
    session_ttl_days: int = 30
    # Storage quotas (0 disables the corresponding limit)
    max_datasets_per_user: int = 25
    max_user_storage_bytes: int = 500 * 1024 * 1024
    max_total_storage_bytes: int = 4 * 1024 * 1024 * 1024
    max_runs_per_user: int = 100
    max_queued_runs: int = 3
    run_retention_days: int = 90
    tmp_max_age_hours: float = 24.0
    # Rate limits (0 disables)
    upload_rate_limit_per_hour: int = 60
    run_rate_limit_per_hour: int = 30
    auth_rate_limit: int = 10
    auth_rate_window_seconds: int = 300

    @property
    def resolved_data_directory(self) -> Path:
        return Path(self.data_directory).expanduser().resolve()

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings(**_read_env_file())
