import io

import pandas as pd
from fastapi.testclient import TestClient

from app.services.datasets import _normalize_column_names


def _csv_file(name: str, content: str):
    return {"file": (name, content.encode("utf-8"), "text/csv")}


def test_upload_csv_and_inspect(client: TestClient) -> None:
    response = client.post(
        "/api/datasets",
        files=_csv_file("people.csv", "name,age\nAlice,30\nBob,25\n"),
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["row_count"] == 2
    assert payload["column_count"] == 2
    assert payload["file_format"] == "csv"
    assert len(payload["sha256"]) == 64
    assert payload["warnings"]

    detail = client.get(f"/api/datasets/{payload['id']}").json()
    assert detail["preview_row_count"] == 2
    assert detail["preview_truncated"] is False
    assert [column["name"] for column in detail["columns"]] == ["name", "age"]
    assert detail["columns"][1]["inferred_type"] == "integer"

    listed = client.get("/api/datasets").json()["datasets"]
    assert [dataset["id"] for dataset in listed] == [payload["id"]]


def test_preview_is_bounded(client: TestClient) -> None:
    rows = "value\n" + "\n".join(str(index) for index in range(25)) + "\n"
    response = client.post("/api/datasets", files=_csv_file("values.csv", rows))
    assert response.status_code == 201
    detail = client.get(f"/api/datasets/{response.json()['id']}").json()
    assert detail["row_count"] == 25
    assert detail["preview_row_count"] == 20
    assert detail["preview_truncated"] is True


def test_rejects_unsupported_extension(client: TestClient) -> None:
    response = client.post(
        "/api/datasets",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 400


def test_rejects_oversized_upload(client: TestClient) -> None:
    response = client.post(
        "/api/datasets",
        files=_csv_file("large.csv", "x\n" + "y" * 20000 + "\n"),
    )
    assert response.status_code == 413


def test_xlsx_requires_sheet_selection(client: TestClient) -> None:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        pd.DataFrame({"x": [1]}).to_excel(writer, sheet_name="One", index=False)
        pd.DataFrame({"y": [2]}).to_excel(writer, sheet_name="Two", index=False)
    content = output.getvalue()

    response = client.post(
        "/api/datasets",
        files={"file": ("book.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "worksheet_selection_required"
    assert detail["sheets"] == ["One", "Two"]

    selected = client.post(
        "/api/datasets",
        files={"file": ("book.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"sheet_name": "Two"},
    )
    assert selected.status_code == 201
    assert selected.json()["worksheet_name"] == "Two"


def test_delete_dataset(client: TestClient) -> None:
    created = client.post("/api/datasets", files=_csv_file("delete.csv", "a\n1\n")).json()
    assert client.delete(f"/api/datasets/{created['id']}").status_code == 204
    assert client.get(f"/api/datasets/{created['id']}").status_code == 404
    assert client.get("/api/datasets").json()["datasets"] == []


def test_column_name_normalization_is_deterministic() -> None:
    names, warnings = _normalize_column_names(["  Name  ", "", "Name", "  "])
    assert names == ["Name", "column_2", "Name_2", "column_4"]
    assert warnings
