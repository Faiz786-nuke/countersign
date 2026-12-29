import type { PointerEvent } from 'react'
import type { BudgetPoint } from '../lib/types'
import { useWidth } from './useWidth'

const HEIGHT = 280
const MARGIN = { top: 16, right: 20, bottom: 44, left: 34 }

interface Props {
  curve: BudgetPoint[]
  other: { name: string; curve: BudgetPoint[] } | undefined
  name: string
  frauds: number
  index: number
  onPick: (index: number) => void
}

/** Frauds caught against review effort. The band is the spread between repeats of the evaluation. */
export function BudgetChart({ curve, other, name, frauds, index, onPick }: Props) {
  const [ref, width] = useWidth(520)
  const low = Math.log(curve[0]!.budget)
  const high = Math.log(curve.at(-1)!.budget)
  const x = (budget: number) =>
    MARGIN.left + ((Math.log(budget) - low) / (high - low)) * (width - MARGIN.left - MARGIN.right)
  const y = (caught: number) => MARGIN.top + (1 - caught / frauds) * (HEIGHT - MARGIN.top - MARGIN.bottom)
  const line = (points: BudgetPoint[]) => `M${points.map((p) => `${x(p.budget)} ${y(p.caught)}`).join('L')}`
  const band = `M${curve.map((p) => `${x(p.budget)} ${y(p.caught_high)}`).join('L')}L${curve
    .toReversed()
    .map((p) => `${x(p.budget)} ${y(p.caught_low)}`)
    .join('L')}Z`
  const point = curve[index]!

  const pick = (event: PointerEvent<SVGSVGElement>) => {
    const at = event.clientX - event.currentTarget.getBoundingClientRect().left
    const distances = curve.map((p) => Math.abs(x(p.budget) - at))
    onPick(distances.indexOf(Math.min(...distances)))
  }

  return (
    <div className="chart">
      <ul className="legend">
        <li data-series="main">{name}</li>
        <li data-series="band">Range across repeats</li>
        {other && <li data-series="other">{other.name}, for comparison</li>}
      </ul>
      <div ref={ref} className="chart-plot">
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          aria-label={`Frauds caught by share of payments reviewed. At ${point.budget * 100}%, ${point.caught} of ${frauds}.`}
          onPointerDown={pick}
          onPointerMove={(event) => event.buttons === 1 && pick(event)}
        >
          {[0, 5, 10].map((mark) => (
            <g key={mark}>
              <line className="grid" x1={MARGIN.left} x2={width - MARGIN.right} y1={y(mark)} y2={y(mark)} />
              <text className="axis" x={MARGIN.left - 8} y={y(mark)} dy="0.32em" textAnchor="end">
                {mark}
              </text>
            </g>
          ))}
          {[0.001, 0.005, 0.02, 0.05].map((mark) => (
            <text key={mark} className="axis" x={x(mark)} y={HEIGHT - 26} textAnchor="middle">
              {mark * 100}%
            </text>
          ))}
          <text className="axis" x={(MARGIN.left + width - MARGIN.right) / 2} y={HEIGHT - 6} textAnchor="middle">
            Share of payments reviewed
          </text>
          <path className="range" d={band} />
          {other && <path className="line-other" d={line(other.curve)} />}
          <path className="line-main" d={line(curve)} />
          <line className="cursor" x1={x(point.budget)} x2={x(point.budget)} y1={y(point.caught)} y2={y(0)} />
          <circle className="dot" cx={x(point.budget)} cy={y(point.caught)} r={6} />
        </svg>
      </div>
    </div>
  )
}
