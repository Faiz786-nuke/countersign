import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { api, ApiError } from '../lib/api'
import { formatMoney, formatNumber, formatPercent } from '../lib/format'
import { useDebounced } from '../lib/hooks'
import { useCanChange } from '../lib/me'
import type { Backtest, Effect, Rule } from '../lib/types'
import { Dialog, EFFECTS, Field, Segmented, StandingTag } from './ui'

interface Props {
  rule: Rule | null
  /** Something to begin a new rule from. */
  start?: { name: string; condition: string } | undefined
  onClose: () => void
  /** Saving can fail because someone else changed the rule. The list behind should then show their version. */
  onFailed: () => void
  onSaved: (rule: Rule) => void
}

export function RuleEditor({ rule, start, onClose, onFailed, onSaved }: Props) {
  const [name, setName] = useState(rule?.name ?? start?.name ?? '')
  const [condition, setCondition] = useState(rule?.condition ?? start?.condition ?? '')
  const [effect, setEffect] = useState<Effect>(rule?.effect ?? 'review')
  const box = useRef<HTMLTextAreaElement>(null)
  const canChange = useCanChange()

  const fields = useQuery({ queryKey: ['rule-fields'], queryFn: api.ruleFields, staleTime: Infinity })
  const settled = useDebounced(condition.trim(), 250)
  const test = useQuery({
    queryKey: ['backtest', settled],
    queryFn: ({ signal }) => api.backtest(settled, signal),
    enabled: settled !== '',
    placeholderData: keepPreviousData,
  })
  const save = useMutation({
    mutationFn: () => {
      const draft = { name: name.trim(), condition: condition.trim(), effect }
      return rule ? api.updateRule(rule.id, { ...draft, seen: rule.updated_at }) : api.createRule({ ...draft, enabled: true })
    },
    onSuccess: onSaved,
    onError: onFailed,
  })

  const problem = settled && test.error instanceof ApiError ? test.error : null
  const insert = (text: string) => {
    const at = box.current?.selectionStart ?? condition.length
    const before = condition.slice(0, at)
    const gap = before && !/[\s([]$/.test(before) ? ' ' : ''
    setCondition(before + gap + text + condition.slice(at))
    requestAnimationFrame(() => {
      const end = at + gap.length + text.length
      box.current?.focus()
      box.current?.setSelectionRange(end, end)
    })
  }
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (canChange) save.mutate()
  }

  return (
    <Dialog label={rule ? `Edit ${rule.name}` : 'New rule'} className="editor" onClose={onClose}>
      <form onSubmit={submit}>
        <h2>{rule ? 'Edit rule' : 'New rule'}</h2>
        <Field label="Name" help="Analysts see this as the reason a payment was flagged.">
          {(props) => (
            <input {...props} type="text" required maxLength={80} value={name} onChange={(event) => setName(event.target.value)} />
          )}
        </Field>

        <Field
          label="Condition"
          error={problem ? `${problem.message}${problem.column ? ` (character ${problem.column})` : ''}` : undefined}
          help={'Compare fields with values, and join comparisons with and, or, not.'}
        >
          {(props) => (
            <textarea
              {...props}
              ref={box}
              className="mono"
              rows={3}
              required
              maxLength={500}
              spellCheck={false}
              placeholder="amount > 50000 and hour < 5"
              value={condition}
              onChange={(event) => setCondition(event.target.value)}
            />
          )}
        </Field>
        <div className="examples" aria-label="Insert a field">
          {fields.data?.map((field) => (
            <button key={field.name} type="button" className="chip mono" title={field.description} onClick={() => insert(field.name)}>
              {field.name}
            </button>
          ))}
        </div>

        <div className="field">
          <span className="field-label">When it matches</span>
          <Segmented
            label="When it matches"
            value={effect}
            onChange={setEffect}
            options={(Object.keys(EFFECTS) as Effect[]).map((value) => ({ value, label: EFFECTS[value].label }))}
          />
          <p className="field-help">{EFFECTS[effect].help}</p>
        </div>

        <BacktestResult test={problem || !settled ? undefined : test.data} />

        {save.isError && (
          <p className="field-error" role="alert">
            {save.error.message}
          </p>
        )}
        <div className="dialog-actions">
          <button type="button" className="button" onClick={onClose}>
            {canChange ? 'Cancel' : 'Close'}
          </button>
          {canChange && (
            <button
              type="submit"
              className="button button-primary"
              disabled={save.isPending || Boolean(problem) || !condition.trim() || !name.trim()}
            >
              Save rule
            </button>
          )}
        </div>
      </form>
    </Dialog>
  )
}

/** Above this share a rule stops being a signal and becomes a second queue. */
const NOISY = 0.05

function BacktestResult({ test }: { test: Backtest | undefined }) {
  if (!test) {
    return (
      <div className="backtest" role="status">
        <p className="muted">Write a condition to try it on the payments already recorded.</p>
      </div>
    )
  }
  const share = test.total ? test.matched / test.total : 0
  return (
    <div className="backtest" role="status">
      <p className="backtest-count">
        <strong>{formatNumber(test.matched)}</strong> of {formatNumber(test.total)} recorded payments match (
        {formatPercent(share)})
      </p>
      <div className="meter" data-noisy={share > NOISY} aria-hidden="true">
        <span style={{ width: `${Math.max(share * 100, test.matched ? 0.6 : 0)}%` }} />
      </div>
      {share > NOISY && <p className="backtest-warning">That is a lot to review. Consider narrowing it.</p>}
      {test.matched > 0 && (
        <p className="muted">
          {formatNumber(test.already_flagged)} of them were already flagged. It covers {test.confirmed_fraud} of the{' '}
          {test.confirmed_fraud_total} confirmed frauds.
        </p>
      )}
      {test.sample.length > 0 && (
        <ul className="backtest-sample">
          {test.sample.slice(0, 3).map((payment) => (
            <li key={payment.id}>
              <code>{payment.id}</code>
              <span>{formatMoney(payment.amount)}</span>
              <StandingTag payment={payment} />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
