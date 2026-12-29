from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import create_app


def _register() -> TestClient:
    client = TestClient(create_app())
    response = client.post(
        "/api/auth/register",
        json={"username": f"user-{uuid4().hex[:12]}", "password": "test-password-123"},
    )
    assert response.status_code == 201, response.text
    return client


def _graph(dataset_id: str) -> dict:
    src, mid, out = str(uuid4()), str(uuid4()), str(uuid4())
    return {
        "version": 1,
        "nodes": [
            {"id": src, "type": "dataset", "config": {"dataset_id": dataset_id}},
            {"id": mid, "type": "select_columns", "config": {"columns": ["name", "age"]}},
            {"id": out, "type": "export_node", "config": {"format": "csv", "filename": "people.csv"}},
        ],
        "edges": [
            {"id": "e1", "source": {"nodeId": src, "port": "output"}, "target": {"nodeId": mid, "port": "input"}},
            {"id": "e2", "source": {"nodeId": mid, "port": "output"}, "target": {"nodeId": out, "port": "input"}},
        ],
    }


def test_auth_flow_and_demo():
    client = TestClient(create_app())
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/datasets").status_code == 401

    demo = client.post("/api/auth/demo")
    assert demo.status_code == 201
    assert demo.json()["is_guest"] is True
    assert client.get("/api/pipelines").status_code == 200

    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401


def test_users_cannot_access_each_others_resources():
    owner = _register()
    intruder = _register()

    upload = owner.post(
        "/api/datasets",
        files={"file": ("private.csv", b"name,age\nAlice,30\n", "text/csv")},
    )
    assert upload.status_code == 201
    dataset_id = upload.json()["id"]

    pipeline = owner.post(
        "/api/pipelines",
        json={"name": "Owner pipeline", "graph": _graph(dataset_id)},
    )
    assert pipeline.status_code == 201
    pipeline_id = pipeline.json()["id"]

    assert [d["id"] for d in owner.get("/api/datasets").json()["datasets"]] == [dataset_id]
    assert intruder.get("/api/datasets").json()["datasets"] == []
    assert intruder.get("/api/pipelines").json()["pipelines"] == []

    assert intruder.get(f"/api/datasets/{dataset_id}").status_code == 404
    assert intruder.delete(f"/api/datasets/{dataset_id}").status_code == 404
    assert intruder.get(f"/api/pipelines/{pipeline_id}").status_code == 404
    assert intruder.put(
        f"/api/pipelines/{pipeline_id}",
        json={"name": "hijack", "graph": {"version": 1, "nodes": [], "edges": []}},
    ).status_code == 404
    assert intruder.delete(f"/api/pipelines/{pipeline_id}").status_code == 404
    assert intruder.get(f"/api/pipelines/{pipeline_id}/runs").status_code == 404
    assert intruder.post(f"/api/pipelines/{pipeline_id}/runs", json={}).status_code == 404

    # Validation must not leak another user's dataset contents.
    validation = intruder.post("/api/pipelines/validate", json={"graph": _graph(dataset_id)})
    assert validation.status_code == 200
    assert validation.json()["ok"] is False

    assert owner.get(f"/api/datasets/{dataset_id}").status_code == 200
    assert owner.get(f"/api/pipelines/{pipeline_id}").status_code == 200
