import type { FeatureDriftResult } from '../types'

interface Props {
  drifts: FeatureDriftResult[]
}

export default function DriftHeatmap({ drifts }: Props) {
  if (!drifts.length) {
    return (
      <div className="text-subtext text-sm text-center py-8">
        No drift evaluation results yet. Upload a reference dataset, ingest telemetry, and run evaluation.
      </div>
    )
  }

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
      {drifts.map(d => {
        const isDrifted = d.is_drifted
        return (
          <div
            key={d.feature}
            className={`rounded-xl p-4 border-2 flex flex-col gap-1 ${
              isDrifted ? 'border-red-200 bg-red-50' : 'border-green-200 bg-green-50'
            }`}
          >
            <span className="text-xs text-subtext font-medium truncate" title={d.feature}>
              {d.feature}
            </span>
            <span className={`text-xl font-bold font-mono ${isDrifted ? 'text-danger' : 'text-success'}`}>
              PSI {d.psi.toFixed(3)}
            </span>
            <span className={`text-xs font-semibold ${isDrifted ? 'text-danger' : 'text-success'}`}>
              {isDrifted ? 'Drifted' : 'Stable'}
            </span>
            <span className="text-xs text-subtext font-mono">
              stat={d.statistic.toFixed(3)} · p={d.p_value.toFixed(3)}
            </span>
          </div>
        )
      })}
    </div>
  )
}
