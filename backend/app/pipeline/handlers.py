from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype, is_object_dtype, is_string_dtype

from app.pipeline.schemas import (
    AggregateConfig,
    AggregateMetric,
    ConvertTypeConfig,
    DatasetConfig,
    DeduplicateConfig,
    DeriveColumnConfig,
    ExportNodeConfig,
    FilterRowsConfig,
    HandleMissingConfig,
    JoinConfig,
    RenameColumnsConfig,
    SelectColumnsConfig,
    SortRowsConfig,
    StrictConfig,
)
from app.pipeline.types import ExecutionContext, NodeResult, frame_schema


@dataclass(frozen=True)
class HandlerSpec:
    input_ports: list[str]
    output_ports: list[str]
    config_model: type[StrictConfig]
    execute: Callable[[dict[str, pd.DataFrame], StrictConfig, ExecutionContext], NodeResult]


def _missing(df: pd.DataFrame, columns: list[str]) -> list[str]:
    return [column for column in columns if column not in df.columns]


def _require_columns(df: pd.DataFrame, columns: list[str]) -> None:
    missing = _missing(df, columns)
    if missing:
        raise ValueError(f"Missing column(s): {', '.join(missing)}")


def _single(df: pd.DataFrame, inputs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    frame = inputs.get("input")
    if frame is None:
        raise ValueError("Missing required input 'input'.")
    return frame


def _numeric(df: pd.DataFrame, column: str) -> pd.Series:
    series = df[column]
    if is_bool_dtype(series) or not (is_numeric_dtype(series) or is_object_dtype(series) or is_string_dtype(series)):
        raise ValueError(f"Column '{column}' is not numeric-compatible. Add a convert_type node if needed.")
    if is_numeric_dtype(series) and not is_bool_dtype(series):
        return series
    converted = pd.to_numeric(series, errors="coerce")
    introduced = converted.isna() & series.notna()
    if introduced.any():
        sample = series[introduced].head(5).tolist()
        raise ValueError(f"Column '{column}' contains non-numeric values: {sample}")
    return converted


def _text(df: pd.DataFrame, column: str) -> pd.Series:
    series = df[column]
    if not (is_object_dtype(series) or is_string_dtype(series)):
        raise ValueError(f"Column '{column}' is not text-compatible. Add a convert_type node if needed.")
    return series


def _exec_dataset(inputs, config: DatasetConfig, context: ExecutionContext) -> NodeResult:
    frame = context.dataset_loader(config.dataset_id)
    return NodeResult(frame=frame.copy(), schema=frame_schema(frame), metrics={"source": "dataset", "dataset_id": config.dataset_id})


def _exec_export(inputs, config: ExportNodeConfig, context: ExecutionContext) -> NodeResult:
    frame = inputs["input"]
    return NodeResult(
        frame=frame.copy(),
        schema=[],
        metrics={"format": config.format, "filename": config.filename, "rows": int(len(frame)), "columns": int(frame.shape[1])},
    )


def _exec_select(inputs, config: SelectColumnsConfig, context: ExecutionContext) -> NodeResult:
    df = _single(df=None, inputs=inputs) if False else inputs["input"]
    _require_columns(df, config.columns)
    out = df[config.columns].copy()
    return NodeResult(frame=out, schema=frame_schema(out), metrics={"selected_columns": len(config.columns)})


def _exec_rename(inputs, config: RenameColumnsConfig, context: ExecutionContext) -> NodeResult:
    df = inputs["input"]
    _require_columns(df, list(config.mapping.keys()))
    targets = list(config.mapping.values())
    existing = set(df.columns)
    for target in targets:
        if target in existing and target not in config.mapping:
            raise ValueError(f"Rename target '{target}' collides with an existing column.")
    out = df.rename(columns=config.mapping).copy()
    if out.columns.duplicated().any():
        raise ValueError("Rename produced duplicate column names.")
    return NodeResult(frame=out, schema=frame_schema(out), metrics={"renamed_columns": len(config.mapping)})


def _exec_filter(inputs, config: FilterRowsConfig, context: ExecutionContext) -> NodeResult:
    df = inputs["input"]
    _require_columns(df, [config.column])
    series = df[config.column]
    op = config.operator
    if op == "is_null":
        mask = series.isna()
    elif op == "not_null":
        mask = series.notna()
    elif op == "in_list":
        mask = series.isin(config.values or []) & series.notna()
    elif op in {"contains", "starts_with", "ends_with"}:
        text = _text(df, config.column)
        value = str(config.value)
        if op == "contains":
            mask = text.astype("string").str.contains(value, na=False, regex=False)
        elif op == "starts_with":
            mask = text.astype("string").str.startswith(value, na=False)
        else:
            mask = text.astype("string").str.endswith(value, na=False)
    else:
        value = config.value
        if op in {"gt", "gte", "lt", "lte"}:
            numeric = _numeric(df, config.column)
            if op == "gt":
                mask = (numeric > value) & numeric.notna()
            elif op == "gte":
                mask = (numeric >= value) & numeric.notna()
            elif op == "lt":
                mask = (numeric < value) & numeric.notna()
            else:
                mask = (numeric <= value) & numeric.notna()
        else:
            base = series.notna()
            if op == "eq":
                mask = (series == value) & base
            elif op == "ne":
                mask = (series != value) & base
            else:
                raise ValueError(f"Unsupported filter operator '{op}'.")
    out = df.loc[mask.fillna(False).astype(bool)].copy()
    return NodeResult(frame=out, schema=frame_schema(out), metrics={"input_rows": len(df), "output_rows": len(out)})


def _exec_sort(inputs, config: SortRowsConfig, context: ExecutionContext) -> NodeResult:
    df = inputs["input"]
    columns = [key.column for key in config.columns]
    _require_columns(df, columns)
    out = df.sort_values(
        by=columns,
        ascending=[key.direction == "asc" for key in config.columns],
        kind="mergesort",
        na_position=config.null_placement,
    ).reset_index(drop=True)
    return NodeResult(frame=out, schema=frame_schema(out), metrics={"sorted_columns": columns})


def _exec_deduplicate(inputs, config: DeduplicateConfig, context: ExecutionContext) -> NodeResult:
    df = inputs["input"]
    subset = config.columns or list(df.columns)
    _require_columns(df, subset)
    out = df.drop_duplicates(subset=subset, keep=config.keep).reset_index(drop=True)
    return NodeResult(frame=out, schema=frame_schema(out), metrics={"input_rows": len(df), "output_rows": len(out), "subset": subset})


def _exec_handle_missing(inputs, config: HandleMissingConfig, context: ExecutionContext) -> NodeResult:
    df = inputs["input"]
    _require_columns(df, [config.column])
    out = df.copy()
    series = out[config.column]
    if config.strategy == "drop_rows":
        out = out.loc[series.notna()].copy()
    elif config.strategy == "fill_value":
        out[config.column] = series.fillna(config.value)
    elif config.strategy in {"mean", "median"}:
        numeric = _numeric(df, config.column)
        fill = float(numeric.mean() if config.strategy == "mean" else numeric.median())
        out[config.column] = series.fillna(fill)
    elif config.strategy == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"Column '{config.column}' has no non-missing value for mode fill.")
        out[config.column] = series.fillna(modes.iloc[0])
    return NodeResult(frame=out, schema=frame_schema(out), metrics={"strategy": config.strategy, "column": config.column})


