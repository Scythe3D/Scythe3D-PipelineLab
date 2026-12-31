from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import check_rate_limit, get_current_user, require_dataset_access
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.dataset import Dataset
from app.models.user import User
from app.schemas.datasets import DatasetDetail, DatasetListResponse, DatasetSummary
from app.services.datasets import DatasetService, dataset_summary
from app.services.errors import (
    DatasetFileError,
    DatasetNotFoundError,
    DatasetValidationError,
    UploadTooLargeError,
    WorksheetSelectionRequired,
)
from app.services.uploads import save_upload

router = APIRouter()
_SUPPORTED_EXTENSIONS = {".csv", ".xlsx"}


@router.post("", response_model=DatasetSummary, status_code=201)
async def upload_dataset(
    file: UploadFile = File(...),
    sheet_name: str | None = Form(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(get_current_user),
) -> DatasetSummary:
    filename = file.filename or "upload"
    if Path(filename).suffix.lower() not in _SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported file type. Upload a .csv or .xlsx file.")

    check_rate_limit("upload", user.id, settings.upload_rate_limit_per_hour, 3600)
    service = DatasetService(settings)
    temp_path = None
    try:
        temp_path = await save_upload(file, service.tmp_directory, settings.max_upload_size_bytes)
        dataset = service.import_dataset(
            db,
            temp_path=temp_path,
            original_filename=filename,
            worksheet_name=sheet_name,
            owner_id=user.id,
        )
    except WorksheetSelectionRequired as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "worksheet_selection_required",
                "message": str(exc),
                "sheets": exc.sheets,
            },
        ) from exc
    except UploadTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except DatasetValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DatasetFileError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return dataset_summary(dataset)


@router.get("", response_model=DatasetListResponse)
def list_datasets(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(get_current_user),
) -> DatasetListResponse:
    service = DatasetService(settings)
    return DatasetListResponse(datasets=[dataset_summary(dataset) for dataset in service.list_datasets(db, owner_id=user.id)])


@router.get("/{dataset_id}", response_model=DatasetDetail)
def get_dataset(
    dataset_id: str,
    _dataset: Dataset = Depends(require_dataset_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DatasetDetail:
    service = DatasetService(settings)
    try:
        dataset = service.get_dataset(db, dataset_id)
    except DatasetNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return service.detail(dataset)


@router.delete("/{dataset_id}", status_code=204)
def delete_dataset(
    dataset_id: str,
    _dataset: Dataset = Depends(require_dataset_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    service = DatasetService(settings)
    try:
        service.delete_dataset(db, dataset_id)
    except DatasetNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
