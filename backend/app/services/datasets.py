import hashlib
import io
import json
import re
import shutil
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Dataset
from app.schemas.datasets import ColumnInfo, DatasetDetail, DatasetSummary, TopValue
from app.services.errors import (
    DatasetFileError,
    DatasetNotFoundError,
    DatasetValidationError,
    UploadTooLargeError,
    WorksheetSelectionRequired,
)

_CSV_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin1")
_CSV_DELIMITERS = (",", ";", "\t", "|")
_SUPPORTED_EXTENSIONS = {".csv", ".xlsx"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_filename(filename: str) -> str:
    name = Path(filename).name.strip() or "dataset"
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name)
    return name[:180] or "dataset"


def _json_safe(value):
    if value is None or value is pd.NaT:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    return str(value)


def _records_json_safe(df: pd.DataFrame, limit: int) -> tuple[list[dict[str, object]], bool]:
    preview = df.head(limit)
    records = preview.astype(object).where(pd.notna(preview), None).to_dict(orient="records")
    return [_json_safe(record) for record in records], len(df) > limit


def _normalize_column_names(columns: list[str]) -> tuple[list[str], list[str]]:
    warnings: list[str] = []
    normalized: list[str] = []
    seen: dict[str, int] = {}
    for index, raw in enumerate(columns, start=1):
        text = unicodedata.normalize("NFC", str(raw)).strip()
        text = re.sub(r"\s+", " ", text)
        if not text:
            text = f"column_{index}"
            warnings.append(f"Empty column header at position {index} was renamed to '{text}'.")
        base = text
        count = seen.get(base, 0) + 1
        seen[base] = count
        if count > 1:
            text = f"{base}_{count}"
            warnings.append(f"Duplicate column header '{base}' was renamed to '{text}'.")
        normalized.append(text)
    return normalized, warnings


def _decode_csv_bytes(content: bytes) -> tuple[str, str, list[str]]:
    warnings: list[str] = []
    for encoding in _CSV_ENCODINGS:
        try:
            text = content.decode(encoding)
            warnings.append(f"CSV decoded using {encoding}.")
            break
        except UnicodeDecodeError:
            continue
    else:
        raise DatasetValidationError("CSV file could not be decoded as UTF-8, UTF-8-SIG, CP1252, or Latin-1.")

    sample = text[:8192]
    delimiter = ","
    try:
        import csv
        import io

        delimiter = csv.Sniffer().sniff(sample, delimiters="".join(_CSV_DELIMITERS)).delimiter
    except Exception:
        delimiter = ","
        warnings.append("Delimiter detection failed; comma was used.")
    return text, encoding, [delimiter] if delimiter in _CSV_DELIMITERS else [","]


def _infer_column(series: pd.Series) -> tuple[str, list[TopValue]]:
    dtype = series.dtype
    kind = getattr(dtype, "kind", "O")
    if kind == "b":
        inferred = "boolean"
    elif kind in {"i", "u"}:
        inferred = "integer"
    elif kind == "f":
        inferred = "float"
    elif kind == "M":
        inferred = "datetime"
    elif kind == "m":
        inferred = "timedelta"
    elif kind == "c":
        inferred = "complex"
    else:
        inferred = _infer_object_column(series)

    top_values: list[TopValue] = []
    if inferred == "text":
        counts = series.dropna().astype(str).value_counts().head(5)
        top_values = [TopValue(value=str(value), count=int(count)) for value, count in counts.items()]
    return inferred, top_values


def _infer_object_column(series: pd.Series) -> str:
    sample = series.dropna().head(1000)
    if sample.empty:
        return "text"
    values = sample.tolist()
    bool_like = {"true", "false", "yes", "no", "0", "1"}
    if all(isinstance(value, bool) or str(value).strip().lower() in bool_like for value in values):
        return "boolean"
    numeric = pd.to_numeric(pd.Series(values), errors="coerce")
    if numeric.notna().all():
        return "number"
    try:
        dates = pd.to_datetime(pd.Series(values), errors="coerce", format="mixed")
        if dates.notna().all() and len(dates) > 0:
            return "date"
    except Exception:
        pass
    return "text"


