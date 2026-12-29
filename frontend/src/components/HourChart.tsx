import { useState } from 'react'
import { formatHour, formatNumber } from '../lib/format'
import type { HourCount } from '../lib/types'
import { column } from './plot'
import { ticks, useWidth } from './useWidth'

const HEIGHT = 290
const MARGIN = { top: 12, right: 4, bottom: 28, left: 36 }

/** Flagged payments by local hour. The panel around it offers the same numbers as a table. */
export function HourChart({ hours }: { hours: HourCount[] }) {
  const [ref, width] = useWidth(480)
  const [active, setActive] = useState<number | null>(null)
  const marks = ticks(Math.max(...hours.map((h) => h.flagged)), 3)
  const top = marks.at(-1) ?? 1
  const inner = HEIGHT - MARGIN.top - MARGIN.bottom
  const y = (value: number) => MARGIN.top + inner * (1 - value / top)
  const band = (width - MARGIN.left - MARGIN.right) / hours.length
  const bar = Math.min(24, band - 2)
  const centre = (index: number) => MARGIN.left + band * (index + 0.5)
  const current = active === null ? undefined : hours[active]

  return (
    <div className="chart">
      <div ref={ref} className="chart-plot" onPointerLeave={() => setActive(null)}>
        <svg width={width} height={HEIGHT} role="img" aria-label="Flagged payments by hour of day">
          {marks.map((mark) => (
            <g key={mark}>
              <line className="grid" x1={MARGIN.left} x2={width - MARGIN.right} y1={y(mark)} y2={y(mark)} />
              <text className="axis" x={MARGIN.left - 8} y={y(mark)} dy="0.32em" textAnchor="end">
                {formatNumber(mark)}
              </text>
            </g>
          ))}
          {hours.map((h, index) => (
            <g key={h.hour} className="day" data-dim={active !== null && active !== index} onPointerEnter={() => setActive(index)}>
              <rect className="hit" x={MARGIN.left + band * index} y={MARGIN.top} width={band} height={inner} />
              {h.flagged > 0 && (
                <path className="fill-main" d={column(centre(index) - bar / 2, y(h.flagged), bar, y(0) - y(h.flagged))} />
              )}
              {h.hour % 6 === 0 && (
                <text className="axis" x={centre(index)} y={HEIGHT - 8} textAnchor={index === 0 ? 'start' : 'middle'}>
                  {formatHour(h.hour)}
                </text>
              )}
            </g>
          ))}
        </svg>
        {current && active !== null && (
          <div
            className="tooltip"
            style={
              centre(active) > width / 2
                ? { right: width - centre(active) + bar / 2 + 8 }
                : { left: centre(active) + bar / 2 + 8 }
            }
          >
            <strong>{formatHour(current.hour)}</strong>
            <span>{formatNumber(current.flagged)} flagged</span>
            <span>of {formatNumber(current.total)} payments</span>
          </div>
        )}
      </div>
    </div>
  )
}
