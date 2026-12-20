import UnsupportedFeaturePage from './UnsupportedFeaturePage'

export default function AnalyticsPage() {
  return (
    <UnsupportedFeaturePage
      title="Legacy Analytics Endpoint Unsupported"
      legacyEndpoint="GET /analytics/summary, GET /analytics/timeseries, GET /analytics/confidence"
      description="Legacy credit-scoring analytics endpoints were replaced by unified reliability snapshots covering health score, quality failures, feature drift, and performance metrics."
      recommendedRoute={{ to: '/dashboard', label: 'Open Reliability Dashboard' }}
    />
  )
}
