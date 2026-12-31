import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { useToast } from '../components/Toasts'
import { Failed, Field, Loading, Segmented, StandingTag } from '../components/ui'
import { expectOwnAlert } from '../lib/alerts'
import { api, ApiError } from '../lib/api'
import { formatMoney, formatNumber, formatTime } from '../lib/format'
import { useDebounced, useTitle } from '../lib/hooks'
import { useCanChange } from '../lib/me'
import { useRefresh } from '../lib/refresh'

const LIMIT = 50

export function Reports() {
  useTitle('Fraud reports')
  const canChange = useCanChange()
  const [params, setParams] = useSearchParams()
  const show = params.get('show') === 'all' ? 'all' : 'waiting'
  const reports = useQuery({
    queryKey: ['reports', show],
    queryFn: () => api.reports({ waiting: show === 'waiting', limit: LIMIT }),
  })

  return (
    <div className="page">
      <div className="page-head">
        <h1>Fraud reports</h1>
        <Segmented
          label="Show"
          value={show}
          onChange={(next) => setParams(next === 'all' ? { show: 'all' } : {}, { replace: true })}
          options={[
            { value: 'waiting', label: 'Waiting' },
            { value: 'all', label: 'All' },
          ]}
        />
      </div>
      <p className="lede">
        When a customer, bank or merchant says a payment was fraud, record it here. A case opens even if the payment had
        passed, and it moves ahead of anything only the model doubts.
      </p>

      <div className="columns columns-form">
        <section aria-label="Reports">
          {reports.isPending && <Loading label="Loading reports" />}
          {reports.isError && <Failed error={reports.error} retry={() => void reports.refetch()} />}
          {reports.data?.items.length === 0 && (
            <p className="notice">
              {show === 'waiting' ? 'Every reported payment has been decided.' : 'Nobody has reported a payment yet.'}
            </p>
          )}
          {reports.data && reports.data.items.length > 0 && (
            <ul className="report-list">
              {reports.data.items.map((report) => (
                <li key={report.id}>
                  <Link to={`/cases/${report.payment_id}?status=all`}>
                    <span className="row-amount">{formatMoney(report.payment.amount)}</span>
                    <code>{report.payment_id}</code>
                    <StandingTag payment={report.payment} />
                  </Link>
                  <p>{report.details}</p>
                  <p className="muted">
                    {report.payment.outcome === 'passed' ? 'We had let it through.' : `We had flagged it: ${report.payment.reason}.`}
                  </p>
                  <p className="muted">
                    {report.reporter}, {formatTime(report.created_at)}
                  </p>
                </li>
              ))}
            </ul>
          )}
          {reports.data && reports.data.total > reports.data.items.length && (
            <p className="muted">
              Showing the newest {LIMIT} of {formatNumber(reports.data.total)}.
            </p>
          )}
        </section>
        <div className="stack">
          {canChange && <ReportForm key={params.get('payment')} payment={params.get('payment') ?? ''} />}
          <section className="panel">
            <h2>Let a partner report directly</h2>
            <p className="muted">
              Banks and merchants can send the same thing to the API. Give each a partner account, which can report and
              do nothing else.
            </p>
            <pre tabIndex={0} aria-label="Example request">{`POST /api/v1/reports
Content-Type: application/json

{
  "payment_id": "PAY-134815",
  "reporter": "City Bank",
  "details": "Card reported stolen"
}`}</pre>
            <p>
              <a href="/docs#/reports">Open the API reference</a>
            </p>
          </section>
        </div>
      </div>
    </div>
  )
}

function ReportForm({ payment: initial }: { payment: string }) {
  const navigate = useNavigate()
  const toast = useToast()
  const refresh = useRefresh()
  const [id, setId] = useState(initial)
  const [reporter, setReporter] = useState('')
  const [details, setDetails] = useState('')
  const settled = useDebounced(id.trim(), 300)
  const found = useQuery({ queryKey: ['payment', settled], queryFn: () => api.payment(settled), enabled: settled !== '' })
  const missing = settled === id.trim() && found.error instanceof ApiError && found.error.status === 404

  const send = useMutation({
    mutationFn: api.report,
    onSuccess: (report) => {
      expectOwnAlert()
      refresh()
      toast(`${report.payment_id} reported`, {
        label: 'Open case',
        run: () => void navigate(`/cases/${report.payment_id}?status=all`),
      })
      setId('')
      setDetails('')
    },
  })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    send.mutate({ payment_id: id.trim(), reporter: reporter.trim(), details: details.trim() })
  }

  return (
    <section className="panel">
      <h2>Report a payment</h2>
      <form className="form" onSubmit={submit}>
        <Field
          label="Payment id"
          error={missing ? 'There is no payment with this id.' : undefined}
          help={
            found.data && settled === id.trim() ? (
              <>
                {formatMoney(found.data.amount)} on {formatTime(found.data.occurred_at)} <StandingTag payment={found.data} />
              </>
            ) : (
              'Find it with the search at the top if you only have the payer.'
            )
          }
        >
          {(props) => <input {...props} type="text" className="mono" required maxLength={64} value={id} onChange={(event) => setId(event.target.value)} />}
        </Field>
        <Field label="Reported by" help="The bank, merchant or customer.">
          {(props) => <input {...props} type="text" required maxLength={80} value={reporter} onChange={(event) => setReporter(event.target.value)} />}
        </Field>
        <Field label="What they said">
          {(props) => <textarea {...props} rows={3} required maxLength={1000} value={details} onChange={(event) => setDetails(event.target.value)} />}
        </Field>
        {send.isError && (
          <p className="field-error" role="alert">
            {send.error.message}
          </p>
        )}
        <button
          type="submit"
          className="button button-primary"
          disabled={send.isPending || missing || !id.trim() || !reporter.trim() || !details.trim()}
        >
          Report fraud
        </button>
      </form>
    </section>
  )
}
