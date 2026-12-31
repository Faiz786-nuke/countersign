import type {
  Activity,
  Alerts,
  Backtest,
  Breakdown,
  Decision,
  Dimension,
  FraudReport,
  ImportResult,
  Insights,
  Me,
  ModelCard,
  PaymentDetail,
  PaymentFields,
  PaymentPage,
  ReportDraft,
  ReportPage,
  Rule,
  RuleDraft,
  RuleField,
  Score,
  Sort,
  StatusFilter,
} from './types'

/** A failed request, carrying the server's explanation when it gave one. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly column?: number,
    readonly fields: { field: string; message: string }[] = [],
  ) {
    super(message)
  }
}

/** Without a limit, a server that stops answering leaves the page waiting forever. */
const PATIENCE = 20_000
const IMPORT_PATIENCE = 120_000

async function request<T>(path: string, init?: RequestInit, patience = PATIENCE): Promise<T> {
  let response: Response
  try {
    const timeout = AbortSignal.timeout(patience)
    response = await fetch(`/api/v1${path}`, {
      ...init,
      signal: init?.signal ? AbortSignal.any([init.signal, timeout]) : timeout,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    if (error instanceof DOMException && error.name === 'TimeoutError') {
      throw new ApiError(0, 'The server took too long to answer. Try again in a moment.')
    }
    throw new ApiError(0, 'The server cannot be reached. Check that it is running, then try again.')
  }
  if (response.status === 204) return undefined as T
  const body = await response.json().catch(() => null)
  if (!response.ok || body === null) {
    throw new ApiError(
      response.status,
      body?.detail ?? 'The server gave an answer that could not be read.',
      body?.column,
      body?.fields,
    )
  }
  return body as T
}

const send = <T>(method: string, path: string, body: unknown, signal?: AbortSignal) =>
  request<T>(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    ...(signal && { signal }),
  })

export const api = {
  me: () => request<Me>('/me'),
  payments: (query: { status: StatusFilter; sort: Sort; q?: string; limit?: number; offset?: number }) => {
    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(query)) if (value) params.set(key, String(value))
    return request<PaymentPage>(`/payments?${params}`)
  },
  payment: (id: string) => request<PaymentDetail>(`/payments/${encodeURIComponent(id)}`),
  preview: (fields: PaymentFields, signal?: AbortSignal) => send<Score>('POST', '/payments/preview', fields, signal),
  record: (payment: PaymentFields & { id: string }) => send<PaymentDetail>('POST', '/payments', payment),
  decide: (id: string, decision: Decision, note?: string) =>
    send<PaymentDetail>('POST', `/payments/${encodeURIComponent(id)}/decision`, { decision, ...(note && { note }) }),
  importCsv: (file: File) => {
    const body = new FormData()
    body.append('file', file)
    return request<ImportResult>('/payments/import', { method: 'POST', body }, IMPORT_PATIENCE)
  },
  rules: () => request<Rule[]>('/rules'),
  ruleFields: () => request<RuleField[]>('/rules/fields'),
  createRule: (rule: RuleDraft) => send<Rule>('POST', '/rules', rule),
  updateRule: (id: number, patch: Partial<RuleDraft> & { seen?: string }) => send<Rule>('PATCH', `/rules/${id}`, patch),
  deleteRule: (id: number) => request<void>(`/rules/${id}`, { method: 'DELETE' }),
  backtest: (condition: string, signal?: AbortSignal) => send<Backtest>('POST', '/rules/backtest', { condition }, signal),
  reports: (query: { waiting: boolean; limit: number }) =>
    request<ReportPage>(`/reports?waiting=${query.waiting}&limit=${query.limit}`),
  report: (draft: ReportDraft) => send<FraudReport>('POST', '/reports', draft),
  insights: (days: number) => request<Insights>(`/insights?days=${days}`),
  breakdown: (by: Dimension, days: number) => request<Breakdown>(`/insights/breakdown?by=${by}&days=${days}`),
  activity: (query: { subject?: 'rule' | 'payment'; limit: number }) =>
    request<Activity[]>(`/activity?limit=${query.limit}${query.subject ? `&subject=${query.subject}` : ''}`),
  alerts: () => request<Alerts>('/alerts'),
  model: () => request<ModelCard>('/model'),
}
