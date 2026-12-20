import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  evaluateReliability,
  extractApiError,
  ingestTelemetry,
  listModels,
} from '../hooks/useApi'
import { useAuth } from '../hooks/useAuth'
import type {
  EvaluateResponse,
  MonitoredModel,
  TelemetryEventInput,
} from '../types'

const MAX_EVENTS_PER_REQUEST = 5000

const SAMPLE_JSON = JSON.stringify(
  [
    {
      features: { income: 62000, age: 34, credit_score: 710, debt_ratio: 0.24 },
      prediction: 1,
      actual: 1,
      confidence: 0.89,
      y_prob: 0.89,
    },
    {
      features: { income: 41000, age: 27, credit_score: 645, debt_ratio: 0.42 },
      prediction: 0,
      actual: 0,
      confidence: 0.76,
      y_prob: 0.24,
    },
  ],
  null,
  2,
)

function parseScalar(raw: string): string | number | boolean | null {
  const trimmed = raw.trim()
  if (trimmed === '' || trimmed.toLowerCase() === 'null' || trimmed.toLowerCase() === 'nan') {
    return null
  }
  if (trimmed.toLowerCase() === 'true') return true
  if (trimmed.toLowerCase() === 'false') return false
  const num = Number(trimmed)
  if (!Number.isNaN(num) && trimmed !== '') {
    return num
  }
  return trimmed
}

function parseCsvLine(line: string): string[] {
  const out: string[] = []
  let current = ''
  let inQuotes = false
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i]
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        current += '"'
        i += 1
      } else {
        inQuotes = !inQuotes
      }
    } else if (ch === ',' && !inQuotes) {
      out.push(current)
      current = ''
    } else {
      current += ch
    }
  }
  out.push(current)
  return out.map((v) => v.trim())
}

function parseCsvTelemetry(text: string): TelemetryEventInput[] {
  const lines = text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean)
  if (lines.length < 2) {
    throw new Error('CSV must include a header row and at least one telemetry row.')
  }

  const headers = parseCsvLine(lines[0])
  const predIdx = headers.findIndex((h) => h.toLowerCase() === 'prediction')
  if (predIdx === -1) {
    throw new Error('CSV header must contain a "prediction" column.')
  }
  const actualIdx = headers.findIndex((h) =>
    ['actual', 'target', 'label', 'y_true'].includes(h.toLowerCase()),
  )
  const confIdx = headers.findIndex((h) => h.toLowerCase() === 'confidence')
  const probIdx = headers.findIndex((h) =>
    ['y_prob', 'probability', 'prob'].includes(h.toLowerCase()),
  )

  const reserved = new Set([predIdx, actualIdx, confIdx, probIdx].filter((idx) => idx >= 0))
  const events: TelemetryEventInput[] = []

  for (let r = 1; r < lines.length; r += 1) {
    const cols = parseCsvLine(lines[r])
    if (cols.length !== headers.length) {
      throw new Error(`Row ${r + 1} has ${cols.length} columns; expected ${headers.length}.`)
    }
    const predVal = parseScalar(cols[predIdx])
    if (predVal === null) {
      throw new Error(`Row ${r + 1} has an empty "prediction" value.`)
    }

    const features: Record<string, string | number | boolean | null> = {}
    headers.forEach((header, idx) => {
      if (!reserved.has(idx)) {
        features[header] = parseScalar(cols[idx])
      }
    })

    const event: TelemetryEventInput = {
      features,
      prediction: predVal,
    }
    if (actualIdx >= 0) {
      event.actual = parseScalar(cols[actualIdx])
    }
    if (confIdx >= 0) {
      const conf = parseScalar(cols[confIdx])
      event.confidence = typeof conf === 'number' ? conf : null
    }
    if (probIdx >= 0) {
      const prob = parseScalar(cols[probIdx])
      event.y_prob = typeof prob === 'number' ? prob : null
    }
    events.push(event)
  }

  return events
}

