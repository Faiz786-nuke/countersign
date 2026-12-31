import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { Evidence } from '../components/Evidence'
import { Seal } from '../components/Seal'
import { useToast } from '../components/Toasts'
import { Field, Segmented, Tag } from '../components/ui'
import { expectOwnAlert } from '../lib/alerts'
import { api, ApiError } from '../lib/api'
import { EXAMPLES, ORDINARY, toFields, type Draft } from '../lib/draft'
import { explain, formatHour, formatMoney, OUTCOMES } from '../lib/format'
import { useDebounced, useTitle } from '../lib/hooks'
import { useCanChange } from '../lib/me'
import { useRefresh } from '../lib/refresh'
import type { PaymentFields } from '../lib/types'
import { ImportCsv } from './ImportCsv'

export function Check() {
  useTitle('Check a payment')
  const [params, setParams] = useSearchParams()
  const canChange = useCanChange()
  const mode = params.get('from') === 'csv' && canChange ? 'csv' : 'one'
  return (
    <div className="page">
      <div className="page-head">
        <h1>Check a payment</h1>
        {canChange && (
          <Segmented
            label="What to check"
            value={mode}
            onChange={(next) => setParams(next === 'csv' ? { from: 'csv' } : {}, { replace: true })}
            options={[
              { value: 'one', label: 'One payment' },
              { value: 'csv', label: 'CSV file' },
            ]}
          />
        )}
      </div>
      {mode === 'one' ? <OnePayment /> : <ImportCsv />}
    </div>
  )
}

// The slider is logarithmic: most payments are small, and the interesting ones are not.
const SLIDER_MAX = 700
const toSlider = (amount: number) => Math.round(Math.log10(Math.max(1, amount)) * 100)
const fromSlider = (position: number) => {
  const amount = 10 ** (position / 100)
  const step = 10 ** Math.max(0, Math.floor(Math.log10(amount)) - 1)
  return Math.round(amount / step) * step
}

const newId = () => `PAY-${crypto.randomUUID().slice(0, 8).toUpperCase()}`

function OnePayment() {
  const navigate = useNavigate()
  const refresh = useRefresh()
  const toast = useToast()
  const canChange = useCanChange()
  const [draft, setDraft] = useState(ORDINARY)
  const [id, setId] = useState(newId)
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((all) => ({ ...all, [key]: value }))

  const fields = toFields(draft)
  const settled = useDebounced(fields ? JSON.stringify(fields) : '', 120)
  const score = useQuery({
    queryKey: ['preview', settled],
    queryFn: ({ signal }) => api.preview(JSON.parse(settled) as PaymentFields, signal),
    enabled: settled !== '',
    placeholderData: keepPreviousData,
  })

  const record = useMutation({
    mutationFn: api.record,
    onSuccess: (payment) => {
      expectOwnAlert()
      refresh()
      setId(newId())
      if (payment.case_status) {
        toast(`${payment.id} recorded, and a case is open`)
        void navigate(`/cases/${payment.id}`)
      } else {
        toast(`${payment.id} recorded. It passed, so no case was opened.`)
      }
    },
  })
  const recordErrors = record.error instanceof ApiError ? record.error.fields : []
  const errorFor = (field: string) => recordErrors.find((e) => e.field === field)?.message
  const codeError = (value: string) => (/^\d{1,6}$/.test(value) ? undefined : 'Enter a whole number.')

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (fields && canChange) record.mutate({ ...fields, id: id.trim() })
  }

  return (
    <div className="check">
      <form onSubmit={submit} noValidate>
        <div className="examples">
          <span className="muted">Start from</span>
          {EXAMPLES.map((example) => (
            <button key={example.label} type="button" className="chip" onClick={() => setDraft(example.draft)}>
              {example.label}
            </button>
          ))}
        </div>

        <Field label="Amount (₹)" error={Number(draft.amount) > 0 ? errorFor('amount') : 'Enter an amount above zero.'}>
          {(props) => (
            <>
              <input
                {...props}
                type="text"
                inputMode="decimal"
                className="input-amount"
                value={draft.amount}
                onChange={(event) => set('amount', event.target.value.replace(/[^\d.]/g, ''))}
              />
              <input
                type="range"
                aria-label="Amount slider"
                aria-valuetext={formatMoney(Number(draft.amount) || 0)}
                min={0}
                max={SLIDER_MAX}
                value={toSlider(Number(draft.amount) || 1)}
                onChange={(event) => set('amount', String(fromSlider(Number(event.target.value))))}
              />
            </>
          )}
        </Field>

        <Field label={`Time of day: ${formatHour(draft.hour)}`}>
          {(props) => (
            <input
              {...props}
              type="range"
              min={0}
              max={23}
              aria-valuetext={formatHour(draft.hour)}
              value={draft.hour}
              onChange={(event) => set('hour', Number(event.target.value))}
            />
          )}
        </Field>

        <div className="field">
          <span className="field-label">Channel</span>
          <Segmented
            label="Channel"
            value={draft.channel}
            onChange={(channel) => set('channel', channel)}
            options={[
              { value: 'web', label: 'Web' },
              { value: 'mobile', label: 'Mobile' },
              { value: 'other', label: 'Other' },
            ]}
          />
        </div>

        <div className="field-row">
          {(
            [
              ['payment_mode', 'Payment mode code'],
              ['gateway_bank', 'Bank code'],
              ['browser', 'Browser code'],
            ] as const
          ).map(([key, label]) => (
            <Field key={key} label={label} error={codeError(draft[key])}>
              {(props) => (
                <input
                  {...props}
                  type="text"
                  inputMode="numeric"
                  value={draft[key]}
                  onChange={(event) => set(key, event.target.value.trim())}
                />
              )}
            </Field>
          ))}
        </div>

        <Field label="Payer id (optional)" help="Lets rules count this payer’s recent payments.">
          {(props) => (
            <input {...props} type="text" maxLength={80} value={draft.payer_id} onChange={(event) => set('payer_id', event.target.value)} />
          )}
        </Field>

        {canChange && (
          <div className="record">
            <Field label="Payment id" error={errorFor('id')}>
              {(props) => <input {...props} type="text" className="mono" value={id} onChange={(event) => setId(event.target.value)} />}
            </Field>
            <button type="submit" className="button button-primary" disabled={!fields || record.isPending}>
              {record.isPending ? 'Recording' : 'Record payment'}
            </button>
          </div>
        )}
        {record.isError && recordErrors.length === 0 && (
          <p className="field-error" role="alert">
            {record.error.message}
          </p>
        )}
      </form>

      <section className="panel check-result" aria-labelledby="result-title" aria-busy={score.isFetching}>
        <h2 id="result-title" className="visually-hidden">
          Result
        </h2>
        {score.isError ? (
          <p className="notice" role="alert">
            {score.error.message}
          </p>
        ) : score.data && fields ? (
          <>
            <div className="check-verdict">
              <Seal payment={fields} rank={score.data.model_rank} outcome={score.data.outcome} size={208} />
              <div role="status">
                <Tag tone={OUTCOMES[score.data.outcome].tone}>{OUTCOMES[score.data.outcome].label}</Tag>
                <p>{explain(score.data)}</p>
                <p className="field-help">{canChange ? 'Nothing is saved until you record it.' : 'Nothing is saved.'}</p>
              </div>
            </div>
            <Evidence {...score.data} rank={score.data.model_rank} rulesChecked={score.data.rules_checked} />
          </>
        ) : (
          <p className="notice">Fill in the fields to see how this payment would be handled.</p>
        )}
      </section>
    </div>
  )
}
