import type { ReactNode } from 'react'
import { GameLogBars } from '~/components/nfl/NflPropDetailSections'
import { useNow } from '~/hooks/useNow'
import { useTennisPropReasons } from '~/hooks/useTennisPropReasons'
import type { PropEvidence, PropEvidenceInput, PropLine, PropReason, TennisPropReasonsResponse } from '~/types/tennis'
import { marketLabel } from '~/utils/tennisPropBoard'
import { backgroundReasons, evidenceView, reasonsChartSample } from '~/utils/tennisPropReasons'
import './tennis-prop-reasons.css'

const TENNIS_SEASON_START_MONTH = 0

function ReasonList({ title, items }: { title: string, items: PropReason[] }) {
  return <section className="tennis-prop-reasons__side" aria-label={title}>
    <h4>{title}</h4>
    {items.length ? <ul>{items.map(item => <li key={item.key}>{item.text}</li>)}</ul>
      : <p className="tennis-prop-reasons__empty">Nothing in the recent data points this way.</p>}
  </section>
}

function InputList({ items }: { items: PropEvidenceInput[] }) {
  return <dl className="tennis-prop-reasons__inputs">
    {items.map(item => <div key={item.key}><dt>{item.label}</dt><dd>{item.text}</dd></div>)}
  </dl>
}

function More({ title, children }: { title: string, children: ReactNode }) {
  return <details className="tennis-prop-reasons__more"><summary>{title}</summary>{children}</details>
}

function Fact({ label, value, note }: { label: string, value: string, note: string | null }) {
  return <div><dt>{label}</dt><dd>{value}{note && <small>{note}</small>}</dd></div>
}

/** Where the projection came from (81): its own inputs only, in neutral text, with no side to take. */
function Projection({ data, evidence, row }: { data: TennisPropReasonsResponse, evidence: PropEvidence, row: PropLine }) {
  const view = evidenceView(evidence, row, useNow())
  const summary = evidence.inputs.filter(item => item.group === 'summary')
  const detail = evidence.inputs.filter(item => item.group === 'detail')
  return <section className="tennis-prop-reasons__projection" aria-label="Projection">
    <p className="tennis-prop-reasons__line"><b>{view.source} line {data.line}</b> {view.seen}</p>
    {view.change && <p className="tennis-prop-reasons__change" role="status">{view.change}</p>}
    <dl className="tennis-prop-reasons__facts">
      <Fact label="Projection" value={view.projection ?? 'None'} note={view.problem ?? marketLabel(data.statType).toLowerCase()} />
      <Fact label="Sample" value={view.sample} note={view.sampleCourt} />
      {view.length && <Fact label="Match length" value={view.length} note={view.lengthSource} />}
    </dl>
    {summary.length > 0 && <>
      <h4>How this was calculated</h4>
      <InputList items={summary} />
      {evidence.formula && <p className="tennis-prop-reasons__formula">{evidence.formula}</p>}
    </>}
    {evidence.notes.length > 0 && <ul className="tennis-prop-reasons__caveats" aria-label="Projection notes">
      {evidence.notes.map(note => <li key={note.key}>{note.text}</li>)}
    </ul>}
    <p className="tennis-prop-reasons__empty">{view.calculated}{view.past && ' These may not be the numbers available before the match.'} Reference, not a pick.</p>
    {detail.length > 0 && <More title="Additional model inputs"><InputList items={detail} /></More>}
  </section>
}

function Background({ data }: { data: TennisPropReasonsResponse }) {
  const { evidence } = data
  const sample = reasonsChartSample(data.recent, data.line)
  return <div className="tennis-prop-reasons">
    <div className="tennis-prop-reasons__chart">
      <h4>{data.recent.length ? `Last ${data.recent.length} completed matches · line ${data.line}` : 'Recent matches'}</h4>
      {data.recent.length ? <GameLogBars row={{ market: data.statType, line: data.line, segment: 'full_game' }} sample={sample} seasonStartMonth={TENNIS_SEASON_START_MONTH} />
        : <p className="tennis-prop-reasons__empty">No recent results to chart.</p>}
    </div>
    <ReasonList title="Why it could go over" items={backgroundReasons(data.over, evidence)} />
    <ReasonList title="Why it could go under" items={backgroundReasons(data.under, evidence)} />
    <footer className="tennis-prop-reasons__foot">
      {data.caveats.length > 0 && <ul className="tennis-prop-reasons__caveats" aria-label="Caveats">
        {data.caveats.map(item => <li key={item.key}>{item.text}</li>)}
      </ul>}
      <p>{evidence ? 'Recent results and opponent averages. These figures are not fed into the projection directly.'
        : "Reference, not a pick. Built from the model projection and the player's recent completed matches."}</p>
    </footer>
  </div>
}

/** A PrizePicks line's projection and the background beside it (63, 81). Gray reference on every row, adopted or not. */
export function TennisPropReasons({ row }: { row: PropLine }) {
  const reasons = useTennisPropReasons(row.id, true)
  if (reasons.isLoading) return <p className="tennis-prop-reasons__status" role="status">Loading projection details...</p>
  if (reasons.isError || !reasons.data) {
    return <p className="tennis-prop-reasons__status" role="status">
      Projection details are unavailable right now.{' '}
      <button type="button" className="tennis-prop-text-action" onClick={() => void reasons.refetch()}>Try again</button>
    </p>
  }
  const { data } = reasons
  if (!data.evidence) return <Background data={data} />
  return <>
    <Projection data={data} evidence={data.evidence} row={row} />
    <More title="Recent results and background"><Background data={data} /></More>
  </>
}
