from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import metrics
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.schemas.common import HealthResponse
from app.services.maintenance import storage_report

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> HealthResponse:
    db.execute(text("SELECT 1"))
    storage = storage_report(settings, db)
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        app_version=settings.app_version,
        database="ok",
        uptime_seconds=round(metrics.uptime_seconds(), 1),
        data_bytes=storage["data_bytes"],
    )


@router.get("/health/deep")
def health_deep(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> dict:
    checks: dict[str, str] = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
    storage = storage_report(settings, db)
    checks["storage"] = "ok"
    status = "ok" if all(value == "ok" for value in checks.values()) else "degraded"
    return {
        "status": status,
        "service": settings.app_name,
        "version": settings.app_version,
        "uptime_seconds": round(metrics.uptime_seconds(), 1),
        "checks": checks,
        "storage": storage,
    }


@router.get("/metrics", response_class=PlainTextResponse)
def prometheus_metrics(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> str:
    storage = storage_report(settings, db)
    gauges = {
        "pipelinelab_storage_data_bytes": float(storage["data_bytes"]),
        "pipelinelab_storage_runs_bytes": float(storage["runs_bytes"]),
        "pipelinelab_datasets_total": float(storage["datasets"]),
        "pipelinelab_runs_total": float(storage["runs"]),
        "pipelinelab_runs_active": float(storage["active_runs"]),
    }
    return metrics.render_prometheus(gauges)
