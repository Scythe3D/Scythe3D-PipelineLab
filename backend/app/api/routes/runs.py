from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import check_rate_limit, get_current_user, require_pipeline_access, require_run_access
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.pipeline import Pipeline
from app.models.pipeline_run import PipelineRun
from app.models.user import User
from app.pipeline.schemas import PipelineGraph
from app.schemas.pipelines import ArtifactInfo, RunCreateRequest, RunDetail, RunListResponse, RunSummary
from app.services.runs import RunConflictError, RunNotFoundError, RunService, run_summary

router = APIRouter()


def _service(settings: Settings) -> RunService:
    return RunService(settings)


@router.post("/pipelines/{pipeline_id}/runs", response_model=RunSummary, status_code=202)
def create_run(
    pipeline_id: str,
    payload: RunCreateRequest,
    pipeline: Pipeline = Depends(require_pipeline_access),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    check_rate_limit("run", user.id, settings.run_rate_limit_per_hour, 3600)
    try:
        run = _service(settings).create_run(
            db, pipeline_id, target_node_id=payload.target_node_id, owner_id=user.id
        )
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RunConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return run_summary(run)


@router.get("/pipelines/{pipeline_id}/runs", response_model=RunListResponse)
def list_runs(
    pipeline_id: str,
    _pipeline: Pipeline = Depends(require_pipeline_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    service = _service(settings)
    return RunListResponse(runs=[RunSummary(**run_summary(run)) for run in service.list_runs(db, pipeline_id)])


@router.get("/runs/{run_id}", response_model=RunDetail)
def get_run(
    run_id: str,
    _run: PipelineRun = Depends(require_run_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        return _service(settings).run_detail(db, run_id)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/runs/{run_id}/graph", response_model=PipelineGraph)
def get_run_graph(
    run_id: str,
    _run: PipelineRun = Depends(require_run_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        detail = _service(settings).run_detail(db, run_id)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return PipelineGraph.model_validate(detail["graph"])


@router.post("/runs/{run_id}/cancel", response_model=RunSummary)
def cancel_run(
    run_id: str,
    _run: PipelineRun = Depends(require_run_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        run = _service(settings).cancel_run(db, run_id)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RunConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return run_summary(run)


@router.get("/runs/{run_id}/artifacts", response_model=list[ArtifactInfo])
def list_artifacts(
    run_id: str,
    _run: PipelineRun = Depends(require_run_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        detail = _service(settings).run_detail(db, run_id)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return detail.get("artifacts", [])


@router.get("/runs/{run_id}/artifacts/{name}")
def download_artifact(
    run_id: str,
    name: str,
    _run: PipelineRun = Depends(require_run_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        path = _service(settings).artifact_path(db, run_id, name)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path, filename=name)
