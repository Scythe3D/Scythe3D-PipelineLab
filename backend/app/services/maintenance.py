"""Safe cleanup and retention jobs for PipelineLab.

Idempotent, logged, dry-run capable. Never touches running/queued runs,
never deletes dataset files, and keeps run metadata rows — only generated
files (artifacts, staging, worker logs, job files) are removed.
"""

from __future__ import annotations

import logging
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.database.session import SessionLocal
from app.models import Dataset, PipelineRun
from app.services.quotas import directory_size
from app.services.runs import ACTIVE_STATUSES, TERMINAL_STATUSES, run_directory

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def cleanup_tmp_files(settings: Settings, *, max_age_hours: float | None = None, dry_run: bool = False) -> dict:
    tmp_dir = settings.resolved_data_directory / "tmp"
    max_age = max_age_hours if max_age_hours is not None else settings.tmp_max_age_hours
    cutoff = time.time() - max_age * 3600
    removed = []
    if tmp_dir.is_dir():
        for entry in tmp_dir.iterdir():
            if not entry.is_file():
                continue
            try:
                if entry.stat().st_mtime < cutoff:
                    removed.append(entry.name)
                    if not dry_run:
                        entry.unlink(missing_ok=True)
            except OSError:
                continue
    for name in removed:
        logger.info("cleanup tmp file %s%s", name, " (dry-run)" if dry_run else "")
    return {"tmp_files_removed": len(removed), "names": removed[:50]}


def cleanup_old_run_files(settings: Settings, db: Session, *, retention_days: int | None = None, dry_run: bool = False) -> dict:
    """Delete generated files for terminal runs older than the retention window.

    Run rows, graph JSON, and result metadata are preserved; artifact
    downloads for purged runs return 404. Active/queued/cancelling runs are
    never touched.
    """
    days = settings.run_retention_days if retention_days is None else retention_days
    if days <= 0:
        return {"retention_disabled": True}
    cutoff_dt = _utcnow() - timedelta(days=days)
    cutoff = cutoff_dt.isoformat()

    candidates = (
        db.query(PipelineRun.id, PipelineRun.status, PipelineRun.finished_at, PipelineRun.created_at)
        .filter(PipelineRun.status.in_(TERMINAL_STATUSES))
        .all()
    )
    purged = []
    freed_bytes = 0
    for run_id, status, finished_at, created_at in candidates:
        stamp = finished_at or created_at
        parsed = _parse_ts(stamp)
        if parsed is None or parsed >= cutoff_dt:
            continue
        run_dir = run_directory(settings, run_id)
        if not run_dir.exists():
            continue
        size = directory_size(run_dir)
        purged.append(run_id)
        freed_bytes += size
        if not dry_run:
            shutil.rmtree(run_dir, ignore_errors=True)
            logger.info("retention: purged run files %s (%d bytes)", run_id, size)
    return {
        "runs_purged": len(purged),
        "bytes_freed": freed_bytes,
        "retention_days": days,
        "ids": purged[:50],
    }


def cleanup_orphaned_run_dirs(settings: Settings, db: Session, *, dry_run: bool = False) -> dict:
    """Delete run directories that have no matching PipelineRun row."""
    runs_root = settings.resolved_data_directory / "runs"
    known = {row.id for row in db.query(PipelineRun.id).all()}
    removed = []
    if runs_root.is_dir():
        for entry in runs_root.iterdir():
            if entry.is_dir() and entry.name not in known:
                removed.append(entry.name)
                if not dry_run:
                    shutil.rmtree(entry, ignore_errors=True)
    for name in removed:
        logger.info("cleanup orphaned run dir %s%s", name, " (dry-run)" if dry_run else "")
    return {"orphaned_run_dirs_removed": len(removed), "names": removed[:50]}


def cleanup_orphaned_dataset_dirs(settings: Settings, db: Session, *, dry_run: bool = False) -> dict:
    """Delete dataset directories not referenced by any Dataset row."""
    datasets_root = settings.resolved_data_directory / "datasets"
    known = {row.id for row in db.query(Dataset.id).all()}
    removed = []
    if datasets_root.is_dir():
        for entry in datasets_root.iterdir():
            if entry.is_dir() and entry.name not in known:
                removed.append(entry.name)
                if not dry_run:
                    shutil.rmtree(entry, ignore_errors=True)
    for name in removed:
        logger.info("cleanup orphaned dataset dir %s%s", name, " (dry-run)" if dry_run else "")
    return {"orphaned_dataset_dirs_removed": len(removed), "names": removed[:50]}


def storage_report(settings: Settings, db: Session) -> dict:
    data_dir = settings.resolved_data_directory
    return {
        "data_directory": str(data_dir),
        "data_bytes": directory_size(data_dir),
        "tmp_bytes": directory_size(data_dir / "tmp"),
        "datasets_bytes": directory_size(data_dir / "datasets"),
        "runs_bytes": directory_size(data_dir / "runs"),
        "datasets": int(db.query(Dataset).count()),
        "runs": int(db.query(PipelineRun).count()),
        "active_runs": int(db.query(PipelineRun).filter(PipelineRun.status.in_(ACTIVE_STATUSES)).count()),
    }


def run_cleanup(settings: Settings | None = None, *, dry_run: bool = False) -> dict:
    from app.core.config import get_settings

    settings = settings or get_settings()
    db = SessionLocal()
    try:
        report = {
            "dry_run": dry_run,
            "tmp": cleanup_tmp_files(settings, dry_run=dry_run),
            "run_files": cleanup_old_run_files(settings, db, dry_run=dry_run),
            "orphan_runs": cleanup_orphaned_run_dirs(settings, db, dry_run=dry_run),
            "orphan_datasets": cleanup_orphaned_dataset_dirs(settings, db, dry_run=dry_run),
            "storage": storage_report(settings, db),
        }
    finally:
        db.close()
    logger.info("maintenance cleanup complete: %s", report)
    return report
