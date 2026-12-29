import { describe, expect, it } from 'vitest';
import { flowToGraph, graphToFlow, portsForType, topologicalOrder } from './pipeline';
import type { PipelineGraph } from '../types/pipeline';

const graph: PipelineGraph = {
  version: 1,
  nodes: [
    { id: 'a', type: 'dataset', position: { x: 0, y: 0 }, config: { dataset_id: 'd1' } },
    { id: 'b', type: 'select_columns', position: { x: 200, y: 0 }, config: { columns: ['name'] } },
    { id: 'c', type: 'export_node', position: { x: 400, y: 0 }, config: { format: 'csv' } },
  ],
  edges: [
    { id: 'e1', source: { nodeId: 'a', port: 'output' }, target: { nodeId: 'b', port: 'input' } },
    { id: 'e2', source: { nodeId: 'b', port: 'output' }, target: { nodeId: 'c', port: 'input' } },
  ],
};

describe('pipeline graph helpers', () => {
  it('converts graph to flow and back without losing config or ports', () => {
    const flow = graphToFlow(graph);
    expect(flow.nodes).toHaveLength(3);
    expect(flow.edges[0].sourceHandle).toBe('output');
    expect(flow.edges[0].targetHandle).toBe('input');
    const roundTrip = flowToGraph(flow.nodes, flow.edges);
    expect(roundTrip).toEqual(graph);
  });

  it('computes deterministic topological order and rejects cycles', () => {
    expect(topologicalOrder(graph.nodes, graph.edges)).toEqual(['a', 'b', 'c']);
    const cyclic: PipelineGraph = {
      version: 1,
      nodes: [
        { id: 'x', type: 'select_columns', position: { x: 0, y: 0 }, config: { columns: ['a'] } },
        { id: 'y', type: 'select_columns', position: { x: 0, y: 0 }, config: { columns: ['a'] } },
      ],
      edges: [
        { id: 'e1', source: { nodeId: 'x', port: 'output' }, target: { nodeId: 'y', port: 'input' } },
        { id: 'e2', source: { nodeId: 'y', port: 'output' }, target: { nodeId: 'x', port: 'input' } },
      ],
    };
    expect(topologicalOrder(cyclic.nodes, cyclic.edges)).toEqual([]);
  });

  it('exposes expected ports for source, transform, join, and export nodes', () => {
    expect(portsForType('dataset')).toEqual({ inputs: [], outputs: ['output'] });
    expect(portsForType('join')).toEqual({ inputs: ['left', 'right'], outputs: ['output'] });
    expect(portsForType('export_node')).toEqual({ inputs: ['input'], outputs: [] });
    expect(portsForType('select_columns')).toEqual({ inputs: ['input'], outputs: ['output'] });
  });
});
