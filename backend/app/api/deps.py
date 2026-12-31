from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core import ratelimit
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.dataset import Dataset
from app.models.pipeline import Pipeline
from app.models.pipeline_run import PipelineRun
from app.models.user import User
from app.services import auth as auth_service

SESSION_COOKIE = "pl_session"


def check_rate_limit(scope: str, key: str, limit: int, window_seconds: float) -> None:
    """Raise 429 when ``key`` exceeds ``limit`` hits within ``window_seconds``."""
    if limit <= 0:
        return
    retry = ratelimit.limiter.retry_after(f"{scope}:{key}", limit, window_seconds)
    if retry is not None:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Try again later.",
            headers={"Retry-After": str(int(retry) + 1)},
        )


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    user = auth_service.get_user_for_token(db, request.cookies.get(SESSION_COOKIE), settings)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return user


def _owned_or_404(resource, owner_id: str, label: str):
    if resource is None or resource.owner_id != owner_id:
        raise HTTPException(status_code=404, detail=f"{label} not found.")
    return resource


def require_dataset_access(
    dataset_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dataset:
    return _owned_or_404(db.get(Dataset, dataset_id), user.id, "Dataset")


def require_pipeline_access(
    pipeline_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Pipeline:
    return _owned_or_404(db.get(Pipeline, pipeline_id), user.id, "Pipeline")


def require_run_access(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PipelineRun:
    return _owned_or_404(db.get(PipelineRun, run_id), user.id, "Run")
