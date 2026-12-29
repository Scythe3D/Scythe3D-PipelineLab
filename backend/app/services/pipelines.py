import hashlib
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Pipeline
from app.pipeline.executor import execution_context, execute_graph
from app.pipeline.graph import structural_errors
from app.pipeline.handlers import node_catalog
from app.pipeline.schemas import PipelineGraph
from app.schemas.pipelines import GraphError, NodeValidationResult, ValidateResponse


class PipelineNotFoundError(Exception):
    pass


class PipelineValidationError(Exception):
    pass


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def semantic_graph(graph: PipelineGraph) -> dict:
    return {
        "version": graph.version,
        "nodes": [
            {"id": node.id, "type": node.type, "config": node.config}
            for node in sorted(graph.nodes, key=lambda item: item.id)
        ],
        "edges": [
            {"id": edge.id, "source": edge.source.model_dump(), "target": edge.target.model_dump()}
            for edge in sorted(graph.edges, key=lambda item: item.id)
        ],
    }


def graph_hash(graph: PipelineGraph) -> str:
    payload = json.dumps(semantic_graph(graph), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def pipeline_summary(pipeline: Pipeline) -> dict:
    graph = PipelineGraph.model_validate(json.loads(pipeline.graph_json))
    return {
        "id": pipeline.id,
        "name": pipeline.name,
        "description": pipeline.description,
        "graph_version": pipeline.graph_version,
        "graph_hash": pipeline.graph_hash,
        "node_count": len(graph.nodes),
        "edge_count": len(graph.edges),
        "created_at": pipeline.created_at,
        "updated_at": pipeline.updated_at,
    }


class PipelineService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def list_pipelines(self, db: Session, owner_id: str | None = None) -> list[Pipeline]:
        query = db.query(Pipeline)
        if owner_id is not None:
            query = query.filter(Pipeline.owner_id == owner_id)
        return query.order_by(Pipeline.updated_at.desc()).all()

    def get_pipeline(self, db: Session, pipeline_id: str) -> Pipeline:
        pipeline = db.get(Pipeline, pipeline_id)
        if pipeline is None:
            raise PipelineNotFoundError(f"Pipeline not found: {pipeline_id}")
        return pipeline

    def create_pipeline(self, db: Session, *, name: str, description: str | None, graph: PipelineGraph, owner_id: str | None = None) -> Pipeline:
        errors, _, _ = structural_errors(graph)
        if errors:
            raise PipelineValidationError("; ".join(error["message"] for error in errors))
        pipeline = Pipeline(
            id=str(uuid.uuid4()),
            owner_id=owner_id,
            name=name,
            description=description,
            graph_version=graph.version,
            graph_hash=graph_hash(graph),
            graph_json=graph.model_dump_json(),
            created_at=_utc_now(),
            updated_at=_utc_now(),
        )
        db.add(pipeline)
        db.commit()
        db.refresh(pipeline)
        return pipeline

    def update_pipeline(self, db: Session, pipeline_id: str, *, name: str, description: str | None, graph: PipelineGraph) -> Pipeline:
        pipeline = self.get_pipeline(db, pipeline_id)
        errors, _, _ = structural_errors(graph)
        if errors:
            raise PipelineValidationError("; ".join(error["message"] for error in errors))
        pipeline.name = name
        pipeline.description = description
        pipeline.graph_version = graph.version
        pipeline.graph_hash = graph_hash(graph)
        pipeline.graph_json = graph.model_dump_json()
        pipeline.updated_at = _utc_now()
        db.commit()
        db.refresh(pipeline)
        return pipeline

    def delete_pipeline(self, db: Session, pipeline_id: str) -> None:
        pipeline = self.get_pipeline(db, pipeline_id)
        db.delete(pipeline)
        db.commit()

    def validate(self, db: Session, graph: PipelineGraph, owner_id: str | None = None) -> ValidateResponse:
        errors, _, order = structural_errors(graph)
        graph_errors = [GraphError(**error) for error in errors]
        if errors:
            return ValidateResponse(ok=False, errors=graph_errors, order=order)
        try:
            execution = execute_graph(graph, execution_context(db, self.settings, owner_id=owner_id))
        except Exception as exc:
            return ValidateResponse(ok=False, errors=[GraphError(message=str(exc))], order=order)
        node_results = {
            node_id: NodeValidationResult.model_validate(_node_result_payload(result))
            for node_id, result in execution.get("nodes", {}).items()
        }
        node_errors = [
            GraphError(node_id=node_id, message=result.get("error", "Node failed."))
            for node_id, result in execution.get("nodes", {}).items()
            if result.get("status") == "failed"
        ]
        warnings = [warning for result in execution.get("nodes", {}).values() for warning in result.get("warnings", [])]
        return ValidateResponse(
            ok=execution.get("ok", False),
            order=execution.get("order", []),
            errors=node_errors,
            warnings=warnings,
            nodes=node_results,
        )


def node_type_catalog() -> list[dict]:
    return node_catalog()


def _node_result_payload(result: dict) -> dict:
    payload = dict(result)
    payload["output_schema"] = payload.pop("schema", None)
    payload.setdefault("input_schemas", {})
    return payload
