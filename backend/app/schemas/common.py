from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    app_name: str
    app_version: str
    database: str
    uptime_seconds: float = 0.0
    data_bytes: int = 0
