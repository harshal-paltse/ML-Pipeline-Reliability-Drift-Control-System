import { useCallback, useEffect, useState } from 'react'
import { createApiKey, extractApiError, listApiKeys, revokeApiKey } from '../hooks/useApi'
import { useAuth } from '../hooks/useAuth'
import type { ApiKey } from '../types'

export default function ApiKeysPage() {
  const { user } = useAuth()
  const canWrite = user?.role === 'admin' || user?.role === 'analyst'

  const [keys, setKeys] = useState<ApiKey[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [newKeyName, setNewKeyName] = useState('')
  const [createdKey, setCreatedKey] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const [copied, setCopied] = useState(false)

  const loadKeys = useCallback(async () => {
    setError(null)
    try {
      const data = await listApiKeys()
      setKeys(data)
    } catch (err: unknown) {
      setError(extractApiError(err, 'Failed to load API keys.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadKeys()
  }, [loadKeys])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!canWrite || !newKeyName.trim()) return
    setCreating(true)
    setError(null)
    setCreatedKey(null)
    try {
      const res = await createApiKey(newKeyName.trim())
      setCreatedKey(res.key)
      setNewKeyName('')
      await loadKeys()
    } catch (err: unknown) {
      setError(extractApiError(err, 'Failed to create API key.'))
    } finally {
      setCreating(false)
    }
  }

  const handleRevoke = async (id: number) => {
    setError(null)
    try {
      await revokeApiKey(id)
      await loadKeys()
    } catch (err: unknown) {
      setError(extractApiError(err, 'Failed to revoke API key.'))
    }
  }

  const copyKey = async (text: string) => {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
    }
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">API Keys</h1>
        <p className="text-sm text-slate-500 mt-1">
          Create and manage programmatic <code className="bg-slate-100 px-1.5 py-0.5 rounded text-slate-700">X-API-Key</code> tokens for CI/CD gates and telemetry ingestion.
        </p>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl p-4 text-sm">
          {error}
        </div>
      )}

      {canWrite ? (
        <div className="bg-white border border-slate-200 rounded-xl p-6">
          <h2 className="text-base font-semibold text-slate-900 mb-3">Create New API Key</h2>
          <form onSubmit={handleCreate} className="flex flex-wrap gap-3">
            <input
              type="text"
              value={newKeyName}
              onChange={(e) => setNewKeyName(e.target.value)}
              placeholder="e.g., CI Pipeline, Telemetry Producer"
              className="flex-1 min-w-[220px] px-3.5 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-slate-900"
              required
            />
            <button
              type="submit"
              disabled={creating}
              className="px-5 py-2 bg-slate-900 text-white rounded-lg text-sm font-medium hover:bg-slate-800 disabled:opacity-50"
            >
              {creating ? 'Generating...' : 'Generate Key'}
            </button>
          </form>

          {createdKey && (
            <div className="mt-4 bg-emerald-50 border border-emerald-200 rounded-lg p-4">
              <p className="text-sm font-medium text-emerald-900 mb-2">
                Key generated. Copy and store it securely — it will not be shown again:
              </p>
              <div className="flex items-center gap-2">
                <code className="flex-1 bg-white px-3 py-2 rounded border border-emerald-200 text-xs font-mono text-slate-900 select-all break-all">
                  {createdKey}
                </code>
                <button
                  type="button"
                  onClick={() => void copyKey(createdKey)}
                  className="px-3.5 py-2 bg-emerald-700 text-white rounded-lg text-xs font-medium hover:bg-emerald-800"
                >
                  {copied ? 'Copied' : 'Copy'}
                </button>
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="bg-amber-50 border border-amber-200 text-amber-800 rounded-xl p-4 text-sm">
          Signed in with role <strong>{user?.role}</strong>. Creating API keys requires an <code>analyst</code> or <code>admin</code> role.
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-xl p-6">
        <h2 className="text-base font-semibold text-slate-900 mb-4">Your API Keys ({keys.length})</h2>
        {loading ? (
          <div className="text-sm text-slate-500 py-4">Loading API keys...</div>
        ) : keys.length === 0 ? (
          <div className="text-sm text-slate-500 py-4">No API keys created yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 text-xs uppercase">
                  <th className="py-2.5 pr-4 font-medium">Name</th>
                  <th className="py-2.5 pr-4 font-medium">Prefix</th>
                  <th className="py-2.5 pr-4 font-medium">Requests</th>
                  <th className="py-2.5 pr-4 font-medium">Last Used</th>
                  <th className="py-2.5 pr-4 font-medium">Status</th>
                  <th className="py-2.5 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {keys.map((k) => (
                  <tr key={k.id} className="hover:bg-slate-50">
                    <td className="py-3 pr-4 font-medium text-slate-900">{k.name}</td>
                    <td className="py-3 pr-4 font-mono text-xs text-slate-600">{k.key_prefix}...</td>
                    <td className="py-3 pr-4 font-mono text-xs text-slate-700">{k.request_count}</td>
                    <td className="py-3 pr-4 text-xs text-slate-500">
                      {k.last_used ? new Date(k.last_used).toLocaleString() : 'Never'}
                    </td>
                    <td className="py-3 pr-4">
                      <span
                        className={`text-xs px-2 py-0.5 rounded-full font-medium ${
                          k.is_active
                            ? 'bg-emerald-50 text-emerald-700'
                            : 'bg-red-50 text-red-700'
                        }`}
                      >
                        {k.is_active ? 'Active' : 'Revoked'}
                      </span>
                    </td>
                    <td className="py-3 text-right">
                      {k.is_active ? (
                        <button
                          type="button"
                          onClick={() => void handleRevoke(k.id)}
                          className="text-xs px-3 py-1 bg-red-50 text-red-700 rounded-md hover:bg-red-100 font-medium"
                        >
                          Revoke
                        </button>
                      ) : (
                        <span className="text-xs text-slate-400">Revoked</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="bg-slate-900 text-slate-100 rounded-xl p-6 space-y-3">
        <h3 className="text-sm font-semibold">Telemetry & Evaluation API Usage</h3>
        <pre className="text-xs font-mono text-emerald-300 overflow-x-auto bg-slate-950 p-4 rounded-lg">
{`curl -X POST http://localhost:8000/api/v1/telemetry/ingest \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: sydrel_your_api_key_here" \\
  -d '{"model_id": 1, "events": [{"features": {"income": 62000, "age": 34}, "prediction": 1, "confidence": 0.91}]}'`}
        </pre>
        <p className="text-xs text-slate-400">
          Endpoints requiring authentication accept either <code className="text-slate-200">Authorization: Bearer &lt;jwt&gt;</code> or <code className="text-slate-200">X-API-Key</code>.
        </p>
      </div>
    </div>
  )
}
