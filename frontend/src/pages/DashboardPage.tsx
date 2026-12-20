import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import AlertPanel from '../components/AlertPanel'
import DriftHeatmap from '../components/DriftHeatmap'
import HealthGauge from '../components/HealthGauge'
import ModelTable from '../components/ModelTable'
import {
  evaluateReliability,
  extractApiError,
  fetchAlerts,
  fetchLatestSnapshot,
  listModels,
} from '../hooks/useApi'
import { useAuth } from '../hooks/useAuth'
import type { AlertRecord, LatestSnapshotResponse, MonitoredModel } from '../types'

export default function DashboardPage() {
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const canWrite = user?.role === 'admin' || user?.role === 'analyst'

  const [models, setModels] = useState<MonitoredModel[]>([])
  const [selectedModelId, setSelectedModelId] = useState<number | null>(null)
  const [snapshot, setSnapshot] = useState<LatestSnapshotResponse | null>(null)
  const [snapshotMissing, setSnapshotMissing] = useState(false)
  const [alerts, setAlerts] = useState<AlertRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [evaluating, setEvaluating] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null)

  const loadSnapshotForModel = useCallback(async (modelId: number) => {
    setSnapshotMissing(false)
    try {
      const snap = await fetchLatestSnapshot(modelId)
      setSnapshot(snap)
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status
      if (status === 404) {
        setSnapshot(null)
        setSnapshotMissing(true)
      } else {
        setError(extractApiError(err, 'Failed to load latest reliability snapshot.'))
      }
    }
  }, [])

  const refresh = useCallback(async () => {
    setError(null)
    try {
      const [modelRows, alertRows] = await Promise.all([listModels(), fetchAlerts('active', 50)])
      setModels(modelRows)
      setAlerts(alertRows)
      setLastRefresh(new Date())

      if (modelRows.length === 0) {
        setSelectedModelId(null)
        setSnapshot(null)
        setSnapshotMissing(false)
        return
      }

      const targetId =
        selectedModelId && modelRows.some(m => m.id === selectedModelId)
          ? selectedModelId
          : (modelRows.find(m => m.is_active)?.id ?? modelRows[0].id)

      setSelectedModelId(targetId)
      await loadSnapshotForModel(targetId)
    } catch (err) {
      setError(extractApiError(err, 'Failed to load dashboard data.'))
    } finally {
      setLoading(false)
    }
  }, [loadSnapshotForModel, selectedModelId])

  useEffect(() => {
    refresh()
  }, [refresh])

  const handleSelectModel = async (modelId: number) => {
    setSelectedModelId(modelId)
    setError(null)
    await loadSnapshotForModel(modelId)
  }

  const handleEvaluate = async () => {
    if (!selectedModelId) return
    setEvaluating(true)
    setError(null)
    try {
      await evaluateReliability(selectedModelId, 500)
      await refresh()
    } catch (err) {
      setError(extractApiError(err, 'Reliability evaluation failed.'))
    } finally {
      setEvaluating(false)
    }
  }

  const selectedModel = models.find(m => m.id === selectedModelId) ?? null
  const report = snapshot?.report ?? null
  const diagnosis = snapshot?.diagnosis ?? null
  const gate = snapshot?.gate ?? null
  const avgConfidence = report?.performance.confidence_metrics?.avg_confidence
  const accuracy = report?.performance.metrics?.accuracy

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64 text-subtext text-sm">
        Loading reliability dashboard...
      </div>
    )
  }

  return (
    <div className="max-w-7xl mx-auto px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <div>
          <p className="text-xs font-semibold text-subtext uppercase tracking-wider mb-1">
            Observability
          </p>
          <h1 className="text-2xl font-bold text-text">Model Reliability Dashboard</h1>
        </div>
        <div className="flex items-center gap-3 flex-wrap">
          {models.length > 0 && (
            <select
              aria-label="Select monitored model"
              value={selectedModelId ?? ''}
              onChange={e => handleSelectModel(Number(e.target.value))}
              className="border border-border rounded-lg px-3 py-1.5 text-sm bg-white text-text"
            >
              {models.map(m => (
                <option key={m.id} value={m.id}>
                  {m.name} ({m.version}){m.is_active ? ' — Active' : ''}
                </option>
              ))}
            </select>
          )}
          {canWrite && selectedModel && (
            <button
              onClick={handleEvaluate}
              disabled={evaluating || !selectedModel.has_reference}
              title={
                selectedModel.has_reference
                  ? 'Run Sydrel reliability evaluation on ingested telemetry'
                  : 'Upload a reference dataset first'
              }
              className="btn-primary px-4 py-1.5 text-sm"
            >
              {evaluating ? 'Evaluating...' : 'Evaluate Reliability'}
            </button>
          )}
          <button
            onClick={refresh}
            className="px-3 py-1.5 text-xs border border-border rounded-lg text-subtext hover:text-text bg-white"
          >
            Refresh
          </button>
          {lastRefresh && (
            <span className="text-xs text-subtext">
              Updated {lastRefresh.toLocaleTimeString()}
            </span>
          )}
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="mb-6 bg-red-50 border border-red-200 text-danger text-sm rounded-xl px-4 py-3"
        >
          {error}
        </div>
      )}

      {models.length === 0 ? (
        <div className="card p-10 text-center mb-6">
          <h2 className="text-lg font-semibold text-text mb-2">No Models Registered Yet</h2>
          <p className="text-sm text-subtext mb-5">
            Register a model and upload a reference dataset (.csv, .parquet, .json, .jsonl) to begin reliability monitoring.
          </p>
          <Link to="/models" className="btn-primary inline-block px-5 py-2 text-sm">
            Register Model
          </Link>
        </div>
      ) : (
        <>
          {/* KPI row */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
            <div className="card p-5">
              <p className="text-xs text-subtext uppercase tracking-wider mb-2">Evaluated Batch Rows</p>
              <p className="text-2xl font-bold font-mono text-accent">
                {report ? report.quality.row_count.toLocaleString() : '—'}
              </p>
              <p className="text-xs text-subtext mt-1">
                {report ? `${report.performance.labeled_count} labeled` : 'No snapshot yet'}
              </p>
            </div>
            <div className="card p-5">
              <p className="text-xs text-subtext uppercase tracking-wider mb-2">Active Alerts</p>
              <p className={`text-2xl font-bold font-mono ${alerts.length > 0 ? 'text-danger' : 'text-success'}`}>
                {alerts.length}
              </p>
              <p className="text-xs text-subtext mt-1">
                {alerts.length > 0 ? 'Needs attention' : 'All clear'}
              </p>
            </div>
            <div className="card p-5">
              <p className="text-xs text-subtext uppercase tracking-wider mb-2">Avg Confidence</p>
              <p className="text-2xl font-bold font-mono text-text">
                {avgConfidence !== undefined ? `${(avgConfidence * 100).toFixed(1)}%` : '—'}
              </p>
              <p className="text-xs text-subtext mt-1">
                {accuracy !== undefined ? `Accuracy ${(accuracy * 100).toFixed(1)}%` : 'Unlabeled telemetry'}
              </p>
            </div>
            <div className="card p-5">
              <p className="text-xs text-subtext uppercase tracking-wider mb-2">Policy Gate</p>
              <p
                className={`text-2xl font-bold font-mono uppercase ${
                  !gate
                    ? 'text-subtext'
                    : gate.status === 'pass'
                      ? 'text-success'
                      : gate.status === 'warn'
                        ? 'text-warn'
                        : 'text-danger'
                }`}
              >
                {gate ? gate.status : '—'}
              </p>
              <p className="text-xs text-subtext mt-1 truncate">
                {gate ? gate.policy_name : selectedModel?.version ?? ''}
              </p>
            </div>
          </div>

          {snapshotMissing && (
            <div className="card p-6 mb-6 border-blue-200 bg-blue-50/40 flex flex-wrap items-center justify-between gap-4">
              <div>
                <p className="text-sm font-semibold text-text">
                  No evaluation snapshot yet for {selectedModel?.name} ({selectedModel?.version})
                </p>
                <p className="text-xs text-subtext mt-1">
                  {selectedModel?.has_reference
                    ? 'Ingest inference telemetry and click Evaluate Reliability to compute drift, quality, and incident diagnosis.'
                    : 'Upload a reference dataset first, then ingest telemetry to run evaluation.'}
                </p>
              </div>
              <div className="flex gap-2">
                {!selectedModel?.has_reference ? (
                  <Link to="/models" className="btn-primary px-4 py-2 text-xs">
                    Upload Reference
                  </Link>
                ) : (
                  <Link to="/ingest" className="btn-primary px-4 py-2 text-xs">
                    Ingest Telemetry
                  </Link>
                )}
              </div>
            </div>
          )}

          {report && (
            <>
              {/* Health gauge + breakdown */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-5 mb-5">
                <div className="card p-6 flex flex-col items-center justify-center gap-3">
                  <p className="text-xs font-semibold text-subtext uppercase tracking-wider self-start">
                    Health Score
                  </p>
                  <HealthGauge score={report.health_score} />
                </div>
                <div className="card p-6 md:col-span-2">
                  <p className="text-xs font-semibold text-subtext uppercase tracking-wider mb-4">
                    Score Breakdown
                  </p>
                  <div className="grid grid-cols-2 gap-4">
                    {[
                      {
                        label: 'Drift Rate',
                        value: report.drift.drift_score * 100,
                        invert: true,
                        weight: '40%',
                      },
                      {
                        label: 'Quality Failure Rate',
                        value: report.quality.failure_score * 100,
                        invert: true,
                        weight: '30%',
                      },
                      {
                        label: 'Avg Confidence',
                        value: (avgConfidence ?? 1) * 100,
                        invert: false,
                        weight: '20%',
                      },
                      {
                        label: 'Importance Stability',
                        value: report.performance.importance_score * 100,
                        invert: false,
                        weight: '10%',
                      },
                    ].map(item => {
                      const isGood = item.invert ? item.value < 20 : item.value >= 75
                      const isBad = item.invert ? item.value > 50 : item.value < 50
                      const color = isGood ? '#16a34a' : isBad ? '#dc2626' : '#d97706'
                      return (
                        <div key={item.label}>
                          <div className="flex justify-between text-xs text-subtext mb-1">
                            <span>{item.label}</span>
                            <span>weight {item.weight}</span>
                          </div>
                          <div className="h-2 bg-surface rounded-full overflow-hidden">
                            <div
                              className="h-full rounded-full transition-all duration-500"
                              style={{ width: `${Math.min(100, Math.max(0, item.value))}%`, background: color }}
                            />
                          </div>
                          <span className="text-sm font-mono mt-1 block" style={{ color }}>
                            {item.value.toFixed(1)}%
                          </span>
                        </div>
                      )
                    })}
                  </div>
                </div>
              </div>

              {/* Drift Heatmap */}
              <div className="card p-6 mb-5">
                <div className="flex items-center justify-between mb-4">
                  <p className="text-xs font-semibold text-subtext uppercase tracking-wider">
                    Feature Drift ({report.drift.method})
                  </p>
                  <span className="text-xs text-subtext">
                    {report.drift.drifted_features.length} / {report.drift.total_features} drifted
                  </span>
                </div>
                <DriftHeatmap drifts={report.drift.features} />
              </div>

              {/* Data Quality & Diagnosis summary */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-5 mb-5">
                <div className="card p-6">
                  <div className="flex items-center justify-between mb-3">
                    <p className="text-xs font-semibold text-subtext uppercase tracking-wider">
                      Data Quality Issues
                    </p>
                    <span className={report.quality.schema_valid ? 'badge-success' : 'badge-danger'}>
                      {report.quality.schema_valid ? 'Schema Valid' : 'Schema Invalid'}
                    </span>
                  </div>
                  {report.quality.issues.length === 0 ? (
                    <p className="text-sm text-success">No schema or data-quality issues detected.</p>
                  ) : (
                    <ul className="space-y-2 text-xs">
                      {report.quality.issues.map((issue, idx) => (
                        <li key={idx} className="p-2.5 rounded-lg bg-surface border border-border">
                          <span className="font-mono font-semibold text-text">{issue.feature}</span>{' '}
                          <span className="badge-warn ml-1">{issue.issue_type}</span>
                          <p className="text-subtext mt-1">{issue.message}</p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="card p-6">
                  <div className="flex items-center justify-between mb-3">
                    <p className="text-xs font-semibold text-subtext uppercase tracking-wider">
                      Incident Diagnosis
                    </p>
                    <Link to="/diagnosis" className="text-xs text-accent hover:underline">
                      Full Diagnosis →
                    </Link>
                  </div>
                  {diagnosis ? (
                    <div>
                      <p className="text-sm text-text mb-2">{diagnosis.narrative}</p>
                      {diagnosis.primary_cause && (
                        <div className="p-3 rounded-lg bg-surface border border-border text-xs">
                          <p className="font-semibold text-text">
                            Primary Cause: <span className="font-mono">{diagnosis.primary_cause.category}</span>{' '}
                            ({Math.round(diagnosis.primary_cause.confidence * 100)}% confidence)
                          </p>
                          <p className="text-subtext mt-1">{diagnosis.primary_cause.summary}</p>
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="text-sm text-subtext">No diagnosis available.</p>
                  )}
                </div>
              </div>
            </>
          )}
        </>
      )}

      {/* Alerts + Models */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <div className="card p-6">
          <div className="flex items-center justify-between mb-4">
            <p className="text-xs font-semibold text-subtext uppercase tracking-wider">Active Alerts</p>
            {alerts.length > 0 && <span className="badge-danger">{alerts.length} active</span>}
          </div>
          <AlertPanel alerts={alerts} canResolve={canWrite} onRefresh={refresh} />
        </div>
        <div className="card p-6">
          <div className="flex items-center justify-between mb-4">
            <p className="text-xs font-semibold text-subtext uppercase tracking-wider">Model Inventory</p>
            <Link to="/models" className="text-xs text-accent hover:underline">
              Manage →
            </Link>
          </div>
          <ModelTable
            models={models}
            isAdmin={isAdmin}
            selectedModelId={selectedModelId}
            onSelect={handleSelectModel}
            onRefresh={refresh}
          />
        </div>
      </div>
    </div>
  )
}