function parseJsonTelemetry(text: string): TelemetryEventInput[] {
  const parsed: unknown = JSON.parse(text)
  const rows = Array.isArray(parsed)
    ? parsed
    : typeof parsed === 'object' && parsed !== null && Array.isArray((parsed as { events?: unknown }).events)
      ? (parsed as { events: unknown[] }).events
      : null

  if (!rows || rows.length === 0) {
    throw new Error('JSON must be a non-empty array of telemetry events or {"events": [...]}.')
  }

  return rows.map((row, idx) => {
    if (typeof row !== 'object' || row === null) {
      throw new Error(`Event #${idx + 1} must be an object.`)
    }
    const obj = row as Record<string, unknown>
    if (typeof obj.features !== 'object' || obj.features === null || Array.isArray(obj.features)) {
      throw new Error(`Event #${idx + 1} is missing a "features" object.`)
    }
    if (obj.prediction === undefined || obj.prediction === null) {
      throw new Error(`Event #${idx + 1} is missing a "prediction" value.`)
    }
    return {
      features: obj.features as Record<string, string | number | boolean | null>,
      prediction: obj.prediction as string | number | boolean,
      actual: (obj.actual ?? null) as string | number | boolean | null,
      confidence: typeof obj.confidence === 'number' ? obj.confidence : null,
      y_prob: typeof obj.y_prob === 'number' ? obj.y_prob : null,
    }
  })
}

