# PipelineLab Development Plan

Date: 2026-12-27  
Revision: 3 — incorporates review feedback on reproducibility, join safety, timeouts, data integrity, derivation safety, transformation semantics, preview accuracy, and accessibility; reorganizes delivery into three combined milestones.  
Status: Planning only — no implementation has started.

## 1. Inspection findings

### Current workspace

`C:\Users\Justice K\Downloads\Scythe3D-PipelineLab` was empty at inspection time: it contained no files or subdirectories before this plan document was created.

### Accessible portfolio documents

The following planning documents were found and read under `C:\Users\Justice K\Downloads\Scythe3DPortfolio\planning\`:

- `DEVELOPMENT-ROADMAP.md`
- `PROJECT-SPECIFICATIONS.md`
- `DESIGN-SYSTEM.md`
- `DEPENDENCY-COST-AUDIT.md`

Relevant established direction:

- PipelineLab is a local workflow editor backed by a constrained pandas transformation engine.
- Supported transformation categories include import, select/rename, filter/sort, deduplicate, missing-value handling, type conversion, derived columns, group/aggregate, joins, and export.
- Workflows and execution history must persist locally.
- Dependencies must be validated before execution.
- Arbitrary Python execution is not allowed.
- The shared design direction for PipelineLab is a clean canvas with a teal accent, system UI typography, monospace for data/code, local assets only, and accessible interaction states.
- The portfolio roadmap sequences PipelineLab after DataGuard, but this new workspace is an independent application and does not depend on DataGuard code or runtime state.

### Existing PipelineLab reference implementation

A separate prior implementation exists at `C:\Users\Justice K\Downloads\Scythe3DPortfolio\pipelinelab`. It is a vanilla HTML/CSS/JS frontend with a single-file FastAPI backend, pandas transformations, SQLite workflow/run metadata, and ordered step execution rather than a node-based DAG editor. Its documentation reports 17 backend/browser tests passing on 2026-12-27; those tests were not rerun for this plan.

This plan treats that project as a specification/reference only. The new PipelineLab will be built independently in the current workspace with the requested React + TypeScript + Vite frontend and a visual node editor.

### DataGuard boundary

`C:\Users\Justice K\Downloads\Scythe3D-DataGuard` and `C:\Users\Justice K\Downloads\Scythe3DPortfolio\dataguard` were inspected read-only for architecture and security conventions. PipelineLab will not import, modify, move, or depend on DataGuard. Similar layering patterns may be used, but all code and data will be separate.

### Environment check

- The current shell did not find `node`, `npm`, `python`, or `py` on `PATH`.
- Node.js v26.15.1 and npm 11.21.3 are installed at `C:\Program Files\nodejs`.
- Python 3.13.17 is installed at `%LOCALAPPDATA%\Programs\Python\Python313\python.exe`.
- Setup documentation and scripts must account for Windows PATH differences or instruct users to install/add prerequisites normally.

## 2. Product scope

PipelineLab will be a polished local-first visual data-pipeline builder.

### Core features

- Landing page and application shell.
- Dataset import library for local CSV and XLSX files.
- Persistent, immutable dataset files and metadata.
- Visual directed-acyclic graph editor for pipeline construction.
- A node-list/outline alternative for users who cannot comfortably use drag-and-drop canvas controls.
- Constrained pandas-backed transformation nodes.
- Node configuration inspector with column-aware controls.
- Graph validation before execution.
- Reproducible pipeline execution with exact graph snapshots, dataset fingerprints, and execution settings.
- Pipeline execution with per-node status, timing, row/column counts, warnings, and errors.
- Reliable timeout/cancellation through process isolation.
- Intermediate and final output inspection with accurate bounded previews.
- CSV export with spreadsheet-formula-injection protection.
- Saved pipeline configurations and execution history in SQLite.
- Responsive, accessible UI with explicit loading, empty, error, and success states.

### Explicit non-goals for the first release

- No arbitrary Python, JavaScript, SQL, expression, eval, exec, or formula execution.
- No cloud services, accounts, telemetry, paid APIs, or hosted databases.
- No multi-user collaboration or authentication system.
- No distributed execution or Kubernetes/container orchestration.
- No silent truncation of joins, previews presented as complete data, or fabricated run results.
- No DataGuard integration or shared mutable state.

## 3. Proposed architecture

```text
Browser
  React + TypeScript + Vite
  React Flow node canvas + accessible node list
  Typed API client
        |
        | HTTP on 127.0.0.1 only
        v
FastAPI backend
  routes -> schemas -> services -> SQLAlchemy models -> SQLite
        |
        +--> execution coordinator
        |      -> isolated Python worker subprocess
        |           -> pandas transformation engine
        |           -> staging artifact writer
        +--> local dataset/run artifact storage
