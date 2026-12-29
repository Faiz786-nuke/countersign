import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../lib/api'
import { formatMoney } from '../lib/format'
import { useDebounced } from '../lib/hooks'
import { toggleTheme } from '../lib/theme'
import type { PaymentSummary } from '../lib/types'
import { Dialog, StandingTag } from './ui'

interface Item {
  key: string
  label: string
  run: () => void
  payment?: PaymentSummary
}

export const PAGES: { path: string; label: string; short?: string }[] = [
  { path: '/', label: 'Queue' },
  { path: '/check', label: 'Check a payment', short: 'Check' },
  { path: '/rules', label: 'Rules' },
  { path: '/reports', label: 'Fraud reports', short: 'Reports' },
  { path: '/overview', label: 'Overview' },
  { path: '/model', label: 'Model' },
  { path: '/about', label: 'How it works' },
]

export function CommandPalette({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const search = useDebounced(query.trim(), 150)
  const payments = useQuery({
    queryKey: ['payments', 'palette', search],
    queryFn: () => api.payments({ status: 'all', sort: 'newest', q: search, limit: 6 }),
    enabled: search.length > 1,
    placeholderData: keepPreviousData,
  })

  const needle = query.trim().toLowerCase()
  const commands = [
    ...PAGES.map((page) => ({ key: page.path, label: page.label, run: () => void navigate(page.path) })),
    { key: 'theme', label: 'Switch between bright and dark mode', run: () => toggleTheme() },
  ].filter((command) => command.label.toLowerCase().includes(needle))
  const found = search.length > 1 && needle ? (payments.data?.items ?? []) : []
  const items: Item[] = [
    ...commands,
    ...found.map((payment) => ({
      key: payment.id,
      label: payment.id,
      payment,
      run: () => void navigate(`/cases/${payment.id}?status=all`),
    })),
  ]
  const selected = Math.min(active, items.length - 1)

  const choose = (index: number) => {
    onClose()
    items[index]?.run()
  }

  return (
    <Dialog label="Search and commands" className="palette" onClose={onClose}>
      <input
        type="text"
        role="combobox"
        aria-expanded="true"
        aria-controls="palette-list"
        aria-activedescendant={items[selected] ? `palette-${selected}` : undefined}
        aria-label="Go to a page, or find a payment, payer or payee by id"
        placeholder="Go to a page, or find an id"
        autoComplete="off"
        spellCheck={false}
        value={query}
        onChange={(event) => {
          setQuery(event.target.value)
          setActive(0)
        }}
        onKeyDown={(event) => {
          const step = { ArrowDown: 1, ArrowUp: -1 }[event.key]
          if (step && items.length) {
            event.preventDefault()
            setActive((selected + step + items.length) % items.length)
          } else if (event.key === 'Enter' && items.length) {
            event.preventDefault()
            choose(selected)
          }
        }}
      />
      <ul id="palette-list" role="listbox" aria-label="Results">
        {items.map((item, index) => (
          <li
            key={item.key}
            id={`palette-${index}`}
            role="option"
            aria-selected={index === selected}
            onMouseMove={() => setActive(index)}
            onClick={() => choose(index)}
          >
            {item.payment ? (
              <>
                <code>{item.payment.id}</code>
                <span>{formatMoney(item.payment.amount)}</span>
                <StandingTag payment={item.payment} />
              </>
            ) : (
              item.label
            )}
          </li>
        ))}
      </ul>
      {items.length === 0 && !payments.isFetching && <p className="notice">Nothing matches “{query}”.</p>}
    </Dialog>
  )
}