def _convert_series(series: pd.Series, column: str, target: str) -> pd.Series:
    if target == "text":
        return series.map(lambda value: None if pd.isna(value) else str(value))
    if target in {"integer", "number"}:
        converted = pd.to_numeric(series, errors="coerce")
        introduced = converted.isna() & series.notna()
        if introduced.any():
            sample = series[introduced].head(5).tolist()
            raise ValueError(f"Column '{column}' has {int(introduced.sum())} value(s) that cannot convert to {target}: {sample}")
        return converted.astype("Int64" if target == "integer" else "Float64")
    if target == "boolean":
        if is_bool_dtype(series):
            return series.astype("boolean")
        def to_bool(value):
            if pd.isna(value):
                return pd.NA
            if isinstance(value, bool):
                return value
            text = str(value).strip().lower()
            if text in {"true", "1", "yes"}:
                return True
            if text in {"false", "0", "no"}:
                return False
            raise ValueError(f"Column '{column}' value {value!r} cannot convert to boolean")
        try:
            return series.map(to_bool).astype("boolean")
        except ValueError as exc:
            raise ValueError(f"Column '{column}' cannot convert to boolean: {exc}") from exc
    if target == "date":
        converted = pd.to_datetime(series, errors="coerce")
        introduced = converted.isna() & series.notna()
        if introduced.any():
            sample = series[introduced].head(5).tolist()
            raise ValueError(f"Column '{column}' has {int(introduced.sum())} value(s) that cannot convert to {target}: {sample}")
        return converted.dt.normalize()
    raise ValueError(f"Unsupported conversion target '{target}'.")


