from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from app.pipeline.executor import execute_graph
from app.pipeline.schemas import PipelineGraph
from app.pipeline.types import ExecutionContext
from app.services.datasets import _json_safe, _load_csv, _load_xlsx, _safe_filename


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _records(frame: pd.DataFrame, limit: int) -> tuple[list[dict[str, Any]], bool]:
    preview = frame.head(limit)
    records = preview.astype(object).where(pd.notna(preview), None).to_dict(orient="records")
    return [_json_safe(record) for record in records], len(frame) > limit


def _artifact_for(node, frame: pd.DataFrame, config: dict[str, Any], artifacts_dir: Path, max_bytes: int) -> dict[str, Any]:
    fmt = str(config.get("format") or "csv")
    ext = "xlsx" if fmt == "xlsx" else "csv"
    filename = _safe_filename(str(config.get("filename") or f"export_{node.id}"))
    if not filename.lower().endswith(f".{ext}"):
        filename = f"{filename}.{ext}"
    path = artifacts_dir / f"{node.id}-{filename}"
    if fmt == "xlsx":
        frame.to_excel(path, index=False, engine="openpyxl")
    else:
        frame.to_csv(path, index=False)
    size = path.stat().st_size
    if size > max_bytes:
        path.unlink(missing_ok=True)
        raise RuntimeError(f"Export artifact '{path.name}' exceeds the configured artifact budget ({size} > {max_bytes} bytes).")
    return {
        "id": node.id,
        "node_id": node.id,
        "name": path.name,
        "format": fmt,
        "bytes": size,
        "sha256": _sha256(path),
        "rows": int(len(frame)),
        "columns": int(frame.shape[1]),
    }


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python -m app.pipeline.worker <job.json>", file=sys.stderr)
        return 2
    job_path = Path(sys.argv[1])
    job = json.loads(job_path.read_text(encoding="utf-8"))
    output_dir = Path(job["output_dir"])
    artifacts_dir = output_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    result_path = output_dir / "result.json"

    try:
        bindings = {item["dataset_id"]: item for item in job.get("dataset_bindings", [])}
        loaded: dict[str, pd.DataFrame] = {}

        def dataset_loader(dataset_id: str) -> pd.DataFrame:
            if dataset_id in loaded:
                return loaded[dataset_id].copy()
            binding = bindings.get(dataset_id)
            if binding is None:
                raise ValueError(f"Dataset binding not found: {dataset_id}")
            path = Path(binding["storage_path"])
            actual = _sha256(path)
            if actual != binding.get("sha256"):
                raise ValueError(f"Dataset fingerprint mismatch for '{dataset_id}': expected {binding.get('sha256')}, got {actual}.")
            if binding.get("file_format") == "csv":
                frame, _, _, _ = _load_csv(path)
            elif binding.get("file_format") == "xlsx":
                frame, _, _, _ = _load_xlsx(path, binding.get("worksheet_name"))
            else:
                raise ValueError(f"Unsupported dataset format: {binding.get('file_format')}")
            limits = job.get("limits", {})
            if len(frame) > int(limits.get("max_rows", 100_000)):
                raise ValueError(f"Dataset '{dataset_id}' exceeds row limit.")
            if frame.shape[1] > int(limits.get("max_columns", 500)):
                raise ValueError(f"Dataset '{dataset_id}' exceeds column limit.")
            loaded[dataset_id] = frame
            return frame.copy()

        graph = PipelineGraph.model_validate(job["graph"])
        limits = job.get("limits", {})
        context = ExecutionContext(
            max_rows=int(limits.get("max_rows", 100_000)),
            max_columns=int(limits.get("max_columns", 500)),
            max_memory_bytes=int(limits.get("max_memory_bytes", 100_000_000)),
            dataset_loader=dataset_loader,
        )
        execution = execute_graph(graph, context, include_frames=True)
        frames: dict[str, pd.DataFrame] = execution.pop("frames", {})
        preview_limit = int(limits.get("max_preview_rows", 100))
        nodes: dict[str, Any] = {}
        warnings: list[str] = []
        for node_id, result in execution.get("nodes", {}).items():
            payload = dict(result)
            payload.pop("input_schemas", None)
            payload["output_schema"] = payload.pop("schema", None)
            frame = frames.get(node_id)
            if payload.get("status") == "success" and frame is not None:
                preview, truncated = _records(frame, preview_limit)
                payload["preview"] = preview
                payload["preview_truncated"] = truncated
            else:
                payload["preview"] = []
                payload["preview_truncated"] = False
            warnings.extend(payload.get("warnings", []))
            nodes[node_id] = payload

        artifacts: list[dict[str, Any]] = []
        if execution.get("ok"):
            export_nodes = {node.id: node for node in graph.nodes if node.type == "export_node"}
            for node_id, node in export_nodes.items():
                result = execution.get("nodes", {}).get(node_id, {})
                if result.get("status") != "success" or node_id not in frames:
                    continue
                artifacts.append(_artifact_for(node, frames[node_id], node.config, artifacts_dir, int(limits.get("max_artifact_bytes", 50 * 1024 * 1024))))

        result = {
            "ok": bool(execution.get("ok")),
            "order": execution.get("order", []),
            "failed": execution.get("failed", []),
            "nodes": nodes,
            "artifacts": artifacts,
            "warnings": warnings,
        }
        result_path.write_text(json.dumps(result, default=str), encoding="utf-8")
        return 0 if result["ok"] else 1
    except Exception as exc:
        failure = {"ok": False, "order": [], "failed": [], "nodes": {}, "artifacts": [], "warnings": [], "error": str(exc)}
        result_path.write_text(json.dumps(failure), encoding="utf-8")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
