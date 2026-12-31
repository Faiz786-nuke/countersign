import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { Link } from 'react-router'
import { Evidence } from '../components/Evidence'
import { Seal } from '../components/Seal'
import { useToast } from '../components/Toasts'
import { Failed, Loading, StandingTag } from '../components/ui'
import { api } from '../lib/api'
import { byWhom, channelLabel, formatMoney, formatTime } from '../lib/format'
import { useShortcuts } from '../lib/hooks'
import { useCanChange } from '../lib/me'
import { useRefresh } from '../lib/refresh'
import type { CaseEvent, Decision, FraudReport, PaymentDetail } from '../lib/types'

const DONE: Record<Decision, string> = {
  confirm_fraud: 'confirmed as fraud',
  release: 'released',
  reopen: 'reopened',
}

export function CaseView({ id, onDecided }: { id: string; onDecided: () => void }) {
  const queries = useQueryClient()
  const toast = useToast()
  const refresh = useRefresh()
  const canChange = useCanChange()
  const detail = useQuery({ queryKey: ['payment', id], queryFn: () => api.payment(id) })

  const decide = useMutation({
    mutationFn: ({ decision, note }: { decision: Decision; note?: string }) => api.decide(id, decision, note),
    onSuccess: (payment, { decision }) => {
      queries.setQueryData(['payment', id], payment)
      refresh()
      if (decision === 'reopen') {
        toast(`${id} reopened`)
        return
      }
      toast(`${id} ${DONE[decision]}`, {
        label: 'Undo',
        run: () => {
          // This view may be gone by now, so go straight to the API.
          api.decide(id, 'reopen').then(
            (reopened) => {
              queries.setQueryData(['payment', id], reopened)
              refresh()
              toast(`${id} reopened`)
            },
            (error: Error) => toast(error.message),
          )
        },
      })
      onDecided()
    },
    onError: (error) => {
      toast(error.message)
      refresh()
    },
  })

  if (detail.isPending) return <Loading label="Loading the case" />
  if (detail.isError) return <Failed error={detail.error} retry={() => void detail.refetch()} />
  const payment = detail.data

  return (
    <article className="case">
      <header className="case-header">
        <div>
          <StandingTag payment={payment} />
          <h2 className="case-amount">{formatMoney(payment.amount)}</h2>
          <p className="case-reason">{payment.reason}</p>
          <p className="muted">
            <code>{payment.id}</code> on {formatTime(payment.occurred_at)}
          </p>
        </div>
        <Seal payment={payment} rank={payment.model_rank} outcome={payment.outcome} />
      </header>

      {payment.case_status === 'open' && canChange && (
        <DecisionBar busy={decide.isPending} onDecide={(decision, note) => decide.mutate({ decision, note })} />
      )}
      {payment.case_status === 'open' && !canChange && (
        <div className="decision decided">
          <p>This case is waiting for an analyst to confirm the fraud or release the payment.</p>
        </div>
      )}
      {payment.case_status && payment.case_status !== 'open' && (
        <div className="decision decided">
          <p>
            {payment.case_status === 'released' ? 'Released' : 'Confirmed as fraud'}
            {payment.decided_at && ` on ${formatTime(payment.decided_at)}`}
            {payment.case_note && <q>{payment.case_note}</q>}
          </p>
          {canChange && (
            <button
              type="button"
              className="button"
              disabled={decide.isPending}
              onClick={() => decide.mutate({ decision: 'reopen' })}
            >
              Reopen case
            </button>
          )}
        </div>
      )}

      {!payment.case_status && (
        <div className="decision decided">
          <p>This payment passed, so there is nothing to decide. If it was fraud, report it and a case will open.</p>
          {canChange && (
            <Link className="button" to={`/reports?payment=${encodeURIComponent(payment.id)}`}>
              Report fraud
            </Link>
          )}
        </div>
      )}

      <div className="case-body">
        <div className="case-main">
          {payment.fraud_reports.length > 0 && <ReportsOn reports={payment.fraud_reports} />}
          <Evidence hits={payment.hits} factors={payment.factors} rank={payment.model_rank} source={payment.source} />
        </div>
        <div className="case-side">
          <Details payment={payment} />
          <Related payment={payment} />
          {payment.events.length > 0 && <History events={payment.events} />}
        </div>
      </div>
    </article>
  )
}

