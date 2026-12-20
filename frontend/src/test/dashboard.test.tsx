import type { AxiosAdapter, InternalAxiosRequestConfig } from 'axios'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import App from '../App'
import {
  api,
  bootstrapAdmin,
  evaluateReliability,
  fetchAlerts,
  fetchLatestSnapshot,
  ingestTelemetry,
  registerUser,
  resolveAlert,
  uploadReferenceDataset,
} from '../hooks/useApi'
import type {
  AlertRecord,
  EvaluateResponse,
  LatestSnapshotResponse,
  MonitoredModel,
} from '../types'

interface RecordedRequest {
  method: string
  url: string
  headers: Record<string, string>
  data: unknown
  params: unknown
}

function makeFixtureEvaluate(model: MonitoredModel): EvaluateResponse {
  return {
    snapshot_id: 42,
    report: {
      timestamp: '2026-12-20T10:00:00Z',
      model_name: model.name,
      model_version: model.version,
      health_score: 74.5,
      status: 'degraded',
      drift: {
        drift_score: 0.35,
        drifted_features: ['income'],
        total_features: 2,
        method: 'ks+psi',
        sample_count: 100,
        features: [
          {
            feature: 'income',
            dtype: 'numeric',
            method: 'ks+psi',
            statistic: 0.28,
            p_value: 0.004,
            adjusted_p_value: 0.008,
            psi: 0.31,
            effect_size: 0.42,
            mean_diff: -8500,
            is_drifted: true,
            severity: 'high',
            sample_count: 100,
            details: {},
          },
          {
            feature: 'age',
            dtype: 'numeric',
            method: 'ks+psi',
            statistic: 0.05,
            p_value: 0.72,
            adjusted_p_value: 0.72,
            psi: 0.03,
            effect_size: 0.04,
            mean_diff: 0.4,
            is_drifted: false,
            severity: 'none',
            sample_count: 100,
            details: {},
          },
        ],
        warnings: [],
      },
      quality: {
        failure_score: 0.1,
        row_count: 100,
        schema_valid: true,
        issues: [
          {
            feature: 'income',
            issue_type: 'high_null_rate',
            severity: 'warning',
            value: 0.08,
            threshold: 0.05,
            message: 'Null rate 8.0% exceeds 5.0% threshold.',
          },
        ],
        feature_failures: { income: true, age: false },
        null_rates: { income: 0.08, age: 0.0 },
      },
      performance: {
        task_type: model.task_type,
        total_predictions: 100,
        labeled_count: 80,
        metrics: { accuracy: 0.84, f1: 0.81 },
        confidence_metrics: { avg_confidence: 0.78 },
        calibration_metrics: { ece: 0.09 },
        baseline_deltas: { accuracy: -0.06 },
        importance_score: 0.12,
        warnings: [],
      },
      warnings: ['Feature drift detected on income'],
    },
    gate: {
      status: 'warn',
      passed: true,
      exit_code: 0,
      policy_name: 'default',
      health_score: 74.5,
      evaluations: [
        {
          rule_id: 'min_health_score',
          metric: 'health_score',
          actual_value: 74.5,
          operator: '>=',
          threshold: 60,
          passed: true,
          action: 'fail',
          message: 'Health score meets minimum threshold.',
        },
        {
          rule_id: 'max_drift_score',
          metric: 'drift.drift_score',
          actual_value: 0.35,
          operator: '<=',
          threshold: 0.25,
          passed: false,
          action: 'warn',
          message: 'Drift score exceeds warning threshold.',
        },
      ],
      failures: [],
      warnings: ['Drift score exceeds warning threshold.'],
      summary: 'Policy gate passed with warnings.',
    },
    diagnosis: {
      timestamp: '2026-12-20T10:00:00Z',
      model_name: model.name,
      model_version: model.version,
      health_score: 74.5,
      health_status: 'degraded',
      is_incident: true,
      primary_cause: {
        category: 'covariate_drift',
        confidence: 0.88,
        severity: 'high',
        summary: 'Distribution shift in income correlates with elevated null rate.',
        affected_features: ['income'],
        evidence: [
          {
            signal: 'drift.psi',
            metric: 'income',
            observed: 0.31,
            expected_or_threshold: 0.2,
            weight: 0.7,
            detail: 'PSI above 0.20 significant drift bound.',
          },
        ],
        recommended_actions: ['Inspect upstream income ETL pipeline for missingness and scaling changes.'],
      },
      hypotheses: [
        {
          category: 'covariate_drift',
          confidence: 0.88,
          severity: 'high',
          summary: 'Distribution shift in income correlates with elevated null rate.',
          affected_features: ['income'],
          evidence: [
            {
              signal: 'drift.psi',
              metric: 'income',
              observed: 0.31,
              expected_or_threshold: 0.2,
              weight: 0.7,
              detail: 'PSI above 0.20 significant drift bound.',
            },
          ],
          recommended_actions: ['Inspect upstream income ETL pipeline for missingness and scaling changes.'],
        },
      ],
      narrative: 'Primary incident driver is covariate drift on income.',
    },
    remediation_plan: {
      plan_id: 'plan-42',
      model_name: model.name,
      model_version: model.version,
      environment: 'production',
      affects_live_traffic: true,
      incident_summary: 'Covariate drift on income',
      recommended_action: 'quarantine_batch',
      fallback_actions: ['retrain_review'],
      requires_approval: true,
      preconditions: ['Human operator approval required'],
      rationale: 'Quarantine anomalous input slice before retraining.',
    },
  }
}

