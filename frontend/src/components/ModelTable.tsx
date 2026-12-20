import { useState } from 'react'
import type { MonitoredModel } from '../types'
import { activateModel, extractApiError } from '../hooks/useApi'

interface Props {
  models: MonitoredModel[]
  isAdmin: boolean
  selectedModelId?: number | null
  onSelect?: (modelId: number) => void
  onRefresh: () => void
}

export default function ModelTable({
  models,
  isAdmin,
  selectedModelId,
  onSelect,
  onRefresh,
}: Props) {
  const [busyId, setBusyId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)

  const handleActivate = async (model: MonitoredModel) => {
    setBusyId(model.id)
    setError(null)
    try {
      await activateModel(model.id)
      onRefresh()
    } catch (err) {
      setError(extractApiError(err, 'Model activation failed.'))
    } finally {
      setBusyId(null)
    }
  }

  if (!models.length) {
    return <div className="text-subtext text-sm py-4">No models registered yet.</div>
  }

  return (
    <div className="overflow-x-auto">
      {error && (
        <div className="mb-3 bg-red-50 border border-red-200 text-danger text-xs rounded-lg px-3 py-2">
          {error}
        </div>
      )}
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-subtext text-xs uppercase tracking-wider">
            <th className="text-left py-2 pr-4">Name</th>
            <th className="text-left py-2 pr-4">Version</th>
            <th className="text-left py-2 pr-4">Task</th>
            <th className="text-left py-2 pr-4">Reference</th>
            <th className="text-left py-2 pr-4">Status</th>
            <th className="text-left py-2">Actions</th>
          </tr>
        </thead>
        <tbody>
          {models.map(m => (
            <tr
              key={m.id}
              className={`border-b border-border/50 hover:bg-surface transition-colors ${
                selectedModelId === m.id ? 'bg-blue-50/40' : ''
              }`}
            >
              <td className="py-2.5 pr-4 font-medium text-text">{m.name}</td>
              <td className="py-2.5 pr-4 font-mono text-accent text-xs">{m.version}</td>
              <td className="py-2.5 pr-4 text-xs capitalize text-subtext">{m.task_type}</td>
              <td className="py-2.5 pr-4">
                <span className={m.has_reference ? 'badge-success' : 'badge-warn'}>
                  {m.has_reference ? 'Ready' : 'Missing'}
                </span>
              </td>
              <td className="py-2.5 pr-4">
                <span className={m.is_active ? 'badge-success' : 'badge-gray'}>
                  {m.is_active ? 'Active' : 'Inactive'}
                </span>
              </td>
              <td className="py-2.5 flex items-center gap-2">
                {onSelect && (
                  <button
                    onClick={() => onSelect(m.id)}
                    className="text-xs text-accent border border-blue-200 rounded-lg px-2 py-1 hover:bg-blue-50 transition-colors"
                  >
                    Inspect
                  </button>
                )}
                {isAdmin && !m.is_active && (
                  <button
                    onClick={() => handleActivate(m)}
                    disabled={busyId === m.id}
                    className="text-xs text-text border border-border rounded-lg px-2 py-1 hover:bg-surface transition-colors disabled:opacity-50"
                  >
                    {busyId === m.id ? 'Activating...' : 'Activate'}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
