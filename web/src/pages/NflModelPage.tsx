import type { ReactNode } from 'react'
import NflGameLineClv from '~/components/nfl/model/NflGameLineClv'
import NflLineGrading from '~/components/nfl/model/NflLineGrading'
import { NflOverProbabilityFit, NflOverProbabilityForward } from '~/components/nfl/model/NflOverProbability'
import NflRankingSlices from '~/components/nfl/model/NflRankingSlices'
import NflVolumeRecord from '~/components/nfl/model/NflVolumeRecord'
import LoadingState from '~/components/shared/LoadingState'
import ModelSection from '~/components/shared/ModelSection'
import PageHead from '~/components/shared/PageHead'
import StatChip from '~/components/shared/StatChip'
import TechnicalDetails from '~/components/shared/TechnicalDetails'
import { useAdminView } from '~/hooks/useAdmin'
import { useNflCurrentWeek } from '~/hooks/useNfl'
import { useNflModelClv, useNflModelFit, useNflModelPropLines, useNflModelRanking } from '~/hooks/useNflModelTrackRecord'
import type { NflModelClv, NflModelRanking } from '~/types/nfl'
import { fmtLocalDate, fmtLocalTime } from '~/utils/format'
import { NFL_TARGETS_RANKING_MODEL, NFL_VOLUME_RANKING_MODEL, summaryCounts } from '~/utils/nflTrackRecord'
import './nfl-model.css'

function Summary({ ranking, clv }: { ranking: NflModelRanking | undefined, clv: NflModelClv | undefined }) {
  const counts = summaryCounts(ranking, clv)
  const verdictLabel = counts.gameLinePasses ? `Game-line verdicts, ${counts.gameLinePasses}` : 'Game-line verdicts'
  return <section className="page-head__stats nfl-model__stats" aria-label="Summary">
    <StatChip value={counts.slicesAdopted} label="Prop slices adopted" />
    <StatChip value={counts.gameLineVerdicts} label={verdictLabel} />
    <StatChip value={counts.lastSettledWeek} label="Last settled week" />
  </section>
}

function Heading({ title, children }: { title: string, children: ReactNode }) {
  return <h2 className="nfl-model-heading">{title} <small>{children}</small></h2>
}

export default function NflModelPage() {
  const currentWeek = useNflCurrentWeek()
  const season = currentWeek.data?.season ?? null
  const adminView = useAdminView()
  const referenceSeason = adminView ? season : null
  const ranking = useNflModelRanking(season)
  const targets = useNflModelRanking(referenceSeason, NFL_TARGETS_RANKING_MODEL)
  const volume = useNflModelRanking(referenceSeason, NFL_VOLUME_RANKING_MODEL)
  const clv = useNflModelClv(season)
  const lines = useNflModelPropLines(season)
  const fit = useNflModelFit()
  const gradedAt = ranking.data?.gradedAt

  if (currentWeek.isLoading) return <LoadingState message="Finding the NFL season..." />
  return <div className="page-shell nfl-model"><div className="page-container is-wide">
    <PageHead
      title="Track record"
      meta={season !== null && <>{season} season{gradedAt && <> · last graded {fmtLocalDate(gradedAt)} {fmtLocalTime(gradedAt)}</>}</>}
      stats={season !== null && <Summary ranking={ranking.data} clv={clv.data} />}
    />
    {season === null
      ? <div className="model-section-empty nfl-model__none">No NFL regular-season games are loaded, so there is no season to grade.</div>
      : <>
        <section aria-label="V4 forward ranking check">
          <Heading title="V4 forward ranking check">predictions saved before kickoff, graded after the game</Heading>
          <ModelSection query={ranking} loading="Grading frozen predictions...">
            {(data) => <NflRankingSlices data={data} planNote="Plan item 27j; its result decides plan item 27h." />}
          </ModelSection>
        </section>
        {adminView && <>
          <section aria-label="Rec Targets forward check">
            <Heading title="Rec Targets forward check">reference only</Heading>
            <ModelSection query={targets} loading="Grading frozen Rec Targets predictions...">
              {(data) => <NflRankingSlices data={data} referenceOnly />}
            </ModelSection>
          </section>
          <section aria-label="Volume model forward check">
            <Heading title="Volume model forward check">receptions · reference only</Heading>
            <ModelSection query={volume} loading="Grading frozen volume predictions...">
              {(data) => <NflVolumeRecord data={data} />}
            </ModelSection>
          </section>
        </>}
        <Heading title="PrizePicks line grading">standard lines · replays today's code</Heading>
        <ModelSection query={lines} loading="Replaying the slate for every graded week; the first load can take up to a minute...">
          {(data) => <NflLineGrading data={data} />}
        </ModelSection>
        <TechnicalDetails><p>Plan item 27a.</p></TechnicalDetails>
        <p className="nfl-model-note">
          Corrected 2026-11-08: kicker fantasy lines were counted as calls before then. Fantasy scoring has no
          kicking terms, so kickers projected 0 and settled at 0, and every one graded as a winning under
          (160 of the 2026 calls). They are left out until kicker scoring is modelled, which moved fantasy points
          from 56.2% to 50.6% and all calls from 51.1% to 49.5%.
        </p>
        <p className="nfl-model-note">
          Corrected 2026-11-08: kicker fantasy lines now settle on PrizePicks&apos; kicking points (field goals 3, 4
          or 5 by distance, 1 per extra point), not 0. The 184 settled standard kicker lines went from all unders
          to 90 overs and 91 unders, moving fantasy points / standard from 42.4% to 48.0% over. Model calls are
          unchanged: kickers still carry no projection. A missed extra point may cost a point on PrizePicks; that
          would change 3 of these lines.
        </p>
        <Heading title="Game-line CLV">does the close move toward the model from the entry line?</Heading>
        <ModelSection query={clv} loading="Grading game lines...">
          {(data) => <NflGameLineClv data={data} />}
        </ModelSection>
        <Heading title="P(over) calibration">display only</Heading>
        <div className="nfl-model-grid">
          <ModelSection query={fit} loading="Loading the calibration fit...">
            {(data) => <NflOverProbabilityFit data={data} />}
          </ModelSection>
          <ModelSection query={lines} loading="Waiting on the line grading above...">
            {(data) => <NflOverProbabilityForward data={data} />}
          </ModelSection>
        </div>
      </>}
  </div></div>
}
