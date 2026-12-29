import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { RankMeter } from '../components/RankMeter'
import { Seal } from '../components/Seal'
import { EffectTag, Failed, Loading, Segmented, TableScroll, Tag } from '../components/ui'
import { api } from '../lib/api'
import { EXAMPLES, toFields } from '../lib/draft'
import { channelLabel, explain, fieldLabel, formatHour, formatMoney, formatNumber, formatRank, OUTCOMES } from '../lib/format'
import { useTitle } from '../lib/hooks'

export function About() {
  useTitle('How it works')
  const model = useQuery({ queryKey: ['model'], queryFn: api.model, staleTime: Infinity })
  const data = model.data?.dataset
  return (
    <div className="page">
      <h1>How Countersign works</h1>
      <p className="lede">
        It checks each payment against rules and a model, and sends the doubtful ones to a person. It began as a DTU
        Hackathon 2025 prototype. We audited that, then rebuilt it.
      </p>

      <FollowPayment />

      <section>
        <h2>How it is built</h2>
        <div className="layers">
          <div className="layer">
            <h3>Browser</h3>
            <p>React and TypeScript. What you are looking at lives in the address bar, so any view can be linked to.</p>
          </div>
          <p className="layer-link">JSON over HTTP, one versioned API</p>
          <div className="layer layer-group">
            <h3>One FastAPI service</h3>
            <div className="layer">
              <h4>API</h4>
              <p>Checks input, names the person asking, and gives every error the same shape.</p>
            </div>
            <div className="layer">
              <h4>Services</h4>
              <p>Scoring, cases, rules, fraud reports, imports and the overview’s numbers.</p>
            </div>
            <div className="layer-row">
              <div className="layer">
                <h4>Domain</h4>
                <p>The rule language and the decision policy. Knows nothing about databases or the web.</p>
              </div>
              <div className="layer">
                <h4>Model</h4>
                <p>One pipeline for training and scoring, so the two cannot drift apart.</p>
              </div>
              <div className="layer">
                <h4>Database</h4>
                <p>Payments, rules, cases, and a history that is only added to.</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="panel">
        <h2>What the audit changed</h2>
        <TableScroll label="What the audit changed">
          <table className="changes">
            <thead>
              <tr>
                <th scope="col">The prototype</th>
                <th scope="col">Now</th>
              </tr>
            </thead>
            <tbody>
              {CHANGES.map(([before, after]) => (
                <tr key={before}>
                  <td>{before}</td>
                  <td>{after}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableScroll>
      </section>

      <div className="columns">
        <section className="panel">
          <h2>What it runs on</h2>
          <dl className="details">
            <div>
              <dt>Service</dt>
              <dd>Python, FastAPI, SQLAlchemy, Alembic</dd>
            </div>
            <div>
              <dt>Client</dt>
              <dd>React, TypeScript, TanStack Query, Vite</dd>
            </div>
            <div>
              <dt>Model</dt>
              <dd>{model.data ? `${model.data.algorithm}, scikit-learn ${model.data.sklearn}` : 'scikit-learn'}</dd>
            </div>
            <div>
              <dt>Data</dt>
              <dd>{data ? `${formatNumber(data.rows)} payments, ${data.frauds} of them fraud` : 'The hackathon dataset'}</dd>
            </div>
            <div>
              <dt>Charts and seal</dt>
              <dd>Hand-written SVG, no chart library</dd>
            </div>
            <div>
              <dt>Design</dt>
              <dd>CSS generated from one DESIGN.md</dd>
            </div>
          </dl>
          <p>
            <a href="/docs">Browse the API</a>
          </p>
        </section>
        <section className="panel">
          <h2>What it does not do yet</h2>
          <ul className="limits">
            <li>Accounts are listed in the settings, not managed here, and cases cannot be assigned to a person.</li>
            <li>It is tested on SQLite and Postgres, but has never carried real payments.</li>
            <li>
              The model has seen {data ? `${data.frauds} frauds` : 'very few frauds'}, which is enough to sort a queue and
              not to block anyone. <Link to="/model">See how far to trust it</Link>.
            </li>
            <li>Alerts go to the app and to one webhook, such as Slack. There is no email, and no rota.</li>
          </ul>
        </section>
      </div>
    </div>
  )
}

const CHANGES = [
  ['Rules ran as Python code. One web request could run commands on the server.', 'A small rule language that can only compare fields with values.'],
  ['Payments that no rule matched failed to save, and the app still answered “OK”.', 'Every payment is saved with its reasons, and errors use real status codes.'],
  ['A rule called “Unsafe merchant” approved payments, because its name contains “safe”.', 'Each rule states its effect: block, review or allow.'],
  ['Large payments in a CSV file skipped the large-payment rule.', 'Values are converted and checked once, wherever they come from.'],
  ['The model saw differently prepared numbers in training and in use.', 'Both use the same pipeline.'],
  ['Fraud reports were stored and never looked at again.', 'A report opens a case and counts towards the measured results.'],
] as const

/** The real pipeline, run on an example, one stage at a time. */
function FollowPayment() {
  const [label, setLabel] = useState(EXAMPLES[1]!.label)
  const { draft } = EXAMPLES.find((example) => example.label === label)!
  const fields = toFields(draft)!
  const score = useQuery({
    queryKey: ['preview', 'example', label],
    queryFn: ({ signal }) => api.preview(fields, signal),
    placeholderData: keepPreviousData,
  })
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Follow a payment through</h2>
        <Segmented label="Example" value={label} onChange={setLabel} options={EXAMPLES.map((e) => ({ value: e.label, label: e.label }))} />
      </div>
      {score.isPending && <Loading label="Scoring the example" />}
      {score.isError && <Failed error={score.error} retry={() => void score.refetch()} />}
      {score.data && (
        <ol className="stages">
          <li>
            <h3>It arrives</h3>
            <p>
              {formatMoney(fields.amount)} at {formatHour(draft.hour)}
            </p>
            <p className="muted">
              {channelLabel(draft.channel)}, browser {draft.browser}, mode {draft.payment_mode}, bank {draft.gateway_bank}
            </p>
          </li>
          <li>
            <h3>Rules check it</h3>
            {score.data.hits.length === 0 ? (
              <p>None of the {score.data.rules_checked} active rules match.</p>
            ) : (
              score.data.hits.map((hit) => (
                <p key={hit.rule_id}>
                  <EffectTag effect={hit.effect} /> {hit.name}
                </p>
              ))
            )}
          </li>
          <li>
            <h3>The model ranks it</h3>
            <p>{formatRank(score.data.model_rank)}</p>
            <RankMeter rank={score.data.model_rank} />
            {score.data.factors[0] && score.data.model_rank >= 0.5 && (
              <p className="muted">Mostly because of: {fieldLabel(score.data.factors[0].field).toLowerCase()}</p>
            )}
          </li>
          <li>
            <h3>The policy decides</h3>
            <div className="stage-verdict">
              <Seal payment={fields} rank={score.data.model_rank} outcome={score.data.outcome} size={96} />
              <p>
                <Tag tone={OUTCOMES[score.data.outcome].tone}>{OUTCOMES[score.data.outcome].label}</Tag>
              </p>
            </div>
            <p className="muted">{explain(score.data)}</p>
          </li>
        </ol>
      )}
      <p>
        These run on the live system without being saved. <Link to="/check">Try your own payment</Link>.
      </p>
    </section>
  )
}
