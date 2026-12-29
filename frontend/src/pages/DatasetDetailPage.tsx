import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { getDataset } from '../services/api';
import type { DatasetDetail } from '../types/dataset';
import { formatBytes, formatCell, formatCount, formatDateTime } from '../utils/format';

export default function DatasetDetailPage() {
  const { datasetId } = useParams<{ datasetId: string }>();
  const [dataset, setDataset] = useState<DatasetDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!datasetId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    getDataset(datasetId)
      .then((detail) => {
        if (!cancelled) setDataset(detail);
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setError(reason instanceof Error ? reason.message : 'Unable to load dataset.');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [datasetId]);

  const previewColumns = useMemo(() => {
    if (!dataset || dataset.preview_rows.length === 0) return dataset?.columns.map((column) => column.name) ?? [];
    return dataset.columns.map((column) => column.name);
  }, [dataset]);

  if (loading) return <div className="state-message">Loading dataset…</div>;
  if (error) return <div className="inline-error" role="alert">{error}</div>;
  if (!dataset) return <div className="inline-error" role="alert">Dataset not found.</div>;

  return (
    <div className="page-stack">
      <section className="page-intro">
        <div className="eyebrow"><Link to="/datasets">Datasets</Link> / Inspection</div>
        <h1>{dataset.original_filename}</h1>
        <p className="lede">
          {dataset.file_format.toUpperCase()}
          {dataset.worksheet_name ? ` · ${dataset.worksheet_name}` : ''} · {formatCount(dataset.row_count)} rows ·{' '}
          {formatCount(dataset.column_count)} columns · uploaded {formatDateTime(dataset.uploaded_at)}
        </p>
      </section>

      <section className="metric-grid" aria-label="Dataset metrics">
        <article className="metric-card"><span>Rows</span><strong>{formatCount(dataset.row_count)}</strong></article>
        <article className="metric-card"><span>Columns</span><strong>{formatCount(dataset.column_count)}</strong></article>
        <article className="metric-card"><span>File size</span><strong>{formatBytes(dataset.file_size_bytes)}</strong></article>
        <article className="metric-card"><span>Memory</span><strong>{formatBytes(dataset.memory_usage_bytes)}</strong></article>
      </section>

      <section className="panel" aria-labelledby="fingerprint-title">
        <div className="panel-heading">
          <div>
            <div className="eyebrow">Integrity</div>
            <h2 id="fingerprint-title">Source fingerprint</h2>
          </div>
        </div>
        <dl className="status-grid">
          <div><dt>SHA-256</dt><dd><code>{dataset.sha256}</code></dd></div>
          <div><dt>Encoding</dt><dd>{dataset.encoding ?? '—'}</dd></div>
          <div><dt>Delimiter</dt><dd>{dataset.delimiter ? JSON.stringify(dataset.delimiter) : '—'}</dd></div>
        </dl>
      </section>

      {dataset.warnings.length > 0 ? (
        <section className="panel" aria-labelledby="warnings-title">
          <div className="panel-heading">
            <div>
              <div className="eyebrow">Normalization</div>
              <h2 id="warnings-title">Warnings</h2>
            </div>
          </div>
          <ul className="warning-list">
            {dataset.warnings.map((warning) => <li key={warning}>{warning}</li>)}
          </ul>
        </section>
      ) : null}

      <section className="panel" aria-labelledby="columns-title">
        <div className="panel-heading">
          <div>
            <div className="eyebrow">Schema</div>
            <h2 id="columns-title">Columns</h2>
          </div>
          <span className="count-pill">{formatCount(dataset.columns.length)}</span>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Column</th>
                <th>Inferred type</th>
                <th>Non-null</th>
                <th>Missing</th>
                <th>Unique</th>
              </tr>
            </thead>
            <tbody>
              {dataset.columns.map((column) => (
                <tr key={column.name}>
                  <td><strong>{column.name}</strong></td>
                  <td><span className="type-pill">{column.inferred_type}</span></td>
                  <td>{formatCount(column.non_null_count)}</td>
                  <td>{formatCount(column.missing_count)}</td>
                  <td>{formatCount(column.unique_count)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" aria-labelledby="preview-title">
        <div className="panel-heading">
          <div>
            <div className="eyebrow">Preview</div>
            <h2 id="preview-title">Sample rows</h2>
          </div>
          <span className="count-pill">{formatCount(dataset.preview_row_count)} shown</span>
        </div>
        {dataset.preview_truncated ? (
          <p className="field-hint">Preview is bounded. The complete dataset remains stored locally for pipeline execution.</p>
        ) : null}
        {dataset.preview_rows.length === 0 ? (
          <div className="empty-state"><h3>No rows</h3><p>This dataset has columns but no data rows.</p></div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>{previewColumns.map((column) => <th key={column}>{column}</th>)}</tr>
              </thead>
              <tbody>
                {dataset.preview_rows.map((row, rowIndex) => (
                  <tr key={rowIndex}>
                    {previewColumns.map((column) => <td key={column}>{formatCell(row[column])}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
