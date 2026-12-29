from __future__ import annotations

import time
from collections import defaultdict
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Dataset
from app.pipeline.handlers import NODE_REGISTRY
from app.pipeline.schemas import PipelineGraph
from app.pipeline.types import ExecutionContext
from app.services.datasets import DatasetService, _load_csv, _load_xlsx


def make_dataset_loader(db: Session, settings: Settings, owner_id: str | None = None):
    service = DatasetService(settings)

    def loader(dataset_id: str) -> pd.DataFrame:
        dataset = db.get(Dataset, dataset_id)
        if dataset is None or (owner_id is not None and dataset.owner_id != owner_id):
            raise ValueError(f"Dataset not found: {dataset_id}")
        path = service.dataset_file_path(dataset)
        if dataset.file_format == "csv":
            frame, _, _, _ = _load_csv(path)
        elif dataset.file_format == "xlsx":
            frame, _, _, _ = _load_xlsx(path, dataset.worksheet_name)
        else:
            raise ValueError(f"Unsupported dataset format: {dataset.file_format}")
        return frame

    return loader


def execution_context(db: Session, settings: Settings, owner_id: str | None = None) -> ExecutionContext:
    return ExecutionContext(
        max_rows=settings.max_dataset_rows,
        max_columns=settings.max_dataset_columns,
        max_memory_bytes=settings.max_dataset_rows * settings.max_dataset_columns * 16,
        dataset_loader=make_dataset_loader(db, settings, owner_id=owner_id),
    )


def topological_order(graph: PipelineGraph) -> list[str]:
    from app.pipeline.graph import topological_order as _topo

    return _topo(graph)


def execute_graph(graph: PipelineGraph, context: ExecutionContext, include_frames: bool = False) -> dict[str, Any]:
    order = topological_order(graph)
    if graph.nodes and not order:
        return {"ok": False, "errors": [{"message": "Pipeline graph contains a cycle."}], "nodes": {}, "order": []}

    nodes_by_id = {node.id: node for node in graph.nodes}
    incoming: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for edge in graph.edges:
        incoming[edge.target.nodeId].append((edge.target.port, edge.source.nodeId))

    frames: dict[str, pd.DataFrame] = {}
    results: dict[str, dict[str, Any]] = {}
    failed: set[str] = set()

    for node_id in order:
        node = nodes_by_id[node_id]
        node_started = time.perf_counter()
        dependencies = [source for _, source in incoming[node_id]]
        if any(source in failed for source in dependencies):
            results[node_id] = {
                "status": "skipped",
                "node_id": node_id,
                "node_type": node.type,
                "label": node.label or node.type,
                "duration_ms": 0,
                "error": "Skipped because an upstream node failed.",
            }
            continue

        inputs: dict[str, pd.DataFrame] = {}
        for port, source in incoming[node_id]:
            inputs[port] = frames[source]

        spec = NODE_REGISTRY[node.type]
        try:
            config = spec.config_model.model_validate(node.config)
            result = spec.execute(inputs, config, context)
            frames[node_id] = result.frame
            input_schemas = {
                port: results[source].get("schema")
                for port, source in incoming[node_id]
                if source in results and results[source].get("schema") is not None
            }
            results[node_id] = {
                "status": "success",
                "node_id": node_id,
                "node_type": node.type,
                "label": node.label or node.type,
                "input_schemas": input_schemas,
                "schema": result.schema,
                "row_count": int(len(result.frame)),
                "column_count": int(result.frame.shape[1]),
                "metrics": result.metrics,
                "warnings": result.warnings,
                "duration_ms": int((time.perf_counter() - node_started) * 1000),
            }
        except Exception as exc:
            failed.add(node_id)
            results[node_id] = {
                "status": "failed",
                "node_id": node_id,
                "node_type": node.type,
                "label": node.label or node.type,
                "duration_ms": int((time.perf_counter() - node_started) * 1000),
                "error": str(exc),
            }

    payload: dict[str, Any] = {"ok": not failed, "nodes": results, "order": order, "failed": sorted(failed)}
    if include_frames:
        payload["frames"] = frames
    return payload