```

The API process owns HTTP, validation, SQLite writes, artifact commit, and run-state transitions. The execution worker owns pandas work and writes only to a per-run staging directory; it never opens the application database. This separation is required for reliable timeout/cancellation and crash isolation.

### Repository layout

```text
Scythe3D-PipelineLab/
  PIPELINELAB-DEVELOPMENT-PLAN.md
  README.md
  docs/
    architecture.md
    operations.md
    limitations.md
  frontend/
    package.json
    package-lock.json
    vite.config.ts
    playwright.config.ts
    src/
      main.tsx
      App.tsx
      pages/
        LandingPage.tsx
        DatasetsPage.tsx
        PipelinesPage.tsx
        PipelineWorkspacePage.tsx
        RunsPage.tsx
      components/
        editor/
          PipelineCanvas.tsx
          NodePalette.tsx
          NodeListPanel.tsx
          NodeInspector.tsx
          ValidationPanel.tsx
          RunPanel.tsx
        data/
          DatasetUpload.tsx
          DatasetLibrary.tsx
          PreviewTable.tsx
      services/
        api.ts
      types/
        pipeline.ts
        dataset.ts
        run.ts
      test/
  backend/
    requirements.txt
    requirements-dev.txt
    app/
      main.py
      api/routes/
        health.py
        datasets.py
        pipelines.py
        runs.py
      schemas/
      models/
      services/
        config.py
        dataset_files.py
        datasets.py
        graph.py
        node_registry.py
        nodes/
        executor.py
        execution_worker.py
        execution_coordinator.py
        artifacts.py
        runs.py
        exports.py
        serializers.py
      database/
    tests/
  scripts/
    start-backend.bat
    start-frontend.bat
    start-all.bat
    stop-all.bat
    run-backend-tests.bat
    run-frontend-checks.bat
    run-playwright.bat
  data/                    # created at runtime, gitignored
```

The backend uses a layered structure so HTTP handling, API schemas, persistence models, transformation logic, and process coordination remain independently testable.

## 4. Pipeline execution model

### Graph representation

A pipeline is a versioned directed acyclic graph:

```ts
type PipelineGraph = {
  version: 1;
  nodes: PipelineNode[];
  edges: PipelineEdge[];
};

type PipelineNode = {
  id: string;
  type: NodeType;
  label?: string;
  position: { x: number; y: number };
  config: Record<string, unknown>;
};

type PipelineEdge = {
  id: string;
  source: { nodeId: string; port: string };
  target: { nodeId: string; port: string };
};
```

Positions and labels are presentation data. Execution depends only on node IDs, node types, configurations, and edges. `graph_hash` is computed over the semantic graph only, excluding positions/labels, so cosmetic edits do not change reproducibility identity.

### Structural rules

- Graph must be acyclic.
- Node and edge counts are bounded.
- Every non-source node must have all required input ports connected.
- Duplicate edges between the same ports are rejected.
- Edges must reference existing nodes and valid ports.
- Node IDs are stable UUIDs so saved graphs and run history remain meaningful.
- Unknown node types and invalid configurations are rejected before execution.
- Saved pipeline graphs are versioned; execution always records the exact snapshot used.

### Execution semantics

1. The client sends the current graph snapshot plus dataset bindings, or references a saved pipeline version.
2. The backend validates graph structure and node configurations.
3. The backend resolves dataset bindings to immutable dataset records and verifies file fingerprints.
4. The backend creates a `runs` record containing the exact graph snapshot, graph version/hash, engine/app versions, dataset bindings/fingerprints, target node, preview/artifact limits, and timeout settings.
5. The backend launches one isolated worker subprocess for the run. Only one heavy execution is active at a time.
6. The worker loads source datasets read-only, executes nodes in deterministic topological order, and writes outputs/previews to a staging directory.
7. The worker writes a machine-readable result manifest with per-node status, metrics, warnings, errors, schema, and artifact paths.
8. The parent validates the manifest, commits staging artifacts to the final run directory, and updates SQLite in a transaction.
9. On success, the run is marked `success`. On handled node failure, the run is marked `failed` with structured node error details. On timeout, cancellation, crash, or artifact-budget failure, the run is marked `failed` or `cancelled` and partial artifacts are removed.
10. Failed/cancelled runs never expose partial outputs as valid results. Completed-node metrics and errors remain visible in history for debugging.

### Reproducibility guarantees

Every run is self-contained and understandable after pipelines are edited or deleted:

- `runs.graph_json` stores the exact graph snapshot used, including node configurations and edge connections.
- `runs.graph_version`, `runs.graph_hash`, `runs.engine_version`, and `runs.app_version` identify the execution semantics.
- `runs.dataset_bindings_json` stores each dataset node binding with dataset ID, display name, format, row/column counts, byte size, and SHA-256 fingerprint.
- `runs.settings_json` stores execution settings such as `target_node_id`, preview row limit, artifact budget, timeout, and effective resource limits.
- `run_nodes.schema_json`, row counts, durations, status, warnings, and errors describe what actually happened.
- Run detail can be viewed without the original pipeline record. If the pipeline was deleted, history still shows the snapshot graph and run metadata.
- If a bound dataset file is missing or its fingerprint no longer matches, rerun/execution fails clearly; historical previews and metadata remain available.

Datasets are immutable after import. To change source data, the user imports a new dataset and binds a new or edited pipeline to it; existing runs remain tied to the original fingerprint.

### Process isolation, timeout, and cancellation

Python threads cannot be safely cancelled once pandas is executing, so pipeline execution does not rely on thread cancellation.

Execution isolation strategy:

- The FastAPI process remains responsible for HTTP and SQLite.
- Each run is executed by a separate Python worker subprocess launched with the application interpreter (`python -m app.execution_worker` or equivalent).
- The worker receives a JSON request file containing the validated graph snapshot, resolved dataset paths/fingerprints, target node, limits, and staging directory.
- The worker has no SQLite connection and no access to modify run metadata.
- The parent monitors the worker with an overall timeout. On timeout it terminates the worker process tree, marks the run `failed`/`cancelled`, and deletes staging artifacts.
- A cancel endpoint terminates the active worker through the same path.
- After launch, the parent records `worker_pid` and `worker_started_at` in the run record/settings before the run is treated as active.
- Cancel and startup recovery use the recorded PID only after verifying the process command line/run ID still matches, avoiding PID-reuse mistakes.
- If the API process restarts while a worker is active, startup recovery marks stale `running` runs as `interrupted`/`failed`, safely terminates verified orphaned workers where possible, and cleans staging directories.
- Only one heavy run is active at a time; additional run requests receive `409 Conflict` until a later phase adds explicit queuing if needed.

Artifact consistency rules:

- Workers write only under `data/runs/.tmp/{run_id}/`.
- The parent moves staging to `data/runs/{run_id}/` only after the worker exits successfully and the manifest validates.
- Any failure before commit deletes the staging directory.
- SQLite run/node rows are written only by the parent after artifact commit or failure classification.
- This makes the database and artifact directory consistent: a run is either committed with valid artifacts or failed/cancelled with no partial outputs.

### Data integrity rules

- Imported source files are stored once and treated as immutable. Pipeline execution never writes to source dataset files.
- Before execution, the parent verifies each bound dataset fingerprint; mismatch or missing file fails the run before the worker starts.
- Node handlers treat input DataFrames as read-only and return new DataFrames. Handlers must not mutate caller-owned frames in place.
- Transformations that appear to modify columns operate on copies.
- Source data remains unchanged after successful, failed, or cancelled runs.
- Failed runs preserve run metadata, node summaries where available, and error details, but do not preserve downloadable partial outputs.

### Join safety

Joins are the highest-risk operation and are handled explicitly:

- Join nodes have exactly two inputs: `left` and `right`.
- Join keys must be explicitly configured for both sides.
- Key types must be compatible after documented normalization: numeric kinds may mix integer/float; text joins text; datetime joins datetime; boolean joins boolean. Mixed incompatible kinds are rejected with an actionable error suggesting a `convert_type` node.
- Null/missing join keys never match each other. Unmatched rows are preserved according to join type: inner drops them, left keeps left rows, right keeps right rows, full keeps both sides.
- Duplicate keys are allowed only within the configured output-row and memory budgets. Many-to-many expansion is estimated before materialization.
- Before merging, the engine estimates output cardinality from key value counts for the requested join type. If the estimate exceeds `max_rows`, `max_columns`, or the memory budget, the node fails before materializing the result.
- For large inputs, the join handler uses a bounded/chunked merge strategy where practical and checks the accumulated output size during materialization. If the actual result would exceed limits, the partial result is discarded and the node fails.
- Joins are never silently truncated with `head()`, `sample()`, or partial writes presented as complete output.
- Node metrics include input/output row counts, matched/unmatched counts where calculable, duplicate-key group count, maximum key multiplicity, and warnings for high-cardinality many-to-many joins that remain under limits.

### Node handler contract

Each node type implements a small backend contract:

```python
class NodeHandler(Protocol):
    type: str
    input_ports: list[PortSpec]
    output_ports: list[PortSpec]

    def validate_config(self, config: dict) -> NodeConfig: ...
    def execute(self, inputs: dict[str, pd.DataFrame], config: NodeConfig, context: ExecutionContext) -> NodeResult: ...
