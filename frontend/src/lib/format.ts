import type { CaseStatus, Outcome, PaymentSummary, Score } from './types'

/** Rules such as `hour < 5` use the server's COUNTERSIGN_TIMEZONE. Times on screen use the same zone. */
export const TIME_ZONE = 'Asia/Kolkata'
const LOCALE = 'en-IN'

const money = new Intl.NumberFormat(LOCALE, { style: 'currency', currency: 'INR', minimumFractionDigits: 0 })
const moneyExact = new Intl.NumberFormat(LOCALE, { style: 'currency', currency: 'INR' })
const number = new Intl.NumberFormat(LOCALE)
const stamp = new Intl.DateTimeFormat(LOCALE, {
  day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: TIME_ZONE,
})
const day = new Intl.DateTimeFormat(LOCALE, { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' })

export const formatMoney = (value: number) =>
  Number.isInteger(value) ? money.format(value) : moneyExact.format(value)
export const formatNumber = (value: number) => number.format(value)
export const formatTime = (iso: string) => stamp.format(new Date(iso))
/** `isoDay` is a calendar date such as 2026-12-28, already in local terms. */
export const formatDay = (isoDay: string) => day.format(new Date(`${isoDay}T00:00:00Z`))

const date = new Intl.DateTimeFormat(LOCALE, { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
export const formatDate = (isoDay: string) => date.format(new Date(`${isoDay.slice(0, 10)}T00:00:00Z`))

/** Large sums in the units people say: ₹71 lakh, ₹3.2 crore. */
export function formatMoneyRough(value: number): string {
  const trim = (n: number) => number.format(Number(n.toPrecision(3)))
  if (value >= 1e7) return `₹${trim(value / 1e7)} crore`
  if (value >= 1e5) return `₹${trim(value / 1e5)} lakh`
  return money.format(Math.round(value))
}

export function formatPercent(share: number): string {
  if (share === 0) return '0%'
  if (share < 0.001) return 'under 0.1%'
  const digits = share < 0.1 && share * 100 !== Math.round(share * 100) ? 1 : 0
  return `${(share * 100).toFixed(digits)}%`
}

/** The score is a rank among ordinary payments. It is never worded as a probability. */
export function formatRank(rank: number): string {
  if (rank < 0.5) return 'Scores like an ordinary payment'
  if (rank >= 0.9999) return 'Riskier than 99.99% of ordinary traffic'
  const percent = rank * 100
  const digits = percent >= 99.9 ? 2 : percent >= 90 ? 1 : 0
  const scale = 10 ** digits
  return `Riskier than ${(Math.floor(percent * scale) / scale).toFixed(digits)}% of ordinary traffic`
}

export const formatHour = (hour: number) => `${String(hour).padStart(2, '0')}:00`

const FIELD_LABELS: Record<string, string> = {
  amount: 'Amount',
  hour: 'Time of day',
  browser: 'Browser',
  channel: 'Channel',
  payment_mode: 'Payment mode',
  gateway_bank: 'Bank',
}
export const fieldLabel = (field: string) => FIELD_LABELS[field] ?? field

export function formatFieldValue(field: string, value: number | string): string {
  if (field === 'amount') return formatMoney(Number(value))
  if (field === 'hour') return formatHour(Number(value))
  if (field === 'channel') return channelLabel(String(value))
  return `code ${value}`
}

export const channelLabel = (channel: string) => channel.charAt(0).toUpperCase() + channel.slice(1)

export type Tone = 'block' | 'review' | 'clear'

export const OUTCOMES: Record<Outcome, { label: string; tone: Tone }> = {
  blocked: { label: 'Blocked', tone: 'block' },
  review: { label: 'Needs review', tone: 'review' },
  passed: { label: 'Passed', tone: 'clear' },
}
export const STATUSES: Record<Exclude<CaseStatus, 'open'>, { label: string; tone: Tone }> = {
  confirmed_fraud: { label: 'Confirmed fraud', tone: 'block' },
  released: { label: 'Released', tone: 'clear' },
}

/** What to call a payment now: the analyst's decision if there is one, otherwise the outcome. */
export const standing = (p: Pick<PaymentSummary, 'case_status' | 'outcome'>) =>
  p.case_status && p.case_status !== 'open' ? STATUSES[p.case_status] : OUTCOMES[p.outcome]

/** Who did something, when that is worth saying. Without sign-in every person is just "analyst". */
export function byWhom(actor: string | null | undefined): string {
  if (!actor || actor === 'analyst') return ''
  return actor.toLowerCase() === 'dataset label' ? ', from the dataset’s label' : ` by ${actor}`
}

/** The policy's reasoning in a sentence. Mirrors backend/src/countersign/domain/policy.py. */
export function explain({ outcome, source, hits }: Pick<Score, 'outcome' | 'source' | 'hits'>): string {
  if (outcome === 'blocked') return 'A block rule matched, so the payment stops and a case opens.'
  if (outcome === 'review') {
    return source === 'rule'
      ? 'A review rule matched, so a person decides.'
      : 'No rule settled it, but the model ranks it above the review line, so a person decides.'
  }
  return hits.some((hit) => hit.effect === 'allow')
    ? 'An allow rule matched, so it goes through whatever the model thinks.'
    : 'No rule matched and it ranks below the review line, so it goes through.'
}
