import { formatHour, TIME_ZONE } from './format'
import type { Channel, PaymentFields } from './types'

/** A payment as typed into the form. */
export interface Draft {
  amount: string
  hour: number
  channel: Channel
  payment_mode: string
  gateway_bank: string
  browser: string
  payer_id: string
}

export const ORDINARY: Draft = {
  amount: '200', hour: 14, channel: 'web', payment_mode: '0', gateway_bank: '6', browser: '12', payer_id: '',
}
export const EXAMPLES: { label: string; draft: Draft }[] = [
  { label: 'Ordinary', draft: ORDINARY },
  { label: 'Unusual device', draft: { ...ORDINARY, amount: '9000', hour: 13, channel: 'mobile', payment_mode: '2', browser: '2766' } },
  { label: 'Large, at night', draft: { ...ORDINARY, amount: '48000', hour: 3 } },
  { label: 'Above 10 lakh', draft: { ...ORDINARY, amount: '1250000', hour: 11 } },
]

const localDate = new Intl.DateTimeFormat('en-CA', { timeZone: TIME_ZONE })
/** Yesterday at the chosen hour, with no zone: the server reads that as local time. */
const occurredAt = (hour: number) => `${localDate.format(Date.now() - 86_400_000)}T${formatHour(hour)}:00`

export function toFields(draft: Draft): PaymentFields | null {
  const amount = Number(draft.amount)
  const codes = [draft.payment_mode, draft.gateway_bank, draft.browser]
  if (!(amount > 0) || codes.some((code) => !/^\d{1,6}$/.test(code))) return null
  return {
    amount,
    channel: draft.channel,
    payment_mode: Number(draft.payment_mode),
    gateway_bank: Number(draft.gateway_bank),
    browser: Number(draft.browser),
    occurred_at: occurredAt(draft.hour),
    ...(draft.payer_id.trim() && { payer_id: draft.payer_id.trim() }),
  }
}
