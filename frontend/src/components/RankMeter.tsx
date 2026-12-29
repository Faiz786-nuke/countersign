import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'

/** Each tenth of the remaining traffic gets equal room, because everything interesting is in the last 1%. */
const DECADES = 4
export const meterPosition = (rank: number) => Math.min(1, -Math.log10(Math.max(1e-9, 1 - rank)) / DECADES)

const MARKS = [
  { at: 0, label: '0' },
  { at: 0.25, label: '90%' },
  { at: 0.5, label: '99%' },
  { at: 0.75, label: '99.9%' },
  { at: 1, label: '99.99%' },
]

/** Where a payment sits among ordinary traffic, and the line above which the model asks for a review. */
export function RankMeter({ rank }: { rank: number }) {
  const model = useQuery({ queryKey: ['model'], queryFn: api.model, staleTime: Infinity })
  const threshold = model.data ? 1 - model.data.review_budget : null
  const over = threshold !== null && rank >= threshold
  return (
    // The heading above says the same thing in words, so this is a picture of it and not a second reading.
    <div className="rank-meter" aria-hidden="true" data-over={over}>
      <div className="rank-track">
        <span className="rank-fill" style={{ width: `${meterPosition(rank) * 100}%` }} />
        {threshold !== null && (
          <span className="rank-line" style={{ left: `${meterPosition(threshold) * 100}%` }}>
            <span>Review line</span>
          </span>
        )}
      </div>
      <div className="rank-marks">
        {MARKS.map((mark) => (
          <span key={mark.label} style={{ left: `${mark.at * 100}%` }}>
            {mark.label}
          </span>
        ))}
      </div>
    </div>
  )
}