def _exec_convert(inputs, config: ConvertTypeConfig, context: ExecutionContext) -> NodeResult:
    df = inputs["input"]
    _require_columns(df, [config.column])
    out = df.copy()
    out[config.column] = _convert_series(df[config.column], config.column, config.target)
    return NodeResult(frame=out, schema=frame_schema(out), metrics={"column": config.column, "target": config.target})


def _exec_derive(inputs, config: DeriveColumnConfig, context: ExecutionContext) -> NodeResult:
    df = inputs["input"]
    if config.output_column in df.columns:
        raise ValueError(f"Output column '{config.output_column}' already exists.")
    out = df.copy()
    method = config.method
    if method in {"add_constant", "subtract_constant", "multiply_constant", "divide_constant"}:
        _require_columns(df, [config.column])
        constant = float(config.constant)
        if not math.isfinite(constant):
            raise ValueError("Constant must be finite.")
        if method == "divide_constant" and constant == 0:
            raise ValueError("divide_constant constant cannot be zero.")
        numeric = _numeric(df, config.column)
        if method == "add_constant":
            out[config.output_column] = numeric + constant
        elif method == "subtract_constant":
            out[config.output_column] = numeric - constant
        elif method == "multiply_constant":
            out[config.output_column] = numeric * constant
        else:
            out[config.output_column] = numeric / constant
    elif method == "concat_columns":
        _require_columns(df, config.columns)
        parts = df[config.columns].astype("string").fillna("")
        out[config.output_column] = parts.apply(lambda row: config.separator.join(row), axis=1)
    else:
        _require_columns(df, [config.column])
        series = df[config.column]
        if method == "lowercase":
            out[config.output_column] = series.map(lambda value: None if pd.isna(value) else str(value).lower())
        elif method == "uppercase":
            out[config.output_column] = series.map(lambda value: None if pd.isna(value) else str(value).upper())
        elif method == "trim_whitespace":
            out[config.output_column] = series.map(lambda value: None if pd.isna(value) else str(value).strip())
    return NodeResult(frame=out, schema=frame_schema(out), metrics={"method": method, "output_column": config.output_column})


def _metric_value(group: pd.DataFrame, metric: AggregateMetric) -> Any:
    op = metric.operation
    if op == "count_rows":
        return len(group)
    _require_columns(group, [metric.column or ""])
    series = group[metric.column]
    if op == "count":
        return int(series.count())
    if op == "nunique":
        return int(series.nunique(dropna=True))
    numeric = _numeric(group, metric.column or "")
    if op == "sum":
        return float(numeric.sum())
    if op == "mean":
        return float(numeric.mean())
    if op == "min":
        return float(numeric.min())
    if op == "max":
        return float(numeric.max())
    raise ValueError(f"Unsupported aggregate operation '{op}'.")


def _exec_aggregate(inputs, config: AggregateConfig, context: ExecutionContext) -> NodeResult:
    df = inputs["input"]
    _require_columns(df, config.group_by + [metric.column for metric in config.metrics if metric.column])
    output_columns = list(config.group_by) + [metric.name for metric in config.metrics]
    if len(output_columns) != len(set(output_columns)):
        raise ValueError("Aggregate output column names must be unique.")
    rows: list[dict[str, Any]] = []
    if config.group_by:
        grouped = df.groupby(config.group_by, dropna=False, sort=False)
        for key, group in grouped:
            key_tuple = key if isinstance(key, tuple) else (key,)
            record = dict(zip(config.group_by, key_tuple))
            for metric in config.metrics:
                record[metric.name] = _metric_value(group, metric)
            rows.append(record)
    else:
        record = {}
        for metric in config.metrics:
            record[metric.name] = _metric_value(df, metric)
        rows.append(record)
    out = pd.DataFrame(rows, columns=output_columns)
    return NodeResult(frame=out, schema=frame_schema(out), metrics={"groups": len(rows), "metrics": len(config.metrics)})


