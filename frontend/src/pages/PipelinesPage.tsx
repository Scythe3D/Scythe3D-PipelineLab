import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import EmptyState from '../components/data/EmptyState';
import { ApiError, createPipeline, deletePipeline, listPipelines } from '../services/api';
import type { PipelineSummary } from '../types/pipeline';
import { formatCount, formatDateTime } from '../utils/format';

export default function PipelinesPage() {
  const navigate = useNavigate();
  const [pipelines, setPipelines] = useState<PipelineSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [creating, setCreating] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setPipelines(await listPipelines());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to load pipelines.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  async function handleCreate() {
    const trimmed = name.trim();
    if (!trimmed) {
      setError('Pipeline name is required.');
      return;
    }
    setCreating(true);
    setError(null);
    try {
      const created = await createPipeline({ name: trimmed, description: description.trim() || null, graph: { version: 1, nodes: [], edges: [] } });
      navigate(`/pipelines/${created.id}`);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : 'Unable to create pipeline.');
      setCreating(false);
    }
  }

  async function handleDelete(pipeline: PipelineSummary) {
    if (!window.confirm(`Delete pipeline "${pipeline.name}"?`)) return;
    setDeletingId(pipeline.id);
    setError(null);
    try {
      await deletePipeline(pipeline.id);
      await refresh();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : 'Unable to delete pipeline.');
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="page-stack">
      <section className="page-intro">
        <div className="eyebrow">Workspace</div>
        <h1>Pipelines</h1>
        <p className="lede">Build, validate, and persist local data pipelines with connected nodes.</p>
      </section>

      <section className="panel pipeline-create">
        <div className="panel-heading"><div><div className="eyebrow">New</div><h2>Create pipeline</h2></div></div>
        <div className="pipeline-create-form">
          <label className="field"><span>Name</span><input value={name} onChange={(event) => setName(event.target.value)} placeholder="Pipeline name" /></label>
          <label className="field"><span>Description</span><input value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Optional description" /></label>
          <button type="button" className="primary-button" onClick={handleCreate} disabled={creating}>{creating ? 'Creating…' : 'Create pipeline'}</button>
        </div>
        <p className="muted">Or <Link to="/pipelines/new">open a blank editor</Link> and save when ready.</p>
      </section>

      <section className="panel" aria-labelledby="pipeline-list-title">
        <div className="panel-heading"><div><div className="eyebrow">Library</div><h2 id="pipeline-list-title">Saved pipelines</h2></div><span className="count-pill">{formatCount(pipelines.length)}</span></div>
        {loading ? <div className="state-message">Loading pipelines…</div> : null}
        {error ? <div className="inline-error" role="alert">{error}</div> : null}
        {!loading && !error && pipelines.length === 0 ? <EmptyState title="No pipelines yet" message="Create a pipeline to start connecting dataset and transformation nodes." /> : null}
        {!loading && pipelines.length > 0 ? (
          <div className="dataset-list">
            {pipelines.map((pipeline) => (
              <article className="dataset-card" key={pipeline.id}>
                <div className="dataset-card-main">
                  <h3><Link to={`/pipelines/${pipeline.id}`}>{pipeline.name}</Link></h3>
                  <p>{pipeline.description || 'No description'}</p>
                  <div className="dataset-meta">
                    <span>{formatCount(pipeline.node_count)} nodes</span>
                    <span>{formatCount(pipeline.edge_count)} edges</span>
                    <span>Updated {formatDateTime(pipeline.updated_at)}</span>
                  </div>
                </div>
                <div className="dataset-card-actions">
                  <Link className="secondary-button" to={`/pipelines/${pipeline.id}`}>Open</Link>
                  <button type="button" className="danger-button" onClick={() => handleDelete(pipeline)} disabled={deletingId === pipeline.id}>{deletingId === pipeline.id ? 'Deleting…' : 'Delete'}</button>
                </div>
              </article>
            ))}
          </div>
        ) : null}
      </section>
    </div>
  );
}
