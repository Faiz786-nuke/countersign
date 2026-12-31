import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { alerts, fakeServer, me, open, payment } from './server'

const amount = (text: string) => screen.findByRole('heading', { level: 2, name: text })

it('moves through the queue with j and k', async () => {
  fakeServer([payment('A', { amount: 100 }), payment('B', { amount: 200 })])
  open('/')
  await amount('₹100')
  await userEvent.keyboard('j')
  await amount('₹200')
  await userEvent.keyboard('k')
  await amount('₹100')
})

it('keeps up with keys pressed in quick succession', async () => {
  fakeServer([100, 200, 300, 400].map((value) => payment(`P${value}`, { amount: value })))
  open('/')
  await amount('₹100')
  act(() => {
    for (let press = 0; press < 3; press++) window.dispatchEvent(new KeyboardEvent('keydown', { key: 'j' }))
  })
  await amount('₹400')
})

it('decides a case from the keyboard, moves on, and can undo', async () => {
  const calls = fakeServer([payment('A', { amount: 100 }), payment('B', { amount: 200 })])
  open('/')
  await amount('₹100')

  // Typing a note must not trigger the shortcuts it contains.
  await userEvent.type(screen.getByLabelText('Note (optional)'), 'cr{Escape}')
  expect(calls.some((call) => call.method === 'POST')).toBe(false)

  await userEvent.keyboard('c')
  await amount('₹200')
  expect(calls.find((call) => call.method === 'POST')).toMatchObject({
    path: '/payments/A/decision',
    body: { decision: 'confirm_fraud', note: 'cr' },
  })
  await waitFor(() => expect(screen.getByText('1 payment')).toBeInTheDocument())

  await userEvent.click(screen.getByRole('button', { name: 'Undo' }))
  await waitFor(() => expect(screen.getByText('2 payments')).toBeInTheDocument())
})

it('says what to do when the queue is empty', async () => {
  fakeServer([])
  open('/')
  expect(await screen.findByText(/The queue is clear/)).toBeInTheDocument()
})

it('explains a missing payment', async () => {
  fakeServer([])
  open('/cases/NOPE')
  expect(await screen.findByText('There is no payment with this id.')).toBeInTheDocument()
})

it('shows rule text as text', async () => {
  // Prototype: rule text went into innerHTML.
  fakeServer([payment('A', { hits: [{ rule_id: 1, name: '<img src=x>', condition: 'amount > 1', effect: 'review' }] })])
  open('/')
  expect(await screen.findByText('<img src=x>')).toBeInTheDocument()
  expect(document.querySelector('img')).toBeNull()
})

it('tries a rule out while it is being written', async () => {
  fakeServer([])
  open('/rules')
  await userEvent.click(await screen.findByRole('button', { name: 'New rule' }))
  const dialog = within(screen.getByRole('dialog'))
  const condition = dialog.getByLabelText('Condition')

  await userEvent.type(condition, 'houre < 5')
  expect(await dialog.findByText(/no field called "houre"/)).toBeInTheDocument()
  expect(condition).toBeInvalid()

  await userEvent.clear(condition)
  await userEvent.type(condition, 'amount > 1')
  expect(await dialog.findByText(/90%/)).toBeInTheDocument()
  expect(dialog.getByText(/That is a lot to review/)).toBeInTheDocument()
})

it('opens a payment from the command palette', async () => {
  fakeServer([payment('A', { amount: 100 }), payment('ZED', { amount: 777 })])
  open('/rules')
  await screen.findByRole('heading', { name: 'Rules' })
  await userEvent.keyboard('{Control>}k{/Control}')
  await userEvent.type(screen.getByRole('combobox'), 'zed')
  await screen.findByRole('option', { name: /ZED/ })
  await userEvent.keyboard('{ArrowDown}{Enter}')
  await amount('₹777')
})

it('remembers the theme', async () => {
  fakeServer([])
  open('/')
  await userEvent.click(screen.getByRole('button', { name: 'Switch to dark mode' }))
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(localStorage.getItem('theme')).toBe('dark')
  expect(screen.getByRole('button', { name: 'Switch to bright mode' })).toBeInTheDocument()
})

it('takes a payment that passed to the report form, and reports it', async () => {
  const calls = fakeServer([payment('OK', { amount: 300, outcome: 'passed', source: 'none', case_status: null })])
  open('/cases/OK?status=all')
  await userEvent.click(await screen.findByRole('link', { name: 'Report fraud' }))

  expect(await screen.findByLabelText('Payment id')).toHaveValue('OK')
  const send = screen.getByRole('button', { name: 'Report fraud' })
  expect(send).toBeDisabled()
  await userEvent.type(screen.getByLabelText('Reported by'), 'City Bank')
  await userEvent.type(screen.getByLabelText('What they said'), 'Stolen card')
  await userEvent.click(send)
  expect(await screen.findByText('OK reported')).toBeInTheDocument()
  expect(calls.find((call) => call.method === 'POST')).toMatchObject({
    path: '/reports',
    body: { payment_id: 'OK', reporter: 'City Bank', details: 'Stolen card' },
  })
})

