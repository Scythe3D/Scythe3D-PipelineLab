import { useMemo, useState } from 'react';
import type { PipelineEdge, PipelineNode, PipelineValidation, NodeTypeSpec } from '../../types/pipeline';
import { portsForType, topologicalOrder } from '../../lib/pipeline';

interface Props {
  catalog: NodeTypeSpec[];
  nodes: PipelineNode[];
  edges: PipelineEdge[];
  selectedId: string | null;
  validation: PipelineValidation | null;
  onAdd: (type: string) => void;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
  onConnect: (sourceId: string, targetId: string, targetPort: string) => void;
}

export default function NodeListPanel({ catalog, nodes, edges, selectedId, validation, onAdd, onSelect, onDelete, onConnect }: Props) {
  const [sourceId, setSourceId] = useState('');
  const [targetId, setTargetId] = useState('');
  const [targetPort, setTargetPort] = useState('input');

  const order = useMemo(() => topologicalOrder(nodes, edges), [nodes, edges]);
  const nodeById = useMemo(() => new Map(nodes.map((node) => [node.id, node])), [nodes]);
  const sources = nodes.filter((node) => portsForType(node.type, catalog).outputs.length > 0);
  const targets = nodes.filter((node) => portsForType(node.type, catalog).inputs.length > 0);
  const targetPorts = useMemo(() => {
    const node = nodes.find((item) => item.id === targetId);
    return node ? portsForType(node.type, catalog).inputs : [];
  }, [catalog, nodes, targetId]);

  function handleTargetChange(id: string) {
    setTargetId(id);
    const node = nodes.find((item) => item.id === id);
    const ports = node ? portsForType(node.type, catalog).inputs : [];
    setTargetPort(ports[0] ?? 'input');
  }

  function submitConnection() {
    if (!sourceId || !targetId || sourceId === targetId) return;
    onConnect(sourceId, targetId, targetPort || targetPorts[0] || 'input');
  }

  return (
    <aside className="node-list-panel" aria-label="Accessible pipeline node list">
      <section>
        <h3>Add node</h3>
        <div className="node-add-grid">
          {catalog.map((spec) => (
            <button key={spec.type} type="button" className="node-add-button" onClick={() => onAdd(spec.type)}>
              {spec.label}
            </button>
          ))}
        </div>
      </section>

      <section>
        <h3>Connect nodes</h3>
        <div className="connect-form">
          <label>
            From
            <select value={sourceId} onChange={(event) => setSourceId(event.target.value)}>
              <option value="">Select source</option>
              {sources.map((node) => <option key={node.id} value={node.id}>{node.label || node.type}</option>)}
            </select>
          </label>
          <label>
            To
            <select value={targetId} onChange={(event) => handleTargetChange(event.target.value)}>
              <option value="">Select target</option>
              {targets.map((node) => <option key={node.id} value={node.id}>{node.label || node.type}</option>)}
            </select>
          </label>
          <label>
            Target port
            <select value={targetPort} onChange={(event) => setTargetPort(event.target.value)} disabled={targetPorts.length === 0}>
              {targetPorts.map((port) => <option key={port} value={port}>{port}</option>)}
            </select>
          </label>
          <button type="button" className="secondary-button" onClick={submitConnection} disabled={!sourceId || !targetId || sourceId === targetId}>
            Add connection
          </button>
        </div>
      </section>

      <section>
        <h3>Execution order</h3>
        {order.length === 0 ? <p className="muted">Add nodes to see execution order.</p> : (
          <ol className="execution-order">
            {order.map((id) => {
              const node = nodeById.get(id);
              const status = validation?.nodes[id]?.status;
              return <li key={id}>{node?.label || node?.type || id}{status ? ` (${status})` : ''}</li>;
            })}
          </ol>
        )}
      </section>

      <section>
        <h3>Nodes</h3>
        {nodes.length === 0 ? <p className="muted">No nodes yet.</p> : (
          <ul className="node-rows">
            {nodes.map((node) => {
              const status = validation?.nodes[node.id];
              return (
                <li key={node.id} className={node.id === selectedId ? 'selected' : ''}>
                  <button type="button" className="node-row-main" onClick={() => onSelect(node.id)}>
                    <span>{node.label || node.type}</span>
                    <small>{node.type.replace(/_/g, ' ')}{status ? ` · ${status.status}` : ''}</small>
                    {status?.error ? <small className="error-text">{status.error}</small> : null}
                  </button>
                  <button type="button" className="icon-button" aria-label={`Delete ${node.label || node.type}`} onClick={() => onDelete(node.id)}>×</button>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </aside>
  );
}