describe('Sydrel Frontend OpenAPI Alignment & Integration', () => {
  const originalAdapter = api.defaults.adapter
  let recorded: RecordedRequest[] = []
  let models: MonitoredModel[] = []
  let snapshots: Record<number, LatestSnapshotResponse> = {}
  let alerts: AlertRecord[] = []
  let role: 'admin' | 'analyst' | 'viewer' = 'admin'

  const ok = (config: InternalAxiosRequestConfig, data: unknown, status = 200) =>
    Promise.resolve({
      data,
      status,
      statusText: 'OK',
      headers: {},
      config,
    })

  const fail = (config: InternalAxiosRequestConfig, detail: string, status: number) => {
    const err = new Error(detail) as Error & { response?: { status: number; data: { detail: string } }; config?: InternalAxiosRequestConfig }
    err.response = { status, data: { detail } }
    err.config = config
    return Promise.reject(err)
  }

  beforeEach(() => {
    recorded = []
    role = 'admin'
    models = [
      {
        id: 1,
        name: 'credit_risk',
        version: '1.0.0',
        task_type: 'classification',
        is_active: true,
        has_reference: true,
        created_at: '2026-12-20T09:00:00Z',
      },
    ]
    snapshots = {}
    alerts = [
      {
        id: 9,
        model_id: 1,
        type: 'drift',
        severity: 'high',
        message: 'Income PSI reached 0.31',
        status: 'active',
        details: { feature: 'income' },
        created_at: '2026-12-20T10:00:00Z',
        resolved_at: null,
      },
    ]

    const mockAdapter: AxiosAdapter = async (config) => {
      const method = (config.method ?? 'get').toUpperCase()
      const base = (config.baseURL ?? '').replace(/\/$/, '')
      const rel = config.url ?? ''
      const fullUrl = rel.startsWith(base) ? rel : `${base}${rel}`
      const headers = Object.fromEntries(
        Object.entries(config.headers ?? {}).map(([k, v]) => [k, String(v)]),
      )
      const rawData =
        typeof config.data === 'string'
          ? (JSON.parse(config.data) as unknown)
          : config.data

      recorded.push({
        method,
        url: fullUrl,
        headers,
        data: rawData,
        params: config.params,
      })

      if (method === 'POST' && fullUrl === '/api/v1/auth/bootstrap-admin') {
        return ok(config, {
          access_token: 'tok-admin',
          token_type: 'bearer',
          user_id: 1,
          username: 'rootadmin',
          role: 'admin',
        })
      }
      if (method === 'POST' && fullUrl === '/api/v1/auth/register') {
        return ok(config, {
          access_token: 'tok-analyst',
          token_type: 'bearer',
          user_id: 2,
          username: 'newanalyst',
          role: 'analyst',
        })
      }
      if (method === 'POST' && fullUrl === '/api/v1/auth/login') {
        return ok(config, {
          access_token: 'tok-user',
          token_type: 'bearer',
          user_id: 1,
          username: 'alice',
          role,
        })
      }
      if (method === 'GET' && fullUrl === '/api/v1/auth/me') {
        return ok(config, {
          id: 1,
          username: 'alice',
          email: 'alice@sydrel.dev',
          role,
          is_active: true,
        })
      }
      if (method === 'GET' && fullUrl === '/api/v1/models') {
        return ok(config, models)
      }
      if (method === 'POST' && fullUrl === '/api/v1/models') {
        const body = rawData as { name: string; version: string; task_type: string; activate?: boolean }
        const created: MonitoredModel = {
          id: models.length + 1,
          name: body.name,
          version: body.version,
          task_type: body.task_type,
          is_active: Boolean(body.activate),
          has_reference: false,
          created_at: '2026-12-20T10:15:00Z',
        }
        models = [created, ...models]
        return ok(config, {
          id: created.id,
          name: created.name,
          version: created.version,
          task_type: created.task_type,
          is_active: created.is_active,
        })
      }
      const activateMatch = fullUrl.match(/^\/api\/v1\/models\/(\d+)\/activate$/)
      if (method === 'POST' && activateMatch) {
        const id = Number(activateMatch[1])
        models = models.map((m) => ({ ...m, is_active: m.id === id }))
        const target = models.find((m) => m.id === id)
        return ok(config, { activated: true, model_id: id, version: target?.version ?? '1.0.0' })
      }
      const refMatch = fullUrl.match(/^\/api\/v1\/models\/(\d+)\/reference$/)
      if (method === 'POST' && refMatch) {
        const id = Number(refMatch[1])
        models = models.map((m) => (m.id === id ? { ...m, has_reference: true } : m))
        return ok(config, { model_id: id, features: ['income', 'age'], row_count: 50 })
      }
      if (method === 'POST' && fullUrl === '/api/v1/telemetry/ingest') {
        const body = rawData as { model_id: number; events: unknown[] }
        return ok(config, { ingested: body.events.length, model_id: body.model_id })
      }
      if (method === 'POST' && fullUrl === '/api/v1/monitoring/evaluate') {
        const body = rawData as { model_id: number }
        const model = models.find((m) => m.id === body.model_id) ?? models[0]
        const evalRes = makeFixtureEvaluate(model)
        snapshots[model.id] = {
          snapshot_id: evalRes.snapshot_id,
          timestamp: evalRes.report.timestamp,
          health_score: evalRes.report.health_score,
          status: evalRes.report.status,
          report: evalRes.report,
          diagnosis: evalRes.diagnosis,
          gate: evalRes.gate,
        }
        return ok(config, evalRes)
      }
      const latestMatch = fullUrl.match(/^\/api\/v1\/monitoring\/latest\/(\d+)$/)
      if (method === 'GET' && latestMatch) {
        const id = Number(latestMatch[1])
        if (!snapshots[id]) {
          return fail(config, 'No evaluation snapshots found for this model.', 404)
        }
        return ok(config, snapshots[id])
      }
      if (method === 'GET' && fullUrl === '/api/v1/alerts') {
        return ok(config, alerts.filter((a) => a.status === 'active'))
      }
      const resolveMatch = fullUrl.match(/^\/api\/v1\/alerts\/(\d+)\/resolve$/)
      if (method === 'POST' && resolveMatch) {
        const id = Number(resolveMatch[1])
        alerts = alerts.map((a) => (a.id === id ? { ...a, status: 'resolved' } : a))
        return ok(config, { resolved: true, id })
      }
      return fail(config, `Unhandled route ${method} ${fullUrl}`, 404)
    }

    api.defaults.adapter = mockAdapter
  })

  afterEach(() => {
    api.defaults.adapter = originalAdapter
  })

  it('sends exact OpenAPI endpoints, headers, and multipart payloads from useApi', async () => {
    await bootstrapAdmin(
      { username: 'root', email: 'root@sydrel.dev', password: 'strongpassword' },
      'bootstrap-secret-token',
    )
    await registerUser({ username: 'a1', email: 'a1@sydrel.dev', password: 'strongpassword' })
    const file = new File(['income,age\n50000,30\n'], 'ref.csv', { type: 'text/csv' })
    await uploadReferenceDataset(1, file)
    await ingestTelemetry({ model_id: 1, events: [{ features: { income: 50000 }, prediction: 1 }] })
    await evaluateReliability(1, 250, true)
    await fetchLatestSnapshot(1)
    await fetchAlerts('active', 20)
    await resolveAlert(9)

    expect(recorded[0].url).toBe('/api/v1/auth/bootstrap-admin')
    expect(recorded[0].headers['X-Bootstrap-Token']).toBe('bootstrap-secret-token')
    expect(recorded[1].url).toBe('/api/v1/auth/register')
    expect(recorded[2].url).toBe('/api/v1/models/1/reference')
    expect(recorded[2].data).toBeInstanceOf(FormData)
    expect(recorded[3].url).toBe('/api/v1/telemetry/ingest')
    expect(recorded[4]).toMatchObject({
      method: 'POST',
      url: '/api/v1/monitoring/evaluate',
      data: { model_id: 1, limit: 250, strict_warnings: true },
    })
    expect(recorded[5].url).toBe('/api/v1/monitoring/latest/1')
    expect(recorded[6]).toMatchObject({
      method: 'GET',
      url: '/api/v1/alerts',
      params: { status: 'active', limit: 20 },
    })
    expect(recorded[7].url).toBe('/api/v1/alerts/9/resolve')
  })

  it('logs in, handles 404 snapshot empty state, runs evaluation, and resolves alerts', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <App />
      </MemoryRouter>,
    )

    // Redirected to /login with official logo
    expect(await screen.findByText(/The Reliability Layer for AI/i)).toBeInTheDocument()
    expect(screen.getByAltText('Sydrel')).toBeInTheDocument()

    await user.type(screen.getByPlaceholderText('Enter username'), 'alice')
    await user.type(screen.getByPlaceholderText('Enter password'), 'strongpass123')
    await user.click(screen.getAllByRole('button', { name: 'Sign In' })[1])

    // Wait until authenticated dashboard renders 404 empty snapshot prompt cleanly
    expect(await screen.findByText(/No evaluation snapshot yet/i)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Evaluate Reliability/i }))

    // Real reliability metrics & active alert render
    expect(await screen.findByText(/Score Breakdown/i)).toBeInTheDocument()
    expect(screen.getByText(/Null rate 8\.0% exceeds 5\.0% threshold/i)).toBeInTheDocument()
    expect(screen.getByText(/Income PSI reached 0\.31/i)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Resolve' }))
    await waitFor(() => {
      expect(screen.queryByText(/Income PSI reached 0\.31/i)).not.toBeInTheDocument()
    })
  })

  it('rejects unsafe pickle uploads on Models page and registers safe model + CSV reference', async () => {
    const user = userEvent.setup({ applyAccept: false })
    localStorage.setItem('sydrel_token', 'tok-admin')

    render(
      <MemoryRouter initialEntries={['/models']}>
        <App />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Model Inventory & Reference Datasets')).toBeInTheDocument()

    // Register a new monitored model
    await user.type(screen.getByLabelText(/Model Name/i), 'churn_guard')
    await user.type(screen.getByLabelText(/Version/i), '2.0.0')
    await user.click(screen.getByRole('button', { name: /Register Model/i }))

    expect(await screen.findByText(/Registered model "churn_guard" \(2\.0\.0\)/i)).toBeInTheDocument()

    // Attempt forbidden .pkl file upload against the credit_risk 1.0.0 model
    const pklFile = new File(['binary'], 'unsafe_model.pkl', { type: 'application/octet-stream' })
    const fileInput = screen.getByLabelText(/Reference dataset for credit_risk 1\.0\.0/i)
    await user.upload(fileInput, pklFile)
    await user.click(screen.getAllByRole('button', { name: /Upload Reference Dataset/i })[1])

    expect(await screen.findByText(/Unsafe binary formats \(\.pkl, \.pickle, \.joblib\) are blocked/i)).toBeInTheDocument()
    expect(recorded.some((r) => r.url.endsWith('/reference'))).toBe(false)

    // Upload valid CSV reference dataset for newly registered churn_guard 2.0.0
    const newInput = screen.getByLabelText(/Reference dataset for churn_guard 2\.0\.0/i)
    const csvFile = new File(['income,age\n60000,35\n'], 'baseline.csv', { type: 'text/csv' })
    await user.upload(newInput, csvFile)
    await user.click(screen.getAllByRole('button', { name: /Upload Reference Dataset/i })[0])

    expect(await screen.findByText(/Reference profile built for model #2: 50 rows/i)).toBeInTheDocument()
  })

  it('supports telemetry ingestion, incident diagnosis, and clearly flags unsupported legacy routes', async () => {
    const user = userEvent.setup()
    localStorage.setItem('sydrel_token', 'tok-admin')

    snapshots[1] = {
      snapshot_id: 42,
      timestamp: '2026-12-20T10:00:00Z',
      health_score: 74.5,
      status: 'degraded',
      report: makeFixtureEvaluate(models[0]).report,
      diagnosis: makeFixtureEvaluate(models[0]).diagnosis,
      gate: makeFixtureEvaluate(models[0]).gate,
    }

    render(
      <MemoryRouter initialEntries={['/ingest']}>
        <App />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Telemetry Ingestion & Evaluation')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Ingest Telemetry Batch/i }))
    expect(await screen.findByText(/Ingested 2 telemetry event\(s\)/i)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Evaluate Reliability Now/i }))
    expect(await screen.findByText('#42')).toBeInTheDocument()

    await user.click(screen.getByRole('link', { name: /Diagnosis & Gate/i }))
    expect(await screen.findByText('Incident Diagnosis & Policy Gate')).toBeInTheDocument()
    expect(screen.getByText('covariate_drift')).toBeInTheDocument()
    expect(screen.getByText('max_drift_score')).toBeInTheDocument()
  })

  it('clearly flags unsupported legacy routes and unsupported profile actions', async () => {
    localStorage.setItem('sydrel_token', 'tok-admin')

    render(
      <MemoryRouter initialEntries={['/predict']}>
        <App />
      </MemoryRouter>,
    )
    expect(await screen.findByText(/Unsupported in Sydrel Core Server/i)).toBeInTheDocument()
    expect(screen.getByText(/POST \/v1\/predict, POST \/predict/i)).toBeInTheDocument()

    render(
      <MemoryRouter initialEntries={['/profile']}>
        <App />
      </MemoryRouter>,
    )
    expect(await screen.findByText('Account Profile')).toBeInTheDocument()
    expect(screen.getByText(/Unsupported Account Management Actions/i)).toBeInTheDocument()
  })
})
