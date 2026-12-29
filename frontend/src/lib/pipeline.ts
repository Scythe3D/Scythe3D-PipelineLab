import type { Edge, Node } from '@xyflow/react';
import type { PipelineEdge, PipelineGraph, PipelineNode, NodeTypeSpec } from '../types/pipeline';

export interface PipelineNodeData extends Record<string, unknown> {
  label: string;
  nodeType: string;
  config: Record<string, unknown>;
}

export type PipelineFlowNode = Node<PipelineNodeData, 'pipelineNode'>;
export type PipelineFlowEdge = Edge<Record<string, unknown>>;

export function portsForType(type: string, catalog?: NodeTypeSpec[]): { inputs: string[]; outputs: string[] } {
  const spec = catalog?.find((item) => item.type === type);
  if (spec) return { inputs: spec.input_ports, outputs: spec.output_ports };
  if (type === 'dataset') return { inputs: [], outputs: ['output'] };
  if (type === 'export_node') return { inputs: ['input'], outputs: [] };
  if (type === 'join') return { inputs: ['left', 'right'], outputs: ['output'] };
  return { inputs: ['input'], outputs: ['output'] };
}

export function graphToFlow(graph: PipelineGraph): { nodes: PipelineFlowNode[]; edges: PipelineFlowEdge[] } {
  return {
    nodes: graph.nodes.map((node) => ({
      id: node.id,
      type: 'pipelineNode',
      position: { x: node.position.x, y: node.position.y },
      data: { label: node.label || node.type, nodeType: node.type, config: node.config },
      deletable: true,
    })),
    edges: graph.edges.map((edge) => ({
      id: edge.id,
      source: edge.source.nodeId,
      target: edge.target.nodeId,
      sourceHandle: edge.source.port,
      targetHandle: edge.target.port,
    })),
  };
}

export function flowToGraph(nodes: PipelineFlowNode[], edges: PipelineFlowEdge[]): PipelineGraph {
  return {
    version: 1,
    nodes: nodes.map((node) => {
      const label = node.data.label && node.data.label !== node.data.nodeType ? node.data.label : undefined;
      return {
        id: node.id,
        type: node.data.nodeType,
        ...(label ? { label } : {}),
        position: { x: node.position.x, y: node.position.y },
        config: node.data.config,
      };
    }),
    edges: edges.map((edge) => ({
      id: edge.id,
      source: { nodeId: edge.source, port: edge.sourceHandle ?? 'output' },
      target: { nodeId: edge.target, port: edge.targetHandle ?? 'input' },
    })),
  };
}

export function topologicalOrder(nodes: PipelineNode[], edges: PipelineEdge[]): string[] {
  const ids = new Set(nodes.map((node) => node.id));
  const indegree = new Map<string, number>(nodes.map((node) => [node.id, 0]));
  const adjacency = new Map<string, string[]>(nodes.map((node) => [node.id, []]));
  const seen = new Set<string>();
  for (const edge of edges) {
    const key = `${edge.source.nodeId}:${edge.source.port}:${edge.target.nodeId}:${edge.target.port}`;
    if (!ids.has(edge.source.nodeId) || !ids.has(edge.target.nodeId) || seen.has(key)) continue;
    seen.add(key);
    adjacency.get(edge.source.nodeId)?.push(edge.target.nodeId);
    indegree.set(edge.target.nodeId, (indegree.get(edge.target.nodeId) ?? 0) + 1);
  }
  const index = new Map(nodes.map((node, i) => [node.id, i]));
  const queue = nodes.filter((node) => (indegree.get(node.id) ?? 0) === 0).sort((a, b) => (index.get(a.id) ?? 0) - (index.get(b.id) ?? 0));
  const order: string[] = [];
  while (queue.length) {
    const node = queue.shift()!;
    order.push(node.id);
    for (const target of adjacency.get(node.id) ?? []) {
      const next = (indegree.get(target) ?? 0) - 1;
      indegree.set(target, next);
      if (next === 0) {
        const targetNode = nodes.find((item) => item.id === target)!;
        queue.push(targetNode);
        queue.sort((a, b) => (index.get(a.id) ?? 0) - (index.get(b.id) ?? 0));
      }
    }
  }
  return order.length === nodes.length ? order : [];
}
