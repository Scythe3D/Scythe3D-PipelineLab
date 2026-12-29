from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Position(BaseModel):
    x: float = 0
    y: float = 0


class PipelineNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    label: str | None = None
    position: Position = Field(default_factory=Position)
    config: dict[str, Any] = Field(default_factory=dict)


class EdgeEndpoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nodeId: str
    port: str


class PipelineEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    source: EdgeEndpoint
    target: EdgeEndpoint


class PipelineGraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = 1
    nodes: list[PipelineNode] = Field(default_factory=list, max_length=100)
    edges: list[PipelineEdge] = Field(default_factory=list, max_length=100)


class StrictConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DatasetConfig(StrictConfig):
    dataset_id: str = Field(min_length=1)


class SelectColumnsConfig(StrictConfig):
    columns: list[str] = Field(min_length=1)


class RenameColumnsConfig(StrictConfig):
    mapping: dict[str, str] = Field(min_length=1)

    @field_validator("mapping")
    @classmethod
    def targets_are_valid(cls, value: dict[str, str]) -> dict[str, str]:
        targets = list(value.values())
        if any(not target.strip() for target in targets):
            raise ValueError("Rename targets cannot be empty.")
        if len(targets) != len(set(targets)):
            raise ValueError("Rename targets must be unique.")
        return value


FilterOperator = Literal[
    "eq",
    "ne",
    "gt",
    "gte",
    "lt",
    "lte",
    "contains",
    "starts_with",
    "ends_with",
    "in_list",
    "is_null",
    "not_null",
]


class FilterRowsConfig(StrictConfig):
    column: str = Field(min_length=1)
    operator: FilterOperator
    value: Any = None
    values: list[Any] | None = None

    @model_validator(mode="after")
    def value_matches_operator(self):
        if self.operator in {"is_null", "not_null"}:
            return self
        if self.operator == "in_list":
            if not self.values:
                raise ValueError("in_list requires a non-empty values list.")
            return self
        if self.value is None:
            raise ValueError(f"Operator '{self.operator}' requires a value.")
        return self


class SortKey(StrictConfig):
    column: str = Field(min_length=1)
    direction: Literal["asc", "desc"] = "asc"


class SortRowsConfig(StrictConfig):
    columns: list[SortKey] = Field(min_length=1)
    null_placement: Literal["first", "last"] = "last"


class DeduplicateConfig(StrictConfig):
    columns: list[str] = Field(default_factory=list)
    keep: Literal["first", "last"] = "first"


class HandleMissingConfig(StrictConfig):
    column: str = Field(min_length=1)
    strategy: Literal["drop_rows", "fill_value", "mean", "median", "mode"]
    value: Any = None

    @model_validator(mode="after")
    def value_required_for_fill(self):
        if self.strategy == "fill_value" and self.value is None:
            raise ValueError("fill_value requires a non-null value.")
        return self


class ConvertTypeConfig(StrictConfig):
    column: str = Field(min_length=1)
    target: Literal["text", "integer", "number", "boolean", "date"]


DeriveMethod = Literal[
    "add_constant",
    "subtract_constant",
    "multiply_constant",
    "divide_constant",
    "concat_columns",
    "lowercase",
    "uppercase",
    "trim_whitespace",
]


class DeriveColumnConfig(StrictConfig):
    output_column: str = Field(min_length=1)
    method: DeriveMethod
    column: str | None = None
    columns: list[str] = Field(default_factory=list)
    constant: float | None = None
    separator: str = " "

    @model_validator(mode="after")
    def method_inputs_are_valid(self):
        if self.method in {"add_constant", "subtract_constant", "multiply_constant", "divide_constant"}:
            if not self.column:
                raise ValueError(f"Method '{self.method}' requires column.")
            if self.constant is None:
                raise ValueError(f"Method '{self.method}' requires constant.")
        elif self.method == "concat_columns":
            if len(self.columns) < 2:
                raise ValueError("concat_columns requires at least two columns.")
        elif not self.column:
            raise ValueError(f"Method '{self.method}' requires column.")
        return self


AggregateOperation = Literal["count_rows", "count", "sum", "mean", "min", "max", "nunique"]


class AggregateMetric(StrictConfig):
    name: str = Field(min_length=1)
    operation: AggregateOperation
    column: str | None = None


class AggregateConfig(StrictConfig):
    group_by: list[str] = Field(default_factory=list)
    metrics: list[AggregateMetric] = Field(min_length=1)


JoinType = Literal["inner", "left", "right", "full"]


class JoinConfig(StrictConfig):
    join_type: JoinType = "inner"
    left_on: list[str] = Field(min_length=1)
    right_on: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def key_counts_match(self):
        if len(self.right_on) != len(self.left_on):
            raise ValueError("left_on and right_on must have the same number of keys.")
        return self


class ExportNodeConfig(StrictConfig):
    format: Literal["csv", "xlsx"] = "csv"
    filename: str | None = None


CONFIG_MODELS: dict[str, type[StrictConfig]] = {
    "dataset": DatasetConfig,
    "select_columns": SelectColumnsConfig,
    "rename_columns": RenameColumnsConfig,
    "filter_rows": FilterRowsConfig,
    "sort_rows": SortRowsConfig,
    "deduplicate": DeduplicateConfig,
    "handle_missing": HandleMissingConfig,
    "convert_type": ConvertTypeConfig,
    "derive_column": DeriveColumnConfig,
    "aggregate": AggregateConfig,
    "join": JoinConfig,
    "export_node": ExportNodeConfig,
}