it('says so when a reported payment does not exist', async () => {
  fakeServer([])
  open('/reports')
  await userEvent.type(screen.getByLabelText('Payment id'), 'NOPE')
  expect(await screen.findByText('There is no payment with this id.')).toBeInTheDocument()
})

it('shows missed fraud apart from caught fraud', async () => {
  fakeServer([])
  open('/overview')
  const table = within((await screen.findByRole('heading', { name: 'Are the flags right?' })).parentElement!)
  expect(table.getByRole('row', { name: /Let through/ })).toHaveTextContent('1 missed')
  expect(table.getByText('50% of decided flags were fraud (precision).')).toBeInTheDocument()
  expect(table.getByText('3 of 4 known frauds were flagged (recall).')).toBeInTheDocument()
})

it('starts a rule from an example', async () => {
  fakeServer([])
  open('/rules')
  await userEvent.click(await screen.findByRole('button', { name: 'Many payments in an hour' }))
  expect(within(screen.getByRole('dialog')).getByLabelText('Condition')).toHaveValue('payer_count_1h >= 5')
})

it('says when someone else has changed the rule being edited', async () => {
  const calls = fakeServer([])
  open('/rules')
  await userEvent.click(await screen.findByRole('button', { name: 'Edit High value' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save rule' }))
  expect(await screen.findByText('Someone changed this rule after you opened it.')).toBeInTheDocument()
  expect(calls.find((c) => c.method === 'PATCH')?.body).toMatchObject({ seen: '2026-12-28T03:26:48Z' })
})

it('gives up on a server that never answers', async () => {
  vi.spyOn(AbortSignal, 'timeout').mockReturnValue(AbortSignal.abort(new DOMException('', 'TimeoutError')))
  vi.stubGlobal('fetch', vi.fn((_: string, init: RequestInit) => Promise.reject(init.signal?.reason as Error)))
  open('/rules')
  expect((await screen.findAllByText(/took too long to answer/)).length).toBeGreaterThan(0)
  vi.restoreAllMocks()
})

it('links straight to the CSV import', async () => {
  fakeServer([])
  open('/check?from=csv')
  expect(await screen.findByText('Drop a CSV file here')).toBeInTheDocument()
})

afterEach(() => {
  vi.useRealTimers()
  alerts.now = { open_cases: 2, waiting_reports: 1, latest: null }
})

it('announces new cases, but not the ones already there', async () => {
  // A minute ahead, clear of any quiet period that an earlier test began.
  vi.useFakeTimers({ shouldAdvanceTime: true, now: Date.now() + 60_000 })
  const latest = (id: number, amount: number) => ({
    open_cases: id, waiting_reports: 0,
    latest: { id, kind: 'flagged' as const, payment: payment(`P${id}`, { amount, outcome: 'blocked', reason: 'High value' }) },
  })
  fakeServer([])
  alerts.now = latest(5, 100)
  open('/rules')
  expect(await screen.findByRole('link', { name: /^Queue 5\s*open cases$/ })).toBeInTheDocument()
  expect(screen.queryByText(/₹100 blocked/)).toBeNull()

  alerts.now = latest(6, 900)
  await act(() => vi.advanceTimersByTimeAsync(10_500))
  expect(await screen.findByText('₹900 blocked: High value')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Open' })).toBeInTheDocument()
})

describe('a visitor to the public demo', () => {
  beforeEach(() => {
    me.now = { name: 'visitor', can_change: false }
  })
  afterEach(() => {
    me.now = { name: 'asha', can_change: true }
  })

  it('can read a case but not decide it, with buttons or keys', async () => {
    const calls = fakeServer([payment('A', { amount: 100 })])
    open('/')
    await amount('₹100')
    expect(await screen.findByText(/This is a read-only demo/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Sign in to make changes' })).toHaveAttribute('href', '/sign-in')
    expect(screen.queryByRole('button', { name: /Confirm fraud|Release payment/ })).not.toBeInTheDocument()
    await userEvent.keyboard('cr')
    expect(calls.some((call) => call.method !== 'GET')).toBe(false)
  })

  it('can try a rule but not save, switch, edit or delete one', async () => {
    fakeServer([])
    open('/rules')
    await userEvent.click(await screen.findByRole('button', { name: 'Try a rule' }))
    await userEvent.type(screen.getByLabelText('Condition'), 'amount > 5')
    expect(await screen.findByText(/recorded payments match/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save rule' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^(Edit|Delete) / })).not.toBeInTheDocument()
    expect(screen.getByRole('switch', { name: 'High value', hidden: true })).toBeDisabled()
  })

  it('is not offered the forms that save something', async () => {
    fakeServer([])
    open('/check?from=csv')
    await screen.findByText(/This is a read-only demo/)
    expect(await screen.findByLabelText('Amount slider')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Record payment|Choose a file/ })).not.toBeInTheDocument()
  })
})
