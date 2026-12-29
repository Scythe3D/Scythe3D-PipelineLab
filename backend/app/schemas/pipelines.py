from typing import Any

from pydantic import BaseModel, Field

from app.pipeline.schemas import PipelineGraph


class PipelineSummary(BaseModel):
    id: str
    name: str
    description: str | None = None
    graph_version: int
    graph_hash: str
    node_count: int
    edge_count: int
    created_at: str
    updated_at: str


class PipelineDetail(PipelineSummary):
    graph: PipelineGraph


class PipelineListResponse(BaseModel):
    pipelines: list[PipelineSummary]


class PipelineUpsert(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    graph: PipelineGraph


class NodeTypeInfo(BaseModel):
    type: str
    label: str
    input_ports: list[str]
    output_ports: list[str]
    config_schema: dict[str, Any]


class NodeTypeListResponse(BaseModel):
    node_types: list[NodeTypeInfo]


class ValidateRequest(BaseModel):
    graph: PipelineGraph


class NodeValidationResult(BaseModel):
    status: str
    node_id: str
    node_type: str
    label: str | None = None
    input_schemas: dict[str, list[dict[str, Any]]] = {}
    output_schema: list[dict[str, Any]] | None = None
    row_count: int | None = None
    column_count: int | None = None
    metrics: dict[str, Any] = {}
    warnings: list[str] = []
    error: str | None = None


class GraphError(BaseModel):
    node_id: str = ""
    port: str = ""
    message: str


class ValidateResponse(BaseModel):
    ok: bool
    order: list[str] = []
    errors: list[GraphError] = []
    warnings: list[str] = []
    nodes: dict[str, NodeValidationResult] = {}


class RunCreateRequest(BaseModel):
    target_node_id: str | None = None


class ArtifactInfo(BaseModel):
    id: str
    node_id: str
    name: str
    format: str
    bytes: int
    sha256: str
    rows: int
    columns: int


class NodeRunResult(NodeValidationResult):
    duration_ms: int | None = None
    preview: list[dict[str, Any]] = []
    preview_truncated: bool = False


class RunSummary(BaseModel):
    id: str
    pipeline_id: str | None = None
    pipeline_name: str
    status: str
    graph_version: int
    graph_hash: str
    target_node_id: str | None = None
    worker_pid: int | None = None
    error: str | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    duration_ms: int | None = None


class RunDetail(RunSummary):
    graph: PipelineGraph
    settings: dict[str, Any]
    dataset_bindings: list[dict[str, Any]]
    order: list[str] = []
    nodes: dict[str, NodeRunResult] = {}
    artifacts: list[ArtifactInfo] = []
    warnings: list[str] = []


class RunListResponse(BaseModel):
    runs: list[RunSummary]
