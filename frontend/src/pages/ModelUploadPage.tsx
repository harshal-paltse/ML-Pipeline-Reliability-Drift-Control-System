import { useCallback, useEffect, useRef, useState } from 'react'
import {
  activateModel,
  createModel,
  extractApiError,
  listModels,
  uploadReferenceDataset,
} from '../hooks/useApi'
import { useAuth } from '../hooks/useAuth'
import type { MonitoredModel, TaskType } from '../types'

export default function ModelUploadPage() {
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const canWrite = user?.role === 'admin' || user?.role === 'analyst'

  const [models, setModels] = useState<MonitoredModel[]>([])
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)
  const [uploadingId, setUploadingId] = useState<number | null>(null)
  const [activatingId, setActivatingId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)
  const fileInputs = useRef<Record<number, HTMLInputElement | null>>({})

  const [form, setForm] = useState({
    name: '',
    version: '',
    task_type: 'classification' as TaskType,
    policy_yaml: '',
    activate: false,
  })

  const load = useCallback(async () => {
    try {
      setModels(await listModels())
    } catch (err) {
      setError(extractApiError(err, 'Failed to load models.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setCreating(true)
    setError(null)
    setSuccess(null)
    try {
      const created = await createModel({
        name: form.name.trim(),
        version: form.version.trim(),
        task_type: form.task_type,
        policy_yaml: form.policy_yaml.trim() || undefined,
        activate: isAdmin ? form.activate : false,
      })
      setSuccess(`Registered model "${created.name}" (${created.version}). Upload a reference dataset next.`)
      setForm({ name: '', version: '', task_type: 'classification', policy_yaml: '', activate: false })
      await load()
    } catch (err) {
      setError(extractApiError(err, 'Failed to register model.'))
    } finally {
      setCreating(false)
    }
  }

  const handleUploadReference = async (modelId: number) => {
    const file = fileInputs.current[modelId]?.files?.[0]
    if (!file) {
      setError('Select a reference dataset file (.csv, .parquet, .json, or .jsonl).')
      return
    }
    const lowerName = file.name.toLowerCase()
    if (lowerName.endsWith('.pkl') || lowerName.endsWith('.pickle') || lowerName.endsWith('.joblib')) {
      setError('Unsafe binary formats (.pkl, .pickle, .joblib) are blocked. Upload .csv, .parquet, .json, or .jsonl instead.')
      return
    }
    setUploadingId(modelId)
    setError(null)
    setSuccess(null)
    try {
      const res = await uploadReferenceDataset(modelId, file)
      setSuccess(
        `Reference profile built for model #${res.model_id}: ${res.row_count} rows, ${res.features.length} features (${res.features.join(', ')}).`,
      )
      if (fileInputs.current[modelId]) {
        fileInputs.current[modelId]!.value = ''
      }
      await load()
    } catch (err) {
      setError(extractApiError(err, 'Reference dataset upload failed.'))
    } finally {
      setUploadingId(null)
    }
  }

  const handleActivate = async (modelId: number) => {
    setActivatingId(modelId)
    setError(null)
    setSuccess(null)
    try {
      const res = await activateModel(modelId)
      setSuccess(`Activated model version ${res.version}.`)
      await load()
    } catch (err) {
      setError(extractApiError(err, 'Activation failed.'))
    } finally {
      setActivatingId(null)
    }
  }

  return (
    <div className="max-w-4xl mx-auto px-4 py-10">
      <div className="mb-8">
        <p className="text-xs font-semibold text-subtext uppercase tracking-wider mb-1">
          Models & Reference Profiles
        </p>
        <h1 className="text-2xl font-bold text-text">Model Inventory & Reference Datasets</h1>
        <p className="text-subtext text-sm mt-1">
          Sydrel is telemetry-first: register monitored models and upload reference datasets (
          <code className="bg-surface px-1 rounded text-xs">.csv</code>,{' '}
          <code className="bg-surface px-1 rounded text-xs">.parquet</code>,{' '}
          <code className="bg-surface px-1 rounded text-xs">.json</code>,{' '}
          <code className="bg-surface px-1 rounded text-xs">.jsonl</code>
          ). Unsafe <code className="bg-surface px-1 rounded text-xs">.pkl</code> /{' '}
          <code className="bg-surface px-1 rounded text-xs">.joblib</code> binary uploads are blocked.
        </p>
      </div>

      {error && (
        <div role="alert" className="mb-6 bg-red-50 border border-red-200 text-danger text-sm rounded-lg px-4 py-3">
          {error}
        </div>
      )}
      {success && (
        <div className="mb-6 bg-green-50 border border-green-200 text-success text-sm rounded-lg px-4 py-3">
          {success}
        </div>
      )}

      {canWrite && (
        <div className="card p-6 mb-8">
          <h2 className="text-sm font-semibold text-text mb-4">Register Monitored Model</h2>
          <form onSubmit={handleCreate} className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label
                htmlFor="model-name"
                className="block text-xs font-semibold text-subtext uppercase tracking-wider mb-1.5"
              >
                Model Name *
              </label>
              <input
                id="model-name"
                value={form.name}
                onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
                required
                placeholder="credit-risk"
                className="w-full border border-border rounded-lg px-3 py-2 text-sm bg-white text-text"
              />
            </div>

            <div>
              <label
                htmlFor="model-version"
                className="block text-xs font-semibold text-subtext uppercase tracking-wider mb-1.5"
              >
                Version *
              </label>
              <input
                id="model-version"
                value={form.version}
                onChange={e => setForm(f => ({ ...f, version: e.target.value }))}
                required
                placeholder="v1.0.0"
                className="w-full border border-border rounded-lg px-3 py-2 text-sm bg-white text-text"
              />
            </div>

            <div>
              <label
                htmlFor="model-task"
                className="block text-xs font-semibold text-subtext uppercase tracking-wider mb-1.5"
              >
                Task Type
              </label>
              <select
                id="model-task"
                value={form.task_type}
                onChange={e => setForm(f => ({ ...f, task_type: e.target.value as TaskType }))}
                className="w-full border border-border rounded-lg px-3 py-2 text-sm bg-white text-text"
              >
                <option value="classification">Classification</option>
                <option value="regression">Regression</option>
              </select>
            </div>

            <div className="md:col-span-3">
              <label
                htmlFor="model-policy"
                className="block text-xs font-semibold text-subtext uppercase tracking-wider mb-1.5"
              >
                Policy YAML <span className="font-normal normal-case">(optional)</span>
              </label>
              <textarea
                id="model-policy"
                rows={3}
                value={form.policy_yaml}
                onChange={e => setForm(f => ({ ...f, policy_yaml: e.target.value }))}
                placeholder="Optional sydrel.yaml overrides..."
                className="w-full border border-border rounded-lg px-3 py-2 text-xs font-mono bg-white text-text"
              />
            </div>

            {isAdmin && (
              <label className="md:col-span-3 flex items-center gap-2 text-xs text-subtext cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.activate}
                  onChange={e => setForm(f => ({ ...f, activate: e.target.checked }))}
                />
                Activate immediately (admin only)
              </label>
            )}

            <div className="md:col-span-3">
              <button type="submit" disabled={creating} className="btn-primary px-5 py-2 text-sm">
                {creating ? 'Registering...' : 'Register Model'}
              </button>
            </div>
          </form>
        </div>
      )}

      <h2 className="text-sm font-semibold text-text mb-4">Registered Models ({models.length})</h2>
      {loading ? (
        <div className="card p-8 text-center text-subtext text-sm">Loading models...</div>
      ) : models.length === 0 ? (
        <div className="card p-10 text-center text-subtext text-sm">No models registered yet.</div>
      ) : (
        <div className="flex flex-col gap-4">
          {models.map(m => (
            <div key={m.id} className="card p-5">
              <div className="flex flex-wrap items-start justify-between gap-3 mb-3">
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <h3 className="font-semibold text-text">{m.name}</h3>
                    <span className="badge-gray font-mono">{m.version}</span>
                    <span className="badge-blue capitalize">{m.task_type}</span>
                    {m.is_active && <span className="badge-success">Active</span>}
                    <span className={m.has_reference ? 'badge-success' : 'badge-warn'}>
                      {m.has_reference ? 'Reference Ready' : 'Reference Missing'}
                    </span>
                  </div>
                  <p className="text-xs text-subtext mt-1">
                    ID #{m.id} · Created {new Date(m.created_at).toLocaleString()}
                  </p>
                </div>

                {isAdmin && !m.is_active && (
                  <button
                    onClick={() => handleActivate(m.id)}
                    disabled={activatingId === m.id}
                    className="text-xs px-3 py-1.5 border border-accent text-accent rounded-lg hover:bg-blue-50 transition-colors disabled:opacity-50"
                  >
                    {activatingId === m.id ? 'Activating...' : 'Activate'}
                  </button>
                )}
              </div>

              {canWrite && (
                <div className="border-t border-border pt-3 mt-3 flex flex-wrap items-center gap-3">
                  <input
                    ref={el => {
                      fileInputs.current[m.id] = el
                    }}
                    aria-label={`Reference dataset for ${m.name} ${m.version}`}
                    type="file"
                    accept=".csv,.parquet,.json,.jsonl"
                    className="text-xs text-subtext file:mr-3 file:py-1 file:px-3 file:rounded file:border-0 file:text-xs file:font-semibold file:bg-surface file:text-text border border-border rounded-lg p-1.5 bg-white"
                  />
                  <button
                    type="button"
                    onClick={() => handleUploadReference(m.id)}
                    disabled={uploadingId === m.id}
                    className="btn-primary px-4 py-1.5 text-xs"
                  >
                    {uploadingId === m.id ? 'Uploading...' : 'Upload Reference Dataset'}
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
