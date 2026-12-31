/** Mirrors backend/src/countersign/services/schemas.py. */

export type Effect = 'block' | 'review' | 'allow'
export type Outcome = 'blocked' | 'review' | 'passed'
export type Source = 'rule' | 'model' | 'none'
export type CaseStatus = 'open' | 'confirmed_fraud' | 'released'
export type Channel = 'web' | 'mobile' | 'other'
export type Decision = 'confirm_fraud' | 'release' | 'reopen'
export type StatusFilter = CaseStatus | 'all'
export type Sort = 'risk' | 'newest' | 'amount'

export interface Hit {
  rule_id: number
  name: string
  condition: string
  effect: Effect
}

export interface Factor {
  field: string
  value: number | string
  typical: number | string
  share: number
}

export interface Score {
  outcome: Outcome
  source: Source
  model_rank: number
  review_threshold: number
  payer_count_1h: number
  hits: Hit[]
  factors: Factor[]
  rules_checked: number
}

export interface PaymentSummary {
  id: string
  amount: number
  channel: Channel
  occurred_at: string
  outcome: Outcome
  source: Source
  model_rank: number
  case_status: CaseStatus | null
  reason: string
  reports: number
}

export interface CaseEvent {
  kind: 'flagged' | 'reported' | Decision
  detail: { actor?: string; reporter?: string; note?: string; outcome?: Outcome; source?: Source }
  at: string
}

export interface PaymentDetail extends PaymentSummary {
  payment_mode: number
  gateway_bank: number
  browser: number
  payer_id: string | null
  payee_id: string | null
  payer_count_1h: number
  model_version: string
  case_note: string | null
  decided_at: string | null
  hits: Hit[]
  factors: Factor[]
  events: CaseEvent[]
  fraud_reports: FraudReport[]
  related: PaymentSummary[]
}

export interface ReportDraft {
  payment_id: string
  reporter: string
  details: string
}

export interface FraudReport extends ReportDraft {
  id: number
  created_at: string
}

export interface ReportPage {
  items: (FraudReport & { payment: PaymentSummary })[]
  total: number
  waiting: number
}

export interface PaymentPage {
  items: PaymentSummary[]
  total: number
}

export interface PaymentFields {
  amount: number
  channel: Channel
  payment_mode: number
  gateway_bank: number
  browser: number
  payer_id?: string
  occurred_at?: string
}

export interface ImportResult {
  accepted: number
  blocked: number
  review: number
  passed: number
  rejected: number
  problems: { line: number; message: string }[]
}

export interface RuleDraft {
  name: string
  condition: string
  effect: Effect
  enabled: boolean
}

export interface Rule extends RuleDraft {
  id: number
  updated_at: string
  hits: number
  open: number
  confirmed: number
  released: number
}

export interface RuleField {
  name: string
  kind: 'number' | 'text'
  description: string
  example: string
}

export interface Backtest {
  matched: number
  total: number
  already_flagged: number
  confirmed_fraud: number
  confirmed_fraud_total: number
  sample: PaymentSummary[]
}

export interface DayCount {
  day: string
  total: number
  blocked: number
  review: number
}

export interface SourceQuality {
  name: string
  flagged: number
  open: number
  confirmed: number
  released: number
}

export interface HourCount {
  hour: number
  total: number
  flagged: number
}

export interface Detection {
  caught: number
  false_alarms: number
  missed: number
  undecided: number
  passed: number
}

export type Dimension = 'channel' | 'payment_mode' | 'gateway_bank' | 'browser' | 'payer_id' | 'payee_id'

export interface Breakdown {
  rows: { value: string | null; payments: number; flagged: number; confirmed: number; amount: number }[]
  groups: number
}

export interface Activity {
  id: number
  kind: 'reported' | 'created' | 'updated' | 'deleted' | Decision
  subject_type: 'payment' | 'rule'
  subject_id: string
  name: string | null
  amount: number | null
  actor: string | null
  at: string
}

export interface Alerts {
  open_cases: number
  waiting_reports: number
  latest: { id: number; kind: 'flagged' | 'reported'; payment: PaymentSummary } | null
}

export interface Insights {
  payments: number
  flagged: number
  open_cases: number
  open_amount: number
  confirmed_amount: number
  days: DayCount[]
  hours: HourCount[]
  sources: SourceQuality[]
  detection: Detection
}

export interface BudgetPoint {
  budget: number
  reviews: number
  caught: number
  caught_low: number
  caught_high: number
}

export interface ModelCard {
  version: string
  trained_at: string
  algorithm: string
  sklearn: string
  review_budget: number
  typical: Record<string, number | string>
  dataset: { rows: number; frauds: number; fraud_payers: number; first_day: string; last_day: string }
  evaluation: {
    method: string
    base_rate: number
    candidates: Record<string, { average_precision: number; budget_curve: BudgetPoint[] }>
  }
}

export interface Me {
  name: string
  can_change: boolean
}