def _column_details(df: pd.DataFrame) -> list[ColumnInfo]:
    details: list[ColumnInfo] = []
    for name in df.columns:
        series = df[name]
        inferred, top_values = _infer_column(series)
        non_null = int(series.notna().sum())
        details.append(
            ColumnInfo(
                name=str(name),
                inferred_type=inferred,
                non_null_count=non_null,
                missing_count=int(len(series) - non_null),
                unique_count=int(series.nunique(dropna=True)),
                top_values=top_values,
            )
        )
    return details


def _load_csv(temp_path: Path) -> tuple[pd.DataFrame, str | None, str, list[str]]:
    content = temp_path.read_bytes()
    text, encoding, delimiters = _decode_csv_bytes(content)
    delimiter = delimiters[0]
    df = pd.read_csv(
        io.StringIO(text),
        sep=delimiter,
        keep_default_na=True,
        na_values=[""],
    )
    if df.columns.empty:
        raise DatasetValidationError("CSV file does not contain any columns.")
    normalized, warnings = _normalize_column_names([str(column) for column in df.columns])
    df.columns = normalized
    warnings.extend([f"CSV delimiter detected as '{delimiter}'."])
    return df, encoding, delimiter, warnings


def _load_xlsx(temp_path: Path, worksheet_name: str | None) -> tuple[pd.DataFrame, str | None, str, list[str]]:
    warnings: list[str] = []
    try:
        excel = pd.ExcelFile(temp_path)
    except Exception as exc:
        raise DatasetFileError(f"Unable to open XLSX workbook: {exc}") from exc

    try:
        sheets = list(excel.sheet_names)
        if not sheets:
            raise DatasetValidationError("XLSX workbook does not contain any worksheets.")
        if worksheet_name:
            if worksheet_name not in sheets:
                raise DatasetValidationError(f"Worksheet '{worksheet_name}' was not found. Available sheets: {', '.join(sheets)}")
            selected = worksheet_name
        elif len(sheets) == 1:
            selected = sheets[0]
        else:
            raise WorksheetSelectionRequired(sheets)
    finally:
        close = getattr(excel, "close", None)
        if callable(close):
            close()

    warnings.append(f"Worksheet '{selected}' selected from workbook.")
    try:
        df = pd.read_excel(temp_path, sheet_name=selected)
    except Exception as exc:
        raise DatasetFileError(f"Unable to read worksheet '{selected}': {exc}") from exc
    if df.columns.empty:
        raise DatasetValidationError("Worksheet does not contain any columns.")
    normalized, normalize_warnings = _normalize_column_names([str(column) for column in df.columns])
    df.columns = normalized
    warnings.extend(normalize_warnings)
    return df, None, "xlsx", warnings


def _validate_shape(df: pd.DataFrame, settings: Settings) -> None:
    rows, columns = df.shape
    if columns > settings.max_dataset_columns:
        raise DatasetValidationError(
            f"Dataset has {columns} columns, exceeding the configured limit of {settings.max_dataset_columns}."
        )
    if rows > settings.max_dataset_rows:
        raise DatasetValidationError(
            f"Dataset has {rows} rows, exceeding the configured limit of {settings.max_dataset_rows}."
        )


