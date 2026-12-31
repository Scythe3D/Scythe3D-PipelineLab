"""Per-user and global storage/run quotas for PipelineLab."""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Dataset, PipelineRun
from app.services.errors import StorageQuotaError

logger = logging.getLogger(__name__)


def user_dataset_count(db: Session, owner_id: str | None) -> int:
    query = db.query(func.count(Dataset.id))
    if owner_id is not None:
        query = query.filter(Dataset.owner_id == owner_id)
    return int(query.scalar() or 0)


def user_dataset_bytes(db: Session, owner_id: str | None) -> int:
    query = db.query(func.coalesce(func.sum(Dataset.file_size_bytes), 0))
    if owner_id is not None:
        query = query.filter(Dataset.owner_id == owner_id)
    return int(query.scalar() or 0)


def user_run_count(db: Session, owner_id: str | None) -> int:
    query = db.query(func.count(PipelineRun.id))
    if owner_id is not None:
        query = query.filter(PipelineRun.owner_id == owner_id)
    return int(query.scalar() or 0)


def directory_size(path: Path) -> int:
    total = 0
    try:
        for entry in path.rglob("*"):
            if entry.is_file() and not entry.is_symlink():
                try:
                    total += entry.stat().st_size
                except OSError:
                    continue
    except OSError:
        pass
    return total


def total_storage_bytes(settings: Settings) -> int:
    return directory_size(settings.resolved_data_directory)


def check_upload_quota(db: Session, settings: Settings, owner_id: str | None, incoming_bytes: int) -> None:
    if owner_id is None:
        return
    max_datasets = settings.max_datasets_per_user
    if max_datasets > 0 and user_dataset_count(db, owner_id) >= max_datasets:
        raise StorageQuotaError(
            f"Dataset limit reached ({max_datasets}). Delete a dataset before uploading another."
        )
    max_bytes = settings.max_user_storage_bytes
    if max_bytes > 0 and user_dataset_bytes(db, owner_id) + incoming_bytes > max_bytes:
        raise StorageQuotaError(
            f"Storage quota exceeded: dataset storage is limited to {max_bytes:,} bytes per user."
        )
    max_total = settings.max_total_storage_bytes
    if max_total > 0 and total_storage_bytes(settings) + incoming_bytes > max_total:
        raise StorageQuotaError("The application's total storage limit has been reached.")


def check_run_quota(db: Session, settings: Settings, owner_id: str | None) -> None:
    """Enforce per-user run-history cap and global storage headroom."""
    if owner_id is None:
        return
    max_runs = settings.max_runs_per_user
    if max_runs > 0 and user_run_count(db, owner_id) >= max_runs:
        raise StorageQuotaError(
            f"Run history limit reached ({max_runs} runs). Delete old pipelines or wait for retention cleanup."
        )
    max_total = settings.max_total_storage_bytes
    if max_total > 0 and total_storage_bytes(settings) >= max_total:
        raise StorageQuotaError("The application's total storage limit has been reached; run retention cleanup may be needed.")
