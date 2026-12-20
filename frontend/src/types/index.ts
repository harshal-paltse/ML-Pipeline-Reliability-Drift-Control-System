export interface User {
  id: number
  username: string
  email: string
  role: 'admin' | 'analyst' | 'viewer' | string
  is_active: boolean
}

export interface AuthState {
  user: User | null
  token: string | null
  isAuthenticated: boolean
  loading: boolean
}

export interface AuthTokenResponse {
  access_token: string
  token_type: string
  user_id: number
  username: string
  role: string
}

export interface ApiKey {
  id: number
  name: string
  key_prefix: string
  is_active: boolean
  request_count: number
  last_used: string | null
  created_at: string
}

export interface ApiKeyCreated {
  id: number
  name: string
  key: string
  key_prefix: string
}

export type TaskType = 'classification' | 'regression'

export interface MonitoredModel {
  id: number
  name: string
  version: string
  task_type: TaskType | string
  is_active: boolean
  has_reference: boolean
  created_at: string
}

export interface CreateModelPayload {
  name: string
  version: string
  task_type: TaskType
  policy_yaml?: string
  activate?: boolean
}

export interface ReferenceUploadResponse {
  model_id: number
  features: string[]
  row_count: number
}

export interface TelemetryEventInput {
  features: Record<string, string | number | boolean | null>
  prediction: string | number | boolean
  actual?: string | number | boolean | null
  confidence?: number | null
  y_prob?: number | null
}

export interface IngestBatchPayload {
  model_id: number
  events: TelemetryEventInput[]
}

export interface IngestBatchResponse {
  ingested: number
  model_id: number
}

export interface FeatureDriftResult {
  feature: string
  dtype: 'numeric' | 'categorical'
  method: string
  statistic: number
  p_value: number
  adjusted_p_value: number | null
  psi: number
  effect_size: number
  mean_diff: number
  is_drifted: boolean
  severity: string
  sample_count: number
  details: Record<string, unknown>
}

export interface DriftReport {
  drift_score: number
  drifted_features: string[]
  total_features: number
  method: string
  sample_count: number
  features: FeatureDriftResult[]
  warnings: string[]
}

export interface FeatureQualityIssue {
  feature: string
  issue_type: string
  severity: string
  value: number | string | null
  threshold: number | string | null
  message: string
}

export interface QualityReport {
  failure_score: number
  row_count: number
  schema_valid: boolean
  issues: FeatureQualityIssue[]
  feature_failures: Record<string, boolean>
  null_rates: Record<string, number>
}

export interface PerformanceReport {
  task_type: string
  total_predictions: number
  labeled_count: number
  metrics: Record<string, number>
  confidence_metrics: Record<string, number>
  calibration_metrics: Record<string, number>
  baseline_deltas: Record<string, number>
  importance_score: number
  warnings: string[]
}

export interface HealthReport {
  timestamp: string
  model_name: string
  model_version: string
  health_score: number
  status: 'healthy' | 'degraded' | 'critical' | string
  drift: DriftReport
  quality: QualityReport
  performance: PerformanceReport
  warnings: string[]
}

export interface RuleEvaluation {
  rule_id: string
  metric: string
  actual_value: number | boolean | null
  operator: string
  threshold: number | boolean
  passed: boolean
  action: string
  message: string
}

export interface GateDecision {
  status: 'pass' | 'warn' | 'fail' | string
  passed: boolean
  exit_code: number
  policy_name: string
  health_score: number
  evaluations: RuleEvaluation[]
  failures: string[]
  warnings: string[]
  summary: string
}

export interface EvidenceItem {
  signal: string
  metric: string
  observed: number | string | boolean
  expected_or_threshold: number | string | boolean
  weight: number
  detail: string
}

export interface DiagnosisHypothesis {
  category: string
  confidence: number
  severity: string
  summary: string
  affected_features: string[]
  evidence: EvidenceItem[]
  recommended_actions: string[]
}

export interface IncidentDiagnosis {
  timestamp: string
  model_name: string
  model_version: string
  health_score: number
  health_status: string
  is_incident: boolean
  primary_cause: DiagnosisHypothesis | null
  hypotheses: DiagnosisHypothesis[]
  narrative: string
}

export interface RemediationPlan {
  plan_id: string
  model_name: string
  model_version: string
  environment: string
  affects_live_traffic: boolean
  incident_summary: string
  recommended_action: string
  fallback_actions: string[]
  requires_approval: boolean
  preconditions: string[]
  rationale: string
}

export interface EvaluateResponse {
  snapshot_id: number
  report: HealthReport
  gate: GateDecision
  diagnosis: IncidentDiagnosis
  remediation_plan: RemediationPlan
}

export interface LatestSnapshotResponse {
  snapshot_id: number
  timestamp: string
  health_score: number
  status: string
  report: HealthReport
  diagnosis: IncidentDiagnosis
  gate: GateDecision
}

export interface AlertRecord {
  id: number
  model_id: number | null
  type: string
  severity: string
  message: string
  status: 'active' | 'resolved' | string
  details: Record<string, unknown>
  created_at: string
  resolved_at: string | null
}
