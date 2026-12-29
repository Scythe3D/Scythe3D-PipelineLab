# Usage

## Import a dataset

1. Start the app with `scripts\start-pipelinelab.bat`.
2. Open http://127.0.0.1:5174/datasets.
3. Choose a `.csv` or `.xlsx` file and select **Import dataset**.
4. For multi-sheet workbooks, choose the worksheet when prompted.

## Inspect a dataset

- The dataset library shows filename, format, worksheet, row/column counts, size, upload time, and a short SHA-256 fingerprint.
- The detail page shows integrity metadata, normalization warnings, inferred column types, missing/non-null/unique counts, and a bounded preview.
- Previews are limited by `PIPELINELAB_MAX_PREVIEW_ROWS`; the stored dataset remains complete for later pipeline execution.

## Build a pipeline

1. Open http://127.0.0.1:5174/pipelines and create a pipeline, or open `/pipelines/new` for a blank editor.
2. Add nodes from the **Add node** panel or drag them on the canvas.
3. Connect nodes either on the canvas or with the accessible **Connect nodes** controls.
4. Select a node to edit its label and configuration in the inspector. Column suggestions appear when upstream validation has produced schema information.
5. The editor debounce-validates the graph and shows per-node status, row counts, warnings, and errors.
6. Save to persist the versioned graph. Invalid graphs are rejected before saving.

Supported node types include dataset inputs, column selection/renaming, row filtering, sorting, deduplication, missing-value handling, strict type conversion, allowlisted derived columns, aggregation, safe joins, and export nodes. Export nodes write CSV/XLSX artifacts during successful runs.

## Run and inspect

1. Save the pipeline, then choose **Run pipeline**. Runs execute the saved graph snapshot in an isolated worker.
2. The **Runs** panel lists history with status, duration, and errors. Select a run to inspect the exact graph snapshot, settings, dataset bindings, node order, per-node status/row counts/durations/errors, bounded previews, warnings, and artifacts.
3. Running runs can be cancelled; timeout and interruption are handled without committing partial artifacts.
4. Successful export-node artifacts are listed with SHA-256, row/column counts, and byte size and can be downloaded.

## Delete a dataset

Select **Delete** on a dataset row and confirm. This removes the SQLite metadata and stored file.

## API

Interactive docs are available at http://127.0.0.1:8010/docs when the backend is running.
