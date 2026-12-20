interface Props {
  label: string
  value: string | number
  sub?: string
  color?: string
}

export default function StatCard({ label, value, sub, color = '#0f172a' }: Props) {
  return (
    <div className="card p-4 flex flex-col gap-1">
      <span className="text-xs text-subtext uppercase tracking-wider">{label}</span>
      <span className="text-2xl font-bold font-mono" style={{ color }}>
        {value}
      </span>
      {sub && <span className="text-xs text-subtext">{sub}</span>}
    </div>
  )
}