class DatasetService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.data_directory = settings.resolved_data_directory
        self.tmp_directory = self.data_directory / "tmp"
        self.datasets_directory = self.data_directory / "datasets"

    def ensure_directories(self) -> None:
        self.tmp_directory.mkdir(parents=True, exist_ok=True)
        self.datasets_directory.mkdir(parents=True, exist_ok=True)

    def dataset_file_path(self, dataset: Dataset) -> Path:
        return self.data_directory / dataset.storage_path

    def list_datasets(self, db: Session, owner_id: str | None = None) -> list[Dataset]:
        query = db.query(Dataset)
        if owner_id is not None:
            query = query.filter(Dataset.owner_id == owner_id)
        return query.order_by(Dataset.uploaded_at.desc()).all()

    def get_dataset(self, db: Session, dataset_id: str) -> Dataset:
        dataset = db.get(Dataset, dataset_id)
        if dataset is None:
            raise DatasetNotFoundError(f"Dataset not found: {dataset_id}")
        return dataset

    def import_dataset(
        self,
        db: Session,
        *,
        temp_path: Path,
        original_filename: str,
        worksheet_name: str | None = None,
        owner_id: str | None = None,
    ) -> Dataset:
        self.ensure_directories()
        suffix = Path(original_filename).suffix.lower()
        if suffix not in _SUPPORTED_EXTENSIONS:
            raise DatasetValidationError("Unsupported file type. Upload a .csv or .xlsx file.")
        if not temp_path.exists():
            raise DatasetFileError("Uploaded temporary file is missing.")

        from app.services.quotas import check_upload_quota

        check_upload_quota(db, self.settings, owner_id, temp_path.stat().st_size)

        if suffix == ".csv":
            df, encoding, delimiter, warnings = _load_csv(temp_path)
            file_format = "csv"
        else:
            df, encoding, delimiter, warnings = _load_xlsx(temp_path, worksheet_name)
            file_format = "xlsx"

        _validate_shape(df, self.settings)

        dataset_id = str(uuid.uuid4())
        dataset_dir = self.datasets_directory / dataset_id
        dataset_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{dataset_id}_{_safe_filename(original_filename)}"
        stored_path = dataset_dir / stored_name
        shutil.copy2(temp_path, stored_path)

        preview_rows, preview_truncated = _records_json_safe(df, self.settings.max_preview_rows)
        memory_usage = int(df.memory_usage(deep=True).sum())
        warnings = list(dict.fromkeys(warnings))

        dataset = Dataset(
            id=dataset_id,
            owner_id=owner_id,
            original_filename=Path(original_filename).name[:255],
            stored_filename=stored_name,
            storage_path=stored_path.relative_to(self.data_directory).as_posix(),
            file_format=file_format,
            worksheet_name=worksheet_name if file_format == "xlsx" else None,
            row_count=int(len(df)),
            column_count=int(len(df.columns)),
            file_size_bytes=int(stored_path.stat().st_size),
            memory_usage_bytes=memory_usage,
            sha256=_sha256_file(stored_path),
            encoding=encoding,
            delimiter=delimiter,
            column_names=json.dumps([str(column) for column in df.columns]),
            column_details=json.dumps([column.model_dump() for column in _column_details(df)], default=_json_safe),
            preview_json=json.dumps(preview_rows, default=_json_safe),
            warnings=json.dumps(warnings),
            uploaded_at=_utc_now(),
        )
        db.add(dataset)
        db.commit()
        db.refresh(dataset)
        return dataset

    def detail(self, dataset: Dataset) -> DatasetDetail:
        columns = [ColumnInfo.model_validate(item) for item in json.loads(dataset.column_details)]
        preview_rows = json.loads(dataset.preview_json)
        summary = dataset_summary(dataset)
        return DatasetDetail(
            **summary.model_dump(),
            columns=columns,
            preview_rows=preview_rows,
            preview_row_count=len(preview_rows),
            preview_truncated=len(preview_rows) < dataset.row_count,
        )

    def delete_dataset(self, db: Session, dataset_id: str) -> None:
        dataset = self.get_dataset(db, dataset_id)
        dataset_dir = self.datasets_directory / dataset.id
        if dataset_dir.exists():
            shutil.rmtree(dataset_dir, ignore_errors=True)
        db.delete(dataset)
        db.commit()


def dataset_summary(dataset: Dataset) -> DatasetSummary:
    return DatasetSummary(
        id=dataset.id,
        original_filename=dataset.original_filename,
        file_format=dataset.file_format,
        worksheet_name=dataset.worksheet_name,
        row_count=dataset.row_count,
        column_count=dataset.column_count,
        file_size_bytes=dataset.file_size_bytes,
        memory_usage_bytes=dataset.memory_usage_bytes,
        sha256=dataset.sha256,
        encoding=dataset.encoding,
        delimiter=dataset.delimiter,
        uploaded_at=dataset.uploaded_at,
        warnings=json.loads(dataset.warnings or "[]"),
    )
