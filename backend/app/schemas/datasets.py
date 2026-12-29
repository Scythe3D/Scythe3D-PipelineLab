from pydantic import BaseModel


class TopValue(BaseModel):
    value: str
    count: int


class ColumnInfo(BaseModel):
    name: str
    inferred_type: str
    non_null_count: int
    missing_count: int
    unique_count: int
    top_values: list[TopValue] = []


class DatasetSummary(BaseModel):
    id: str
    original_filename: str
    file_format: str
    worksheet_name: str | None = None
    row_count: int
    column_count: int
    file_size_bytes: int
    memory_usage_bytes: int
    sha256: str
    encoding: str | None = None
    delimiter: str | None = None
    uploaded_at: str
    warnings: list[str] = []


class DatasetListResponse(BaseModel):
    datasets: list[DatasetSummary]


class DatasetDetail(DatasetSummary):
    columns: list[ColumnInfo]
    preview_rows: list[dict[str, object]]
    preview_row_count: int
    preview_truncated: bool
