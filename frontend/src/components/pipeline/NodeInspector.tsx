import { useEffect, useState } from 'react';
import type { DatasetSummary } from '../../types/dataset';
import type { NodeTypeSpec, NodeValidation, PipelineNode } from '../../types/pipeline';

interface Props {
  node: PipelineNode | null;
  catalog: NodeTypeSpec[];
  datasets: DatasetSummary[];
  columns: string[];
  validationNode: NodeValidation | null;
  onChange: (id: string, updates: { label?: string; config?: Record<string, unknown> }) => void;
}

function asText(value: unknown): string {
  if (value === null || value === undefined) return '';
  if (Array.isArray(value)) return value.join(', ');
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

function parseScalar(text: string): unknown {
  const trimmed = text.trim();
  if (trimmed === '') return null;
  if (trimmed === 'true') return true;
  if (trimmed === 'false') return false;
  if (trimmed === 'null') return null;
  if (!Number.isNaN(Number(trimmed)) && trimmed !== '') return Number(trimmed);
  return trimmed;
}

function TextField({ label, value, onChange, placeholder, list }: { label: string; value: unknown; onChange: (value: string) => void; placeholder?: string; list?: string }) {
  return (
    <label className="field">
      <span>{label}</span>
      <input value={asText(value)} placeholder={placeholder} list={list} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function ColumnField({ label, value, onChange, placeholder }: { label: string; value: unknown; onChange: (value: string) => void; placeholder?: string }) {
  return <TextField label={label} value={value} onChange={onChange} placeholder={placeholder} list="pipeline-column-options" />;
}

function SelectField({ label, value, onChange, options }: { label: string; value: unknown; onChange: (value: string) => void; options: Array<{ value: string; label: string }> }) {
  return (
    <label className="field">
      <span>{label}</span>
      <select value={asText(value)} onChange={(event) => onChange(event.target.value)}>
        {options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
      </select>
    </label>
  );
}

function NumberField({ label, value, onChange }: { label: string; value: unknown; onChange: (value: number | null) => void }) {
  return (
    <label className="field">
      <span>{label}</span>
      <input
        type="number"
        step="any"
        value={value === null || value === undefined ? '' : String(value)}
        onChange={(event) => onChange(event.target.value === '' ? null : Number(event.target.value))}
      />
    </label>
  );
}

function ListField({ label, value, onChange, placeholder }: { label: string; value: unknown; onChange: (value: string[]) => void; placeholder?: string }) {
  const serialized = Array.isArray(value) ? value.join(', ') : '';
  const [text, setText] = useState(serialized);
  useEffect(() => setText(serialized), [serialized]);
  return (
    <label className="field">
      <span>{label}</span>
      <input
        value={text}
        placeholder={placeholder ?? 'comma-separated values'}
        onChange={(event) => setText(event.target.value)}
        onBlur={() => onChange(text.split(',').map((item) => item.trim()).filter(Boolean))}
      />
    </label>
  );
}

function MappingField({ label, value, onChange }: { label: string; value: unknown; onChange: (value: Record<string, string>) => void }) {
  const serialized = value && typeof value === 'object' && !Array.isArray(value)
    ? Object.entries(value as Record<string, unknown>).map(([key, val]) => `${key} -> ${String(val)}`).join('\n')
    : '';
  const [text, setText] = useState(serialized);
  useEffect(() => setText(serialized), [serialized]);
  function commit() {
    const mapping: Record<string, string> = {};
    for (const line of text.split('\n')) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      const idx = trimmed.indexOf('->');
      if (idx <= 0) continue;
      const source = trimmed.slice(0, idx).trim();
      const target = trimmed.slice(idx + 2).trim();
      if (source && target) mapping[source] = target;
    }
    onChange(mapping);
  }
  return (
    <label className="field field-wide">
      <span>{label} (one per line: source -&gt; target)</span>
      <textarea rows={4} value={text} onChange={(event) => setText(event.target.value)} onBlur={commit} />
    </label>
  );
}

function JsonField({ label, value, onChange, placeholder }: { label: string; value: unknown; onChange: (value: unknown) => void; placeholder?: string }) {
  const serialized = value === undefined ? '' : JSON.stringify(value);
  const [text, setText] = useState(serialized);
  const [invalid, setInvalid] = useState(false);
  useEffect(() => { setText(serialized); setInvalid(false); }, [serialized]);
  function commit() {
    try {
      onChange(JSON.parse(text));
      setInvalid(false);
    } catch {
      setInvalid(true);
    }
  }
  return (
    <label className="field field-wide">
      <span>{label}</span>
      <textarea rows={4} value={text} placeholder={placeholder} onChange={(event) => setText(event.target.value)} onBlur={commit} />
      {invalid ? <small className="error-text">Invalid JSON; keeping previous value.</small> : null}
    </label>
  );
}

function options(values: string[]): Array<{ value: string; label: string }> {
  return values.map((value) => ({ value, label: value.replace(/_/g, ' ') }));
}

export default function NodeInspector({ node, catalog, datasets, columns, validationNode, onChange }: Props) {
  const spec = catalog.find((item) => item.type === node?.type);
  if (!node) {
    return <aside className="inspector empty"><p>Select a node to configure it.</p></aside>;
  }

  const config = node.config;
  const setConfig = (patch: Record<string, unknown>) => onChange(node.id, { config: { ...config, ...patch } });
  const method = asText(config.method);
  const strategy = asText(config.strategy);

  return (
    <aside className="inspector" aria-label="Node inspector">
      <datalist id="pipeline-column-options">
        {columns.map((column) => <option key={column} value={column} />)}
      </datalist>
      <div className="inspector-heading">
        <div className="eyebrow">{spec?.label ?? node.type}</div>
        <h3>{node.label || node.type}</h3>
        {validationNode ? <p className={`status status-${validationNode.status}`}>Validation: {validationNode.status}{validationNode.row_count !== null ? ` · ${validationNode.row_count} rows` : ''}</p> : null}
        {validationNode?.error ? <p className="error-text">{validationNode.error}</p> : null}
        {validationNode?.warnings?.length ? <ul className="warning-list">{validationNode.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul> : null}
      </div>

      <label className="field">
        <span>Label</span>
        <input value={node.label ?? ''} onChange={(event) => onChange(node.id, { label: event.target.value })} />
      </label>

      {node.type === 'dataset' ? (
        <SelectField label="Dataset" value={config.dataset_id} onChange={(value) => setConfig({ dataset_id: value })} options={datasets.map((dataset) => ({ value: dataset.id, label: `${dataset.original_filename} (${dataset.row_count} rows)` }))} />
      ) : null}

      {node.type === 'select_columns' ? <ListField label="Columns" value={config.columns} onChange={(value) => setConfig({ columns: value })} /> : null}

      {node.type === 'rename_columns' ? <MappingField label="Column mapping" value={config.mapping} onChange={(value) => setConfig({ mapping: value })} /> : null}

      {node.type === 'filter_rows' ? (
        <>
          <ColumnField label="Column" value={config.column} onChange={(value) => setConfig({ column: value })} />
          <SelectField label="Operator" value={config.operator ?? 'eq'} onChange={(value) => setConfig({ operator: value })} options={options(['eq', 'ne', 'gt', 'gte', 'lt', 'lte', 'contains', 'starts_with', 'ends_with', 'in_list', 'is_null', 'not_null'])} />
          {asText(config.operator) === 'in_list' ? <ListField label="Values" value={config.values} onChange={(value) => setConfig({ values: value })} /> : <TextField label="Value" value={config.value} onChange={(value) => setConfig({ value: parseScalar(value) })} />}
        </>
      ) : null}

      {node.type === 'sort_rows' ? (
        <>
          <JsonField label="Sort keys" value={config.columns} onChange={(value) => setConfig({ columns: value })} placeholder='[{"column":"age","direction":"desc"}]' />
          <SelectField label="Null placement" value={config.null_placement ?? 'last'} onChange={(value) => setConfig({ null_placement: value })} options={options(['first', 'last'])} />
        </>
      ) : null}

      {node.type === 'deduplicate' ? (
        <>
          <ListField label="Columns (blank = all)" value={config.columns} onChange={(value) => setConfig({ columns: value })} />
          <SelectField label="Keep" value={config.keep ?? 'first'} onChange={(value) => setConfig({ keep: value })} options={options(['first', 'last'])} />
        </>
      ) : null}

      {node.type === 'handle_missing' ? (
        <>
          <ColumnField label="Column" value={config.column} onChange={(value) => setConfig({ column: value })} />
          <SelectField label="Strategy" value={config.strategy} onChange={(value) => setConfig({ strategy: value })} options={options(['drop_rows', 'fill_value', 'mean', 'median', 'mode'])} />
          {strategy === 'fill_value' ? <TextField label="Fill value" value={config.value} onChange={(value) => setConfig({ value: parseScalar(value) })} /> : null}
        </>
      ) : null}

      {node.type === 'convert_type' ? (
        <>
          <ColumnField label="Column" value={config.column} onChange={(value) => setConfig({ column: value })} />
          <SelectField label="Target type" value={config.target} onChange={(value) => setConfig({ target: value })} options={options(['text', 'integer', 'number', 'boolean', 'date'])} />
        </>
      ) : null}

      {node.type === 'derive_column' ? (
        <>
          <TextField label="Output column" value={config.output_column} onChange={(value) => setConfig({ output_column: value })} />
          <SelectField label="Method" value={config.method} onChange={(value) => setConfig({ method: value })} options={options(['add_constant', 'subtract_constant', 'multiply_constant', 'divide_constant', 'concat_columns', 'lowercase', 'uppercase', 'trim_whitespace'])} />
          {method === 'concat_columns' ? (
            <>
              <ListField label="Columns" value={config.columns} onChange={(value) => setConfig({ columns: value })} />
              <TextField label="Separator" value={config.separator ?? ' '} onChange={(value) => setConfig({ separator: value })} />
            </>
          ) : (
            <>
              <ColumnField label="Column" value={config.column} onChange={(value) => setConfig({ column: value })} />
              {['add_constant', 'subtract_constant', 'multiply_constant', 'divide_constant'].includes(method) ? <NumberField label="Constant" value={config.constant} onChange={(value) => setConfig({ constant: value })} /> : null}
            </>
          )}
        </>
      ) : null}

      {node.type === 'aggregate' ? (
        <>
          <ListField label="Group by" value={config.group_by} onChange={(value) => setConfig({ group_by: value })} />
          <JsonField label="Metrics" value={config.metrics} onChange={(value) => setConfig({ metrics: value })} placeholder='[{"name":"total","operation":"sum","column":"amount"}]' />
        </>
      ) : null}

      {node.type === 'join' ? (
        <>
          <SelectField label="Join type" value={config.join_type ?? 'inner'} onChange={(value) => setConfig({ join_type: value })} options={options(['inner', 'left', 'right', 'full'])} />
          <ListField label="Left keys" value={config.left_on} onChange={(value) => setConfig({ left_on: value })} />
          <ListField label="Right keys" value={config.right_on} onChange={(value) => setConfig({ right_on: value })} />
        </>
      ) : null}

      {node.type === 'export_node' ? (
        <>
          <SelectField label="Format" value={config.format ?? 'csv'} onChange={(value) => setConfig({ format: value })} options={options(['csv', 'xlsx'])} />
          <TextField label="Filename" value={config.filename} onChange={(value) => setConfig({ filename: value || null })} placeholder="optional" />
        </>
      ) : null}
    </aside>
  );
}
