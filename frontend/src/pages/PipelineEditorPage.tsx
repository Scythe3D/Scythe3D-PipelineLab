import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Background, Controls, ReactFlow, addEdge, useEdgesState, useNodesState } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import NodeInspector from '../components/pipeline/NodeInspector';
import NodeListPanel from '../components/pipeline/NodeListPanel';
import PipelineNodeView from '../components/pipeline/PipelineNodeView';
import { ApiError, artifactDownloadUrl, cancelRun, createPipeline, createRun, getPipeline, getRun, listDatasets, listNodeTypes, listRuns, updatePipeline, validatePipelineGraph } from '../services/api';
import { flowToGraph, graphToFlow, portsForType, type PipelineFlowEdge, type PipelineFlowNode } from '../lib/pipeline';
import type { DatasetSummary } from '../types/dataset';
import type { NodeTypeSpec, PipelineGraph, PipelineValidation, RunDetail, RunSummary } from '../types/pipeline';

function defaultConfig(type: string, datasets: DatasetSummary[]): Record<string, unknown> {
  switch (type) {
    case 'dataset':
      return { dataset_id: datasets[0]?.id ?? '' };
    case 'export_node':
      return { format: 'csv' };
    case 'filter_rows':
      return { column: '', operator: 'eq', value: null };
    case 'sort_rows':
      return { columns: [], null_placement: 'last' };
    case 'handle_missing':
      return { column: '', strategy: 'drop_rows' };
    case 'convert_type':
      return { column: '', target: 'text' };
    case 'derive_column':
      return { output_column: '', method: 'lowercase', column: '' };
    case 'aggregate':
      return { group_by: [], metrics: [] };
    case 'join':
      return { join_type: 'inner', left_on: [], right_on: [] };
    case 'rename_columns':
      return { mapping: {} };
    case 'select_columns':
    case 'deduplicate':
      return { columns: [] };
    default:
      return {};
  }
}

