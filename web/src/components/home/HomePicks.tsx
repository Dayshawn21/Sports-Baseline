import { memo } from 'react'
import { Link } from 'react-router-dom'
import { ValidatedTag } from '~/components/props/PropRows'
import type { HomePick, HomePicksView } from '~/utils/homeToday'
import './home.css'

function PickCard({ pick }: { pick: HomePick }) {
  const payout = pick.payout && pick.payout !== 'standard' ? ` ${pick.payout}` : ''
  const title = `${pick.playerName} ${pick.side} ${pick.line}${payout}`
  return <article className="home-pick">
    <div className="home-pick__top">
      <ValidatedTag />
      {pick.tag && <span className="home-pick__tag">{pick.tag}</span>}
      <span className="home-pick__time">{pick.when}</span>
    </div>
    <div>
      <h3 className="home-pick__title">{pick.path ? <Link to={pick.path}>{title}</Link> : title}</h3>
      <p className="home-pick__sub">{pick.market}{pick.matchup ? ` · ${pick.matchup}` : ''}</p>
    </div>
    <div className="home-pick__foot">
      <div><span>Model P({pick.side.toLowerCase()})</span><b>{pick.probability}</b></div>
      <div><span>Break-even</span><b>{pick.breakEven}</b></div>
      <div className="is-margin"><span>Margin</span><b>{pick.margin}</b></div>
    </div>
  </article>
}

/** Only lines whose slice passed its pre-registered check; an empty list says so rather than filling the space. */
export const HomePicks = memo(function HomePicks({ view: { cards, links, status } }: { view: HomePicksView }) {
  if (cards.length > 0) return <>
    <div className="home-picks">{cards.map(pick => <PickCard key={pick.key} pick={pick} />)}</div>
    {links.length > 0 && <p className="home-picks__more">{links.map(link => <Link key={link.path} to={link.path}>{link.label} <span aria-hidden="true">→</span></Link>)}</p>}
    <p className="home-picks__note">Lineform compares its models with sportsbook odds and prop lines. Green picks passed a test on live games; gray numbers are for reference only.</p>
  </>
  const text = status === 'loading' ? 'Loading validated picks'
    : status === 'error' ? 'Validated picks could not load. The slates below still work.'
      : 'No validated picks right now. Lineform compares its models with sportsbook odds and prop lines. A pick turns green and shows here only after its type of bet passes a test on live games; gray numbers are for reference only.'
  return <p className="home-panel home-picks__empty">{text}</p>
})
