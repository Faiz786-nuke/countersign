import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'
import { ActivityList } from '../components/ActivityList'
import { DayChart } from '../components/DayChart'
import { HourChart } from '../components/HourChart'
import { ChartPanel, Failed, Loading, Segmented, TableScroll } from '../components/ui'
import { api } from '../lib/api'
import { channelLabel, formatDay, formatHour, formatMoneyRough, formatNumber, formatPercent } from '../lib/format'
import { useTitle } from '../lib/hooks'
import type { Detection, Dimension, Insights } from '../lib/types'

const PERIODS = [
  { value: '1', label: 'Last day' },
  { value: '3', label: '3 days' },
  { value: '7', label: '7 days' },
]

export function Overview() {
  useTitle('Overview')
  const [params, setParams] = useSearchParams()
  const period = PERIODS.some((p) => p.value === params.get('days')) ? params.get('days')! : '7'
  const days = Number(period)
  const insights = useQuery({
    queryKey: ['insights', days],
    queryFn: () => api.insights(days),
    placeholderData: keepPreviousData,
  })
  const activity = useQuery({ queryKey: ['activity', 'all'], queryFn: () => api.activity({ limit: 7 }) })
  const change = (key: string, value: string, fallback: string) => {
    const next = new URLSearchParams(params)
    if (value === fallback) next.delete(key)
    else next.set(key, value)
    setParams(next, { replace: true })
  }

  if (insights.isPending) return <Loading label="Loading the overview" />
  if (insights.isError) return <Failed error={insights.error} retry={() => void insights.refetch()} />
  const data = insights.data
  if (data.payments === 0) {
    return (
      <div className="notice">
        <p>No payments have been recorded yet.</p>
        <Link className="button" to="/check">
          Check a payment
        </Link>
      </div>
    )
  }
  return (
    <div className="page" aria-busy={insights.isPlaceholderData}>
      <div className="page-head">
        <h1>
          {data.open_cases === 0
            ? 'No open cases'
            : `${formatNumber(data.open_cases)} open ${data.open_cases === 1 ? 'case' : 'cases'}, worth ${formatMoneyRough(data.open_amount)}`}
        </h1>
        <Segmented label="Period" value={period} onChange={(value) => change('days', value, '7')} options={PERIODS} />
      </div>
      <p className="lede">
        {formatNumber(data.flagged)} of {formatNumber(data.payments)} payments were flagged (
        {formatPercent(data.flagged / data.payments)}){' '}
        {data.days.length === 1 ? `on ${formatDay(data.days[0]!.day)}` : `over ${data.days.length} days`}.{' '}
        {formatMoneyRough(data.confirmed_amount)} is confirmed fraud.
      </p>

      <div className="columns">
        <Results detection={data.detection} />
        <section className="panel">
          <h2>Latest decisions and changes</h2>
          {activity.data?.length === 0 && <p className="muted">Nobody has decided a case or changed a rule yet.</p>}
          {activity.data && <ActivityList items={activity.data} />}
        </section>
      </div>
      <Days data={data} />
      <div className="columns">
        <Hours data={data} />
        <Concentration
          days={days}
          by={(params.get('by') ?? 'browser') as Dimension}
          onChange={(by) => change('by', by, 'browser')}
        />
      </div>
      <Sources data={data} />
    </div>
  )
}

/** Flags against what people decided. Unknowns are shown as unknown, not counted as correct. */
function Results({ detection: d }: { detection: Detection }) {
  const decided = d.caught + d.false_alarms
  const known = d.caught + d.missed
  return (
    <section className="panel">
      <h2>Are the flags right?</h2>
      <table className="results">
        <thead>
          <tr>
            <td />
            <th scope="col">Was fraud</th>
            <th scope="col">Was fine</th>
            <th scope="col">Not known</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Flagged</th>
            <td>
              <strong>{formatNumber(d.caught)}</strong> caught
            </td>
            <td>
              <strong>{formatNumber(d.false_alarms)}</strong> false alarms
            </td>
            <td>
              <strong>{formatNumber(d.undecided)}</strong> not decided
            </td>
          </tr>
          <tr>
            <th scope="row">Let through</th>
            <td>
              <strong>{formatNumber(d.missed)}</strong> missed
            </td>
            <td colSpan={2}>
              <strong>{formatNumber(d.passed - d.missed)}</strong> not confirmed as fraud
            </td>
          </tr>
        </tbody>
      </table>
      <ul className="limits">
        <li>
          {decided === 0
            ? 'No flagged payment has been decided yet.'
            : `${formatPercent(d.caught / decided)} of decided flags were fraud (precision).`}
        </li>
        <li>
          {known === 0
            ? 'No fraud has been confirmed yet.'
            : `${formatNumber(d.caught)} of ${formatNumber(known)} known ${known === 1 ? 'fraud was' : 'frauds were'} flagged (recall).`}
        </li>
      </ul>
      <p className="muted">
        Fraud that nobody <Link to="/reports">reports</Link> stays invisible here, and the demo flatters the model.{' '}
        <Link to="/model">See its tested results</Link>.
      </p>
    </section>
  )
}

