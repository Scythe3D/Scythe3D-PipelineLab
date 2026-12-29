import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getHealth } from '../services/api';
import type { HealthResponse } from '../types/api';

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getHealth()
      .then((response) => {
        if (!cancelled) setHealth(response);
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setHealthError(reason instanceof Error ? reason.message : 'Backend unavailable');
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="page-stack">
      <section className="hero-card">
        <div className="eyebrow">Local-first data tooling</div>
        <h1>Build data pipelines without sending data anywhere.</h1>
        <p className="lede">
          PipelineLab imports CSV and Excel files into a local workspace, profiles their structure,
          and prepares them for visual transformation pipelines.
        </p>
        <div className="hero-actions">
          <Link className="button-primary" to="/datasets">Open dataset library</Link>
          <a className="button-secondary" href="/docs">API docs</a>
        </div>
      </section>

      <section className="feature-grid" aria-label="PipelineLab capabilities">
        <article className="feature-card">
          <h2>Import</h2>
          <p>Upload local CSV or XLSX files with size, row, and column safeguards.</p>
        </article>
        <article className="feature-card">
          <h2>Inspect</h2>
          <p>Review row counts, inferred column types, missing values, and bounded previews.</p>
        </article>
        <article className="feature-card">
          <h2>Pipeline-ready</h2>
          <p>Datasets are fingerprinted and stored immutably for reproducible transformations.</p>
        </article>
      </section>

      <section className="panel status-panel" aria-labelledby="backend-status-title">
        <div className="panel-heading">
          <div>
            <div className="eyebrow">Runtime</div>
            <h2 id="backend-status-title">Backend status</h2>
          </div>
          {health ? <span className="status-pill status-ok">Healthy</span> : null}
        </div>
        {healthError ? <div className="inline-error" role="alert">Backend unavailable: {healthError}</div> : null}
        {health ? (
          <dl className="status-grid">
            <div><dt>Service</dt><dd>{health.app_name}</dd></div>
            <div><dt>Version</dt><dd>{health.app_version}</dd></div>
            <div><dt>Database</dt><dd>{health.database}</dd></div>
          </dl>
        ) : !healthError ? <div className="state-message">Checking backend…</div> : null}
      </section>
    </div>
  );
}
