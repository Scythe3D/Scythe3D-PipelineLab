"""Tests for quotas, rate limits, run queueing, maintenance, and observability."""

import os
import time
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import metrics, ratelimit
from app.core.config import Settings, get_settings
from app.models import Dataset, PipelineRun
from app.services.datasets import DatasetService
from app.services.errors import RunQueueFullError, StorageQuotaError
from app.services.maintenance import run_cleanup
from app.services.runs import MANAGER, RunService, run_directory, start_dispatcher


def _settings(**overrides) -> Settings:
    base = dict(
        database_url=f"sqlite:///{Path(os.environ['PIPELINELAB_DATABASE_URL'].replace('sqlite:///', '')).as_posix()}",
        data_directory=os.environ["PIPELINELAB_DATA_DIRECTORY"],
    )
    base.update(overrides)
    return Settings(**base)


def _import(service, db, owner_id, name="d.csv"):
    tmp_dir = Path(service.tmp_directory)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    temp = tmp_dir / f"{uuid4().hex}.csv"
    temp.write_bytes(b"a,b\n1,x\n2,y\n")
    try:
        return service.import_dataset(db, temp_path=temp, original_filename=name, owner_id=owner_id)
    finally:
        temp.unlink(missing_ok=True)


def _node(node_id, node_type, config):
    return {"id": node_id, "type": node_type, "position": {"x": 0, "y": 0}, "config": config}


def _edge(edge_id, source, target):
    return {"id": edge_id, "source": {"nodeId": source, "port": "output"}, "target": {"nodeId": target, "port": "input"}}


def _pipeline(client, dataset_id):
    a, b, c = str(uuid4()), str(uuid4()), str(uuid4())
    created = client.post("/api/pipelines", json={
        "name": "P",
        "graph": {"version": 1, "nodes": [
            _node(a, "dataset", {"dataset_id": dataset_id}),
            _node(b, "select_columns", {"columns": ["name"]}),
            _node(c, "export_node", {"format": "csv", "filename": "o.csv"}),
        ], "edges": [_edge("e1", a, b), _edge("e2", b, c)]},
    })
    assert created.status_code == 201, created.text
    return created.json()["id"]