export default function BatchPredictPage() {
  const { user } = useAuth()
  const canWrite = user?.role === 'admin' || user?.role === 'analyst'

  const [models, setModels] = useState<MonitoredModel[]>([])
  const [selectedModelId, setSelectedModelId] = useState<number | ''>('')
  const [loadingModels, setLoadingModels] = useState(true)

  const [inputMode, setInputMode] = useState<'json' | 'csv'>('json')
  const [rawPayload, setRawPayload] = useState(SAMPLE_JSON)
  const [evalLimit, setEvalLimit] = useState(500)
  const [strictWarnings, setStrictWarnings] = useState(false)

  const [ingesting, setIngesting] = useState(false)
  const [evaluating, setEvaluating] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [ingestSummary, setIngestSummary] = useState<{ ingested: number; modelId: number } | null>(null)
  const [evalResult, setEvalResult] = useState<EvaluateResponse | null>(null)

  const loadModels = useCallback(async () => {
    setLoadingModels(true)
    setError(null)
    try {
      const rows = await listModels()
      setModels(rows)
      if (rows.length > 0) {
        const active = rows.find((m) => m.is_active) ?? rows[0]
        setSelectedModelId(active.id)
      }
    } catch (err: unknown) {
      setError(extractApiError(err, 'Failed to load monitored models.'))
    } finally {
      setLoadingModels(false)
    }
  }, [])

  useEffect(() => {
    void loadModels()
  }, [loadModels])

  const handleFileLoad = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    const text = await file.text()
    setRawPayload(text)
    if (file.name.toLowerCase().endsWith('.csv')) {
      setInputMode('csv')
    } else {
      setInputMode('json')
    }
    setError(null)
  }

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!canWrite) {
      setError('Ingestion requires analyst or admin role.')
      return
    }
    if (selectedModelId === '') {
      setError('Select a monitored model first.')
      return
    }

    setError(null)
    setIngestSummary(null)

    let events: TelemetryEventInput[]
    try {
      events =
        inputMode === 'csv' ? parseCsvTelemetry(rawPayload) : parseJsonTelemetry(rawPayload)
    } catch (parseErr: unknown) {
      setError(parseErr instanceof Error ? parseErr.message : 'Unable to parse telemetry payload.')
      return
    }

    setIngesting(true)
    try {
      let totalIngested = 0
      for (let i = 0; i < events.length; i += MAX_EVENTS_PER_REQUEST) {
        const chunk = events.slice(i, i + MAX_EVENTS_PER_REQUEST)
        const res = await ingestTelemetry({ model_id: selectedModelId, events: chunk })
        totalIngested += res.ingested
      }
      setIngestSummary({ ingested: totalIngested, modelId: selectedModelId })
    } catch (err: unknown) {
      setError(extractApiError(err, 'Telemetry ingestion failed.'))
    } finally {
      setIngesting(false)
    }
  }

  const handleEvaluate = async () => {
    if (!canWrite) {
      setError('Reliability evaluation requires analyst or admin role.')
      return
    }
    if (selectedModelId === '') {
      setError('Select a monitored model first.')
      return
    }

    setEvaluating(true)
    setError(null)
    try {
      const res = await evaluateReliability(selectedModelId, evalLimit, strictWarnings)
      setEvalResult(res)
    } catch (err: unknown) {
      setError(extractApiError(err, 'Reliability evaluation failed.'))
    } finally {
      setEvaluating(false)
    }
  }

  const selectedModel = models.find((m) => m.id === selectedModelId)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Telemetry Ingestion & Evaluation</h1>
          <p className="text-sm text-slate-500 mt-1">
            Stream prediction batches to <code className="bg-slate-100 px-1.5 py-0.5 rounded text-slate-700">/api/v1/telemetry/ingest</code> and run core reliability evaluation.
          </p>
        </div>
        <Link
          to="/dashboard"
          className="px-3.5 py-2 text-sm font-medium bg-white border border-slate-200 rounded-lg text-slate-700 hover:bg-slate-50"
        >
          Back to Dashboard
        </Link>
      </div>

      {!canWrite && (
        <div className="bg-amber-50 border border-amber-200 text-amber-800 rounded-xl p-4 text-sm">
          Signed in with role <strong>{user?.role}</strong>. Telemetry ingestion and evaluation require an <code>analyst</code> or <code>admin</code> account.
        </div>
      )}

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl p-4 text-sm flex items-center justify-between gap-3">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)} className="text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      {loadingModels ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center text-sm text-slate-500">
          Loading monitored models...
        </div>
      ) : models.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center space-y-3">
          <h2 className="text-base font-semibold text-slate-900">No monitored models registered</h2>
          <p className="text-sm text-slate-500">
            Register a model and upload a reference dataset before ingesting telemetry batches.
          </p>
          <Link
            to="/models"
            className="inline-block px-4 py-2 bg-slate-900 text-white text-sm font-medium rounded-lg hover:bg-slate-800"
          >
            Register Model
          </Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <form
            onSubmit={handleIngest}
            className="lg:col-span-2 bg-white border border-slate-200 rounded-xl p-6 space-y-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold text-slate-900">1. Ingest Prediction Batch</h2>
                <p className="text-xs text-slate-500">
                  Submit tabular feature events alongside predictions, optional labels, and confidence scores.
                </p>
              </div>
              <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50 text-xs font-medium">
                <button
                  type="button"
                  onClick={() => setInputMode('json')}
                  className={`px-3 py-1.5 rounded-md ${
                    inputMode === 'json' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600'
                  }`}
                >
                  JSON
                </button>
                <button
                  type="button"
                  onClick={() => setInputMode('csv')}
                  className={`px-3 py-1.5 rounded-md ${
                    inputMode === 'csv' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600'
                  }`}
                >
                  CSV
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="ingest-model-select" className="block text-xs font-medium text-slate-700 mb-1">
                  Target Monitored Model
                </label>
                <select
                  id="ingest-model-select"
                  value={selectedModelId}
                  onChange={(e) => setSelectedModelId(Number(e.target.value))}
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white text-slate-900"
                >
                  {models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} v{m.version} ({m.task_type}){m.has_reference ? '' : ' — no reference'}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="telemetry-file" className="block text-xs font-medium text-slate-700 mb-1">
                  Load from CSV or JSON File (Optional)
                </label>
                <input
                  id="telemetry-file"
                  type="file"
                  accept=".json,.jsonl,.csv"
                  onChange={handleFileLoad}
                  className="w-full text-xs text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border file:border-slate-200 file:text-xs file:font-medium file:bg-slate-50 file:text-slate-700 hover:file:bg-slate-100"
                />
              </div>
            </div>

            {selectedModel && !selectedModel.has_reference && (
              <div className="bg-amber-50 border border-amber-200 text-amber-800 rounded-lg p-3 text-xs">
                Selected model does not have a baseline reference dataset yet. You can ingest telemetry now, but reliability evaluation requires uploading a reference dataset on the{' '}
                <Link to="/models" className="underline font-medium">
                  Models page
                </Link>
                .
              </div>
            )}

            <div>
              <label htmlFor="telemetry-payload" className="block text-xs font-medium text-slate-700 mb-1">
                {inputMode === 'json'
                  ? 'Telemetry Events JSON (array or {"events": [...]})'
                  : 'Telemetry CSV (requires "prediction" header; optional "actual", "confidence", "y_prob")'}
              </label>
              <textarea
                id="telemetry-payload"
                rows={11}
                value={rawPayload}
                onChange={(e) => setRawPayload(e.target.value)}
                className="w-full font-mono text-xs p-3 border border-slate-200 rounded-lg bg-slate-50 text-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-900"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <button
                type="submit"
                disabled={ingesting || !canWrite}
                className="px-4 py-2 bg-slate-900 text-white text-sm font-medium rounded-lg hover:bg-slate-800 disabled:opacity-50"
              >
                {ingesting ? 'Ingesting...' : 'Ingest Telemetry Batch'}
              </button>
              {ingestSummary && (
                <span className="text-xs font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1.5 rounded-lg">
                  Ingested {ingestSummary.ingested} telemetry event(s) for model #{ingestSummary.modelId}.
                </span>
              )}
            </div>
          </form>

          <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">2. Trigger Evaluation</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Runs data quality, statistical drift, performance monitoring, policy gate, diagnosis, and remediation planning on ingested events.
              </p>
            </div>

            <div>
              <label htmlFor="eval-limit" className="block text-xs font-medium text-slate-700 mb-1">
                Recent Event Window Limit
              </label>
              <input
                id="eval-limit"
                type="number"
                min={1}
                max={10000}
                value={evalLimit}
                onChange={(e) => setEvalLimit(Math.max(1, Number(e.target.value) || 500))}
                className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
              />
            </div>

            <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={strictWarnings}
                onChange={(e) => setStrictWarnings(e.target.checked)}
                className="rounded border-slate-300"
              />
              Fail policy gate on warnings (strict mode)
            </label>

            <button
              type="button"
              onClick={handleEvaluate}
              disabled={evaluating || !canWrite || selectedModelId === ''}
              className="w-full px-4 py-2.5 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50"
            >
              {evaluating ? 'Evaluating...' : 'Evaluate Reliability Now'}
            </button>

            {evalResult && (
              <div className="border-t border-slate-100 pt-4 space-y-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Snapshot ID</span>
                  <span className="font-mono font-semibold text-slate-900">#{evalResult.snapshot_id}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Health Score</span>
                  <span className="font-semibold text-slate-900">
                    {evalResult.report.health_score.toFixed(1)} ({evalResult.report.status})
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Policy Gate</span>
                  <span
                    className={`px-2 py-0.5 rounded font-medium ${
                      evalResult.gate.passed
                        ? 'bg-emerald-50 text-emerald-700'
                        : 'bg-red-50 text-red-700'
                    }`}
                  >
                    {evalResult.gate.status.toUpperCase()} (exit {evalResult.gate.exit_code})
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Drift / Quality Failure</span>
                  <span className="font-mono text-slate-800">
                    {(evalResult.report.drift.drift_score * 100).toFixed(1)}% / {(evalResult.report.quality.failure_score * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Incident Detected</span>
                  <span className="font-medium text-slate-900">
                    {evalResult.diagnosis.is_incident ? 'Yes' : 'No'}
                  </span>
                </div>
                <div className="pt-2 flex flex-wrap gap-2">
                  <Link
                    to="/dashboard"
                    className="flex-1 text-center px-3 py-1.5 bg-slate-100 text-slate-800 rounded-lg font-medium hover:bg-slate-200"
                  >
                    View Dashboard
                  </Link>
                  <Link
                    to="/diagnosis"
                    className="flex-1 text-center px-3 py-1.5 bg-slate-900 text-white rounded-lg font-medium hover:bg-slate-800"
                  >
                    Open Diagnosis
                  </Link>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
