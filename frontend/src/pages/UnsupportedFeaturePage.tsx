import { Link } from 'react-router-dom'

interface UnsupportedFeaturePageProps {
  title: string
  legacyEndpoint: string
  description: string
  recommendedRoute?: { to: string; label: string }
}

export default function UnsupportedFeaturePage({
  title,
  legacyEndpoint,
  description,
  recommendedRoute = { to: '/dashboard', label: 'Go to Reliability Dashboard' },
}: UnsupportedFeaturePageProps) {
  return (
    <div className="max-w-2xl mx-auto bg-white border border-slate-200 rounded-xl p-8 space-y-4">
      <span className="inline-block text-xs font-semibold px-2.5 py-1 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
        Unsupported in Sydrel Core Server
      </span>
      <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
      <p className="text-sm text-slate-600 leading-relaxed">{description}</p>
      <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 text-xs text-slate-700">
        Removed legacy endpoint(s): <code className="font-mono text-slate-900">{legacyEndpoint}</code>
      </div>
      <div className="pt-2 flex flex-wrap gap-3">
        <Link
          to={recommendedRoute.to}
          className="px-4 py-2 bg-slate-900 text-white text-sm font-medium rounded-lg hover:bg-slate-800"
        >
          {recommendedRoute.label}
        </Link>
        <Link
          to="/ingest"
          className="px-4 py-2 bg-white border border-slate-200 text-slate-700 text-sm font-medium rounded-lg hover:bg-slate-50"
        >
          Telemetry Ingestion
        </Link>
      </div>
    </div>
  )
}
