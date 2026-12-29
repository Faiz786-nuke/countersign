/**
 * The risk seal: a guilloche, the interlaced line work printed on banknotes, drawn from a payment's details.
 *
 * Its shape comes from the payment (codes choose the lobes, amount sets the depth of the waves). Its
 * condition comes from the risk: at 0 every line follows its curve, and towards 1 the lines come apart.
 */
import type { Outcome } from './types'

export interface SealInput {
  amount: number
  payment_mode: number
  gateway_bank: number
  browser: number
}

const SIZE = 200
const STEPS = 180
const TAU = Math.PI * 2

/** Rank and outcome to a 0..1 strain. Ranks bunch up near 1, so count the nines rather than use them raw. */
export function strain(rank: number, outcome: Outcome): number {
  if (outcome === 'blocked') return 1
  const nines = Math.min(1, -Math.log10(Math.max(1e-6, 1 - rank)) / 3.8)
  return Math.max(outcome === 'review' ? 0.45 : 0, nines ** 2)
}

export function describeStrain(value: number): 'clean' | 'disturbed' | 'broken' {
  return value < 0.2 ? 'clean' : value < 0.8 ? 'disturbed' : 'broken'
}

/** Small deterministic generator, so a payment always draws the same seal. */
function randomFrom(seed: number) {
  let state = (seed ^ 0x9e3779b9) >>> 0
  return () => {
    state = (state + 0x6d2b79f5) >>> 0
    let t = Math.imul(state ^ (state >>> 15), 1 | state)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

interface Ring {
  radius: number
  depth: number
  lobes: number
  lines: number
}

/** One SVG path per ring, in a 200 by 200 box. */
export function sealPaths(input: SealInput, amountOfStrain: number): string[] {
  const depth = Math.min(1, Math.log10(1 + input.amount) / 7)
  const rings: Ring[] = [
    { radius: 80, depth: 5 + depth * 7, lobes: 18 + (input.gateway_bank % 7) * 2, lines: 7 },
    { radius: 53, depth: 7 + depth * 10, lobes: 8 + (input.payment_mode % 7), lines: 8 },
    { radius: 22, depth: 8 + depth * 8, lobes: 5 + (input.browser % 4), lines: 6 },
  ]
  const random = randomFrom(input.browser * 31 + input.gateway_bank * 7 + input.payment_mode)

  return rings.map((ring) => {
    let path = ''
    for (let line = 0; line < ring.lines; line++) {
      const phase = (line / ring.lines) * TAU
      const faults = [2, 3, 5, 9].map((frequency) => ({
        frequency,
        phase: random() * TAU,
        size: ((random() * 9 + 3) * amountOfStrain) / Math.sqrt(frequency),
      }))
      const slip = (random() - 0.5) * 12 * amountOfStrain ** 2
      for (let step = 0; step <= STEPS; step++) {
        const angle = (step / STEPS) * TAU
        let radius = ring.radius + ring.depth * Math.sin(ring.lobes * angle + phase)
        for (const fault of faults) radius += fault.size * Math.sin(fault.frequency * angle + fault.phase)
        const x = SIZE / 2 + slip + radius * Math.cos(angle)
        const y = SIZE / 2 + radius * Math.sin(angle)
        path += `${step ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`
      }
    }
    return path
  })
}