def _key_kind(series: pd.Series) -> str:
    dtype = series.dtype
    kind = getattr(dtype, "kind", "O")
    if kind in {"i", "u", "f"} and not is_bool_dtype(series):
        return "numeric"
    if is_bool_dtype(series) or kind == "b":
        return "boolean"
    if is_datetime64_any_dtype(series):
        return "datetime"
    if is_object_dtype(series) or is_string_dtype(series):
        return "text"
    return "other"


def _key_counts(df: pd.DataFrame, keys: list[str]) -> dict[tuple[Any, ...], int]:
    if not keys:
        return {}
    grouped = df.groupby(keys, dropna=False, sort=False).size()
    counts: dict[tuple[Any, ...], int] = {}
    for key, count in grouped.items():
        key_tuple = key if isinstance(key, tuple) else (key,)
        counts[key_tuple] = int(count)
    return counts


def _join_estimate(left_counts, right_counts, invalid_left: int, invalid_right: int, join_type: str) -> int:
    common = set(left_counts) & set(right_counts)
    matched = sum(left_counts[key] * right_counts[key] for key in common)
    unmatched_left = sum(count for key, count in left_counts.items() if key not in right_counts)
    unmatched_right = sum(count for key, count in right_counts.items() if key not in left_counts)
    if join_type == "inner":
        return matched
    if join_type == "left":
        return matched + unmatched_left + invalid_left
    if join_type == "right":
        return matched + unmatched_right + invalid_right
    return matched + unmatched_left + unmatched_right + invalid_left + invalid_right


def _exec_join(inputs, config: JoinConfig, context: ExecutionContext) -> NodeResult:
    left = inputs.get("left")
    right = inputs.get("right")
    if left is None or right is None:
        raise ValueError("Join requires 'left' and 'right' inputs.")
    _require_columns(left, config.left_on)
    _require_columns(right, config.right_on)
    for lkey, rkey in zip(config.left_on, config.right_on):
        lkind, rkind = _key_kind(left[lkey]), _key_kind(right[rkey])
        compatible = lkind == rkind or (lkind == "numeric" and rkind == "numeric")
        if not compatible:
            raise ValueError(
                f"Join key types are incompatible: '{lkey}' is {lkind}, '{rkey}' is {rkind}. Add a convert_type node if needed."
            )

    left_valid = left[config.left_on].notna().all(axis=1)
    right_valid = right[config.right_on].notna().all(axis=1)
    lv = left.loc[left_valid].copy()
    rv = right.loc[right_valid].copy()
    invalid_left = int((~left_valid).sum())
    invalid_right = int((~right_valid).sum())

    left_counts = _key_counts(lv, config.left_on)
    right_counts = _key_counts(rv, config.right_on)
    estimated = _join_estimate(left_counts, right_counts, invalid_left, invalid_right, config.join_type)
    estimated_columns = left.shape[1] + right.shape[1]
    if estimated > context.max_rows:
        raise ValueError(f"Join would produce about {estimated} rows, exceeding the limit of {context.max_rows}. No truncation is performed.")
    if estimated_columns > context.max_columns:
        raise ValueError(f"Join would produce about {estimated_columns} columns, exceeding the limit of {context.max_columns}.")
    if estimated * max(1, estimated_columns) * 8 > context.max_memory_bytes:
        raise ValueError("Join is estimated to exceed the memory budget. No truncation is performed.")

    suffixes = ("_x", "_y")
    left_empty = lv.iloc[0:0]
    right_empty = rv.iloc[0:0]
    join_type = config.join_type
    if join_type == "inner":
        out = lv.merge(rv, how="inner", left_on=config.left_on, right_on=config.right_on, suffixes=suffixes)
    elif join_type == "left":
        out = lv.merge(rv, how="left", left_on=config.left_on, right_on=config.right_on, suffixes=suffixes)
        extra = left.loc[~left_valid].merge(right_empty, how="left", left_on=config.left_on, right_on=config.right_on, suffixes=suffixes)
        extra = extra.reindex(columns=out.columns)
        out = pd.concat([out, extra], ignore_index=True, sort=False)
    elif join_type == "right":
        out = lv.merge(rv, how="right", left_on=config.left_on, right_on=config.right_on, suffixes=suffixes)
        extra = left_empty.merge(right.loc[~right_valid], how="right", left_on=config.left_on, right_on=config.right_on, suffixes=suffixes)
        extra = extra.reindex(columns=out.columns)
        out = pd.concat([out, extra], ignore_index=True, sort=False)
    else:
        out = lv.merge(rv, how="full", left_on=config.left_on, right_on=config.right_on, suffixes=suffixes)
        extra_left = left.loc[~left_valid].merge(right_empty, how="left", left_on=config.left_on, right_on=config.right_on, suffixes=suffixes)
        extra_right = left_empty.merge(right.loc[~right_valid], how="right", left_on=config.left_on, right_on=config.right_on, suffixes=suffixes)
        extra_left = extra_left.reindex(columns=out.columns)
        extra_right = extra_right.reindex(columns=out.columns)
        out = pd.concat([out, extra_left, extra_right], ignore_index=True, sort=False)

    if len(out) > context.max_rows:
        raise ValueError(f"Join produced {len(out)} rows, exceeding the limit of {context.max_rows}. Partial results were discarded.")
    if out.shape[1] > context.max_columns:
        raise ValueError(f"Join produced {out.shape[1]} columns, exceeding the limit of {context.max_columns}.")
    if len(out) * max(1, out.shape[1]) * 8 > context.max_memory_bytes:
        raise ValueError("Join output exceeds the memory budget. Partial results were discarded.")

    duplicate_groups = sum(1 for count in left_counts.values() if count > 1) + sum(1 for count in right_counts.values() if count > 1)
    max_multiplicity = max([1, *left_counts.values(), *right_counts.values()])
    warnings: list[str] = []
    if matched := sum(left_counts[key] * right_counts[key] for key in set(left_counts) & set(right_counts)):
        if matched > 10000:
            warnings.append(f"Join has high-cardinality expansion ({matched} estimated matched rows).")
    return NodeResult(
        frame=out,
        schema=frame_schema(out),
        metrics={
            "join_type": join_type,
            "left_rows": len(left),
            "right_rows": len(right),
            "output_rows": len(out),
            "estimated_rows": estimated,
            "null_key_rows_left": invalid_left,
            "null_key_rows_right": invalid_right,
            "duplicate_key_groups": duplicate_groups,
            "max_key_multiplicity": max_multiplicity,
        },
        warnings=warnings,
    )


