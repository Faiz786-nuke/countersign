import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { useNavigate } from 'react-router'
import { useToast } from '../components/Toasts'
import { api } from './api'
import { formatMoney } from './format'
import { useRefresh } from './refresh'
import type { Alerts } from './types'

const EVERY = 10_000

let quietUntil = 0
/**
 * Call after making a case yourself, just before refreshing. The refresh asks for alerts at once, so a short pause is
 * enough to keep your own case from being announced to you, without hiding anyone else's for long.
 */
export const expectOwnAlert = () => {
  quietUntil = Date.now() + 2000
}

export function announcement({ kind, payment }: NonNullable<Alerts['latest']>): string {
  const amount = formatMoney(payment.amount)
  if (kind === 'reported') return `${amount} payment reported as fraud`
  return `${amount} ${payment.outcome === 'blocked' ? 'blocked' : 'sent to review'}: ${payment.reason}`
}

/** Watches for new cases from any page, and says so when one arrives. */
export function useAlerts(): Alerts | undefined {
  const navigate = useNavigate()
  const toast = useToast()
  const refresh = useRefresh()
  const { data } = useQuery({ queryKey: ['alerts'], queryFn: api.alerts, refetchInterval: EVERY })
  const seen = useRef<number | null>(null)

  useEffect(() => {
    if (!data) return
    const latest = data.latest
    const id = latest?.id ?? 0
    const before = seen.current
    seen.current = id
    // The first answer says what is already there. Only what comes after it is news.
    if (before === null || id <= before || !latest) return
    refresh()
    if (Date.now() < quietUntil) return
    toast(announcement(latest), { label: 'Open', run: () => void navigate(`/cases/${latest.payment.id}`) })
  }, [data, navigate, refresh, toast])

  return data
}
