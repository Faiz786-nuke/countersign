import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { BudgetChart } from '../components/BudgetChart'
import { Failed, Field, Loading } from '../components/ui'
import { api } from '../lib/api'
import { fieldLabel, formatDate, formatFieldValue, formatNumber } from '../lib/format'
import { useTitle } from '../lib/hooks'
import type { ModelCard } from '../lib/types'

const percent = (share: number) => `${Number((share * 100).toFixed(2))}%`

export function Model() {
  useTitle('Model')
  const model = useQuery({ queryKey: ['model'], queryFn: api.model, staleTime: Infinity })
  if (model.isPending) return <Loading label="Loading the model card" />
  if (model.isError) return <Failed error={model.error} retry={() => void model.refetch()} />
  return <Card card={model.data} />
}

function Card({ card }: { card: ModelCard }) {
  const chosen = card.evaluation.candidates[card.algorithm]!
  const other = Object.entries(card.evaluation.candidates).find(([name]) => name !== card.algorithm)
  const curve = chosen.budget_curve
  const current = Math.max(0, curve.findIndex((point) => point.budget >= card.review_budget))
  const [index, setIndex] = useState(current)
  const point = curve[index]!
  const { dataset, evaluation } = card

  return (
    <div className="page">
      <h1>How far to trust the model</h1>
      <p className="lede">
        It puts the riskiest payments at the top of the queue. It never blocks a payment, because it has only seen{' '}
        {dataset.frauds} frauds.
      </p>

      <section className="panel budget">
        <div className="budget-control">
          <h2>What your time buys</h2>
          <p className="figure">
            {point.caught} <span>of {dataset.frauds} known frauds caught, on average</span>
          </p>
          <p>
            by reviewing {formatNumber(point.reviews)} of {formatNumber(dataset.rows)} payments. Depending on how the
            data was split, it caught between {point.caught_low} and {point.caught_high}.
          </p>
          <Field
            label={`Share of payments you can review: ${percent(point.budget)}`}
            help={index === current ? 'This is the current setting.' : `The current setting is ${percent(card.review_budget)}.`}
          >
            {(props) => (
              <input
                {...props}
                type="range"
                min={0}
                max={curve.length - 1}
                value={index}
                aria-valuetext={`${percent(point.budget)}, ${point.caught} frauds caught`}
                onChange={(event) => setIndex(Number(event.target.value))}
              />
            )}
          </Field>
        </div>
        <BudgetChart
          curve={curve}
          other={other && { name: other[0], curve: other[1].budget_curve }}
          name={card.algorithm}
          frauds={dataset.frauds}
          index={index}
          onPick={setIndex}
        />
      </section>

      <div className="columns">
      <section className="panel">
        <h2>What it looks at</h2>
        <p className="muted">
          Six facts about the payment. It never sees who is paying or being paid.
        </p>
        <table>
          <thead>
            <tr>
              <th scope="col">Fact</th>
              <th scope="col">Typical value</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(card.typical).map(([field, value]) => (
              <tr key={field}>
                <th scope="row">{fieldLabel(field)}</th>
                <td>{formatFieldValue(field, value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="muted">
          To explain a score, each fact is swapped for its typical value. The ones that lower the score most are the reasons
          shown on the case.
        </p>
      </section>
      <div className="stack">
      <section className="panel">
        <h2>Limits</h2>
        <ul className="limits">
          <li>
            All {dataset.frauds} frauds come from {dataset.fraud_payers} payers, between{' '}
            {formatDate(dataset.first_day)} and {formatDate(dataset.last_day)}. Fraud that looks different will not stand out.
          </li>
          <li>
            Browser, bank and payment mode are anonymous codes, so the model can notice that a code is unusual but not
            what it means.
          </li>
          <li>Scores are ranks among ordinary payments. They are not the chance that a payment is fraud.</li>
          <li>
            The demo queue includes the same {dataset.frauds} frauds the final model learned from, so it looks better
            there than it would on new payments. The figures above do not have this problem.
          </li>
        </ul>
      </section>
      <section className="panel">
        <h2>Why there is no accuracy figure</h2>
        <p>
          Calling every payment “not fraud” would be {((1 - dataset.frauds / dataset.rows) * 100).toFixed(2)}% accurate and
          catch nothing. So the model is judged on how many frauds it brings to the top of a queue that people have time to
          read.
        </p>
      </section>
      </div>
      </div>

      <LiveResults />

      <section className="panel">
        <h2>How it was measured</h2>
        <dl className="details">
          <div>
            <dt>Method</dt>
            <dd>{evaluation.method}</dd>
          </div>
          <div>
            <dt>Average precision</dt>
            <dd>
              {chosen.average_precision}, against {evaluation.base_rate} for guessing
            </dd>
          </div>
          <div>
            <dt>Algorithm</dt>
            <dd>
              {card.algorithm}, scikit-learn {card.sklearn}
            </dd>
          </div>
          <div>
            <dt>Version</dt>
            <dd>
              <code>{card.version}</code>, trained {formatDate(card.trained_at)}
            </dd>
          </div>
        </dl>
      </section>
    </div>
  )
}

const SOURCE = 'Ranking model'

/** How the model's own flags have turned out on this desk. */
function LiveResults() {
  const insights = useQuery({ queryKey: ['insights', 90], queryFn: () => api.insights(90) })
  const own = insights.data?.sources.find((source) => source.name === SOURCE)
  if (!own) return null
  return (
    <section className="panel">
      <h2>On this desk so far</h2>
      <p>
        The model alone sent {formatNumber(own.flagged)} payments to review. So far {formatNumber(own.confirmed)} were
        confirmed as fraud and {formatNumber(own.released)} were released. {formatNumber(own.open)} are waiting in the{' '}
        <Link to="/">queue</Link>.
      </p>
    </section>
  )
}
