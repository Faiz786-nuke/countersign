import { fieldLabel, formatFieldValue, formatRank } from '../lib/format'
import type { Factor, Hit, Source } from '../lib/types'
import { RankMeter } from './RankMeter'
import { EffectTag } from './ui'

interface Props {
  hits: Hit[]
  factors: Factor[]
  rank: number
  source: Source
  /** How many rules were on. Given when it is worth saying that none matched. */
  rulesChecked?: number
}

/** Why a payment stands where it does: the rules it matched, then what moved the model. */
export function Evidence({ hits, factors, rank, source, rulesChecked }: Props) {
  return (
    <div className="evidence">
      {hits.length === 0 && rulesChecked !== undefined && (
        <section>
          <h3>No rule matched</h3>
          <p className="muted">
            {rulesChecked === 0
              ? 'No rules are on, so only the model looked at it.'
              : `It was checked against ${rulesChecked} ${rulesChecked === 1 ? 'rule' : 'rules'}.`}
          </p>
        </section>
      )}
      {hits.length > 0 && (
        <section>
          <h3>{hits.length === 1 ? 'Matched a rule' : `Matched ${hits.length} rules`}</h3>
          <ul className="hits">
            {hits.map((hit) => (
              <li key={hit.rule_id}>
                <EffectTag effect={hit.effect} />
                <span>{hit.name}</span>
                <code>{hit.condition}</code>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section>
        <h3>{formatRank(rank)}</h3>
        <RankMeter rank={rank} />
        {factors.length > 0 && rank >= 0.5 ? (
          <>
            <p className="muted">
              {source === 'model' ? 'What made the model flag it' : 'What raised its score'}, compared with a typical
              payment
            </p>
            <ul className="factors">
              {factors.map((factor) => (
                <li key={factor.field}>
                  <span className="factor-name">{fieldLabel(factor.field)}</span>
                  <span className="factor-value">
                    {formatFieldValue(factor.field, factor.value)}{' '}
                    <span className="muted">usually {formatFieldValue(factor.field, factor.typical)}</span>
                  </span>
                  <span className="factor-bar" aria-hidden="true">
                    <span style={{ width: `${factor.share * 100}%` }} />
                  </span>
                  <span className="visually-hidden">{Math.round(factor.share * 100)}% of the explanation</span>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="muted">The model found nothing that stands out.</p>
        )}
      </section>
    </div>
  )
}
