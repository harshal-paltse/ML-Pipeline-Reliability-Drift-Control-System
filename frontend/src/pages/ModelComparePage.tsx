import UnsupportedFeaturePage from './UnsupportedFeaturePage'

export default function ModelComparePage() {
  return (
    <UnsupportedFeaturePage
      title="Legacy A/B Model Compare Unsupported"
      legacyEndpoint="GET /models/compare"
      description="Side-by-side legacy artifact comparison is not exposed by sydrel.server. Register multiple versions on the Models page and evaluate each version independently."
      recommendedRoute={{ to: '/models', label: 'Open Model Inventory' }}
    />
  )
}
