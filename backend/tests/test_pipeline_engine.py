import uuid

import pandas as pd
import pytest

from app.pipeline.executor import execute_graph
from app.pipeline.graph import structural_errors, topological_order
from app.pipeline.handlers import NODE_REGISTRY
from app.pipeline.schemas import DeriveColumnConfig, PipelineEdge, PipelineGraph, PipelineNode, Position
from app.pipeline.types import ExecutionContext


def ctx(max_rows: int = 1000, max_columns: int = 100) -> ExecutionContext:
    return ExecutionContext(
        max_rows=max_rows,
        max_columns=max_columns,
        max_memory_bytes=10_000_000,
        dataset_loader=lambda _dataset_id: pd.DataFrame(),
    )


def run(node_type: str, config: dict, inputs: dict[str, pd.DataFrame], context: ExecutionContext | None = None):
    spec = NODE_REGISTRY[node_type]
    validated = spec.config_model.model_validate(config)
    return spec.execute(inputs, validated, context or ctx())


def test_select_rename_filter_sort_dedup() -> None:
    df = pd.DataFrame({"name": ["b", "a", "a", None], "age": [30, 20, 20, 40], "city": ["x", "y", "y", "z"]})
    selected = run("select_columns", {"columns": ["name", "age"]}, {"input": df})
    assert list(selected.frame.columns) == ["name", "age"]

    renamed = run("rename_columns", {"mapping": {"name": "full_name"}}, {"input": selected.frame})
    assert "full_name" in renamed.frame.columns

    filtered = run("filter_rows", {"column": "age", "operator": "gte", "value": 20}, {"input": renamed.frame})
    assert filtered.frame["age"].notna().all()

    sorted_result = run("sort_rows", {"columns": [{"column": "age", "direction": "desc"}], "null_placement": "last"}, {"input": filtered.frame})
    assert sorted_result.frame["age"].is_monotonic_decreasing

    deduped = run("deduplicate", {"columns": ["age"], "keep": "last"}, {"input": sorted_result.frame})
    assert deduped.frame["age"].is_unique


def test_missing_convert_and_derive_semantics() -> None:
    df = pd.DataFrame({"amount": ["1", "2", None], "label": [" A ", "b", "C"]})
    converted = run("convert_type", {"column": "amount", "target": "integer"}, {"input": df})
    assert str(converted.frame["amount"].dtype) == "Int64"

    derived = run(
        "derive_column",
        {"output_column": "amount_plus", "method": "add_constant", "column": "amount", "constant": 2},
        {"input": converted.frame},
    )
    assert derived.frame["amount_plus"].tolist()[:2] == [3, 4]

    text = run("derive_column", {"output_column": "label_trim", "method": "trim_whitespace", "column": "label"}, {"input": df})
    assert text.frame["label_trim"].tolist() == ["A", "b", "C"]

    with pytest.raises(ValueError, match="divide_constant"):
        run(
            "derive_column",
            {"output_column": "bad", "method": "divide_constant", "column": "amount", "constant": 0},
            {"input": converted.frame},
        )

    filled = run("handle_missing", {"column": "label", "strategy": "fill_value", "value": "missing"}, {"input": df})
    assert filled.frame["label"].isna().sum() == 0


def test_aggregate_is_deterministic() -> None:
    df = pd.DataFrame({"group": ["b", "a", "b", "a"], "value": [1, 2, 3, 4]})
    result = run(
        "aggregate",
        {"group_by": ["group"], "metrics": [{"name": "total", "operation": "sum", "column": "value"}, {"name": "n", "operation": "count_rows"}]},
        {"input": df},
    )
    assert result.frame["group"].tolist() == ["b", "a"]
    assert result.frame["total"].tolist() == [4.0, 6.0]


def test_join_null_keys_never_match_and_limits_apply() -> None:
    left = pd.DataFrame({"k": [1, None, 2], "lv": ["a", "b", "c"]})
    right = pd.DataFrame({"k": [None, 1, 3], "rv": ["x", "y", "z"]})
    inner = run("join", {"join_type": "inner", "left_on": ["k"], "right_on": ["k"]}, {"left": left, "right": right})
    assert len(inner.frame) == 1
    assert inner.frame.iloc[0]["lv"] == "a"

    left_join = run("join", {"join_type": "left", "left_on": ["k"], "right_on": ["k"]}, {"left": left, "right": right})
    assert len(left_join.frame) == 3
    assert left_join.metrics["null_key_rows_left"] == 1

    with pytest.raises(ValueError, match="exceeding the limit"):
        run("join", {"join_type": "inner", "left_on": ["k"], "right_on": ["k"]}, {"left": left, "right": right}, ctx(max_rows=0))

    bad_right = pd.DataFrame({"k": ["x"], "rv": [1]})
    with pytest.raises(ValueError, match="incompatible"):
        run("join", {"join_type": "inner", "left_on": ["k"], "right_on": ["k"]}, {"left": left, "right": bad_right})


def test_derive_method_enum_rejects_arbitrary_methods() -> None:
    with pytest.raises(Exception):
        DeriveColumnConfig.model_validate({"output_column": "x", "method": "eval", "column": "a"})


def _node(node_id: str, node_type: str, config: dict | None = None) -> PipelineNode:
    return PipelineNode(id=node_id, type=node_type, position=Position(x=0, y=0), config=config or {})


def _edge(edge_id: str, source: str, target: str, source_port: str = "output", target_port: str = "input") -> PipelineEdge:
    return PipelineEdge(id=edge_id, source={"nodeId": source, "port": source_port}, target={"nodeId": target, "port": target_port})


def test_graph_validation_rules() -> None:
    a, b, c = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    graph = PipelineGraph(
        nodes=[_node(a, "dataset", {"dataset_id": "x"}), _node(b, "select_columns", {"columns": ["a"]}), _node(c, "select_columns", {"columns": ["a"]})],
        edges=[_edge("e1", a, b), _edge("e2", a, b), _edge("e3", c, b)],
    )
    errors, _, order = structural_errors(graph)
    assert any("Duplicate edge" in error["message"] for error in errors)
    assert len(order) == 3

    cyclic = PipelineGraph(nodes=[_node(a, "select_columns", {"columns": ["a"]}), _node(b, "select_columns", {"columns": ["a"]})], edges=[_edge("e1", a, b), _edge("e2", b, a)])
    errors, _, _ = structural_errors(cyclic)
    assert any("cycle" in error["message"].lower() for error in errors)

    missing_port = PipelineGraph(nodes=[_node(a, "select_columns", {"columns": ["a"]})], edges=[])
    errors, _, _ = structural_errors(missing_port)
    assert any("input" in error["message"] for error in errors)

    bad_config = PipelineGraph(nodes=[_node(a, "dataset", {"dataset_id": ""})], edges=[])
    errors, _, _ = structural_errors(bad_config)
    assert errors
