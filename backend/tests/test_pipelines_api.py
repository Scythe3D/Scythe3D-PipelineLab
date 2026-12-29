import uuid

from fastapi.testclient import TestClient


def _node(node_id: str, node_type: str, config: dict) -> dict:
    return {"id": node_id, "type": node_type, "position": {"x": 0, "y": 0}, "config": config}


def _edge(edge_id: str, source: str, target: str, target_port: str = "input") -> dict:
    return {"id": edge_id, "source": {"nodeId": source, "port": "output"}, "target": {"nodeId": target, "port": target_port}}


def test_pipeline_crud_validate_and_node_catalog(client: TestClient) -> None:
    uploaded = client.post("/api/datasets", files={"file": ("people.csv", b"name,age\nAlice,30\nBob,25\n", "text/csv")}).json()
    dataset_node, select_node, rename_node = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    graph = {
        "version": 1,
        "nodes": [
            _node(dataset_node, "dataset", {"dataset_id": uploaded["id"]}),
            _node(select_node, "select_columns", {"columns": ["name", "age"]}),
            _node(rename_node, "rename_columns", {"mapping": {"name": "full_name"}}),
        ],
        "edges": [_edge("e1", dataset_node, select_node), _edge("e2", select_node, rename_node)],
    }

    catalog = client.get("/api/pipelines/node-types").json()["node_types"]
    assert {item["type"] for item in catalog} >= {"dataset", "select_columns", "join", "derive_column"}

    created = client.post("/api/pipelines", json={"name": "People pipeline", "description": "test", "graph": graph})
    assert created.status_code == 201, created.text
    pipeline_id = created.json()["id"]
    assert created.json()["node_count"] == 3

    validated = client.post("/api/pipelines/validate", json={"graph": graph})
    assert validated.status_code == 200, validated.text
    payload = validated.json()
    assert payload["ok"] is True
    assert payload["nodes"][rename_node]["status"] == "success"
    assert payload["nodes"][rename_node]["row_count"] == 2

    fetched = client.get(f"/api/pipelines/{pipeline_id}").json()
    assert fetched["graph"]["nodes"][0]["type"] == "dataset"

    graph["nodes"][1]["config"] = {"columns": ["age"]}
    updated = client.put(f"/api/pipelines/{pipeline_id}", json={"name": "People pipeline v2", "graph": graph})
    assert updated.status_code == 200

    validated_after = client.post("/api/pipelines/validate", json={"graph": graph})
    assert validated_after.status_code == 200
    assert validated_after.json()["ok"] is False
    assert any("Missing column" in error["message"] for error in validated_after.json()["errors"])

    assert client.delete(f"/api/pipelines/{pipeline_id}").status_code == 204
    assert client.get(f"/api/pipelines/{pipeline_id}").status_code == 404
