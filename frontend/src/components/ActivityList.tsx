import { Link } from 'react-router'
import { byWhom, formatMoney, formatTime } from '../lib/format'
import type { Activity } from '../lib/types'

const VERBS: Record<Activity['kind'], string> = {
  confirm_fraud: 'confirmed as fraud',
  release: 'released',
  reopen: 'reopened',
  reported: 'reported as fraud',
  created: 'added',
  updated: 'changed',
  deleted: 'deleted',
}

/** What people did, newest first. */
export function ActivityList({ items }: { items: Activity[] }) {
  return (
    <ol className="history">
      {items.map((item) => (
        <li key={item.id}>
          <span>
            {item.subject_type === 'payment' ? (
              <Link to={`/cases/${item.subject_id}?status=all`}>
                {item.amount === null ? item.subject_id : formatMoney(item.amount)}
              </Link>
            ) : (
              <strong>{item.name ?? 'A deleted rule'}</strong>
            )}{' '}
            {VERBS[item.kind]}
            {byWhom(item.actor)}
          </span>
          <time className="muted" dateTime={item.at}>
            {formatTime(item.at)}
          </time>
        </li>
      ))}
    </ol>
  )
}
