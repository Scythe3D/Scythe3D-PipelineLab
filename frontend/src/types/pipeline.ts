export interface Position {
  x: number;
  y: number;
}

export interface GraphPort {
  nodeId: string;
  port: string;
}

export interface PipelineNode {
  id: string;
  type: string;
  label?: string | null;
  position: Position;
  config: Record<string, unknown>;
}

export interface PipelineEdge {
  id: string;
  source: GraphPort;
  target: GraphPort;
}

export interface PipelineGraph {
  version: number;
  nodes: PipelineNode[];
  edges: PipelineEdge[];
}

export interface PipelineSummary {
  id: string;
  name: string;
  description: string | null;
  node_count: number;
  edge_count: number;
  created_at: string;
  updated_at: string;
}

export interface PipelineDetail extends PipelineSummary {
  graph: PipelineGraph;
}

export interface NodeTypeSpec {
  type: string;
  label: string;
  input_ports: string[];
  output_ports: string[];
  config_schema: Record<string, unknown>;
}

export interface NodeValidation {
  status: string;
  node_id: string;
  node_type: string;
  label: string | null;
  input_schemas: Record<string, Array<Record<string, unknown>>>;
  output_schema: Array<Record<string, unknown>> | null;
  row_count: number | null;
  column_count: number | null;
  metrics: Record<string, unknown>;
  warnings: string[];
  error: string | null;
}

export interface ValidationError {
  node_id: string;
  port: string;
  message: string;
}

export interface PipelineValidation {
  ok: boolean;
  order: string[];
  errors: ValidationError[];
  warnings: string[];
  nodes: Record<string, NodeValidation>;
}

export interface PipelineInput {
  name: string;
  description?: string | null;
  graph: PipelineGraph;
}

export interface RunSummary {
  id: string;
  pipeline_id: string | null;
  pipeline_name: string;
  status: string;
  graph_version: number;
  graph_hash: string;
  target_node_id: string | null;
  worker_pid: number | null;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
}

export interface ArtifactInfo {
  id: string;
  node_id: string;
  name: string;
  format: string;
  bytes: number;
  sha256: string;
  rows: number;
  columns: number;
}

export interface NodeRunResult extends NodeValidation {
  duration_ms?: number | null;
  preview?: Array<Record<string, unknown>>;
  preview_truncated?: boolean;
}

export interface RunDetail extends RunSummary {
  graph: PipelineGraph;
  settings: Record<string, unknown>;
  dataset_bindings: Array<Record<string, unknown>>;
  order: string[];
  nodes: Record<string, NodeRunResult>;
  artifacts: ArtifactInfo[];
  warnings: string[];
}