EXECUTORS: dict[str, Callable[[dict[str, pd.DataFrame], StrictConfig, ExecutionContext], NodeResult]] = {
    "dataset": _exec_dataset,
    "export_node": _exec_export,
    "select_columns": _exec_select,
    "rename_columns": _exec_rename,
    "filter_rows": _exec_filter,
    "sort_rows": _exec_sort,
    "deduplicate": _exec_deduplicate,
    "handle_missing": _exec_handle_missing,
    "convert_type": _exec_convert,
    "derive_column": _exec_derive,
    "aggregate": _exec_aggregate,
    "join": _exec_join,
}

_PORTS: dict[str, tuple[list[str], list[str], type[StrictConfig]]] = {
    "dataset": ([], ["output"], DatasetConfig),
    "select_columns": (["input"], ["output"], SelectColumnsConfig),
    "rename_columns": (["input"], ["output"], RenameColumnsConfig),
    "filter_rows": (["input"], ["output"], FilterRowsConfig),
    "sort_rows": (["input"], ["output"], SortRowsConfig),
    "deduplicate": (["input"], ["output"], DeduplicateConfig),
    "handle_missing": (["input"], ["output"], HandleMissingConfig),
    "convert_type": (["input"], ["output"], ConvertTypeConfig),
    "derive_column": (["input"], ["output"], DeriveColumnConfig),
    "aggregate": (["input"], ["output"], AggregateConfig),
    "join": (["left", "right"], ["output"], JoinConfig),
    "export_node": (["input"], [], ExportNodeConfig),
}

NODE_REGISTRY: dict[str, HandlerSpec] = {
    node_type: HandlerSpec(input_ports=ports[0], output_ports=ports[1], config_model=ports[2], execute=EXECUTORS[node_type])
    for node_type, ports in _PORTS.items()
}


def node_catalog() -> list[dict[str, Any]]:
    return [
        {
            "type": node_type,
            "label": node_type.replace("_", " ").title(),
            "input_ports": spec.input_ports,
            "output_ports": spec.output_ports,
            "config_schema": spec.config_model.model_json_schema(),
        }
        for node_type, spec in NODE_REGISTRY.items()
    ]