```

`NodeResult` contains the output frame, output schema, row/column counts, duration, warnings, and optional artifact references. This keeps node behavior testable without FastAPI or the UI.

### Initial node catalog

| Node | Inputs | Purpose |
| --- | --- | --- |
| `dataset` | none | References an imported local dataset |
| `select_columns` | `input` | Keep selected columns |
| `rename_columns` | `input` | Rename columns with collision checks |
| `filter_rows` | `input` | Constrained row filter operators |
| `sort_rows` | `input` | Sort by one or more columns |
| `deduplicate` | `input` | Remove duplicate rows by selected columns |
| `handle_missing` | `input` | Drop rows or fill missing values |
| `convert_type` | `input` | Convert a column to a supported type |
| `derive_column` | `input` | Create a column using an allowlisted method |
| `aggregate` | `input` | Group and compute named metrics |
| `join` | `left`, `right` | Inner/left/right/full join on explicit keys |

The first release intentionally excludes arbitrary expressions, Python nodes, SQL nodes, loops, and external API nodes.

### Derived-column safety

`derive_column` supports only the following explicit methods:

| Method | Inputs | Behavior |
| --- | --- | --- |
| `add_constant` | one numeric column + finite numeric constant | Adds constant to numeric values |
| `subtract_constant` | one numeric column + finite numeric constant | Subtracts constant from numeric values |
| `multiply_constant` | one numeric column + finite numeric constant | Multiplies numeric values by constant |
| `divide_constant` | one numeric column + finite nonzero numeric constant | Divides numeric values by constant; zero rejected |
| `concat_columns` | two or more columns | Joins text representations with a configured separator; missing values become empty strings |
| `lowercase` | one column | Converts text to lowercase; missing preserved |
| `uppercase` | one column | Converts text to uppercase; missing preserved |
| `trim_whitespace` | one column | Trims leading/trailing whitespace; missing preserved |

Rules:

- Method names come from a fixed enum; user input never selects a Python callable, attribute path, or expression.
- No `eval`, `exec`, `compile`, arbitrary Python, spreadsheet formulas, or unrestricted expression language is permitted.
- Arithmetic methods require numeric-compatible input and reject non-numeric values with an actionable error.
- `divide_constant` rejects zero and non-finite constants.
- Output column names must be valid, unused, and non-conflicting at that point in the graph.
- All other derivation requests are rejected as unsupported.

### Transformation semantics

General rules:

- Missing columns produce a `422` error naming the node, missing column(s), and, where possible, the step that removed or renamed them.
- Duplicate output column names are never allowed. Import-time header normalization is deterministic and reported as warnings.
- Operations never silently discard unexpected data. Rows/columns are removed only by nodes whose explicit purpose is selection, filtering, deduplication, missing-row dropping, or aggregation.
- Incompatible types fail with actionable errors unless the user explicitly adds a `convert_type` node.
- Errors identify the node ID/label, port, column, operation, and reason.

Per-operation semantics:

- `select_columns`: preserves row order and values; requires all selected columns to exist.
- `rename_columns`: deterministic mapping; rejects empty/duplicate target names and collisions with existing columns.
- `filter_rows`: comparison operators never match nulls. `is_null` and `not_null` are explicit. Numeric comparisons require numeric-compatible columns; text operators require text-compatible columns; mismatches suggest `convert_type`.
- `sort_rows`: stable deterministic multi-column sort using mergesort; null placement is configurable but defaults to last; ties preserve prior row order; output index is reset for deterministic downstream behavior.
- `deduplicate`: missing values are treated as equal for duplicate detection within selected columns; `keep` supports `first`/`last`; ties follow stable input order.
- `handle_missing`: supports `drop_rows`, `fill_value`, `mean`, `median`, and `mode`. Mean/median require numeric-compatible columns; mode requires at least one non-missing value; failures are explicit.
- `convert_type`: strict by default. Invalid conversions fail the node with the column name, target type, and count/sample of offending values. Supported targets: text, integer, number, boolean, date/datetime.
- `derive_column`: limited to the exact methods above.
- `aggregate`: supports `count_rows`, `count`, `sum`, `mean`, `min`, `max`, and `nunique`. Numeric metrics ignore nulls but require numeric-compatible columns; `count` counts non-missing values; `count_rows` counts rows per group. Group output order is deterministic first-seen order unless a later phase adds explicit sort configuration.
- `join`: follows the join-safety rules above; null keys do not match; duplicate-key expansion is bounded; incompatible key types are rejected.

### Preview accuracy

- Node previews are generated from the actual output DataFrame produced by that node during that run.
- Preview artifacts contain the first N rows in execution order and are labeled as bounded previews.
- CSV exports contain the complete materialized output for the selected node/run target.
- The UI must label previews as "Preview — first 100 rows" or the configured limit, and exports as "CSV — all rows."
- If preview artifacts are unavailable due to budget or failure, the UI says so and offers rerun; it never presents stale or recomputed data as the run result.

### Column availability

Column-dependent controls need schema information at each node. The recommended approach is:

- Client performs immediate structural checks: cycles, missing ports, duplicate edges, obvious config errors.
- Backend `validate` endpoint executes a bounded dry run against the real imported data and returns per-node input/output schemas, row counts, warnings, and errors.
- The editor debounces validation calls and displays per-node badges.
- If profiling shows dry-run validation is too slow, add a schema-inference layer that computes output columns/types without materializing every row.

## 5. Data and storage design

### Dataset persistence

Imported files are stored under an application-managed local data directory with UUID storage names. SQLite stores metadata only. Datasets are immutable after successful import.

Recommended initial formats:

- `.csv` with encoding and delimiter detection.
- `.xlsx` using openpyxl.

Legacy `.xls`, JSON, Parquet, and multi-sheet workbook selection can be evaluated after the core flow works. If multi-sheet XLSX is included early, the import API should return worksheet choices before parsing.

Column-name handling at import is deterministic and transparent:

- Blank headers become `column_{index+1}`.
- Duplicate headers are disambiguated with deterministic suffixes such as `_2`, `_3`.
- The import response includes `column_warnings` describing every normalization so the UI can show exactly what changed.
- Files with no usable header/columns are rejected.

### SQLite tables

```text
datasets
  id, name, original_filename, format, storage_path,
  size_bytes, row_count, column_count, sheet_name,
  sha256, created_at, updated_at

