import { describe, expect, it } from 'vitest'
import { ticks } from '../components/useWidth'
import { formatMoney, formatMoneyRough, formatPercent, formatRank, formatTime, standing } from '../lib/format'
import { describeStrain, sealPaths, strain } from '../lib/seal'

describe('format', () => {
  it('writes Indian amounts', () => {
    expect(formatMoney(1000018.88)).toBe('₹10,00,018.88')
    expect(formatMoney(3000)).toBe('₹3,000')
    expect(formatMoneyRough(7_090_000)).toBe('₹70.9 lakh')
    expect(formatMoneyRough(32_000_000)).toBe('₹3.2 crore')
  })

  it('never rounds a rank up, and never calls it a probability', () => {
    expect(formatRank(0.99999)).toBe('Riskier than 99.99% of ordinary traffic')
    expect(formatRank(0.9949)).toBe('Riskier than 99.4% of ordinary traffic')
    expect(formatRank(0.2)).toBe('Scores like an ordinary payment')
  })

  it('does not turn a small share into zero', () => {
    expect(formatPercent(0.0004)).toBe('under 0.1%')
    expect(formatPercent(0.049)).toBe('4.9%')
    expect(formatPercent(0)).toBe('0%')
  })

  it('shows times where the payments happen', () => {
    expect(formatTime('2024-11-04T22:00:00Z')).toContain('03:30')
  })

  it('prefers the decision over the outcome', () => {
    expect(standing({ case_status: 'released', outcome: 'blocked' }).label).toBe('Released')
    expect(standing({ case_status: 'open', outcome: 'blocked' }).label).toBe('Blocked')
  })
})

describe('seal', () => {
  const input = { amount: 200, payment_mode: 0, gateway_bank: 6, browser: 12 }

  it('is the same every time for the same payment', () => {
    expect(sealPaths(input, 0.5)).toEqual(sealPaths(input, 0.5))
    expect(sealPaths(input, 0)).not.toEqual(sealPaths({ ...input, payment_mode: 3 }, 0))
  })

  it('strains with risk', () => {
    const values = [strain(0.1, 'passed'), strain(0.99, 'passed'), strain(0.9999, 'review')]
    expect(values).toEqual(values.toSorted((a, b) => a - b))
    expect(strain(0, 'blocked')).toBe(1)
    expect(describeStrain(strain(0.1, 'passed'))).toBe('clean')
    expect(describeStrain(strain(0.1, 'review'))).toBe('disturbed')
  })
})

it('picks round axis steps', () => {
  expect(ticks(106)).toEqual([0, 50, 100, 150])
  expect(ticks(0)).toEqual([0, 1])
})
