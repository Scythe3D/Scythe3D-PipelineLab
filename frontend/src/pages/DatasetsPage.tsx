import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import DatasetUpload from '../components/data/DatasetUpload';
import EmptyState from '../components/data/EmptyState';
import { ApiError, deleteDataset, listDatasets } from '../services/api';
import type { DatasetSummary } from '../types/dataset';
import { formatBytes, formatCount, formatDateTime, shortHash } from '../utils/format';

export default function DatasetsPage() {
  const navigate = useNavigate();
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setDatasets(await listDatasets());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to load datasets.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  function handleUploaded(dataset: DatasetSummary) {
    void refresh();
    navigate(`/datasets/${dataset.id}`);
  }

  async function handleDelete(dataset: DatasetSummary) {
    if (!window.confirm(`Delete "${dataset.original_filename}" and its stored file?`)) return;
    setDeletingId(dataset.id);
    setError(null);
    try {
      await deleteDataset(dataset.id);
      await refresh();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : 'Unable to delete dataset.');
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="page-stack">
      <section className="page-intro">
        <div className="eyebrow">Workspace</div>
        <h1>Datasets</h1>
        <p className="lede">Import local CSV or Excel files and inspect accurate structural profiles.</p>
      </section>

      <DatasetUpload onUploaded={handleUploaded} />

      <section className="panel" aria-labelledby="dataset-list-title">
        <div className="panel-heading">
          <div>
            <div className="eyebrow">Library</div>
            <h2 id="dataset-list-title">Imported datasets</h2>
          </div>
          <span className="count-pill">{formatCount(datasets.length)}</span>
        </div>

        {loading ? <div className="state-message">Loading datasets…</div> : null}
        {error ? <div className="inline-error" role="alert">{error}</div> : null}
        {!loading && !error && datasets.length === 0 ? (
          <EmptyState
            title="No datasets yet"
            message="Import a CSV or XLSX file above to create the first local dataset profile."
          />
        ) : null}

        {!loading && datasets.length > 0 ? (
          <div className="dataset-list">
            {datasets.map((dataset) => (
              <article className="dataset-row" key={dataset.id}>
                <button type="button" className="dataset-main" onClick={() => navigate(`/datasets/${dataset.id}`)}>
                  <span className="dataset-name">{dataset.original_filename}</span>
                  <span className="dataset-meta">
                    {dataset.file_format.toUpperCase()}
                    {dataset.worksheet_name ? ` · ${dataset.worksheet_name}` : ''} · {formatCount(dataset.row_count)} rows ·{' '}
                    {formatCount(dataset.column_count)} columns · {formatBytes(dataset.file_size_bytes)} ·{' '}
                    {formatDateTime(dataset.uploaded_at)}
                  </span>
                  <span className="dataset-fingerprint">SHA-256 {shortHash(dataset.sha256)}</span>
                </button>
                <button
                  type="button"
                  className="button-danger"
                  onClick={() => void handleDelete(dataset)}
                  disabled={deletingId === dataset.id}
                >
                  {deletingId === dataset.id ? 'Deleting…' : 'Delete'}
                </button>
              </article>
            ))}
          </div>
        ) : null}
      </section>
    </div>
  );
}
