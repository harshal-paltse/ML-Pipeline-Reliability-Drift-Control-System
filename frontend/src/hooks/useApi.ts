import axios from 'axios'
import type {
  AlertRecord,
  ApiKey,
  ApiKeyCreated,
  AuthTokenResponse,
  CreateModelPayload,
  EvaluateResponse,
  IngestBatchPayload,
  IngestBatchResponse,
  LatestSnapshotResponse,
  MonitoredModel,
  ReferenceUploadResponse,
  User,
} from '../types'

const BASE = import.meta.env.VITE_API_URL || '/api/v1'

export const api = axios.create({ baseURL: BASE })

// Inject JWT auth token on every request
api.interceptors.request.use(cfg => {
  const token = localStorage.getItem('sydrel_token') || localStorage.getItem('ml_token')
  if (token) {
    cfg.headers.Authorization = `Bearer ${token}`
  }
  return cfg
})

// ── Auth & API Keys ───────────────────────────────────────────────────────────

export const bootstrapAdmin = (
  data: { username: string; email: string; password: string },
  bootstrapToken: string,
): Promise<AuthTokenResponse> =>
  api
    .post('/auth/bootstrap-admin', data, {
      headers: { 'X-Bootstrap-Token': bootstrapToken },
    })
    .then(r => r.data)

export const registerUser = (data: {
  username: string
  email: string
  password: string
}): Promise<AuthTokenResponse> => api.post('/auth/register', data).then(r => r.data)

export const loginUser = (data: {
  username: string
  password: string
}): Promise<AuthTokenResponse> => api.post('/auth/login', data).then(r => r.data)

export const getMe = (): Promise<User> => api.get('/auth/me').then(r => r.data)

export const createApiKey = (name: string): Promise<ApiKeyCreated> =>
  api.post('/api-keys', { name }).then(r => r.data)

export const listApiKeys = (): Promise<ApiKey[]> =>
  api.get('/api-keys').then(r => r.data)

export const revokeApiKey = (id: number): Promise<{ revoked: boolean; id: number }> =>
  api.delete(`/api-keys/${id}`).then(r => r.data)

// ── Models & Reference Datasets ───────────────────────────────────────────────

export const listModels = (): Promise<MonitoredModel[]> =>
  api.get('/models').then(r => r.data)

export const createModel = (
  payload: CreateModelPayload,
): Promise<{ id: number; name: string; version: string; task_type: string; is_active: boolean }> =>
  api.post('/models', payload).then(r => r.data)

export const activateModel = (
  modelId: number,
): Promise<{ activated: boolean; model_id: number; version: string }> =>
  api.post(`/models/${modelId}/activate`).then(r => r.data)

export const uploadReferenceDataset = (
  modelId: number,
  file: File,
): Promise<ReferenceUploadResponse> => {
  const fd = new FormData()
  fd.append('file', file)
  return api
    .post(`/models/${modelId}/reference`, fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    .then(r => r.data)
}

// ── Telemetry & Reliability Evaluation ────────────────────────────────────────

export const ingestTelemetry = (
  payload: IngestBatchPayload,
): Promise<IngestBatchResponse> =>
  api.post('/telemetry/ingest', payload).then(r => r.data)

export const evaluateReliability = (
  modelId: number,
  limit = 500,
  strictWarnings = false,
): Promise<EvaluateResponse> =>
  api
    .post('/monitoring/evaluate', {
      model_id: modelId,
      limit,
      strict_warnings: strictWarnings,
    })
    .then(r => r.data)

export const fetchLatestSnapshot = (modelId: number): Promise<LatestSnapshotResponse> =>
  api.get(`/monitoring/latest/${modelId}`).then(r => r.data)

// ── Alerts ────────────────────────────────────────────────────────────────────

export const fetchAlerts = (status = 'active', limit = 50): Promise<AlertRecord[]> =>
  api.get('/alerts', { params: { status, limit } }).then(r => r.data)

export const resolveAlert = (id: number): Promise<{ resolved: boolean; id: number }> =>
  api.post(`/alerts/${id}/resolve`).then(r => r.data)

// ── Helpers ───────────────────────────────────────────────────────────────────

export function extractApiError(err: unknown, fallback = 'Request failed.'): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail.length > 0) {
      return detail.map((d: { msg?: string }) => d.msg || JSON.stringify(d)).join('; ')
    }
    return err.message || fallback
  }
  if (err instanceof Error) return err.message
  return fallback
}
