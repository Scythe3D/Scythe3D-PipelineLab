from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.database.session import SessionLocal
from app.models import Dataset, Pipeline, PipelineRun
from app.pipeline.schemas import PipelineGraph
from app.services.datasets import DatasetService

ENGINE_VERSION = "0.1.0"
TERMINAL_STATUSES = {"succeeded", "failed", "cancelled", "timed_out", "interrupted"}
ACTIVE_STATUSES = {"running", "cancelling", "queued"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RunNotFoundError(Exception):
    pass


class RunConflictError(Exception):
    pass


class ExecutionManager:
    """Bounded run queue with a single active subprocess.

    ``submit`` either reserves the active slot ("start"), enqueues the run
    ("queued"), or reports the queue is full ("full"). A single dispatcher
    thread promotes queued runs to active as slots free up.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)
        self._processes: dict[str, subprocess.Popen[bytes]] = {}
        self._active_run_id: str | None = None
        self._queue: deque[str] = deque()

    def submit(self, run_id: str, max_queued: int) -> str:
        with self._cv:
            if self._active_run_id is None:
                self._active_run_id = run_id
                return "start"
            if len(self._queue) >= max_queued:
                return "full"
            self._queue.append(run_id)
            return "queued"

    def queue_depth(self) -> int:
        with self._lock:
            return len(self._queue)

    def activate(self, run_id: str, process: subprocess.Popen[bytes]) -> None:
        with self._cv:
            self._processes[run_id] = process
            self._active_run_id = run_id

    def finish(self, run_id: str) -> None:
        with self._cv:
            self._processes.pop(run_id, None)
            if self._active_run_id == run_id:
                self._active_run_id = None
            self._cv.notify_all()

    def get(self, run_id: str) -> subprocess.Popen[bytes] | None:
        with self._lock:
            return self._processes.get(run_id)

    def notify(self) -> None:
        with self._cv:
            self._cv.notify_all()

    def wait_for_work(self, timeout: float = 30.0) -> str | None:
        """Block until a queued run can be promoted; reserves the active slot."""
        with self._cv:
            while True:
                if self._active_run_id is None and self._queue:
                    run_id = self._queue.popleft()
                    self._active_run_id = run_id
                    return run_id
                self._cv.wait(timeout=timeout)

    def release_reservation(self, run_id: str) -> None:
        with self._cv:
            if self._active_run_id == run_id and run_id not in self._processes:
                self._active_run_id = None
                self._cv.notify_all()

    def remove_queued(self, run_id: str) -> bool:
        with self._cv:
            try:
                self._queue.remove(run_id)
                return True
            except ValueError:
                return False

    def cancel(self, run_id: str) -> bool:
        process = self.get(run_id)
        if process is not None:
            _terminate_process_tree(process)
            return True
        return self.remove_queued(run_id)


MANAGER = ExecutionManager()
_dispatcher_started = False
_dispatcher_lock = threading.Lock()


def start_dispatcher(settings: Settings) -> None:
    """Start the background thread that promotes queued runs to running."""
    global _dispatcher_started
    with _dispatcher_lock:
        if _dispatcher_started:
            return
        _dispatcher_started = True
    service = RunService(settings)
    threading.Thread(target=_dispatch_loop, args=(service,), daemon=True).start()


def _dispatch_loop(service: RunService) -> None:
    while True:
        run_id = MANAGER.wait_for_work()
        if run_id is None:
            continue
        try:
            service._promote(run_id)
        except Exception:
            MANAGER.release_reservation(run_id)
            MANAGER.notify()


def _terminate_process_tree(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        try:
            os.killpg(process.pid, 9)
        except Exception:
            process.kill()
    try:
        process.wait(timeout=5)
    except Exception:
        process.kill()


def run_directory(settings: Settings, run_id: str) -> Path:
    return settings.resolved_data_directory / "runs" / run_id


def run_summary(run: PipelineRun) -> dict[str, Any]:
    graph = PipelineGraph.model_validate(json.loads(run.graph_json))
    return {
        "id": run.id,
        "pipeline_id": run.pipeline_id,
        "pipeline_name": run.pipeline_name,
        "status": run.status,
        "graph_version": run.graph_version,
        "graph_hash": run.graph_hash,
        "target_node_id": run.target_node_id,
        "worker_pid": run.worker_pid,
        "error": run.error,
        "created_at": run.created_at,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "duration_ms": run.duration_ms,
        "node_count": len(graph.nodes),
        "edge_count": len(graph.edges),
    }


class RunService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.dataset_service = DatasetService(settings)

    def _dataset_bindings(self, db: Session, graph: PipelineGraph, owner_id: str | None = None) -> list[dict[str, Any]]:
        bindings: list[dict[str, Any]] = []
        seen: set[str] = set()
        for node in graph.nodes:
            if node.type != "dataset":
                continue
            dataset_id = str(node.config.get("dataset_id") or "")
            if not dataset_id or dataset_id in seen:
                continue
            seen.add(dataset_id)
            dataset = db.get(Dataset, dataset_id)
            if dataset is None or (owner_id is not None and dataset.owner_id != owner_id):
                raise RunNotFoundError(f"Dataset not found: {dataset_id}")
            path = self.dataset_service.dataset_file_path(dataset)
            if not path.exists():
                raise RunNotFoundError(f"Dataset file missing: {dataset_id}")
            actual = DatasetService._sha256_file(path) if hasattr(DatasetService, "_sha256_file") else _sha256_file(path)
            if actual != dataset.sha256:
                raise RunNotFoundError(f"Dataset fingerprint mismatch for '{dataset_id}'.")
            bindings.append(
                {
                    "dataset_id": dataset.id,
                    "storage_path": str(path),
                    "file_format": dataset.file_format,
                    "worksheet_name": dataset.worksheet_name,
                    "sha256": dataset.sha256,
                }
            )
        return bindings

    def create_run(self, db: Session, pipeline_id: str, *, target_node_id: str | None = None, owner_id: str | None = None) -> PipelineRun:
        from app.services.quotas import check_run_quota
        from app.services.errors import RunQueueFullError

        pipeline = db.get(Pipeline, pipeline_id)
        if pipeline is None or (owner_id is not None and pipeline.owner_id != owner_id):
            raise RunNotFoundError(f"Pipeline not found: {pipeline_id}")
        check_run_quota(db, self.settings, owner_id)
        graph = PipelineGraph.model_validate(json.loads(pipeline.graph_json))
        bindings = self._dataset_bindings(db, graph, owner_id=owner_id)
        run_id = str(uuid.uuid4())
        now = _utc_now()
        run = PipelineRun(
            id=run_id,
            owner_id=pipeline.owner_id,
            pipeline_id=pipeline.id,
            pipeline_name=pipeline.name,
            status="queued",
            graph_version=graph.version,
            graph_hash=pipeline.graph_hash,
            graph_json=pipeline.graph_json,
            settings_json=json.dumps(self._settings_payload(), sort_keys=True),
            dataset_bindings_json=json.dumps(bindings, sort_keys=True),
            target_node_id=target_node_id,
            created_at=now,
        )
        db.add(run)
        db.commit()

        run_dir = run_directory(self.settings, run_id)
        staging_dir = run_dir / "staging"
        artifacts_dir = run_dir / "artifacts"
        staging_dir.mkdir(parents=True, exist_ok=True)
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        job = {
            "run_id": run_id,
            "graph": json.loads(pipeline.graph_json),
            "dataset_bindings": bindings,
            "limits": {
                "max_rows": self.settings.max_dataset_rows,
                "max_columns": self.settings.max_dataset_columns,
                "max_memory_bytes": self.settings.max_dataset_rows * self.settings.max_dataset_columns * 16,
                "max_preview_rows": self.settings.max_preview_rows,
                "max_artifact_bytes": self.settings.max_artifact_bytes,
            },
            "output_dir": str(staging_dir),
        }
        job_path = run_dir / "job.json"
        job_path.write_text(json.dumps(job), encoding="utf-8")

        action = MANAGER.submit(run_id, self.settings.max_queued_runs)
        if action == "full":
            db.delete(run)
            db.commit()
            shutil.rmtree(run_dir, ignore_errors=True)
            raise RunQueueFullError("Pipeline run queue is full. Wait for a running or queued run to finish.")
        if action == "start":
            try:
                self._launch(run_id)
            except Exception:
                MANAGER.release_reservation(run_id)
                MANAGER.notify()
                raise
        else:
            MANAGER.notify()
        db.refresh(run)
        return run

    def _spawn_process(self, run_id: str) -> subprocess.Popen[bytes]:
        run_dir = run_directory(self.settings, run_id)
        job_path = run_dir / "job.json"
        backend_root = Path(__file__).resolve().parents[2]
        stdout_path = run_dir / "worker.stdout.log"
        stderr_path = run_dir / "worker.stderr.log"
        stdout_handle = stdout_path.open("wb")
        stderr_handle = stderr_path.open("wb")
        env = dict(os.environ)
        env["PYTHONPATH"] = str(backend_root)
        try:
            return subprocess.Popen(
                [sys.executable, "-m", "app.pipeline.worker", str(job_path)],
                cwd=str(backend_root),
                env=env,
                stdout=stdout_handle,
                stderr=stderr_handle,
            )
        finally:
            stdout_handle.close()
            stderr_handle.close()

    def _launch(self, run_id: str) -> None:
        """Spawn the worker for a queued-or-claimed run and start monitoring."""
        db = SessionLocal()
        try:
            run = db.get(PipelineRun, run_id)
            if run is None or run.status not in {"queued", "running"}:
                MANAGER.release_reservation(run_id)
                return
            try:
                process = self._spawn_process(run_id)
            except Exception as exc:
                run.status = "failed"
                run.error = f"Worker failed to start: {exc}"
                run.finished_at = _utc_now()
                db.commit()
                MANAGER.release_reservation(run_id)
                MANAGER.notify()
                return
            MANAGER.activate(run_id, process)
            run.status = "running"
            run.worker_pid = process.pid
            run.worker_started_at = _utc_now()
            run.started_at = run.started_at or _utc_now()
            db.commit()
            threading.Thread(target=self._wait_for_run, args=(run_id, process.pid), daemon=True).start()
        finally:
            db.close()

    def _wait_for_run(self, run_id: str, pid: int) -> None:
        db = SessionLocal()
        try:
            process = MANAGER.get(run_id)
            timed_out = False
            try:
                if process is not None:
                    process.wait(timeout=self.settings.run_timeout_seconds)
                else:
                    time.sleep(0.1)
            except subprocess.TimeoutExpired:
                timed_out = True
                _terminate_process_tree(process) if process is not None else None
            finally:
                MANAGER.finish(run_id)

            db.expire_all()
            run = db.get(PipelineRun, run_id)
            if run is None:
                return
            staging_dir = run_directory(self.settings, run_id) / "staging"
            result_path = staging_dir / "result.json"
            result: dict[str, Any] | None = None
            if result_path.exists():
                try:
                    result = json.loads(result_path.read_text(encoding="utf-8"))
                except Exception:
                    result = None

            if run.status == "cancelling":
                run.status = "cancelled"
                run.error = "Run cancelled by user."
                run.result_json = None
            elif timed_out:
                run.status = "timed_out"
                run.error = f"Run exceeded timeout of {self.settings.run_timeout_seconds} seconds."
                run.result_json = None
            elif result is None:
                run.status = "failed"
                run.error = "Worker exited without producing a result."
            elif result.get("ok"):
                self._commit_artifacts(run, staging_dir)
                run.status = "succeeded"
                run.error = None
                run.result_json = json.dumps(result, sort_keys=True)
            else:
                run.status = "failed"
                run.error = result.get("error") or "Pipeline execution failed."
                run.result_json = json.dumps(result, sort_keys=True)

            run.finished_at = _utc_now()
            if run.started_at:
                try:
                    start = datetime.fromisoformat(run.started_at)
                    run.duration_ms = int((datetime.now(timezone.utc) - start).total_seconds() * 1000)
                except Exception:
                    run.duration_ms = None
            db.commit()
        finally:
            db.close()

    def _commit_artifacts(self, run: PipelineRun, staging_dir: Path) -> None:
        staging_artifacts = staging_dir / "artifacts"
        final_artifacts = run_directory(self.settings, run.id) / "artifacts"
        final_artifacts.mkdir(parents=True, exist_ok=True)
        if staging_artifacts.exists():
            for item in staging_artifacts.iterdir():
                if item.is_file():
                    shutil.move(str(item), str(final_artifacts / item.name))
        shutil.rmtree(staging_dir, ignore_errors=True)

    def _promote(self, run_id: str) -> None:
        """Claim a queued run (queued→running) and launch its worker."""
        db = SessionLocal()
        try:
            claimed = db.execute(
                update(PipelineRun)
                .where(PipelineRun.id == run_id, PipelineRun.status == "queued")
                .values(status="running")
            ).rowcount
            db.commit()
            if claimed != 1:
                MANAGER.release_reservation(run_id)
                MANAGER.notify()
                return
        finally:
            db.close()
        self._launch(run_id)

    def cancel_run(self, db: Session, run_id: str) -> PipelineRun:
        run = self.get_run(db, run_id)
        if run.status in TERMINAL_STATUSES:
            return run
        if run.status not in ACTIVE_STATUSES:
            raise RunConflictError(f"Run cannot be cancelled from status '{run.status}'.")
        if run.status == "queued":
            run.status = "cancelled"
            run.error = "Run cancelled by user before it started."
            run.finished_at = _utc_now()
            db.commit()
            MANAGER.remove_queued(run_id)
            return run
        run.status = "cancelling"
        db.commit()
        MANAGER.cancel(run_id)
        return run

    def get_run(self, db: Session, run_id: str) -> PipelineRun:
        run = db.get(PipelineRun, run_id)
        if run is None:
            raise RunNotFoundError(f"Run not found: {run_id}")
        return run

    def list_runs(self, db: Session, pipeline_id: str | None = None) -> list[PipelineRun]:
        query = db.query(PipelineRun)
        if pipeline_id:
            query = query.filter(PipelineRun.pipeline_id == pipeline_id)
        return query.order_by(PipelineRun.created_at.desc()).all()

    def run_detail(self, db: Session, run_id: str) -> dict[str, Any]:
        run = self.get_run(db, run_id)
        detail = run_summary(run)
        detail.update(
            {
                "graph": json.loads(run.graph_json),
                "settings": json.loads(run.settings_json or "{}"),
                "dataset_bindings": json.loads(run.dataset_bindings_json or "[]"),
                "nodes": {},
                "artifacts": [],
                "warnings": [],
            }
        )
        result = json.loads(run.result_json) if run.result_json else None
        if result:
            detail["order"] = result.get("order", [])
            detail["nodes"] = result.get("nodes", {})
            detail["artifacts"] = result.get("artifacts", [])
            detail["warnings"] = result.get("warnings", [])
        return detail

    def artifact_path(self, db: Session, run_id: str, name: str) -> Path:
        run = self.get_run(db, run_id)
        if run.status != "succeeded":
            raise RunNotFoundError("Artifacts are only available for successful runs.")
        safe = Path(name).name
        if safe != name or not safe:
            raise RunNotFoundError("Invalid artifact name.")
        path = run_directory(self.settings, run_id) / "artifacts" / safe
        if not path.exists() or not path.is_file():
            raise RunNotFoundError(f"Artifact not found: {name}")
        return path

    def _settings_payload(self) -> dict[str, Any]:
        return {
            "app_version": self.settings.app_version,
            "engine_version": ENGINE_VERSION,
            "run_timeout_seconds": self.settings.run_timeout_seconds,
            "max_artifact_bytes": self.settings.max_artifact_bytes,
            "max_preview_rows": self.settings.max_preview_rows,
            "max_dataset_rows": self.settings.max_dataset_rows,
            "max_dataset_columns": self.settings.max_dataset_columns,
        }


def _sha256_file(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def recover_interrupted_runs() -> None:
    db = SessionLocal()
    try:
        runs = db.query(PipelineRun).filter(PipelineRun.status.in_(ACTIVE_STATUSES)).all()
        for run in runs:
            run.status = "interrupted"
            run.error = "Run interrupted by application restart."
            run.finished_at = _utc_now()
            staging = run_directory(get_settings_for_recovery(), run.id) / "staging"
            shutil.rmtree(staging, ignore_errors=True)
        db.commit()
    finally:
        db.close()


def get_settings_for_recovery() -> Settings:
    from app.core.config import get_settings

    return get_settings()