function ReportsOn({ reports }: { reports: FraudReport[] }) {
  return (
    <section>
      <h3>Reported as fraud</h3>
      <ul className="reported">
        {reports.map((report) => (
          <li key={report.id}>
            <p>{report.details}</p>
            <p className="muted">
              {report.reporter}, {formatTime(report.created_at)}
            </p>
          </li>
        ))}
      </ul>
    </section>
  )
}

interface DecisionBarProps {
  busy: boolean
  onDecide: (decision: Decision, note: string) => void
}

function DecisionBar({ busy, onDecide }: DecisionBarProps) {
  const [note, setNote] = useState('')
  const noteRef = useRef<HTMLInputElement>(null)
  const act = (decision: Decision) => !busy && onDecide(decision, note.trim())
  useShortcuts({
    c: () => act('confirm_fraud'),
    r: () => act('release'),
    n: () => noteRef.current?.focus(),
  })
  return (
    <div className="decision">
      <input
        ref={noteRef}
        type="text"
        aria-label="Note (optional)"
        placeholder="Add a note (optional)"
        maxLength={500}
        value={note}
        onChange={(event) => setNote(event.target.value)}
        onKeyDown={(event) => event.key === 'Escape' && event.currentTarget.blur()}
      />
      <button type="button" className="button button-block" disabled={busy} onClick={() => act('confirm_fraud')}>
        Confirm fraud <kbd>C</kbd>
      </button>
      <button type="button" className="button" disabled={busy} onClick={() => act('release')}>
        Release payment <kbd>R</kbd>
      </button>
    </div>
  )
}

function Details({ payment }: { payment: PaymentDetail }) {
  const rows: [string, string][] = [
    ['Channel', channelLabel(payment.channel)],
    ['Payment mode', `Code ${payment.payment_mode}`],
    ['Bank', `Code ${payment.gateway_bank}`],
    ['Browser', `Code ${payment.browser}`],
    ['Payer', payment.payer_id ?? 'Unknown'],
    ['Payee', payment.payee_id ?? 'Unknown'],
    ['Payer’s payments that hour', payment.payer_id ? String(payment.payer_count_1h) : 'Unknown'],
  ]
  return (
    <section>
      <h3>Payment details</h3>
      <dl className="details">
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}

function Related({ payment }: { payment: PaymentDetail }) {
  if (!payment.payer_id) return null
  return (
    <section>
      <h3>Other payments by this payer</h3>
      {payment.related.length === 0 ? (
        <p className="muted">This is the only one on record.</p>
      ) : (
        <ul className="related">
          {payment.related.map((other) => (
            <li key={other.id}>
              <Link to={`/cases/${other.id}?status=all&q=${encodeURIComponent(payment.payer_id ?? '')}`}>
                <span>{formatMoney(other.amount)}</span>
                <span className="muted">{formatTime(other.occurred_at)}</span>
                <StandingTag payment={other} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function describe(event: CaseEvent): string {
  switch (event.kind) {
    case 'flagged': {
      const by = event.detail.source === 'model' ? 'the ranking model' : 'a rule'
      return event.detail.outcome === 'blocked' ? `Blocked by ${by}` : `Sent to review by ${by}`
    }
    case 'reported':
      return `Reported by ${event.detail.reporter ?? 'someone'}`
    case 'confirm_fraud':
      return 'Confirmed as fraud'
    case 'release':
      return 'Released'
    case 'reopen':
      return 'Reopened'
  }
}

function History({ events }: { events: CaseEvent[] }) {
  return (
    <section>
      <h3>History</h3>
      <ol className="history">
        {events.map((event, index) => (
          <li key={index}>
            <span>
              {describe(event)}
              {event.kind !== 'reported' && byWhom(event.detail.actor)}
              {event.kind !== 'reported' && event.detail.note && <q>{event.detail.note}</q>}
            </span>
            <time className="muted" dateTime={event.at}>
              {formatTime(event.at)}
            </time>
          </li>
        ))}
      </ol>
    </section>
  )
}