def _wait_slot_free(timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with MANAGER._lock:
            if MANAGER._active_run_id is None and not MANAGER._queue:
                return
        time.sleep(0.1)
    with MANAGER._lock:
        state = (MANAGER._active_run_id, list(MANAGER._queue), list(MANAGER._processes))
    raise AssertionError(f"execution slot did not become free: {state}")


def _upload(client):
    up = client.post("/api/datasets", files={"file": ("p.csv", b"name,age\nA,1\n", "text/csv")})
    assert up.status_code == 201, up.text
    return up.json()["id"]


class TestQuotas:
    def test_dataset_count_quota(self, db_session):
        settings = _settings(max_datasets_per_user=1)
        service = DatasetService(settings)
        owner = f"u-{uuid4().hex[:8]}"
        _import(service, db_session, owner)
        with pytest.raises(StorageQuotaError, match="Dataset limit"):
            _import(service, db_session, owner, "d2.csv")

    def test_quota_is_per_user(self, db_session):
        settings = _settings(max_datasets_per_user=1)
        service = DatasetService(settings)
        _import(service, db_session, "user-a")
        _import(service, db_session, "user-b")
        assert db_session.query(Dataset).count() == 2

    def test_run_count_quota(self, client, db_session):
        dataset_id = _upload(client)
        pipeline_id = _pipeline(client, dataset_id)
        me = client.get("/api/auth/me").json()
        settings = _settings(max_runs_per_user=1)
        service = RunService(settings)
        service.create_run(db_session, pipeline_id, owner_id=me["id"])
        time.sleep(0.2)
        with pytest.raises(StorageQuotaError, match="Run history limit"):
            service.create_run(db_session, pipeline_id, owner_id=me["id"])

    def test_upload_quota_returns_413(self, client, monkeypatch):
        monkeypatch.setenv("PIPELINELAB_MAX_DATASETS_PER_USER", "1")
        get_settings.cache_clear()
        try:
            assert client.post("/api/datasets", files={"file": ("a.csv", b"a\n1\n", "text/csv")}).status_code == 201
            second = client.post("/api/datasets", files={"file": ("b.csv", b"a\n1\n", "text/csv")})
            assert second.status_code == 413
        finally:
            monkeypatch.delenv("PIPELINELAB_MAX_DATASETS_PER_USER", raising=False)
            get_settings.cache_clear()


class TestRateLimit:
    def test_upload_rate_limit_returns_429(self, client, monkeypatch):
        monkeypatch.setenv("PIPELINELAB_UPLOAD_RATE_LIMIT_PER_HOUR", "2")
        get_settings.cache_clear()
        try:
            codes = [
                client.post("/api/datasets", files={"file": ("d.csv", b"a\n1\n", "text/csv")}).status_code
                for _ in range(3)
            ]
            assert codes[:2] == [201, 201]
            assert codes[2] == 429
        finally:
            monkeypatch.delenv("PIPELINELAB_UPLOAD_RATE_LIMIT_PER_HOUR", raising=False)
            get_settings.cache_clear()

    def test_run_rate_limit_returns_429(self, client, monkeypatch):
        dataset_id = _upload(client)
        pipeline_id = _pipeline(client, dataset_id)
        monkeypatch.setenv("PIPELINELAB_RUN_RATE_LIMIT_PER_HOUR", "1")
        get_settings.cache_clear()
        try:
            first = client.post(f"/api/pipelines/{pipeline_id}/runs", json={})
            assert first.status_code == 202
            second = client.post(f"/api/pipelines/{pipeline_id}/runs", json={})
            assert second.status_code == 429
            assert "Retry-After" in second.headers
        finally:
            monkeypatch.delenv("PIPELINELAB_RUN_RATE_LIMIT_PER_HOUR", raising=False)
            get_settings.cache_clear()

    def test_limiter_window(self):
        lim = ratelimit.SlidingWindowRateLimiter()
        assert lim.retry_after("k", 2, 60) is None
        assert lim.retry_after("k", 2, 60) is None
        assert lim.retry_after("k", 2, 60) is not None
        assert lim.retry_after("other", 2, 60) is None


class TestRunQueue:
    def test_queue_full_raises(self, client, db_session):
        dataset_id = _upload(client)
        pipeline_id = _pipeline(client, dataset_id)
        me = client.get("/api/auth/me").json()
        settings = _settings(max_queued_runs=0, max_runs_per_user=0)
        service = RunService(settings)
        # occupy the single active slot
        _wait_slot_free()
        assert MANAGER.submit("fake-active", 0) == "start"
        try:
            with pytest.raises(RunQueueFullError):
                service.create_run(db_session, pipeline_id, owner_id=me["id"])
        finally:
            MANAGER.finish("fake-active")
            MANAGER.notify()

    def test_queued_run_promotes_and_completes(self, client, db_session):
        dataset_id = _upload(client)
        pipeline_id = _pipeline(client, dataset_id)
        me = client.get("/api/auth/me").json()
        settings = _settings(max_queued_runs=5)
        service = RunService(settings)
        start_dispatcher(settings)
        _wait_slot_free()
        assert MANAGER.submit("fake-active-2", 0) == "start"
        try:
            queued = service.create_run(db_session, pipeline_id, owner_id=me["id"])
            assert queued.status == "queued"
            MANAGER.finish("fake-active-2")
            MANAGER.notify()
            deadline = time.time() + 30
            status = None
            while time.time() < deadline:
                db_session.expire_all()
                current = db_session.get(PipelineRun, queued.id)
                status = current.status if current else None
                if status in {"succeeded", "failed", "cancelled", "timed_out", "interrupted"}:
                    break
                time.sleep(0.2)
            assert status == "succeeded", status
        finally:
            MANAGER.finish("fake-active-2")
            MANAGER.notify()

    def test_cancel_queued_run(self, client, db_session):
        dataset_id = _upload(client)
        pipeline_id = _pipeline(client, dataset_id)
        me = client.get("/api/auth/me").json()
        settings = _settings(max_queued_runs=5)
        service = RunService(settings)
        _wait_slot_free()
        assert MANAGER.submit("fake-active-3", 0) == "start"
        try:
            queued = service.create_run(db_session, pipeline_id, owner_id=me["id"])
            cancelled = service.cancel_run(db_session, queued.id)
            assert cancelled.status == "cancelled"
        finally:
            MANAGER.finish("fake-active-3")
            MANAGER.notify()


class TestMaintenance:
    def test_tmp_cleanup(self):
        settings = _settings(tmp_max_age_hours=1)
        tmp = Path(settings.data_directory) / "tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        stale = tmp / "stale.bin"
        stale.write_bytes(b"old")
        old = time.time() - 7200
        os.utime(stale, (old, old))
        fresh = tmp / "fresh.bin"
        fresh.write_bytes(b"new")
        result = run_cleanup(settings)
        assert result["tmp"]["tmp_files_removed"] >= 1
        assert not stale.exists() and fresh.exists()

    def test_run_file_retention_keeps_metadata(self, db_session):
        settings = _settings(run_retention_days=30)
        run_id = str(uuid4())
        run = PipelineRun(
            id=run_id, pipeline_id=None, pipeline_name="old",
            status="succeeded", graph_version=1, graph_hash="0" * 64,
            graph_json='{"version":1,"nodes":[],"edges":[]}',
            settings_json="{}", dataset_bindings_json="[]",
            created_at="2020-01-01T00:00:00+00:00",
            finished_at="2020-01-01T00:00:01+00:00",
        )
        db_session.add(run)
        db_session.commit()
        run_dir = run_directory(settings, run_id)
        (run_dir / "artifacts").mkdir(parents=True)
        (run_dir / "artifacts" / "out.csv").write_text("a\n1\n")
        result = run_cleanup(settings)
        assert run_id in result["run_files"]["ids"]
        assert not run_dir.exists()
        db_session.expire_all()
        assert db_session.get(PipelineRun, run_id) is not None  # metadata preserved

    def test_orphaned_run_dir_removed(self, db_session):
        settings = _settings()
        orphan = Path(settings.data_directory) / "runs" / "no-such-run"
        orphan.mkdir(parents=True)
        (orphan / "job.json").write_text("{}")
        result = run_cleanup(settings)
        assert result["orphan_runs"]["orphaned_run_dirs_removed"] >= 1
        assert not orphan.exists()

    def test_dry_run_deletes_nothing(self, db_session):
        settings = _settings()
        orphan = Path(settings.data_directory) / "runs" / "dry-run-orphan"
        orphan.mkdir(parents=True)
        result = run_cleanup(settings, dry_run=True)
        assert result["dry_run"] is True
        assert orphan.exists()


class TestObservability:
    def test_health_fields(self, client):
        body = client.get("/api/health").json()
        assert body["status"] == "ok"
        assert body["uptime_seconds"] >= 0
        assert body["data_bytes"] >= 0

    def test_deep_health_and_metrics(self, client):
        deep = client.get("/api/health/deep")
        assert deep.status_code == 200
        assert deep.json()["checks"]["database"] == "ok"
        prom = client.get("/api/metrics")
        assert prom.status_code == 200
        assert "pipelinelab_uptime_seconds" in prom.text
        assert "http_requests_total" in prom.text

    def test_security_headers(self, client):
        response = client.get("/api/health")
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"

    def test_metrics_recorded(self, client):
        metrics.reset()
        client.get("/api/health")
        # starlette >=1.x reports route.path without the include_router prefix
        assert 'route="/health"' in metrics.render_prometheus() or 'route="/api/health"' in metrics.render_prometheus()
