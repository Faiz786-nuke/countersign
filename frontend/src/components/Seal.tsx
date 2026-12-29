import { useEffect, useMemo, useRef, useState } from 'react'
import { describeStrain, sealPaths, strain, type SealInput } from '../lib/seal'
import type { Outcome } from '../lib/types'

const DURATION = 420

/** Moves towards `target`, unless the reader has asked for less motion. */
function useEased(target: number): number {
  const [value, setValue] = useState(target)
  const latest = useRef(target)
  useEffect(() => {
    const from = latest.current
    if (from === target) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      latest.current = target
      setValue(target)
      return
    }
    let frame = 0
    const start = performance.now()
    const tick = (now: number) => {
      const t = Math.min(1, Math.max(0, now - start) / DURATION)
      latest.current = from + (target - from) * (1 - (1 - t) ** 3)
      setValue(latest.current)
      if (t < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [target])
  return value
}

interface Props {
  payment: SealInput
  rank: number
  outcome: Outcome
  size?: number
}

export function Seal({ payment, rank, outcome, size = 168 }: Props) {
  const target = strain(rank, outcome)
  const eased = useEased(target)
  const { amount, payment_mode, gateway_bank, browser } = payment
  const paths = useMemo(
    () => sealPaths({ amount, payment_mode, gateway_bank, browser }, eased),
    [amount, payment_mode, gateway_bank, browser, eased],
  )
  return (
    <svg
      className="seal"
      data-outcome={outcome}
      viewBox="-6 -6 212 212"
      width={size}
      height={size}
      role="img"
      aria-label={`Risk seal, ${describeStrain(target)}`}
    >
      {paths.map((d, index) => (
        <path key={index} d={d} />
      ))}
    </svg>
  )
}
