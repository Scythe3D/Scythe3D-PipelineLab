export interface TopValue {
  value: string;
  count: number;
}

export interface ColumnInfo {
  name: string;
  inferred_type: string;
  non_null_count: number;
  missing_count: number;
  unique_count: number;
  top_values: TopValue[];
}

export interface DatasetSummary {
  id: string;
  original_filename: string;
  file_format: string;
  worksheet_name: string | null;
  row_count: number;
  column_count: number;
  file_size_bytes: number;
  memory_usage_bytes: number;
  sha256: string;
  encoding: string | null;
  delimiter: string | null;
  uploaded_at: string;
  warnings: string[];
}

export interface DatasetListResponse {
  datasets: DatasetSummary[];
}

export interface DatasetDetail extends DatasetSummary {
  columns: ColumnInfo[];
  preview_rows: Array<Record<string, unknown>>;
  preview_row_count: number;
  preview_truncated: boolean;
}
