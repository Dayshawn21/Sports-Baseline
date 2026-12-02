import { useMemo } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { SoccerSlateTable } from '~/components/soccer/SoccerSlateTable'
import ErrorState from '~/components/shared/ErrorState'
import PageHead from '~/components/shared/PageHead'
import { SegmentSwitch } from '~/components/shared/SegmentSwitch'
import SlateDatePicker from '~/components/shared/SlateDatePicker'
import SlateFinalsWindow from '~/components/shared/SlateFinalsWindow'
import SlateLegend from '~/components/shared/SlateLegend'
import { useRegisterSlateCommand, useSlateCommand } from '~/components/shared/SlateCommandProvider'
import TableSkeleton from '~/components/shared/TableSkeleton'
import { useNow } from '~/hooks/useNow'
import { usePhoneLayout } from '~/hooks/usePhoneLayout'
import { useSoccerSlate } from '~/hooks/useSoccer'
import { matchingSlateCommandRows, normalizeSlateCommand } from '~/utils/slateCommand'
import { commandGameContext, soccerSlateCommandRows } from '~/utils/slateCommandRows'
import { SLATE_LEGENDS } from '~/utils/slateLegend'
import { finalsStartOpen, slatePhase, splitFinals } from '~/utils/slateOrder'
import { slatePeriodLine, startTimes, tableCountPart } from '~/utils/slatePeriod'
import {
  competitionLabel, filterByCompetition, parseCompetition, parseSlateDate, slateCompetitions, slateDateLabel,
  type SoccerSlateRowModel, soccerSlateLine, soccerSlateRow, soccerSlateSummary,
} from '~/utils/soccerSlate'
import './nfl-slate.css'
import './soccer-slate.css'

const ALL = 'all'

function commandContext(row: SoccerSlateRowModel): string {
  const label = row.state === 'upcoming' ? row.kickoff : row.stateLabel
  return commandGameContext(`${row.competitionLabel} · ${label}`)
}

function slatePath(date: string | null, league: string | null): string {
  const params = new URLSearchParams()
  if (date) params.set('date', date)
  if (league) params.set('league', league)
  const query = params.toString()
  return query ? `/soccer?${query}` : '/soccer'
}

/** Why no price shows: hidden on the public demo, or none stored yet; null once any match is priced. */
function priceNote(pricesShown: boolean, priced: number, games: number): string | null {
  if (!pricesShown) return 'Prices are not shown on the public demo yet.'
  return games > 0 && priced === 0 ? 'No prices stored yet for these matches.' : null
}

export default function SoccerSlatePage() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const league = parseCompetition(searchParams.get('league'))
  const slate = useSoccerSlate(parseSlateDate(searchParams.get('date')))
  const { query } = useSlateCommand()
  const phone = usePhoneLayout()
  const now = useNow()
  const allGames = useMemo(() => slate.data?.games ?? [], [slate.data])
  const games = useMemo(() => filterByCompetition(allGames, league), [allGames, league])
  const rows = useMemo(() => games.map(game => soccerSlateRow(game, new Date(now))), [games, now])
  const commandRows = useMemo(() => soccerSlateCommandRows(games.map((game, index) => ({
    ...game, commandContext: commandContext(rows[index]),
  }))), [games, rows])
  const scope = useMemo(() => slate.isLoading || slate.isError || !slate.data
    ? null : { periodKey: `${slate.data.date}-${league ?? ALL}`, rows: commandRows },
  [commandRows, league, slate.data, slate.isError, slate.isLoading])
  useRegisterSlateCommand(scope)
  const searchActive = normalizeSlateCommand(query).length > 0
  const filtered = useMemo(() => {
    if (!searchActive) return rows
    const ids = new Set(matchingSlateCommandRows(commandRows, query).map(row => Number(row.path.split('/').at(-1))))
    return rows.filter(row => ids.has(row.gameId))
  }, [commandRows, query, rows, searchActive])
  const split = useMemo(() => splitFinals(rows, row => slatePhase(row.state)), [rows])
  const shown = useMemo(() => splitFinals(filtered, row => slatePhase(row.state)), [filtered])

  if (slate.isLoading || slate.isError || !slate.data) return <div className="page-shell nfl-slate soccer-slate"><div className="page-container is-wide">
    <PageHead title="Soccer slate" />
    {slate.isLoading ? <TableSkeleton label="Loading soccer slate..." columns={6} /> : <ErrorState error={slate.error} onRetry={() => void slate.refetch()} />}
  </div></div>
  const { date, previousDate, nextDate, pricesShown } = slate.data
  const summary = soccerSlateSummary(games)
  const line = soccerSlateLine(slateDateLabel(date), games, startTimes(games.map(game => game.startUtc)), now)
  const datePath = (target: string | null) => target === null ? null : slatePath(target, league)
  const competitions = slateCompetitions(allGames)
  const note = priceNote(pricesShown, summary.priced, games.length)
  return <div className="page-shell nfl-slate soccer-slate is-game-slate"><div className="page-container is-wide">
    <PageHead title="Soccer slate" meta={line}
      period={{
        label: 'Slate date', previous: datePath(previousDate), next: datePath(nextDate),
        picker: <SlateDatePicker date={date} onPick={picked => { if (picked) navigate(slatePath(picked, league)) }} />,
      }} />
    {allGames.length === 0 ? <div className="nfl-empty">
      No soccer matches on {slateDateLabel(date)}.{' '}
      {nextDate && <Link className="nfl-empty__next" to={slatePath(nextDate, league)}>Next slate: {slateDateLabel(nextDate)} →</Link>}
    </div> : <>
      {competitions.length > 1 && <div className="soccer-slate-filter">
        <SegmentSwitch label="League" value={league ?? ALL}
          options={[{ value: ALL, label: 'All' }, ...competitions.map(slug => ({ value: slug, label: competitionLabel(slug) }))]}
          onChange={value => navigate(slatePath(date, value === ALL ? null : value))} />
      </div>}
      {!phone && <SlateLegend {...SLATE_LEGENDS.soccer} />}
      {note && <p className="lf-page-head__meta soccer-slate__note">{note}</p>}
      {games.length === 0 ? <div className="nfl-empty">
        No {league ? competitionLabel(league) : ''} matches on {slateDateLabel(date)}.{' '}
        <Link className="nfl-empty__next" to={slatePath(date, null)}>Show every league →</Link>
      </div> : <>
        {(shown.open.length > 0 || (searchActive && filtered.length === 0)) && <section className="nfl-slate-window" aria-label="Matches">
          <h2 className="nfl-slate-window__title">{split.finals.length > 0 ? 'Still to play' : 'All matches'} <small>{slatePeriodLine([
            tableCountPart(shown.open.length, split.open.length, searchActive, 'match', 'matches'),
          ])}</small></h2>
          {searchActive && filtered.length === 0 ? <div className="nfl-empty">No matches found for this slate search.</div>
            : shown.open.length > 0 && <SoccerSlateTable rows={shown.open} />}
        </section>}
        {shown.finals.length > 0 && <SlateFinalsWindow
          key={`${date}-${league ?? ALL}-${searchActive}`}
          subtitle={tableCountPart(shown.finals.length, split.finals.length, searchActive, 'match', 'matches')}
          startOpen={finalsStartOpen(split.open.length, searchActive)}
        >
          <SoccerSlateTable label="Final matches" rows={shown.finals} />
        </SlateFinalsWindow>}
      </>}
      {phone && <SlateLegend {...SLATE_LEGENDS.soccer} />}
    </>}
  </div></div>
}
