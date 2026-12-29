from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_pipeline_access
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.pipeline import Pipeline
from app.models.user import User
from app.pipeline.schemas import PipelineGraph
from app.schemas.pipelines import (
    NodeTypeListResponse,
    PipelineDetail,
    PipelineListResponse,
    PipelineSummary,
    PipelineUpsert,
    ValidateRequest,
    ValidateResponse,
)
from app.services.pipelines import PipelineNotFoundError, PipelineService, PipelineValidationError, node_type_catalog, pipeline_summary

router = APIRouter()


@router.get("/node-types", response_model=NodeTypeListResponse)
def list_node_types(user: User = Depends(get_current_user)) -> NodeTypeListResponse:
    return NodeTypeListResponse(node_types=node_type_catalog())


@router.post("/validate", response_model=ValidateResponse)
def validate_draft(
    payload: ValidateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(get_current_user),
) -> ValidateResponse:
    return PipelineService(settings).validate(db, payload.graph, owner_id=user.id)


@router.get("", response_model=PipelineListResponse)
def list_pipelines(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(get_current_user),
) -> PipelineListResponse:
    service = PipelineService(settings)
    return PipelineListResponse(pipelines=[PipelineSummary(**pipeline_summary(pipeline)) for pipeline in service.list_pipelines(db, owner_id=user.id)])


@router.post("", response_model=PipelineSummary, status_code=201)
def create_pipeline(
    payload: PipelineUpsert,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(get_current_user),
) -> PipelineSummary:
    service = PipelineService(settings)
    try:
        pipeline = service.create_pipeline(db, name=payload.name, description=payload.description, graph=payload.graph, owner_id=user.id)
    except PipelineValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return PipelineSummary(**pipeline_summary(pipeline))


@router.get("/{pipeline_id}", response_model=PipelineDetail)
def get_pipeline(
    pipeline_id: str,
    _pipeline: Pipeline = Depends(require_pipeline_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PipelineDetail:
    service = PipelineService(settings)
    try:
        pipeline = service.get_pipeline(db, pipeline_id)
    except PipelineNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    summary = pipeline_summary(pipeline)
    return PipelineDetail(**summary, graph=PipelineGraph.model_validate_json(pipeline.graph_json))


@router.put("/{pipeline_id}", response_model=PipelineSummary)
def update_pipeline(
    pipeline_id: str,
    payload: PipelineUpsert,
    _pipeline: Pipeline = Depends(require_pipeline_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PipelineSummary:
    service = PipelineService(settings)
    try:
        pipeline = service.update_pipeline(db, pipeline_id, name=payload.name, description=payload.description, graph=payload.graph)
    except PipelineNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PipelineValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return PipelineSummary(**pipeline_summary(pipeline))


@router.delete("/{pipeline_id}", status_code=204)
def delete_pipeline(
    pipeline_id: str,
    _pipeline: Pipeline = Depends(require_pipeline_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    service = PipelineService(settings)
    try:
        service.delete_pipeline(db, pipeline_id)
    except PipelineNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
