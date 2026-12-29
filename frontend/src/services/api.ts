import type { DatasetDetail, DatasetListResponse, DatasetSummary } from '../types/dataset';
import type { AuthUser, HealthResponse } from '../types/api';
import type { ArtifactInfo, NodeTypeSpec, PipelineDetail, PipelineGraph, PipelineInput, PipelineSummary, PipelineValidation, RunDetail, RunSummary } from '../types/pipeline';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? import.meta.env.BASE_URL.replace(/\/$/, '');

export class ApiError extends Error {
  readonly status: number;
  readonly payload: unknown;

  constructor(status: number, message: string, payload: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.payload = payload;
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    credentials: 'include',
    headers: { Accept: 'application/json' },
    ...options,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith('/api/auth')) {
      window.dispatchEvent(new Event('pl:unauthorized'));
    }
    const detail = body?.detail;
    const message =
      typeof detail === 'string'
        ? detail
        : typeof detail === 'object' && detail !== null && 'message' in detail
          ? String((detail as { message: unknown }).message)
          : `Request failed with status ${response.status}`;
    throw new ApiError(response.status, message, detail);
  }

  return body as T;
}

export async function getHealth(): Promise<HealthResponse> {
  return request<HealthResponse>('/api/health');
}

export async function getMe(): Promise<AuthUser> {
  return request<AuthUser>('/api/auth/me');
}

export async function login(username: string, password: string): Promise<AuthUser> {
  return request<AuthUser>('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
}

export async function register(username: string, password: string): Promise<AuthUser> {
  return request<AuthUser>('/api/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
}

export async function demoLogin(): Promise<AuthUser> {
  return request<AuthUser>('/api/auth/demo', { method: 'POST' });
}

export async function logout(): Promise<void> {
  await request<void>('/api/auth/logout', { method: 'POST' });
}

export async function listDatasets(): Promise<DatasetSummary[]> {
  const response = await request<DatasetListResponse>('/api/datasets');
  return response.datasets;
}

export async function uploadDataset(file: File, sheetName?: string): Promise<DatasetSummary> {
  const formData = new FormData();
  formData.append('file', file);
  if (sheetName) {
    formData.append('sheet_name', sheetName);
  }
  return request<DatasetSummary>('/api/datasets', { method: 'POST', body: formData });
}

export async function getDataset(datasetId: string): Promise<DatasetDetail> {
  return request<DatasetDetail>(`/api/datasets/${encodeURIComponent(datasetId)}`);
}

export async function deleteDataset(datasetId: string): Promise<void> {
  await request<void>(`/api/datasets/${encodeURIComponent(datasetId)}`, { method: 'DELETE' });
}

export async function listNodeTypes(): Promise<NodeTypeSpec[]> {
  const response = await request<{ node_types: NodeTypeSpec[] }>('/api/pipelines/node-types');
  return response.node_types;
}

export async function listPipelines(): Promise<PipelineSummary[]> {
  const response = await request<{ pipelines: PipelineSummary[] }>('/api/pipelines');
  return response.pipelines;
}

export async function getPipeline(pipelineId: string): Promise<PipelineDetail> {
  return request<PipelineDetail>(`/api/pipelines/${encodeURIComponent(pipelineId)}`);
}

export async function createPipeline(input: PipelineInput): Promise<PipelineDetail> {
  return request<PipelineDetail>('/api/pipelines', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  });
}

export async function updatePipeline(pipelineId: string, input: PipelineInput): Promise<PipelineDetail> {
  return request<PipelineDetail>(`/api/pipelines/${encodeURIComponent(pipelineId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  });
}

export async function deletePipeline(pipelineId: string): Promise<void> {
  await request<void>(`/api/pipelines/${encodeURIComponent(pipelineId)}`, { method: 'DELETE' });
}

export async function validatePipelineGraph(graph: PipelineGraph): Promise<PipelineValidation> {
  return request<PipelineValidation>('/api/pipelines/validate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph }),
  });
}

export async function createRun(pipelineId: string): Promise<RunSummary> {
  return request<RunSummary>(`/api/pipelines/${encodeURIComponent(pipelineId)}/runs`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({}),
  });
}

export async function listRuns(pipelineId: string): Promise<RunSummary[]> {
  const response = await request<{ runs: RunSummary[] }>(`/api/pipelines/${encodeURIComponent(pipelineId)}/runs`);
  return response.runs;
}

export async function getRun(runId: string): Promise<RunDetail> {
  return request<RunDetail>(`/api/runs/${encodeURIComponent(runId)}`);
}

export async function cancelRun(runId: string): Promise<RunSummary> {
  return request<RunSummary>(`/api/runs/${encodeURIComponent(runId)}/cancel`, { method: 'POST' });
}

export async function listRunArtifacts(runId: string): Promise<ArtifactInfo[]> {
  return request<ArtifactInfo[]>(`/api/runs/${encodeURIComponent(runId)}/artifacts`);
}

export function artifactDownloadUrl(runId: string, name: string): string {
  return `${API_BASE_URL}/api/runs/${encodeURIComponent(runId)}/artifacts/${encodeURIComponent(name)}`;
}
