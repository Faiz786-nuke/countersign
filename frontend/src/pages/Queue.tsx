import { useInfiniteQuery } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { Failed, Loading, StandingTag } from '../components/ui'
import { api } from '../lib/api'
import { formatMoney, formatNumber, formatTime } from '../lib/format'
import { useDebounced, useMediaQuery, useShortcuts, useTitle } from '../lib/hooks'
import type { PaymentSummary, Sort, StatusFilter } from '../lib/types'
import { CaseView } from './CaseView'

const PAGE = 40
const FILTERS: { value: StatusFilter; label: string }[] = [
  { value: 'open', label: 'Open' },
  { value: 'confirmed_fraud', label: 'Confirmed fraud' },
  { value: 'released', label: 'Released' },
  { value: 'all', label: 'All payments' },
]

export function Queue() {
  useTitle('Queue')
  const navigate = useNavigate()
  const wide = useMediaQuery('(min-width: 900px)')
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const status = (params.get('status') ?? 'open') as StatusFilter
  const sort = (params.get('sort') ?? 'risk') as Sort
  const q = params.get('q') ?? ''
  const search = useDebounced(q.trim())

  const list = useInfiniteQuery({
    queryKey: ['payments', 'queue', status, sort, search],
    queryFn: ({ pageParam }) => api.payments({ status, sort, q: search, limit: PAGE, offset: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((sum, page) => sum + page.items.length, 0)
      return loaded < last.total && last.items.length ? loaded : undefined
    },
    refetchInterval: 15_000,
  })
  const items = list.data?.pages.flatMap((page) => page.items) ?? []
  const total = list.data?.pages[0]?.total ?? 0

  // On a wide screen the first case opens by itself. On a phone the list comes first.
  const selected = id ?? (wide ? items[0]?.id : undefined)
  const position = items.findIndex((item) => item.id === selected)
  const suffix = params.size ? `?${params}` : ''
  const open = (item: PaymentSummary | undefined) => item && void navigate(`/cases/${item.id}${suffix}`)

  // Keys can arrive faster than pages render, so step from the last case asked for, not the last one drawn.
  const cursor = useRef(selected)
  useEffect(() => {
    cursor.current = selected
  }, [selected])
  const step = (by: 1 | -1) => {
    const next = items[items.findIndex((item) => item.id === cursor.current) + by]
    if (!next) return
    cursor.current = next.id
    open(next)
  }
  useShortcuts({ j: () => step(1), k: () => step(-1) })

  const selectedRow = useRef<HTMLAnchorElement>(null)
  useEffect(() => {
    // Braces matter: newer browsers return a promise here, and React would try to call it as a cleanup.
    selectedRow.current?.scrollIntoView({ block: 'nearest' })
  }, [selected])

  const change = (key: string, value: string, fallback: string) => {
    const next = new URLSearchParams(params)
    if (value === fallback) next.delete(key)
    else next.set(key, value)
    if (key === 'q') setParams(next, { replace: true })
    else void navigate(`/${next.size ? `?${next}` : ''}`)
  }

  /** After a decision the case leaves this list, so move to its neighbour. */
  const advance = () => {
    if (status !== 'open' || position < 0) return
    const neighbour = items[position + 1] ?? items[position - 1]
    if (neighbour && wide) open(neighbour)
    else void navigate(`/${suffix}`)
  }

  return (
    <div className="queue" data-case={Boolean(id)}>
      <h1 className="visually-hidden">Queue</h1>
      <section className="queue-list" aria-label="Payments">
        <div className="queue-controls">
          <div className="queue-selects">
            <select
              aria-label="Show"
              value={status}
              onChange={(event) => change('status', event.target.value, 'open')}
            >
              {FILTERS.map((filter) => (
                <option key={filter.value} value={filter.value}>
                  {filter.label}
                </option>
              ))}
            </select>
            <select aria-label="Sort by" value={sort} onChange={(event) => change('sort', event.target.value, 'risk')}>
              <option value="risk">Riskiest first</option>
              <option value="newest">Newest first</option>
              <option value="amount">Largest first</option>
            </select>
          </div>
          <input
            type="search"
            aria-label="Filter by payment, payer or payee id"
            placeholder="Filter by id"
            value={q}
            onChange={(event) => change('q', event.target.value, '')}
          />
          <p className="queue-count muted" role="status">
            {list.isPending ? 'Loading' : `${formatNumber(total)} ${total === 1 ? 'payment' : 'payments'}`}
          </p>
        </div>

        {list.isError && <Failed error={list.error} retry={() => void list.refetch()} />}
        {list.isPending && <Loading label="Loading the queue" />}
        {list.isSuccess && items.length === 0 && <EmptyQueue status={status} searching={Boolean(search)} />}

        <ul className="rows">
          {items.map((item) => (
            <li key={item.id}>
              <Link
                ref={item.id === selected ? selectedRow : null}
                to={`/cases/${item.id}${suffix}`}
                className="row"
                aria-current={item.id === selected ? 'true' : undefined}
              >
                <span className="row-amount">{formatMoney(item.amount)}</span>
                <StandingTag payment={item} />
                <span className="row-reason">{item.reason}</span>
                <span className="row-meta">
                  <code>{item.id}</code>
                  <time dateTime={item.occurred_at}>{formatTime(item.occurred_at)}</time>
                </span>
              </Link>
            </li>
          ))}
        </ul>
        {list.hasNextPage && (
          <button
            type="button"
            className="button rows-more"
            disabled={list.isFetchingNextPage}
            onClick={() => void list.fetchNextPage()}
          >
            {list.isFetchingNextPage ? 'Loading' : `Show more (${formatNumber(total - items.length)} left)`}
          </button>
        )}
      </section>

      <section className="queue-case" aria-label="Case">
        {id && (
          <Link className="back-link" to={`/${suffix}`}>
            Back to the queue
          </Link>
        )}
        {selected ? (
          <CaseView key={selected} id={selected} onDecided={advance} />
        ) : (
          wide && !list.isPending && <p className="notice">Pick a payment to see its details.</p>
        )}
      </section>
    </div>
  )
}

function EmptyQueue({ status, searching }: { status: StatusFilter; searching: boolean }) {
  if (searching) return <p className="notice">No payment here has an id like that. Try “All payments”.</p>
  if (status === 'open') {
    return (
      <div className="notice">
        <p>The queue is clear. New cases appear here when a rule or the model flags a payment.</p>
        <Link className="button" to="/check">
          Check a payment
        </Link>
      </div>
    )
  }
  return <p className="notice">Nothing here yet.</p>
}
