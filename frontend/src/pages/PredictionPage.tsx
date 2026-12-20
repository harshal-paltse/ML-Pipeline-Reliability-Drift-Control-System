import UnsupportedFeaturePage from './UnsupportedFeaturePage'

export default function PredictionPage() {
  return (
    <UnsupportedFeaturePage
      title="Interactive Model Inference (Deprecated)"
      legacyEndpoint="POST /v1/predict, POST /predict"
      description="Sydrel operates telemetry-first without deserializing arbitrary pickle/joblib model binaries on the server. Stream predictions and feature batches via Telemetry Ingestion instead."
      recommendedRoute={{ to: '/ingest', label: 'Open Telemetry Ingestion' }}
    />
  )
}
