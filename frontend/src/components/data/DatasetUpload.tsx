import { useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { ApiError, uploadDataset } from '../../services/api';
import type { DatasetSummary } from '../../types/dataset';

interface DatasetUploadProps {
  onUploaded: (dataset: DatasetSummary) => void;
}

interface WorksheetErrorPayload {
  code?: string;
  message?: string;
  sheets?: unknown;
}

function worksheetPayload(payload: unknown): WorksheetErrorPayload | null {
  if (!payload || typeof payload !== 'object') return null;
  return payload as WorksheetErrorPayload;
}

export default function DatasetUpload({ onUploaded }: DatasetUploadProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [sheetName, setSheetName] = useState('');
  const [sheetOptions, setSheetOptions] = useState<string[] | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function handleFileChange(event: React.ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0] ?? null;
    setFile(selected);
    setSheetName('');
    setSheetOptions(null);
    setError(null);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setError('Choose a CSV or XLSX file first.');
      return;
    }
    setUploading(true);
    setError(null);
    try {
      const dataset = await uploadDataset(file, sheetName || undefined);
      setFile(null);
      setSheetName('');
      setSheetOptions(null);
      if (inputRef.current) inputRef.current.value = '';
      onUploaded(dataset);
    } catch (reason) {
      if (reason instanceof ApiError) {
        const payload = worksheetPayload(reason.payload);
        if (payload?.code === 'worksheet_selection_required' && Array.isArray(payload.sheets)) {
          setSheetOptions(payload.sheets.map(String));
          setError(payload.message || 'This workbook has multiple worksheets. Choose one and import again.');
        } else {
          setError(reason.message);
        }
      } else {
        setError('Upload failed. Check that the backend is running.');
      }
    } finally {
      setUploading(false);
    }
  }

  return (
    <form className="upload-panel" onSubmit={(event) => void handleSubmit(event)}>
      <div className="upload-field">
        <label htmlFor="dataset-file">Dataset file</label>
        <input
          ref={inputRef}
          id="dataset-file"
          type="file"
          accept=".csv,.xlsx"
          onChange={handleFileChange}
          aria-label="Dataset file"
        />
        <span className="field-hint">CSV or XLSX up to the configured local limit.</span>
      </div>
      {sheetOptions ? (
        <div className="upload-field">
          <label htmlFor="worksheet-name">Worksheet</label>
          <select
            id="worksheet-name"
            value={sheetName}
            onChange={(event) => setSheetName(event.target.value)}
            required
          >
            <option value="">Choose a worksheet</option>
            {sheetOptions.map((sheet) => (
              <option key={sheet} value={sheet}>
                {sheet}
              </option>
            ))}
          </select>
        </div>
      ) : null}
      <button type="submit" className="button-primary" disabled={uploading || !file}>
        {uploading ? 'Importing…' : 'Import dataset'}
      </button>
      {error ? <div className="inline-error" role="alert">{error}</div> : null}
    </form>
  );
}
