from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd


@dataclass
class NodeResult:
    frame: pd.DataFrame
    schema: list[dict[str, str]] = field(default_factory=list)
    metrics: dict[str, object] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ExecutionContext:
    max_rows: int
    max_columns: int
    max_memory_bytes: int
    dataset_loader: Callable[[str], pd.DataFrame]


def frame_schema(df: pd.DataFrame) -> list[dict[str, str]]:
    return [{"name": str(column), "type": _dtype_name(df[column])} for column in df.columns]


def _dtype_name(series: pd.Series) -> str:
    dtype = series.dtype
    kind = getattr(dtype, "kind", "O")
    if kind == "b":
        return "boolean"
    if kind in {"i", "u"}:
        return "integer"
    if kind == "f":
        return "float"
    if kind == "M":
        return "datetime"
    if kind == "m":
        return "timedelta"
    if kind == "c":
        return "complex"
    return "text"
