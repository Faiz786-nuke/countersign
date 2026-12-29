import { useState } from 'react'
import { formatDay, formatNumber } from '../lib/format'
import type { DayCount } from '../lib/types'
import { column } from './plot'
import { ticks, useWidth } from './useWidth'

const HEIGHT = 240
const MARGIN = { top: 12, right: 8, bottom: 28, left: 40 }
const GAP = 2

export function DayChart({ days }: { days: DayCount[] }) {
  const [ref, width] = useWidth()
  const [active, setActive] = useState<number | null>(null)
  const marks = ticks(Math.max(...days.map((d) => d.blocked + d.review)))
  const top = marks.at(-1) ?? 1
  const inner = HEIGHT - MARGIN.top - MARGIN.bottom
  const y = (value: number) => MARGIN.top + inner * (1 - value / top)
  const band = (width - MARGIN.left - MARGIN.right) / days.length
  const bar = Math.min(24, band * 0.6)
  const day = active === null ? undefined : days[active]
  const centre = (index: number) => MARGIN.left + band * (index + 0.5)

  return (
    <div className="chart">
      <ul className="legend">
        <li data-series="review">Sent to review</li>
        <li data-series="block">Blocked</li>
      </ul>
      <div ref={ref} className="chart-plot" onPointerLeave={() => setActive(null)}>
        <svg width={width} height={HEIGHT} role="group" aria-label="Flagged payments by day">
          {marks.map((mark) => (
            <g key={mark}>
              <line className="grid" x1={MARGIN.left} x2={width - MARGIN.right} y1={y(mark)} y2={y(mark)} />
              <text className="axis" x={MARGIN.left - 8} y={y(mark)} dy="0.32em" textAnchor="end">
                {formatNumber(mark)}
              </text>
            </g>
          ))}
          {days.map((d, index) => {
            const x = centre(index) - bar / 2
            const review = (d.review / top) * inner
            const blocked = (d.blocked / top) * inner
            const base = y(0)
            return (
              <g
                key={d.day}
                role="img"
                tabIndex={0}
                aria-label={`${formatDay(d.day)}: ${d.review} sent to review, ${d.blocked} blocked, of ${formatNumber(d.total)} payments`}
                className="day"
                data-dim={active !== null && active !== index}
                onPointerEnter={() => setActive(index)}
                onFocus={() => setActive(index)}
                onBlur={() => setActive(null)}
              >
                <rect className="hit" x={MARGIN.left + band * index} y={MARGIN.top} width={band} height={inner} />
                {d.review > 0 && <path className="fill-review" d={column(x, base - review, bar, review, d.blocked === 0)} />}
                {d.blocked > 0 && (
                  <path className="fill-block" d={column(x, base - review - GAP - Math.max(blocked, 3), bar, Math.max(blocked, 3))} />
                )}
                <text className="axis" x={centre(index)} y={HEIGHT - 8} textAnchor="middle">
                  {band > 84 ? formatDay(d.day) : formatDay(d.day).split(' ').at(1)}
                </text>
              </g>
            )
          })}
        </svg>
        {day && active !== null && (
          <div
            className="tooltip"
            style={
              centre(active) > width / 2
                ? { right: width - centre(active) + bar / 2 + 8 }
                : { left: centre(active) + bar / 2 + 8 }
            }
          >
            <strong>{formatDay(day.day)}</strong>
            <span data-series="block">{formatNumber(day.blocked)} blocked</span>
            <span data-series="review">{formatNumber(day.review)} sent to review</span>
            <span>of {formatNumber(day.total)} payments</span>
          </div>
        )}
      </div>
    </div>
  )
}
