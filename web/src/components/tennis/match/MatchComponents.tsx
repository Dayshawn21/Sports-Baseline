import { Tooltip } from 'antd'
import type { CSSProperties } from 'react'
import type { MatchDetail } from '~/types/tennis'
import { getDisplayFlagLabel, getDisplayFlags } from '~/components/tennis/qualityFlags'
import { useAdminView } from '~/hooks/useAdmin'
import { fmtPct } from '~/utils/odds'
import { explainForecast, usageLabel, type ForecastExplanation } from '~/utils/tennisForecastExplanation'
import { componentRows, heroSide, sideView } from '~/utils/tennisMatch'

function lastName(name: string): string {
  return name.split(/\s+/).filter(Boolean).pop() ?? name
}

function CalculationDetails({ details }: { details: ForecastExplanation['details'] }) {
  const rows = [
    ['Formula', details.formula], ['ELO source', details.eloSource],
    ['Model version', details.modelVersion], ['Forecast time', details.time],
  ].filter(([, value]) => value != null)
  if (rows.length === 0) return null
  return (
    <details className="tennis-match-calc">
      <summary>How it was calculated</summary>
      <dl>{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
    </details>
  )
}

export default function MatchComponents({ detail }: { detail: MatchDetail }) {
  const adminView = useAdminView()
  const prediction = detail.prediction
  if (!prediction) return null
  const side = heroSide(detail)
  const explanation = explainForecast(detail)
  const rows = componentRows(detail, side).map(row => ({
    ...row, usage: row.key === 'ensemble' ? null : usageLabel(explanation, row.key),
  }))
  const flags = adminView ? getDisplayFlags(prediction.qualityFlags) : []

  return (
    <section aria-labelledby="tennis-match-components">
      <h2 id="tennis-match-components" className="tennis-match-section">Where the number comes from</h2>
      {explanation && <p className="tennis-match-explain">{explanation.sentences.join(' ')}</p>}
      {explanation?.warnings.map(warning => <p key={warning} className="tennis-match-explain is-warning"><strong>Note</strong> {warning}</p>)}
      <div className="tennis-match-card tennis-match-components">
        <div className="tennis-match-comp is-head">
          <span>Input</span>
          <span>{lastName(sideView(detail, side).name)} win chance</span>
          <span>Status</span>
        </div>
        {rows.map((row) => (
          <div key={row.key} className={`tennis-match-comp${row.key === 'ensemble' ? ' is-ensemble' : ''}${row.usage === 'Not used' ? ' is-unused' : ''}`}>
            <span>{row.label}</span>
            <div className="tennis-match-comp__track" aria-hidden="true">
              {row.prob != null && <div className="tennis-match-comp__fill" style={{ '--p': `${row.prob * 100}%` } as CSSProperties} />}
              <div className="tennis-match-comp__mid" />
            </div>
            <span className="tennis-match-comp__num">{row.prob != null ? fmtPct(row.prob) : <em>{row.missingNote}</em>}</span>
            <span className="tennis-match-comp__num is-dim">{row.usage}</span>
          </div>
        ))}
        {flags.length > 0 && (
          <div className="tennis-match-flags">
            {flags.map((flag) => (
              <Tooltip key={flag} title={getDisplayFlagLabel(flag)}>
                <span className="tennis-match-flag">{flag.replaceAll('_', ' ')}</span>
              </Tooltip>
            ))}
          </div>
        )}
      </div>
      {explanation && <CalculationDetails details={explanation.details} />}
    </section>
  )
}
