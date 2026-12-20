import { useState } from 'react'
import type { AlertRecord } from '../types'
import { extractApiError, resolveAlert } from '../hooks/useApi'

interface Props {
  alerts: AlertRecord[]
  canResolve?: boolean
  onRefresh: () => void
}

const SEVERITY_STYLE: Record<string, string> = {
  critical: 'border-red-200 bg-red-50',
  high: 'border-red-200 bg-red-50',
  medium: 'border-amber-200 bg-amber-50',
  low: 'border-blue-200 bg-blue-50',
  info: 'border-blue-200 bg-blue-50',
}

const SEVERITY_DOT: Record<string, string> = {
  critical: 'bg-danger',
  high: 'bg-danger',
  medium: 'bg-warn',
  low: 'bg-accent',
  info: 'bg-accent',
}

const SEVERITY_TEXT: Record<string, string> = {
  critical: 'text-danger',
  high: 'text-danger',
  medium: 'text-warn',
  low: 'text-accent',
  info: 'text-accent',
}

export default function AlertPanel({ alerts, canResolve = true, onRefresh }: Props) {
  const [resolvingId, setResolvingId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)

  const active = alerts.filter(a => a.status === 'active')

  const handleResolve = async (id: number) => {
    setResolvingId(id)
    setError(null)
    try {
      await resolveAlert(id)
      onRefresh()
    } catch (err) {
      setError(extractApiError(err, 'Failed to resolve alert.'))
    } finally {
      setResolvingId(null)
    }
  }

  if (!active.length) {
    return (
      <div className="flex items-center gap-2 text-success text-sm py-4">
        <span className="w-2 h-2 rounded-full bg-success" />
        All systems nominal — no active alerts
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-2 max-h-72 overflow-y-auto pr-1">
      {error && (
        <div className="bg-red-50 border border-red-200 text-danger text-xs rounded-lg px-3 py-2">
          {error}
        </div>
      )}
      {active.map(alert => {
        const sev = alert.severity.toLowerCase()
        return (
          <div
            key={alert.id}
            className={`rounded-xl border p-3 flex items-start justify-between gap-3 ${SEVERITY_STYLE[sev] || SEVERITY_STYLE.info}`}
          >
            <div className="flex items-start gap-2 flex-1 min-w-0">
              <div className={`w-2 h-2 rounded-full mt-1.5 flex-shrink-0 ${SEVERITY_DOT[sev] || 'bg-accent'}`} />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-0.5">
                  <span className={`text-xs font-bold uppercase tracking-wider ${SEVERITY_TEXT[sev] || 'text-accent'}`}>
                    {alert.severity}
                  </span>
                  <span className="text-xs text-subtext font-mono">{alert.type}</span>
                </div>
                <p className="text-sm text-text leading-snug">{alert.message}</p>
                <span className="text-xs text-subtext mt-1 block">
                  {new Date(alert.created_at).toLocaleString()}
                </span>
              </div>
            </div>
            {canResolve && (
              <button
                onClick={() => handleResolve(alert.id)}
                disabled={resolvingId === alert.id}
                className="text-xs text-subtext hover:text-text border border-border rounded-lg px-2 py-1 flex-shrink-0 bg-white transition-colors disabled:opacity-50"
              >
                {resolvingId === alert.id ? 'Resolving...' : 'Resolve'}
              </button>
            )}
          </div>
        )
      })}
    </div>
  )
}
