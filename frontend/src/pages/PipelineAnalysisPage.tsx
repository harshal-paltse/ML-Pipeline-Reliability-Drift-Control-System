import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  evaluateReliability,
  extractApiError,
  fetchLatestSnapshot,
  listModels,
} from '../hooks/useApi'
import { useAuth } from '../hooks/useAuth'
import type {
  DiagnosisHypothesis,
  GateDecision,
  IncidentDiagnosis,
  MonitoredModel,
  RemediationPlan,
} from '../types'

function SeverityBadge({ severity }: { severity: string }) {
  const s = severity.toLowerCase()
  const cls =
    s === 'critical' || s === 'high'
      ? 'bg-red-50 text-red-700 border-red-200'
      : s === 'medium' || s === 'warning'
        ? 'bg-amber-50 text-amber-700 border-amber-200'
        : 'bg-slate-100 text-slate-700 border-slate-200'
  return (
    <span className={`text-xs font-medium px-2 py-0.5 rounded-full border ${cls}`}>
      {severity.toUpperCase()}
    </span>
  )
}

function HypothesisCard({
  hypothesis,
  isPrimary,
}: {
  hypothesis: DiagnosisHypothesis
  isPrimary: boolean
}) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            {isPrimary && (
              <span className="text-xs font-semibold px-2 py-0.5 rounded bg-slate-900 text-white">
                Primary Cause
              </span>
            )}
            <h3 className="text-base font-semibold text-slate-900">{hypothesis.category}</h3>
            <SeverityBadge severity={hypothesis.severity} />
          </div>
          <p className="text-sm text-slate-600 mt-1">{hypothesis.summary}</p>
        </div>
        <div className="text-right">
          <div className="text-xs text-slate-500">Confidence</div>
          <div className="text-lg font-bold text-slate-900">
            {(hypothesis.confidence * 100).toFixed(0)}%
          </div>
        </div>
      </div>

      {hypothesis.affected_features.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-slate-500 font-medium">Affected features:</span>
          {hypothesis.affected_features.map((feat) => (
            <span
              key={feat}
              className="font-mono bg-slate-100 text-slate-800 px-2 py-0.5 rounded"
            >
              {feat}
            </span>
          ))}
        </div>
      )}

      {hypothesis.evidence.length > 0 && (
        <div className="overflow-x-auto border border-slate-100 rounded-lg">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-3 py-2 font-medium">Signal</th>
                <th className="px-3 py-2 font-medium">Metric</th>
                <th className="px-3 py-2 font-medium">Observed</th>
                <th className="px-3 py-2 font-medium">Threshold</th>
                <th className="px-3 py-2 font-medium">Detail</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700">
              {hypothesis.evidence.map((ev, idx) => (
                <tr key={`${ev.signal}-${ev.metric}-${idx}`}>
                  <td className="px-3 py-2 font-medium text-slate-900">{ev.signal}</td>
                  <td className="px-3 py-2 font-mono">{ev.metric}</td>
                  <td className="px-3 py-2 font-mono">{String(ev.observed)}</td>
                  <td className="px-3 py-2 font-mono">{String(ev.expected_or_threshold)}</td>
                  <td className="px-3 py-2">{ev.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {hypothesis.recommended_actions.length > 0 && (
        <div>
          <div className="text-xs font-medium text-slate-700 mb-1.5">Recommended Actions</div>
          <ul className="list-disc list-inside space-y-1 text-xs text-slate-600">
            {hypothesis.recommended_actions.map((action, idx) => (
              <li key={idx}>{action}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export default function PipelineAnalysisPage() {
  const { user } = useAuth()
  const canWrite = user?.role === 'admin' || user?.role === 'analyst'

  const [models, setModels] = useState<MonitoredModel[]>([])
  const [selectedModelId, setSelectedModelId] = useState<number | ''>('')
  const [diagnosis, setDiagnosis] = useState<IncidentDiagnosis | null>(null)
  const [gate, setGate] = useState<GateDecision | null>(null)
  const [remediationPlan, setRemediationPlan] = useState<RemediationPlan | null>(null)
  const [snapshotMissing, setSnapshotMissing] = useState(false)
  const [loading, setLoading] = useState(true)
  const [evaluating, setEvaluating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadSnapshot = useCallback(async (modelId: number) => {
    setSnapshotMissing(false)
    setRemediationPlan(null)
    try {
      const snap = await fetchLatestSnapshot(modelId)
      setDiagnosis(snap.diagnosis)
      setGate(snap.gate)
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status
      if (status === 404) {
        setDiagnosis(null)
        setGate(null)
        setSnapshotMissing(true)
      } else {
        setError(extractApiError(err, 'Failed to load incident diagnosis snapshot.'))
      }
    }
  }, [])

  const loadInitial = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const rows = await listModels()
      setModels(rows)
      if (rows.length > 0) {
        const active = rows.find((m) => m.is_active) ?? rows[0]
        setSelectedModelId(active.id)
        await loadSnapshot(active.id)
      }
    } catch (err: unknown) {
      setError(extractApiError(err, 'Failed to load monitored models.'))
    } finally {
      setLoading(false)
    }
  }, [loadSnapshot])

  useEffect(() => {
    void loadInitial()
  }, [loadInitial])

  const handleModelChange = async (modelId: number) => {
    setSelectedModelId(modelId)
    setError(null)
    setLoading(true)
    await loadSnapshot(modelId)
    setLoading(false)
  }

  const handleRunEvaluation = async () => {
    if (selectedModelId === '' || !canWrite) return
    setEvaluating(true)
    setError(null)
    try {
      const res = await evaluateReliability(selectedModelId)
      setDiagnosis(res.diagnosis)
      setGate(res.gate)
      setRemediationPlan(res.remediation_plan)
      setSnapshotMissing(false)
    } catch (err: unknown) {
      setError(extractApiError(err, 'Reliability evaluation failed.'))
    } finally {
      setEvaluating(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Incident Diagnosis & Policy Gate</h1>
          <p className="text-sm text-slate-500 mt-1">
            Evidence-based root-cause correlation across quality, drift, confidence, and performance, plus read-only remediation planning.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {models.length > 0 && (
            <select
              aria-label="Select model for diagnosis"
              value={selectedModelId}
              onChange={(e) => void handleModelChange(Number(e.target.value))}
              className="px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white text-slate-900"
            >
              {models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} v{m.version}
                </option>
              ))}
            </select>
          )}
          {canWrite && selectedModelId !== '' && (
            <button
              type="button"
              onClick={handleRunEvaluation}
              disabled={evaluating}
              className="px-4 py-2 bg-slate-900 text-white text-sm font-medium rounded-lg hover:bg-slate-800 disabled:opacity-50"
            >
              {evaluating ? 'Evaluating...' : 'Run Evaluation & Remediation Plan'}
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl p-4 text-sm">
          {error}
        </div>
      )}

      {loading ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center text-sm text-slate-500">
          Loading diagnosis report...
        </div>
      ) : models.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center space-y-3">
          <h2 className="text-base font-semibold text-slate-900">No monitored models registered</h2>
          <Link
            to="/models"
            className="inline-block px-4 py-2 bg-slate-900 text-white text-sm font-medium rounded-lg hover:bg-slate-800"
          >
            Register Model
          </Link>
        </div>
      ) : snapshotMissing ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center space-y-3">
          <h2 className="text-base font-semibold text-slate-900">No diagnosis snapshot yet</h2>
          <p className="text-sm text-slate-500">
            Ingest telemetry events and run a reliability evaluation to inspect root-cause hypotheses and policy gate rules.
          </p>
          <div className="flex justify-center gap-3">
            <Link
              to="/ingest"
              className="px-4 py-2 bg-white border border-slate-200 text-slate-800 text-sm font-medium rounded-lg hover:bg-slate-50"
            >
              Ingest Telemetry
            </Link>
            {canWrite && (
              <button
                type="button"
                onClick={handleRunEvaluation}
                disabled={evaluating}
                className="px-4 py-2 bg-slate-900 text-white text-sm font-medium rounded-lg hover:bg-slate-800 disabled:opacity-50"
              >
                {evaluating ? 'Evaluating...' : 'Evaluate Now'}
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="space-y-6">
          {diagnosis && (
            <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span
                    className={`text-xs font-semibold px-2.5 py-1 rounded-full ${
                      diagnosis.is_incident
                        ? 'bg-red-50 text-red-700 border border-red-200'
                        : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                    }`}
                  >
                    {diagnosis.is_incident ? 'Incident Active' : 'No Incident'}
                  </span>
                  <span className="text-sm font-medium text-slate-900">
                    {diagnosis.model_name} v{diagnosis.model_version}
                  </span>
                </div>
                <span className="text-xs text-slate-500">
                  Health Score: <strong>{diagnosis.health_score.toFixed(1)}</strong> ({diagnosis.health_status})
                </span>
              </div>
              <p className="text-sm text-slate-700 whitespace-pre-line">{diagnosis.narrative}</p>
            </div>
          )}

          {remediationPlan && (
            <div className="bg-amber-50 border border-amber-200 rounded-xl p-5 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-amber-950">
                  Remediation Plan ({remediationPlan.recommended_action})
                </h2>
                <span className="text-xs font-mono text-amber-800">
                  Plan ID: {remediationPlan.plan_id} · env: {remediationPlan.environment}
                </span>
              </div>
              <p className="text-sm text-amber-900">{remediationPlan.rationale}</p>
              <p className="text-xs text-amber-800">
                Governance notice: live remediation execution is intentionally not auto-triggered from the web dashboard. Applying a production action requires verifiable human{' '}
                <code>RemediationApproval</code> via the Sydrel core engine.
              </p>
            </div>
          )}

          {diagnosis && diagnosis.hypotheses.length > 0 && (
            <div className="space-y-4">
              <h2 className="text-lg font-semibold text-slate-900">
                Ranked Root-Cause Hypotheses ({diagnosis.hypotheses.length})
              </h2>
              {diagnosis.hypotheses.map((hyp, idx) => (
                <HypothesisCard
                  key={`${hyp.category}-${idx}`}
                  hypothesis={hyp}
                  isPrimary={idx === 0}
                />
              ))}
            </div>
          )}

          {gate && (
            <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">
                    Policy Gate Evaluation ({gate.policy_name})
                  </h2>
                  <p className="text-xs text-slate-500">{gate.summary}</p>
                </div>
                <span
                  className={`text-xs font-semibold px-2.5 py-1 rounded-full ${
                    gate.passed
                      ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                      : 'bg-red-50 text-red-700 border border-red-200'
                  }`}
                >
                  {gate.status.toUpperCase()} · Exit {gate.exit_code}
                </span>
              </div>

              {gate.evaluations.length > 0 && (
                <div className="overflow-x-auto border border-slate-100 rounded-lg">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 text-slate-500 uppercase">
                      <tr>
                        <th className="px-3 py-2 font-medium">Rule</th>
                        <th className="px-3 py-2 font-medium">Metric</th>
                        <th className="px-3 py-2 font-medium">Actual</th>
                        <th className="px-3 py-2 font-medium">Condition</th>
                        <th className="px-3 py-2 font-medium">Outcome</th>
                        <th className="px-3 py-2 font-medium">Message</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 text-slate-700">
                      {gate.evaluations.map((rule) => (
                        <tr key={rule.rule_id}>
                          <td className="px-3 py-2 font-mono text-slate-900">{rule.rule_id}</td>
                          <td className="px-3 py-2 font-mono">{rule.metric}</td>
                          <td className="px-3 py-2 font-mono">
                            {rule.actual_value === null ? '—' : String(rule.actual_value)}
                          </td>
                          <td className="px-3 py-2 font-mono">
                            {rule.operator} {String(rule.threshold)}
                          </td>
                          <td className="px-3 py-2">
                            <span
                              className={`px-2 py-0.5 rounded font-medium ${
                                rule.passed
                                  ? 'bg-emerald-50 text-emerald-700'
                                  : 'bg-red-50 text-red-700'
                              }`}
                            >
                              {rule.passed ? 'PASS' : rule.action.toUpperCase()}
                            </span>
                          </td>
                          <td className="px-3 py-2">{rule.message}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
