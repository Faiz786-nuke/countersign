import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { ActivityList } from '../components/ActivityList'
import { RuleEditor } from '../components/RuleEditor'
import { useToast } from '../components/Toasts'
import { EffectTag, Failed, Loading, TableScroll } from '../components/ui'
import { api } from '../lib/api'
import { formatNumber } from '../lib/format'
import { useTitle } from '../lib/hooks'
import { useCanChange } from '../lib/me'
import { useRefresh } from '../lib/refresh'
import type { Rule } from '../lib/types'

const STARTERS = [
  { name: 'Many payments in an hour', condition: 'payer_count_1h >= 5' },
  { name: 'Mobile in the small hours', condition: 'channel == "mobile" and hour < 5 and amount > 1000' },
  { name: 'Rare browser, large amount', condition: 'browser not in [12, 2766] and amount > 5000' },
]

export function Rules() {
  useTitle('Rules')
  const toast = useToast()
  const [editing, setEditing] = useState<Rule | 'new' | null>(null)
  const [start, setStart] = useState<(typeof STARTERS)[number]>()
  const rules = useQuery({ queryKey: ['rules'], queryFn: api.rules })
  const changes = useQuery({ queryKey: ['activity', 'rule'], queryFn: () => api.activity({ subject: 'rule', limit: 6 }) })
  const refresh = useRefresh()
  const canChange = useCanChange()
  const write = (starter?: (typeof STARTERS)[number]) => {
    setStart(starter)
    setEditing('new')
  }

  const toggle = useMutation({
    mutationFn: (rule: Rule) => api.updateRule(rule.id, { enabled: !rule.enabled }),
    onSuccess: (rule) => toast(`“${rule.name}” is ${rule.enabled ? 'on' : 'off'}`),
    onError: (error) => toast(error.message),
    onSettled: refresh,
  })
  const remove = useMutation({
    mutationFn: (rule: Rule) => api.deleteRule(rule.id),
    onSuccess: (_, { name, condition, effect, enabled }) =>
      toast(`“${name}” deleted`, {
        label: 'Undo',
        run: () => void api.createRule({ name, condition, effect, enabled }).then(refresh, (e: Error) => toast(e.message)),
      }),
    onError: (error) => toast(error.message),
    onSettled: refresh,
  })

  return (
    <div className="page">
      <div className="page-head">
        <h1>Rules</h1>
        <button type="button" className="button button-primary" onClick={() => write()}>
          {canChange ? 'New rule' : 'Try a rule'}
        </button>
      </div>
      <p className="lede">
        Every payment is checked against every rule that is on. New and edited rules apply to payments from then on.
      </p>

      {rules.isPending && <Loading label="Loading rules" />}
      {rules.isError && <Failed error={rules.error} retry={() => void rules.refetch()} />}
      {rules.data?.length === 0 && (
        <p className="notice">There are no rules, so only the ranking model is flagging payments.</p>
      )}
      <ul className="rules">
        {rules.data?.map((rule) => (
          <li key={rule.id} data-off={!rule.enabled}>
            <button
              type="button"
              role="switch"
              className="switch"
              aria-checked={rule.enabled}
              aria-label={rule.name}
              disabled={!canChange || (toggle.isPending && toggle.variables.id === rule.id)}
              onClick={() => toggle.mutate(rule)}
            />
            <div className="rule-text">
              <p className="rule-name">
                {rule.name} <EffectTag effect={rule.effect} />
              </p>
              <code>{rule.condition}</code>
            </div>
            <p className="rule-hits">
              {rule.hits === 0 ? 'No matches yet' : `${formatNumber(rule.hits)} ${rule.hits === 1 ? 'match' : 'matches'}`}
              {rule.confirmed + rule.released > 0 && (
                <span>
                  {formatNumber(rule.confirmed)} fraud, {formatNumber(rule.released)} released
                </span>
              )}
            </p>
            {canChange && (
              <div className="rule-actions">
                <button type="button" className="button" aria-label={`Edit ${rule.name}`} onClick={() => setEditing(rule)}>
                  Edit
                </button>
                <button
                  type="button"
                  className="button button-quiet"
                  aria-label={`Delete ${rule.name}`}
                  onClick={() => remove.mutate(rule)}
                >
                  Delete
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>

      <section>
        <h2>When several rules match</h2>
        <ol className="stages">
          <li>
            <h3>
              <EffectTag effect="block" /> comes first
            </h3>
            <p>Stops the payment and opens a case, whatever else matched.</p>
          </li>
          <li>
            <h3>
              Then <EffectTag effect="allow" />
            </h3>
            <p>Lets it through. It also overrules the model, so keep it narrow.</p>
          </li>
          <li>
            <h3>
              Then <EffectTag effect="review" />
            </h3>
            <p>Opens a case for someone to decide.</p>
          </li>
          <li>
            <h3>No match</h3>
            <p>The ranking model may ask for a review. It can never block.</p>
          </li>
        </ol>
      </section>

      <FieldGuide onStart={write} />

      {changes.data && changes.data.length > 0 && (
        <section className="panel">
          <h2>Recent changes</h2>
          <ActivityList items={changes.data} />
        </section>
      )}

      {editing && (
        <RuleEditor
          rule={editing === 'new' ? null : editing}
          start={start}
          onClose={() => setEditing(null)}
          onFailed={refresh}
          onSaved={(rule) => {
            setEditing(null)
            refresh()
            toast(`“${rule.name}” saved`)
          }}
        />
      )}
    </div>
  )
}

/** What a condition can use, and somewhere to start from. */
function FieldGuide({ onStart }: { onStart: (starter: (typeof STARTERS)[number]) => void }) {
  const fields = useQuery({ queryKey: ['rule-fields'], queryFn: api.ruleFields, staleTime: Infinity })
  return (
    <section className="panel">
      <h2>What a rule can look at</h2>
      <TableScroll label="Fields a rule can use">
        <table className="fields">
          <thead>
            <tr>
              <th scope="col">Field</th>
              <th scope="col">Meaning</th>
              <th scope="col">Example</th>
            </tr>
          </thead>
          <tbody>
            {fields.data?.map((field) => (
              <tr key={field.name}>
                <th scope="row">
                  <code>{field.name}</code>
                </th>
                <td>{field.description}</td>
                <td>
                  <code className="muted">{field.example}</code>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableScroll>
      <h3>Start from an example</h3>
      <div className="examples">
        {STARTERS.map((starter) => (
          <button key={starter.name} type="button" className="chip" onClick={() => onStart(starter)}>
            {starter.name}
          </button>
        ))}
      </div>
    </section>
  )
}
