import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import { App } from '../app'
import { ToastProvider } from '../components/Toasts'
import type { Alerts, Insights, PaymentDetail, Rule } from '../lib/types'

export const payment = (id: string, over: Partial<PaymentDetail> = {}): PaymentDetail => ({
  id,
  amount: 5000,
  channel: 'web',
  occurred_at: '2026-12-28T03:26:48Z',
  outcome: 'review',
  source: 'model',
  model_rank: 0.9995,
  case_status: 'open',
  reason: 'Unusual browser and amount',
  reports: 0,
  payment_mode: 10,
  gateway_bank: 6,
  browser: 3212,
  payer_id: 'payer-1',
  payee_id: 'MER-12',
  payer_count_1h: 2,
  model_version: 'abc',
  case_note: null,
  decided_at: null,
  hits: [],
  factors: [{ field: 'browser', value: 3212, typical: 12, share: 0.6 }],
  events: [],
  fraud_reports: [],
  related: [],
  ...over,
})

export const rule: Rule = {
  id: 1, name: 'High value', condition: 'amount > 1000000', effect: 'block', enabled: true, updated_at: '2026-12-28T03:26:48Z', hits: 3,
  open: 1, confirmed: 1, released: 1,
}

export const insights: Insights = {
  payments: 100, flagged: 10, open_cases: 4, open_amount: 5000, confirmed_amount: 900,
  days: [{ day: '2026-12-28', total: 100, blocked: 2, review: 8 }],
  hours: Array.from({ length: 24 }, (_, hour) => ({ hour, total: 4, flagged: hour === 9 ? 10 : 0 })),
  sources: [{ name: 'High value', flagged: 10, open: 4, confirmed: 3, released: 3 }],
  detection: { caught: 3, false_alarms: 3, missed: 1, undecided: 4, passed: 90 },
}

/** Whether /me says that this person may change things. */
export const me = { now: { name: 'asha', can_change: true } }

/** What /alerts answers. Tests change it to make something happen. */
export const alerts: { now: Alerts } = { now: { open_cases: 2, waiting_reports: 1, latest: null } }

/** A small stand-in for the API, with enough state to make decisions stick. */
export function fakeServer(payments: PaymentDetail[]) {
  const store = new Map(payments.map((p) => [p.id, p]))
  const calls: { method: string; path: string; body: unknown }[] = []
  const answer = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })

  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const url = new URL(input, 'http://test')
      const path = url.pathname.replace('/api/v1', '')
      const method = init?.method ?? 'GET'
      const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
      calls.push({ method, path, body })

      if (path === '/payments') {
        const status = url.searchParams.get('status')
        const items = [...store.values()].filter((p) => status === 'all' || p.case_status === status)
        return answer({ items, total: items.length })
      }
      if (path.endsWith('/decision')) {
        const found = store.get(path.split('/')[2]!)!
        const next = { confirm_fraud: 'confirmed_fraud', release: 'released', reopen: 'open' } as const
        const updated = { ...found, case_status: next[body.decision as keyof typeof next] }
        store.set(found.id, updated)
        return answer(updated)
      }
      if (path === '/me') return answer(me.now)
      if (path === '/alerts') return answer(alerts.now)
      if (path === '/activity') return answer([])
      if (path === '/insights') return answer(insights)
      if (path === '/insights/breakdown') {
        return answer({ rows: [{ value: null, payments: 60, flagged: 6, confirmed: 1, amount: 10 }], groups: 1 })
      }
      if (path === '/reports' && method === 'POST') {
        const found = store.get(body.payment_id)!
        store.set(found.id, { ...found, case_status: 'open' })
        return answer({ id: 1, created_at: '2026-12-28T03:26:48Z', ...body }, 201)
      }
      if (path === '/reports') return answer({ items: [], total: 0, waiting: 0 })
      if (path === '/rules') return answer([rule])
      if (path === '/rules/fields') return answer([{ name: 'amount', kind: 'number', description: '', example: '' }])
      if (path === '/rules/backtest') {
        return body.condition.includes('houre')
          ? answer({ detail: 'There is no field called "houre".', column: 5 }, 422)
          : answer({
              matched: 90, total: 100, already_flagged: 4, confirmed_fraud: 1, confirmed_fraud_total: 1, sample: [],
            })
      }
      if (path === '/rules/1' && method === 'PATCH') {
        // Someone else has saved it since.
        return answer({ detail: 'Someone changed this rule after you opened it.' }, 409)
      }
      const found = store.get(path.split('/')[2] ?? '')
      return found ? answer(found) : answer({ detail: 'There is no payment with this id.' }, 404)
    }),
  )
  return calls
}

export function open(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>
          <App />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}