function NodePreview({ rows }: { rows: Array<Record<string, unknown>> }) {
  const columns = Object.keys(rows[0] ?? {});
  return (
    <div className="preview-scroll">
      <table>
        <thead><tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr></thead>
        <tbody>
          {rows.slice(0, 10).map((row, index) => (
            <tr key={index}>{columns.map((column) => <td key={column}>{row[column] === null || row[column] === undefined ? '' : String(row[column])}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RunDetailView({ detail }: { detail: RunDetail }) {
  const orderIndex = new Map(detail.order.map((id, index) => [id, index]));
  const nodes = Object.values(detail.nodes).sort((a, b) => (orderIndex.get(a.node_id) ?? 999) - (orderIndex.get(b.node_id) ?? 999));
  return (
    <div className="run-detail">
      <div className="run-detail-meta">
        <span>Status: <strong>{detail.status}</strong></span>
        <span>Hash: {detail.graph_hash.slice(0, 12)}</span>
        <span>Engine: {String(detail.settings.engine_version ?? '')}</span>
        {detail.error ? <span className="error-text">{detail.error}</span> : null}
      </div>
      {detail.warnings.length > 0 ? <ul className="warning-list">{detail.warnings.map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}</ul> : null}
      <div className="run-nodes">
        <h4>Nodes</h4>
        <ul>
          {nodes.map((node) => (
            <li key={node.node_id}>
              <div className="run-node-row">
                <strong>{node.label || node.node_type}</strong>
                <span>{node.status}</span>
                {node.row_count !== null && node.row_count !== undefined ? <span>{node.row_count} rows</span> : null}
                {node.duration_ms !== null && node.duration_ms !== undefined ? <span>{node.duration_ms} ms</span> : null}
              </div>
              {node.error ? <div className="error-text">{node.error}</div> : null}
              {node.preview && node.preview.length > 0 ? (
                <details>
                  <summary>Preview ({node.preview.length}{node.preview_truncated ? ' truncated' : ''})</summary>
                  <NodePreview rows={node.preview} />
                </details>
              ) : null}
            </li>
          ))}
        </ul>
      </div>
      {detail.artifacts.length > 0 ? (
        <div className="run-artifacts">
          <h4>Artifacts</h4>
          <ul>
            {detail.artifacts.map((artifact) => (
              <li key={artifact.name}>
                <a href={artifactDownloadUrl(detail.id, artifact.name)} download>{artifact.name}</a>
                <small>{artifact.rows} rows · {artifact.bytes} bytes · sha256 {artifact.sha256.slice(0, 12)}</small>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

export default function PipelineEditorPage() {
  const { pipelineId } = useParams();
  const navigate = useNavigate();
  const isNew = !pipelineId || pipelineId === 'new';

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [validating, setValidating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState('Untitled pipeline');
  const [description, setDescription] = useState('');
  const [savedId, setSavedId] = useState<string | null>(isNew ? null : pipelineId ?? null);
  const [catalog, setCatalog] = useState<NodeTypeSpec[]>([]);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [nodes, setNodes, onNodesChange] = useNodesState<PipelineFlowNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<PipelineFlowEdge>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [validation, setValidation] = useState<PipelineValidation | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [selectedRun, setSelectedRun] = useState<RunDetail | null>(null);
  const [runBusy, setRunBusy] = useState(false);

  const refreshRuns = useCallback(async () => {
    if (!savedId) {
      setRuns([]);
      setSelectedRun(null);
      return;
    }
    try {
      setRuns(await listRuns(savedId));
    } catch {
      setRuns([]);
    }
  }, [savedId]);

  useEffect(() => {
    void refreshRuns();
  }, [refreshRuns]);

  useEffect(() => {
    Promise.allSettled([listNodeTypes(), listDatasets()]).then(([typesResult, datasetsResult]) => {
      if (typesResult.status === 'fulfilled') setCatalog(typesResult.value);
      if (datasetsResult.status === 'fulfilled') setDatasets(datasetsResult.value);
      const failure = [typesResult, datasetsResult].find((result) => result.status === 'rejected');
      if (failure && failure.status === 'rejected') {
        setError(failure.reason instanceof Error ? failure.reason.message : 'Unable to load editor resources.');
      }
    });
  }, []);

  useEffect(() => {
    if (isNew) {
      setLoading(false);
      return;
    }
    getPipeline(pipelineId!)
      .then((pipeline) => {
        setName(pipeline.name);
        setDescription(pipeline.description ?? '');
        setSavedId(pipeline.id);
        const flow = graphToFlow(pipeline.graph);
        setNodes(flow.nodes);
        setEdges(flow.edges);
      })
      .catch((reason) => setError(reason instanceof ApiError ? reason.message : 'Unable to load pipeline.'))
      .finally(() => setLoading(false));
  }, [isNew, pipelineId, setEdges, setNodes]);

  const graph = useMemo<PipelineGraph>(() => flowToGraph(nodes, edges), [nodes, edges]);
  const nodeTypes = useMemo(() => ({ pipelineNode: PipelineNodeView }), []);
  const selectedNode = useMemo(() => graph.nodes.find((node) => node.id === selectedId) ?? null, [graph.nodes, selectedId]);
  const selectedValidation = selectedId ? validation?.nodes[selectedId] ?? null : null;
  const availableColumns = useMemo(() => {
    const names = new Set<string>();
    Object.values(selectedValidation?.input_schemas ?? {}).forEach((rows) => {
      rows.forEach((column) => {
        const name = column.name ?? column.column ?? column.inferred_type;
        if (typeof name === 'string' && name) names.add(name);
      });
    });
    return [...names];
  }, [selectedValidation]);

  useEffect(() => {
    if (loading) return;
    const timer = window.setTimeout(() => {
      setValidating(true);
      validatePipelineGraph(graph)
        .then(setValidation)
        .catch(() => setValidation(null))
        .finally(() => setValidating(false));
    }, 600);
    return () => window.clearTimeout(timer);
  }, [graph, loading]);

  async function pollRun(runId: string) {
    for (let attempt = 0; attempt < 120; attempt += 1) {
      const detail = await getRun(runId);
      setSelectedRun(detail);
      if (['succeeded', 'failed', 'cancelled', 'timed_out', 'interrupted'].includes(detail.status)) break;
      await new Promise((resolve) => window.setTimeout(resolve, 800));
    }
    await refreshRuns();
  }

  async function startRun() {
    if (!savedId) {
      setError('Save the pipeline before running it.');
      return;
    }
    setRunBusy(true);
    setError(null);
    try {
      const run = await createRun(savedId);
      await pollRun(run.id);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : 'Unable to start pipeline run.');
    } finally {
      setRunBusy(false);
    }
  }

  async function handleCancelRun(runId: string) {
    try {
      await cancelRun(runId);
      await pollRun(runId);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : 'Unable to cancel run.');
    }
  }

  async function selectRun(runId: string) {
    try {
      setSelectedRun(await getRun(runId));
    } catch {
      setSelectedRun(null);
    }
  }

  function addNode(type: string) {
    const spec = catalog.find((item) => item.type === type);
    const id = crypto.randomUUID();
    const node: PipelineFlowNode = {
      id,
      type: 'pipelineNode',
      position: { x: 80 + (nodes.length % 4) * 280, y: 80 + Math.floor(nodes.length / 4) * 170 },
      data: { label: spec?.label ?? type, nodeType: type, config: defaultConfig(type, datasets) },
      deletable: true,
    };
    setNodes((current) => [...current, node]);
    setSelectedId(id);
  }

  function updateNode(id: string, updates: { label?: string; config?: Record<string, unknown> }) {
    setNodes((current) => current.map((node) => node.id === id
      ? { ...node, data: { ...node.data, label: updates.label ?? node.data.label, config: updates.config ?? node.data.config } }
      : node));
  }

  function deleteNode(id: string) {
    setNodes((current) => current.filter((node) => node.id !== id));
    setEdges((current) => current.filter((edge) => edge.source !== id && edge.target !== id));
    if (selectedId === id) setSelectedId(null);
  }

  function connectNodes(sourceId: string, targetId: string, targetPort: string) {
    const source = graph.nodes.find((node) => node.id === sourceId);
    if (!source) return;
    const outputs = portsForType(source.type, catalog).outputs;
    const sourcePort = outputs.includes('output') ? 'output' : outputs[0];
    if (!sourcePort) return;
    const duplicate = edges.some((edge) => edge.source === sourceId && edge.target === targetId && edge.targetHandle === targetPort);
    const portTaken = edges.some((edge) => edge.target === targetId && edge.targetHandle === targetPort);
    if (duplicate || portTaken) return;
    setEdges((current) => [...current, { id: crypto.randomUUID(), source: sourceId, target: targetId, sourceHandle: sourcePort, targetHandle: targetPort }]);
  }

  async function save() {
    const trimmed = name.trim();
    if (!trimmed) {
      setError('Pipeline name is required.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const check = await validatePipelineGraph(graph);
      setValidation(check);
      if (!check.ok) {
        const messages = [...check.errors.map((item) => item.message), ...Object.values(check.nodes).map((node) => node.error).filter((item): item is string => Boolean(item))];
        setError(messages.join(' ') || 'Pipeline validation failed.');
        return;
      }
      const payload = { name: trimmed, description: description.trim() || null, graph };
      if (savedId) {
        await updatePipeline(savedId, payload);
      } else {
        const created = await createPipeline(payload);
        setSavedId(created.id);
        navigate(`/pipelines/${created.id}`, { replace: true });
      }
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : 'Unable to save pipeline.');
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return <div className="state-message">Loading pipeline editor…</div>;
  }

  return (
    <div className="pipeline-page">
      <section className="pipeline-header panel">
        <div className="pipeline-header-fields">
          <label className="field"><span>Name</span><input value={name} onChange={(event) => setName(event.target.value)} /></label>
          <label className="field field-wide"><span>Description</span><input value={description} onChange={(event) => setDescription(event.target.value)} /></label>
        </div>
        <div className="pipeline-header-actions">
          <span className={`status status-${validation?.ok ? 'success' : 'error'}`}>{validating ? 'Validating…' : validation ? (validation.ok ? 'Valid' : 'Invalid') : 'Not validated'}</span>
          <button type="button" className="secondary-button" onClick={startRun} disabled={!savedId || runBusy}>{runBusy ? 'Running…' : 'Run pipeline'}</button>
          <button type="button" className="primary-button" onClick={save} disabled={saving}>{saving ? 'Saving…' : savedId ? 'Save pipeline' : 'Create pipeline'}</button>
        </div>
        {error ? <div className="inline-error" role="alert">{error}</div> : null}
      </section>

      <div className="pipeline-layout">
        <NodeListPanel
          catalog={catalog}
          nodes={graph.nodes}
          edges={graph.edges}
          selectedId={selectedId}
          validation={validation}
          onAdd={addNode}
          onSelect={setSelectedId}
          onDelete={deleteNode}
          onConnect={connectNodes}
        />
        <div className="pipeline-canvas-wrap panel">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            fitView
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={(connection) => {
              if (connection.source && connection.target) {
                setEdges((current) => addEdge({ ...connection, id: crypto.randomUUID() }, current) as PipelineFlowEdge[]);
              }
            }}
            onNodeClick={(_, node) => setSelectedId(node.id)}
            onPaneClick={() => setSelectedId(null)}
          >
            <Background />
            <Controls />
          </ReactFlow>
        </div>
        <NodeInspector
          node={selectedNode}
          catalog={catalog}
          datasets={datasets}
          columns={availableColumns}
          validationNode={selectedValidation}
          onChange={updateNode}
        />
      </div>

      <section className="panel pipeline-runs" aria-labelledby="runs-title">
        <div className="panel-heading">
          <div><div className="eyebrow">Execution</div><h2 id="runs-title">Runs</h2></div>
          <button type="button" className="secondary-button" onClick={() => void refreshRuns()} disabled={!savedId}>Refresh</button>
        </div>
        {runs.length === 0 ? <p className="muted">No runs yet. Save the pipeline, then run it.</p> : (
          <ul className="run-list">
            {runs.map((run) => (
              <li key={run.id} className={selectedRun?.id === run.id ? 'selected' : ''}>
                <button type="button" className="run-row" onClick={() => void selectRun(run.id)}>
                  <strong>{run.status}</strong>
                  <span>{run.pipeline_name}</span>
                  <small>{run.created_at.replace('T', ' ').slice(0, 19)}{run.duration_ms !== null ? ` · ${run.duration_ms} ms` : ''}</small>
                  {run.error ? <small className="error-text">{run.error}</small> : null}
                </button>
                {run.status === 'running' || run.status === 'cancelling' ? <button type="button" className="danger-button" onClick={() => void handleCancelRun(run.id)}>Cancel</button> : null}
              </li>
            ))}
          </ul>
        )}
        {selectedRun ? <RunDetailView detail={selectedRun} /> : null}
      </section>

      {validation && (validation.errors.length > 0 || validation.warnings.length > 0) ? (
        <section className="validation-panel panel" aria-live="polite">
          {validation.errors.length > 0 ? <ul className="error-list">{validation.errors.map((item) => <li key={`${item.node_id}:${item.port}:${item.message}`}>{item.message}</li>)}</ul> : null}
          {validation.warnings.length > 0 ? <ul className="warning-list">{validation.warnings.map((item) => <li key={item}>{item}</li>)}</ul> : null}
        </section>
      ) : null}
    </div>
  );
}
