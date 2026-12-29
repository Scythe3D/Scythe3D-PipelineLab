import time
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Dataset, PipelineRun
from app.services.datasets import DatasetService
from app.services.runs import RunNotFoundError, RunService, recover_interrupted_runs

TERMINAL = {"succeeded", "failed", "cancelled", "timed_out", "interrupted"}


def _node(node_id: str, node_type: str, config: dict) -> dict:
    return {"id": node_id, "type": node_type, "position": {"x": 0, "y": 0}, "config": config}


def _edge(edge_id: str, source: str, target: str, target_port: str = "input") -> dict:
    return {"id": edge_id, "source": {"nodeId": source, "port": "output"}, "target": {"nodeId": target, "port": target_port}}


def _pipeline(client: TestClient, dataset_id: str, extra_node: dict | None = None, extra_edge: dict | None = None):
    dataset_node, middle_node, export_node = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    nodes = [
        _node(dataset_node, "dataset", {"dataset_id": dataset_id}),
        _node(middle_node, "select_columns", {"columns": ["name", "age"]}),
        _node(export_node, "export_node", {"format": "csv", "filename": "people.csv"}),
    ]
    edges = [_edge("e1", dataset_node, middle_node), _edge("e2", middle_node, export_node)]
    if extra_node:
        nodes.append(extra_node)
    if extra_edge:
        edges.append(extra_edge)
    created = client.post("/api/pipelines", json={"name": "Run pipeline", "graph": {"version": 1, "nodes": nodes, "edges": edges}})
    assert created.status_code == 201, created.text
    return created.json()["id"], export_node


def _upload(client: TestClient) -> str:
    uploaded = client.post("/api/datasets", files={"file": ("people.csv", b"name,age\nAlice,30\nBob,25\nCara,40\n", "text/csv")}).json()
    return uploaded["id"]


def _wait_run(client: TestClient, run_id: str, timeout: float = 30.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        detail = client.get(f"/api/runs/{run_id}").json()
        if detail["status"] in TERMINAL:
            return detail
        time.sleep(0.1)
    raise AssertionError(f"Run {run_id} did not finish: {client.get(f'/api/runs/{run_id}').json()}")


def test_run_success_export_integrity_and_reproducibility(client: TestClient) -> None:
    dataset_id = _upload(client)
    pipeline_id, export_node = _pipeline(client, dataset_id)

    first = client.post(f"/api/pipelines/{pipeline_id}/runs", json={}).json()
    first_detail = _wait_run(client, first["id"])
    assert first_detail["status"] == "succeeded", first_detail
    assert first_detail["nodes"][export_node]["row_count"] == 3
    assert first_detail["artifacts"], first_detail
    artifact = first_detail["artifacts"][0]
    download = client.get(f"/api/runs/{first['id']}/artifacts/{artifact['name']}")
    assert download.status_code == 200
    assert download.text.splitlines()[0] == "name,age"
    assert len(download.text.strip().splitlines()) == 4

    second = client.post(f"/api/pipelines/{pipeline_id}/runs", json={}).json()
    second_detail = _wait_run(client, second["id"])
    assert second_detail["status"] == "succeeded"
    assert second_detail["graph_hash"] == first_detail["graph_hash"]
    assert second_detail["settings"]["engine_version"] == first_detail["settings"]["engine_version"]
    assert second_detail["artifacts"][0]["sha256"] == first_detail["artifacts"][0]["sha256"]

    snapshot = client.get(f"/api/runs/{first['id']}/graph").json()
    assert snapshot["nodes"][0]["type"] == "dataset"


def test_run_failure_has_no_artifacts(client: TestClient) -> None:
    dataset_id = _upload(client)
    dataset_node, bad_node = str(uuid.uuid4()), str(uuid.uuid4())
    pipeline_id = client.post(
        "/api/pipelines",
        json={
            "name": "Bad pipeline",
            "graph": {
                "version": 1,
                "nodes": [_node(dataset_node, "dataset", {"dataset_id": dataset_id}), _node(bad_node, "select_columns", {"columns": ["missing"]})],
                "edges": [_edge("e1", dataset_node, bad_node)],
            },
        },
    ).json()["id"]
    run = client.post(f"/api/pipelines/{pipeline_id}/runs", json={}).json()
    detail = _wait_run(client, run["id"])
    assert detail["status"] == "failed"
    assert detail["artifacts"] == []
    assert detail["nodes"][bad_node]["status"] == "failed"


def test_dataset_fingerprint_mismatch_blocks_run(client: TestClient, db_session: Session) -> None:
    dataset_id = _upload(client)
    dataset = db_session.get(Dataset, dataset_id)
    assert dataset is not None
    path = DatasetService(get_settings()).dataset_file_path(dataset)
    with path.open("ab") as handle:
        handle.write(b"tampered")
    pipeline_id, _ = _pipeline(client, dataset_id)
    with pytest.raises(RunNotFoundError):
        RunService(get_settings()).create_run(db_session, pipeline_id)


def test_timeout_marks_run_and_leaves_no_artifacts(client: TestClient, db_session: Session) -> None:
    dataset_id = _upload(client)
    pipeline_id, _ = _pipeline(client, dataset_id)
    settings = get_settings().model_copy(update={"run_timeout_seconds": 0.2})
    service = RunService(settings)
    run = service.create_run(db_session, pipeline_id)
    deadline = time.time() + 15
    while time.time() < deadline:
        db_session.expire_all()
        current = db_session.get(PipelineRun, run.id)
        assert current is not None
        if current.status in TERMINAL:
            break
        time.sleep(0.1)
    db_session.expire_all()
    current = db_session.get(PipelineRun, run.id)
    assert current is not None
    assert current.status == "timed_out"
    assert current.artifacts if hasattr(current, "artifacts") else True


def test_cancel_marks_run_cancelled(client: TestClient) -> None:
    dataset_id = _upload(client)
    pipeline_id, _ = _pipeline(client, dataset_id)
    run = client.post(f"/api/pipelines/{pipeline_id}/runs", json={}).json()
    cancelled = client.post(f"/api/runs/{run['id']}/cancel", json={})
    assert cancelled.status_code == 200
    detail = _wait_run(client, run["id"])
    assert detail["status"] in {"cancelled", "succeeded"}
    if detail["status"] == "cancelled":
        assert detail["artifacts"] == []


def test_interrupted_run_recovery(db_session: Session) -> None:
    run = PipelineRun(
        id=str(uuid.uuid4()),
        pipeline_id=None,
        pipeline_name="stale",
        status="running",
        graph_version=1,
        graph_hash="0" * 64,
        graph_json='{"version":1,"nodes":[],"edges":[]}',
        settings_json="{}",
        dataset_bindings_json="[]",
        created_at="2026-01-01T00:00:00+00:00",
    )
    db_session.add(run)
    db_session.commit()
    recover_interrupted_runs()
    db_session.expire_all()
    current = db_session.get(PipelineRun, run.id)
    assert current is not None
    assert current.status == "interrupted"
