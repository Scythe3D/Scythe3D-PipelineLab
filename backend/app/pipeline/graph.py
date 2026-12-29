from __future__ import annotations

import uuid
from collections import defaultdict, deque

from app.pipeline.schemas import CONFIG_MODELS, PipelineGraph


def _port_map(node_type: str) -> tuple[list[str], list[str]]:
    from app.pipeline.handlers import NODE_REGISTRY

    spec = NODE_REGISTRY[node_type]
    return spec.input_ports, spec.output_ports


def structural_errors(graph: PipelineGraph) -> tuple[list[dict[str, str]], list[str], list[str]]:
    errors: list[dict[str, str]] = []
    warnings: list[str] = []
    if graph.version != 1:
        errors.append({"node_id": "", "port": "", "message": f"Unsupported graph version {graph.version}."})

    node_ids = [node.id for node in graph.nodes]
    if len(node_ids) != len(set(node_ids)):
        errors.append({"node_id": "", "port": "", "message": "Node IDs must be unique."})
    node_types = {node.id: node.type for node in graph.nodes}
    node_ports = {node.id: _port_map(node.type) if node.type in NODE_TYPES else ([], []) for node in graph.nodes}

    for node in graph.nodes:
        try:
            uuid.UUID(node.id)
        except Exception:
            errors.append({"node_id": node.id, "port": "", "message": "Node ID must be a UUID."})
        if node.type not in NODE_TYPES:
            errors.append({"node_id": node.id, "port": "", "message": f"Unknown node type '{node.type}'."})
            continue
        model = CONFIG_MODELS.get(node.type)
        if model is None:
            errors.append({"node_id": node.id, "port": "", "message": f"Node type '{node.type}' has no config schema."})
            continue
        try:
            model.model_validate(node.config)
        except Exception as exc:
            errors.append({"node_id": node.id, "port": "", "message": f"Invalid configuration: {exc}"})

    edge_keys = set()
    incoming: dict[str, list[str]] = defaultdict(list)
    outgoing: dict[str, list[str]] = defaultdict(list)
    indegree = {node_id: 0 for node_id in node_ids}

    for edge in graph.edges:
        src, dst = edge.source, edge.target
        if src.nodeId not in node_types or dst.nodeId not in node_types:
            errors.append({"node_id": edge.id, "port": "", "message": "Edge references a missing node."})
            continue
        src_inputs, src_outputs = node_ports.get(src.nodeId, ([], []))
        dst_inputs, dst_outputs = node_ports.get(dst.nodeId, ([], []))
        if src.port not in src_outputs:
            errors.append({"node_id": src.nodeId, "port": src.port, "message": f"Node '{src.nodeId}' has no output port '{src.port}'."})
        if dst.port not in dst_inputs:
            errors.append({"node_id": dst.nodeId, "port": dst.port, "message": f"Node '{dst.nodeId}' has no input port '{dst.port}'."})
        key = (src.nodeId, src.port, dst.nodeId, dst.port)
        if key in edge_keys:
            errors.append({"node_id": edge.id, "port": dst.port, "message": "Duplicate edge between the same ports."})
        edge_keys.add(key)
        incoming[dst.nodeId].append(src.nodeId)
        outgoing[src.nodeId].append(dst.nodeId)
        indegree[dst.nodeId] += 1

    for node in graph.nodes:
        required_inputs, _ = node_ports.get(node.id, ([], []))
        connected = {edge.target.port for edge in graph.edges if edge.target.nodeId == node.id}
        for port in required_inputs:
            if port not in connected:
                errors.append({"node_id": node.id, "port": port, "message": f"Required input port '{port}' is not connected."})

    order = topological_order(graph, errors)
    return errors, warnings, order


def topological_order(graph: PipelineGraph, errors: list[dict[str, str]] | None = None) -> list[str]:
    indegree: dict[str, int] = {node.id: 0 for node in graph.nodes}
    adjacency: dict[str, list[str]] = defaultdict(list)
    node_types = {node.id: node.type for node in graph.nodes}
    seen_edges: set[tuple[str, str, str, str]] = set()
    for edge in graph.edges:
        key = (edge.source.nodeId, edge.source.port, edge.target.nodeId, edge.target.port)
        if key in seen_edges:
            continue
        seen_edges.add(key)
        if edge.source.nodeId in node_types and edge.target.nodeId in node_types:
            adjacency[edge.source.nodeId].append(edge.target.nodeId)
            indegree[edge.target.nodeId] += 1
    queue = deque(sorted(node_id for node_id, degree in indegree.items() if degree == 0))
    order: list[str] = []
    while queue:
        node_id = queue.popleft()
        order.append(node_id)
        for target in sorted(adjacency[node_id]):
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    if len(order) != len(graph.nodes):
        if errors is not None:
            errors.append({"node_id": "", "port": "", "message": "Pipeline graph contains a cycle."})
        return []
    return order


NODE_TYPES = set(CONFIG_MODELS)