pipelines
  id, name, description, graph_json, graph_version,
  created_at, updated_at

pipeline_versions                         # optional but recommended
  id, pipeline_id, version, graph_json, created_at

runs
  id, pipeline_id, pipeline_name,
  graph_json, graph_version, graph_hash,
  engine_version, app_version,
  dataset_bindings_json, settings_json,
  target_node_id, status, worker_pid,
  started_at, finished_at, duration_ms,
  input_rows, output_rows, node_count,
  error_json, created_at

run_nodes
  run_id, node_id, node_type, status,
  rows_before, rows_after, columns_before, columns_after,
  duration_ms, error_json, schema_json,
  preview_path, output_path
```

SQLite is appropriate for a single-user local app. SQLAlchemy provides typed models and safer queries while remaining free and offline.

### Run artifacts

Run artifacts live under `data/runs/{run_id}/` only after successful commit:

- `manifest.json` — graph hash, dataset bindings/fingerprints, settings, status, timings, artifact inventory.
- `previews/{node_id}.csv` — bounded preview rows for successful nodes when the artifact budget permits.
- `outputs/{node_id}.csv` — full CSV for result/target nodes.

Staging artifacts live under `data/runs/.tmp/{run_id}/` during execution and are deleted unless the run commits successfully.

Intermediate nodes are inspectable through bounded previews. Full intermediate output is materialized on demand by running the pipeline to that node (`target_node_id`) and then exporting the resulting run artifact. This avoids storing every intermediate frame for every run while preserving real functionality.

### Retention and cleanup

- Uploaded datasets remain until explicitly deleted.
- Deleting a dataset removes its stored file and metadata; run history remains but may mark dataset references as unavailable.
- Run artifacts are subject to configurable byte/count budgets.
- Failed/cancelled runs retain metadata but not partial artifacts.
- Startup cleanup removes orphaned staging directories and marks stale running runs as interrupted/failed.
- Documentation will explain exactly what is stored and how to delete it.

## 6. API surface

Proposed endpoints, all under `/api`:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Backend health check |
| `GET` | `/node-types` | Node catalog, ports, config schemas, docs |
| `POST` | `/datasets` | Upload CSV/XLSX |
| `GET` | `/datasets` | List datasets |
| `GET` | `/datasets/{id}` | Dataset metadata, schema, and fingerprint |
| `GET` | `/datasets/{id}/preview` | Bounded dataset preview |
| `DELETE` | `/datasets/{id}` | Delete dataset and stored file |
| `POST` | `/pipelines` | Create pipeline |
| `GET` | `/pipelines` | List saved pipelines |
| `GET` | `/pipelines/{id}` | Load pipeline graph |
| `PUT` | `/pipelines/{id}` | Save/update pipeline graph |
| `DELETE` | `/pipelines/{id}` | Delete pipeline |
| `POST` | `/pipelines/validate` | Validate graph against dataset bindings |
| `POST` | `/runs` | Execute graph or saved pipeline snapshot |
| `GET` | `/runs` | List execution history |
| `GET` | `/runs/{id}` | Run detail, node summaries, and stored graph snapshot |
| `GET` | `/runs/{id}/graph` | Exact graph snapshot used for the run |
| `POST` | `/runs/{id}/cancel` | Cancel an active run |
| `GET` | `/runs/{id}/nodes/{node_id}/preview` | Node preview |
| `GET` | `/runs/{id}/nodes/{node_id}/export.csv` | Export materialized node output |
| `DELETE` | `/runs/{id}` | Delete run metadata/artifacts |

The frontend will send a graph snapshot for validation/execution so unsaved drafts can be tested without creating a pipeline record. Run requests include the graph snapshot, dataset bindings, target node, and execution settings; the backend stores all of them for reproducibility.

## 7. UI structure

### Landing page

Route: `/`

- Professional product introduction for PipelineLab.
- Clear value proposition: local, visual, constrained, reproducible data transformation.
- Feature sections for import, node editing, validation, execution history, reproducibility, and export.
- Visual sample pipeline or static SVG diagram.
- Primary CTA to open the workspace; secondary explanation of local-only operation.
- No fabricated metrics, testimonials, or external assets.

### Application routes

- `/app/datasets` — dataset library and import.
- `/app/pipelines` — saved pipeline list.
- `/app/pipelines/:id` — visual pipeline workspace.
- `/app/runs` — execution history and run inspection.
- `/app/pipelines/new` may redirect into a workspace draft state.

### Workspace layout

Desktop layout:

- Top bar: product mark, pipeline name, save state, validate/run/cancel/export actions, history access.
- Left rail: dataset sources and node palette.
- Center: React Flow canvas with pan/zoom, minimap, controls, nodes, edges, and validation badges.
- Right inspector: selected node configuration, input schema, latest output preview, and run details.
- Bottom/status area: execution progress, errors, row counts, and artifact links.
- Accessibility panel: node list/outline showing nodes, types, connections, validation state, and topological execution order.

Mobile layout:

- Panels stack vertically.
- Canvas remains usable with touch pan/zoom and a simplified inspector.
- Node palette and node list become compact drawers or bottom sheets.
- No horizontal page overflow.

### Accessibility alternative to canvas drag-and-drop

The visual canvas is an enhancement, not the only way to build a pipeline.

Required alternative:

- A "Pipeline steps"/node list panel lists every node with type, label, inputs, outputs, validation status, and last-run status.
- Users can add a node by choosing a type from a keyboard-accessible menu.
- Users can edit node configuration in the inspector without using the canvas.
- Users can create/remove connections through labeled form controls: choose source node/port and target node/port from dropdowns.
- Users can select, delete, and inspect nodes from the list.
- The list reflects topological execution order during/after validation so users understand dependencies without reading the canvas.
- Focus management, visible focus states, aria-live run status, and labels are required for primary flows.

### Visual language

- Clean light canvas with teal accent, matching the shared design direction.
- Deep ink text, neutral surfaces, restrained borders, and semantic success/warning/error colors.
- System sans for UI text; monospace for column names, values, JSON/config previews, and logs.
- Short transitions for selection, connection, and run-state changes.
- Respect `prefers-reduced-motion`.
- Status must not rely on color alone; use icons, labels, and text.

### Key interactions

- Drag node types from palette onto canvas, or add via the accessible node list.
- Connect output ports to input ports with compatibility rules, or connect via the node-list form controls.
- Select a node to edit config in the inspector.
- Validate graph and see node-level errors/warnings.
- Run pipeline, run to selected node, cancel active run, inspect node preview, export CSV.
- Save/load/delete pipelines and browse execution history.
- View historical run graph snapshots even after pipeline edits/deletion.
- Confirm destructive actions such as deleting datasets, pipelines, or runs.

## 8. Security, reliability, and performance

### Security

- Bind backend and frontend to `127.0.0.1` only.
- Restrict CORS to local Vite origins.
- Add CSP, `X-Content-Type-Options`, `Referrer-Policy`, and request IDs.
- Validate uploads by extension, content, size, row/column counts, and XLSX archive expansion.
- Store uploads outside the web root with UUID names; prevent path traversal.
- Use parameterized ORM queries; never interpolate user input into SQL.
- Keep node execution allowlisted; no eval/exec or arbitrary code paths.
- Sanitize CSV exports against spreadsheet formula injection.
- Do not log file contents, row values, or sensitive user data.
- Treat the app as single-user local software; do not expose it on LAN without a separate security review.

### Reliability

- Structured error taxonomy:
  - `400` malformed request/file.
  - `404` missing dataset/pipeline/run/node.
  - `409` run already active or invalid state transition.
  - `413` resource limit exceeded.
  - `415` unsupported file type.
  - `422` graph/config/execution validation failure.
  - `500` unexpected internal error with request ID only.
- Errors include node ID, node label, port, and actionable reason where possible.
- DB writes use transactions and are performed only by the API process.
- Run status transitions are explicit: `queued`/`running`/`success`/`failed`/`cancelled`/`interrupted` as applicable.
- Execution workers cannot modify SQLite; they return manifests consumed by the parent.
- Startup cleanup handles orphaned staging directories and stale running runs.
- Frontend surfaces backend errors without swallowing them.

### Performance

Initial documented bounds, adjustable through settings:

- Upload size: 50 MB.
- Dataset size: 100,000 rows and 500 columns.
- Pipeline size: 100 nodes and 100 edges.
- Preview rows: 100.
- Run history: bounded list with pagination or cap.
- Artifact storage: configurable byte budget.
- Execution timeout: configurable, initially conservative.
- One heavy execution at a time to avoid memory spikes; additional requests receive `409 Conflict` until a later phase adds explicit queuing if needed.
- Worker subprocess startup cost is accepted for reliable cancellation/isolation; it will be measured during Phase 3/5 and optimized only if it materially harms UX.

Pandas work runs in the isolated worker, not in the API event loop. The UI receives previews and summaries rather than unbounded full datasets.

## 9. Implementation milestones

The approved Revision 2 requirements are unchanged. The six original phases are combined into three implementation milestones. Completing a milestone means every deliverable, acceptance criterion, and test from its original phases is finished; no original requirement is removed, simplified, or postponed. Work does not stop for approval between original phases inside a milestone, but each milestone ends with a completion report and explicit user approval before the next milestone starts.

### Milestone 0 — Plan approval

Deliverable: this document.

Acceptance: user reviews and approves architecture, scope, milestones, and constraints before implementation.

### Milestone 1 — Foundation + data import

Combines original Phase 1 and Phase 2.

Deliverables:

- Repository structure.
- Backend FastAPI app, settings, logging, middleware, SQLite initialization, health endpoint.
- Frontend React/TypeScript/Vite scaffold.
- Landing page and basic app shell.
- Design tokens and reusable UI primitives.
- Windows launch/check scripts.
- Initial README and dependency notes.
- CSV/XLSX upload endpoint.
- Encoding/delimiter detection and bounded parsing.
- Immutable dataset file storage, SHA-256 fingerprinting, and SQLite metadata.
- Deterministic column-name normalization with visible warnings.
- Dataset list/detail/preview/delete endpoints.
- Dataset library UI with upload, schema preview, row/column counts, fingerprint/status, and errors.

Tests/acceptance:

- Backend pytest health test passes.
- Frontend Vitest smoke test passes.
- `npm run typecheck`, `npm run lint`, and `npm run build` pass.
- Backend and frontend start locally on Windows.
- Landing page loads with no external runtime requests.
- `/api/health` returns a healthy response through the Vite proxy.
- pytest covers valid CSV, malformed CSV, unsupported file, size/row/column limits, XLSX import, metadata persistence across restart, preview bounds, fingerprint verification, deletion cleanup, and column-normalization warnings.
- Vitest covers API serialization and error handling.
- Playwright covers upload, preview, malformed-file error, normalization warning display, and dataset list rendering.
- Uploaded files are stored under the app data directory and are not served as static files.
- Source files are not modified by import, preview, or later pipeline execution.

### Milestone 2 — Pipeline engine + visual editor

Combines original Phase 3 and Phase 4.

Deliverables:

- Versioned graph schemas and node registry.
- Pydantic config schemas for all initial node types.
- Topological executor with deterministic ordering.
- Constrained pandas handlers for select, rename, filter, sort, deduplicate, missing values, convert, derive, aggregate, and join.
- Join cardinality/type/null/duplicate-key safety checks.
- Isolated worker execution, timeout, cancellation, staging/commit artifact handling, and startup recovery.
- Structural and semantic validation endpoint.
- Per-node metrics, warnings, and structured errors.
- Exact derive-method enum with no arbitrary code execution.
- React Flow canvas with pan/zoom, minimap, controls, and custom nodes.
- Node palette and edge creation with port compatibility.
- Accessible node list/outline and form-based connection controls.
- Node inspector forms driven by node type and available columns.
- Client-side structural validation and debounced backend validation.
- Save/load/list/delete pipeline endpoints and UI.
- Unsaved-draft execution support.

Tests/acceptance:

- pytest covers every node operation against known pandas fixtures.
- pytest covers ordering, branching, join behavior, invalid graphs, cycles, missing inputs, duplicate edges, invalid configs, limits, and failure propagation.
- pytest covers join estimate rejection, duplicate-key cardinality bounds, null-key semantics, incompatible key types, and no silent truncation.
- pytest covers worker timeout/cancel/crash cleanup, staging deletion, DB consistency, and stale-run recovery.
- pytest covers null/invalid-conversion/duplicate-column/missing-column/incompatible-type semantics and deterministic sort/aggregate behavior.
- Validation returns actionable errors for unavailable columns and invalid dependencies.
- No arbitrary code execution path exists.
- Vitest covers graph utilities, node config serialization, validation-state mapping, node-list state, and API client behavior.
- Playwright covers creating a two-node pipeline by canvas and by accessible controls, configuring a transform, saving, reloading, and seeing restored positions/configuration.
- Invalid connections are rejected or clearly flagged in both canvas and list workflows.
- Saved graphs survive backend/frontend restart.
- Keyboard users can add, connect, configure, validate, and select nodes without drag-and-drop.

### Milestone 3 — Execution + release

Combines original Phase 5 and Phase 6.

Deliverables:

- Run execution endpoint and artifact writer.
- Exact run graph snapshots, dataset fingerprints, settings, engine/app versions, and reproducibility metadata.
- Per-node status/timing/row/column summaries.
- Node preview and result export endpoints with accurate preview labeling.
- Run-to-node execution for intermediate outputs.
- Run history UI, run detail inspector, graph snapshot viewer, and cancel control.
- CSV export with formula-injection protection.
- Busy/error states and retry guidance.
- Documented failed-run and partial-artifact behavior.
- Landing page refinement and workspace visual polish.
- Responsive layouts and accessibility pass, including the node-list alternative.
- Empty/loading/error states throughout.
- Performance audit at documented limits, including worker startup and join safety.
- Security review of uploads, paths, exports, graph validation, CORS, headers, and subprocess boundaries.
- Offline operation verification after dependency installation.
- README, architecture, operations, limitations, and dependency/license documentation.
- Windows start/stop/test scripts finalized.

Tests/acceptance:

- pytest covers successful runs, failed runs, cancelled/timed-out runs, crash recovery, artifact commit/cleanup, run-to-node execution, preview accuracy, export contents, formula-injection neutralization, history persistence, dataset fingerprint mismatch, and pipeline deletion not breaking run history.
- Playwright covers import → build → validate → run → inspect node → export → reload history → view historical graph after pipeline edit/delete.
- A failed node shows the correct node and reason in the UI.
- A cancelled/timed-out run cannot be exported and leaves no partial artifacts.
- Intermediate node preview is visible without storing every full intermediate frame.
- Full backend pytest suite passes.
- Full frontend typecheck/lint/Vitest/build passes.
- Full Playwright suite passes on desktop and mobile viewport checks.
- No external network requests are required at runtime.
- Documentation matches actual commands and behavior.
- Known limitations are explicit and honest.

### Milestone completion report

At the end of each milestone, provide:

- Features actually implemented.
- Important files created or modified.
- Tests executed and exact results.
- Build, lint, and type-check results.
- End-to-end verification results.
- Security and reliability checks completed.
- Known limitations and unresolved issues.
- Confirmation that all acceptance criteria for the milestone were addressed.
- Exact instructions to launch and test the application.

Stop after each milestone and wait for explicit approval before starting the next one.

## 10. Testing strategy

### Backend — pytest

- Unit tests for node handlers and graph utilities.
- API tests with FastAPI `TestClient`.
- Filesystem tests using temporary directories.
- Persistence tests that close and reopen the app/database.
- Execution-worker tests for success, handled failure, timeout, cancellation, crash, and stale recovery.
- Join safety tests for cardinality estimates, duplicate keys, null keys, incompatible types, and no truncation.
- Reproducibility tests proving run history remains understandable after pipeline edits/deletion.
- Preview/export tests proving previews are bounded and exports are complete.
- Performance-bound tests using generated fixtures near documented limits where practical.

### Frontend — Vitest

- API client request/response/error tests.
- Graph serialization and validation utilities.
- Node config form state and schema-driven controls.
- Node-list/outline state and accessible connection controls.
- Reducer/state tests for editor operations.

### Browser — Playwright

- Landing page and navigation.
- Dataset import and error states.
- Visual pipeline creation and editing.
- Accessible node-list pipeline creation/editing.
- Validation and execution flow.
- Node inspection, export download, history, save/load, cancel, and historical graph snapshot.
- Responsive overflow checks and keyboard/focus smoke checks.

### Manual verification

- Launch backend and frontend using documented Windows scripts.
- Exercise the primary path with a sample CSV.
- Restart services and verify datasets, pipelines, and run history persist.
- Edit/delete a pipeline after a run and verify the run still shows its original graph snapshot.
- Confirm runtime works without internet after dependencies are installed.

## 11. Dependencies and estimated cost

All proposed dependencies are free/open-source. Final versions will be pinned in manifests and lockfiles during implementation, and licenses recorded in `DEPENDENCIES.md`.

### Backend

| Dependency | Purpose | License/cost |
| --- | --- | --- |
| Python 3.11+ | Runtime and worker subprocesses | PSF / $0 |
| SQLite | Embedded persistence | Public domain / $0 |
| FastAPI | HTTP API | MIT / $0 |
| Uvicorn | ASGI server | BSD-3-Clause / $0 |
| Pydantic / pydantic-settings | Validation/config | MIT / $0 |
| SQLAlchemy | SQLite ORM | MIT / $0 |
| pandas | Data transformations | BSD-3-Clause / $0 |
| openpyxl | XLSX reading | MIT / $0 |
| python-multipart | Upload parsing | Apache-2.0 / $0 |
| pytest | Backend tests | MIT / $0 |
| httpx | Test client transport | BSD-3-Clause / $0 |
| Ruff | Optional Python linting | MIT / $0 |

### Frontend

| Dependency | Purpose | License/cost |
| --- | --- | --- |
| React / react-dom | UI runtime | MIT / $0 |
| react-router-dom | Client routing | MIT / $0 |
| Vite | Build/dev server | MIT / $0 |
| TypeScript | Type safety | Apache-2.0 / $0 |
| @xyflow/react | Node editor canvas | MIT / $0 |
| @dagrejs/dagre | Optional graph auto-layout | MIT / $0 |
| Vitest | Unit tests | MIT / $0 |
| ESLint / typescript-eslint | Linting | MIT / $0 |
| @playwright/test | Browser tests | Apache-2.0 / $0 |
| @types/* | Type declarations | MIT / $0 |

### Cost conclusion

Estimated monetary cost: **$0**.

The only unavoidable one-time costs are package downloads during setup and optional Playwright browser download if a compatible installed browser channel is unavailable. Runtime operation is local and offline after installation.

React Flow may display a small attribution link; the MIT license does not require payment, and no Pro features are planned.

## 12. Risks and limitations

- **Graph complexity:** Node-based DAG editing is more complex than the prior ordered-step MVP. Mitigate with a constrained node catalog, port rules, topological execution, strong validation, and an accessible node-list alternative.
- **Column lineage:** Column-aware forms need accurate schema information. Initial implementation may use bounded dry-run validation; schema-only inference can be added if needed.
- **Memory usage:** Pandas loads datasets and intermediate frames into memory. Hard limits, join cardinality checks, and single-run execution reduce risk, but PipelineLab is not intended for very large data.
- **Worker overhead:** Subprocess isolation is more reliable than thread cancellation but adds startup cost and Windows process-management complexity. It will be measured and kept simple; no extra paid orchestration is used.
- **Artifact storage:** Persisting every intermediate frame would be wasteful. The plan stores bounded previews plus materialized result outputs; full intermediate data is produced through run-to-node execution.
- **Artifact budget failures:** Very large valid pipelines may exceed artifact budgets. The run fails explicitly rather than silently producing incomplete exports; budgets are configurable and documented.
- **XLSX scope:** Workbook handling needs clear rules for sheets, formulas, dates, and malformed files. Initial support should be conservative.
- **Canvas accessibility:** Node canvases are pointer-heavy. The node list/outline and form-based connection controls are required, not optional.
- **Windows environment:** Node/npm/python may not be on `PATH` in every shell. Setup scripts and README must handle or document this clearly.
- **No arbitrary code:** The constrained engine will not support every possible transformation. This is intentional for safety and clarity.
- **Single-user local app:** No authentication, audit trail for multiple users, or remote access is included.

## 13. Decisions recommended for approval

1. Use React Flow (`@xyflow/react`) for the node canvas and keep its free attribution.
2. Use SQLAlchemy + SQLite for persistence.
3. Persist uploaded dataset files locally as immutable sources with SHA-256 fingerprints so saved pipelines remain runnable and runs reproducible after restart.
4. Execute pipelines in an isolated worker subprocess for reliable timeout/cancellation; the API process owns SQLite and artifact commit.
5. Store bounded node previews and full result-node outputs in staging-then-commit artifacts; failed/cancelled runs keep metadata only.
6. Store the exact graph snapshot, dataset fingerprints, settings, graph version/hash, and engine/app version for every run.
7. Enforce join safety through key-type checks, null-key semantics, duplicate-key cardinality estimates, memory/row budgets, and no silent truncation.
8. Support only the exact derive-method enum listed in this plan; prohibit eval/exec/arbitrary expressions.
9. Support CSV and XLSX initially; defer JSON/Parquet/multi-sheet selection unless early implementation proves them necessary.
10. Serialize heavy pipeline executions initially; add queuing only if real usage demands it.
11. Keep PipelineLab completely separate from DataGuard and the prior `Scythe3DPortfolio\pipelinelab` implementation.

## 14. Next step

Await approval of this revised plan. After approval, implementation begins with Phase 1 only: foundation, application shell, backend health/configuration, frontend scaffold, landing page, scripts, and initial tests. No pipeline functionality will be implemented before Phase 1 acceptance criteria pass.