function Days({ data }: { data: Insights }) {
  return (
    <ChartPanel
      title="Flagged payments by day"
      chart={<DayChart days={data.days} />}
      table={
        <table>
          <thead>
            <tr>
              <th scope="col">Day</th>
              <th scope="col" className="num">Sent to review</th>
              <th scope="col" className="num">Blocked</th>
              <th scope="col" className="num">All payments</th>
            </tr>
          </thead>
          <tbody>
            {data.days.map((day) => (
              <tr key={day.day}>
                <th scope="row">{formatDay(day.day)}</th>
                <td className="num">{formatNumber(day.review)}</td>
                <td className="num">{formatNumber(day.blocked)}</td>
                <td className="num">{formatNumber(day.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      }
    />
  )
}

function Hours({ data }: { data: Insights }) {
  const busiest = data.hours.reduce((most, hour) => (hour.flagged > most.flagged ? hour : most))
  return (
    <ChartPanel
      title="Flagged payments by hour"
      note={busiest.flagged > 0 ? `The busiest hour starts at ${formatHour(busiest.hour)}. Plan reviewers around it.` : 'Nothing was flagged.'}
      chart={<HourChart hours={data.hours} />}
      table={
        <table>
          <thead>
            <tr>
              <th scope="col">Hour</th>
              <th scope="col" className="num">Flagged</th>
              <th scope="col" className="num">All payments</th>
            </tr>
          </thead>
          <tbody>
            {data.hours.filter((hour) => hour.total > 0).map((hour) => (
              <tr key={hour.hour}>
                <th scope="row">{formatHour(hour.hour)}</th>
                <td className="num">{formatNumber(hour.flagged)}</td>
                <td className="num">{formatNumber(hour.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      }
    />
  )
}

const DIMENSIONS: { value: Dimension; label: string }[] = [
  { value: 'browser', label: 'Browser' },
  { value: 'channel', label: 'Channel' },
  { value: 'payment_mode', label: 'Payment mode' },
  { value: 'gateway_bank', label: 'Bank' },
  { value: 'payer_id', label: 'Payer' },
  { value: 'payee_id', label: 'Payee' },
]

function Concentration({ by, days, onChange }: { by: Dimension; days: number; onChange: (by: Dimension) => void }) {
  const dimension = DIMENSIONS.find((d) => d.value === by) ?? DIMENSIONS[0]!
  const breakdown = useQuery({
    queryKey: ['insights', 'breakdown', dimension.value, days],
    queryFn: () => api.breakdown(dimension.value, days),
    placeholderData: keepPreviousData,
  })
  const isId = by === 'payer_id' || by === 'payee_id'
  const name = (value: string | null) => {
    if (value === null) return 'Unknown'
    if (by === 'channel') return channelLabel(value)
    return isId ? value : `Code ${value}`
  }
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Where flags concentrate</h2>
        <select aria-label="Group by" value={dimension.value} onChange={(event) => onChange(event.target.value as Dimension)}>
          {DIMENSIONS.map((d) => (
            <option key={d.value} value={d.value}>
              {d.label}
            </option>
          ))}
        </select>
      </div>
      {breakdown.isError && <Failed error={breakdown.error} retry={() => void breakdown.refetch()} />}
      {breakdown.data && (
        <>
          <TableScroll label="Where flags concentrate">
            <table>
              <thead>
                <tr>
                  <th scope="col">{dimension.label}</th>
                  <th scope="col" className="num">Flagged</th>
                  <th scope="col" className="num">Of payments</th>
                  <th scope="col" className="num">Share</th>
                  <th scope="col" className="num">Fraud</th>
                </tr>
              </thead>
              <tbody>
                {breakdown.data.rows.map((row) => (
                  <tr key={row.value}>
                    <th scope="row">
                      {isId && row.value ? <Link to={`/?status=all&q=${encodeURIComponent(row.value)}`}>{name(row.value)}</Link> : name(row.value)}
                    </th>
                    <td className="num">{formatNumber(row.flagged)}</td>
                    <td className="num">{formatNumber(row.payments)}</td>
                    <td className="num">{formatPercent(row.flagged / row.payments)}</td>
                    <td className="num">{formatNumber(row.confirmed)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
          {breakdown.data.groups > breakdown.data.rows.length && (
            <p className="muted">
              The {breakdown.data.rows.length} most flagged of {formatNumber(breakdown.data.groups)}.
            </p>
          )}
        </>
      )}
    </section>
  )
}

function Sources({ data }: { data: Insights }) {
  const most = Math.max(1, ...data.sources.map((source) => source.flagged))
  return (
    <section className="panel">
      <h2>What opens cases</h2>
      <p className="muted">A payment that matches two rules counts for both.</p>
      {data.sources.length === 0 ? (
        <p className="notice">No case was opened in this period.</p>
      ) : (
        <TableScroll label="Sources">
          <table className="sources">
            <thead>
              <tr>
                <th scope="col">Source</th>
                <th scope="col">Cases</th>
                <th scope="col" className="num">Open</th>
                <th scope="col" className="num">Confirmed fraud</th>
                <th scope="col" className="num">Released</th>
                <th scope="col" className="num">Fraud among decided</th>
              </tr>
            </thead>
            <tbody>
              {data.sources.map((source) => {
                const decided = source.confirmed + source.released
                return (
                  <tr key={source.name}>
                    <th scope="row">{source.name}</th>
                    <td>
                      <span className="bar-cell">
                        <span className="bar" style={{ width: `${(source.flagged / most) * 100}%` }} />
                        <span>{formatNumber(source.flagged)}</span>
                      </span>
                    </td>
                    <td className="num">{formatNumber(source.open)}</td>
                    <td className="num">{formatNumber(source.confirmed)}</td>
                    <td className="num">{formatNumber(source.released)}</td>
                    <td className="num">{decided ? formatPercent(source.confirmed / decided) : 'None decided'}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </TableScroll>
      )}
    </section>
  )
}
