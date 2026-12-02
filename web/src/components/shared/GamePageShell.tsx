import { Tabs } from 'antd'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import PageHead from '~/components/shared/PageHead'
import '~/pages/nfl-slate.css'
import '~/pages/nfl-game.css'
import './game-page.css'

export type GameSport = 'nfl' | 'nba' | 'nhl' | 'soccer'

const SPORT_LABEL: Record<GameSport, string> = { nfl: 'NFL', nba: 'NBA', nhl: 'NHL', soccer: 'Soccer' }
const EVENT_NOUN: Record<GameSport, string> = { nfl: 'game', nba: 'game', nhl: 'game', soccer: 'match' }

interface CrumbProps {
  sport: GameSport
  /** The slate the game sits on, e.g. `/nba?date=2026-11-09`; the sport's slate root by default. */
  to?: string
}

function GameCrumb({ sport, to }: CrumbProps) {
  return <Link className="game-crumb" to={to ?? `/${sport}`}>← {SPORT_LABEL[sport]} slate</Link>
}

function shellClass(sport: GameSport): string {
  return ['page-shell nfl-slate nfl-game', sport === 'nfl' ? null : `${sport}-game`].filter(Boolean).join(' ')
}

interface ShellProps extends CrumbProps {
  /** `BUF @ KC`; the hero shows it, so the heading is for screen readers and the tab title. */
  title: string
  hero: ReactNode
  /** Joined with one separator, the same on every sport. */
  meta: string[]
  /** A line between the head and the tabs, e.g. NFL's data guide. */
  notice?: ReactNode
  tabsKey: number
  matchup: ReactNode
  /** Omitted for a sport with no props (soccer): the matchup content then shows without tabs. */
  props?: ReactNode
}

/** The frame every game page shares: Back crumb, hero head with one meta line, then Player Props and Matchup tabs. */
export function GamePageShell({ sport, to, title, hero, meta, notice, tabsKey, matchup, props }: ShellProps) {
  return <div className={shellClass(sport)}><div className="page-container is-wide">
    <GameCrumb sport={sport} to={to} />
    <header className="game-head">
      <h1 className="game-head__title">{title}</h1>
      {hero}
      <p className="game-head__meta">{meta.join(' · ')}</p>
    </header>
    {notice}
    {props === undefined ? matchup : <Tabs key={tabsKey} className="nfl-game-tabs lf-pill-tabs" defaultActiveKey="props" destroyOnHidden aria-label="Game sections" animated={false}
      items={[{ key: 'matchup', label: 'Matchup', children: matchup }, { key: 'props', label: 'Player props', children: props }]} />}
  </div></div>
}

/** Loading, error and not-found pages: the same crumb, with a placeholder head. */
export function GamePageState({ sport, children }: { sport: GameSport, children: ReactNode }) {
  return <div className={shellClass(sport)}><div className="page-container is-wide">
    <GameCrumb sport={sport} />
    <PageHead title={`${SPORT_LABEL[sport]} ${EVENT_NOUN[sport]}`} />
    {children}
  </div></div>
}

export function GameNotFound({ sport, reason }: { sport: GameSport, reason: string }) {
  return <GamePageState sport={sport}><p className="nfl-game-empty is-page">{EVENT_NOUN[sport] === 'match' ? 'Match' : 'Game'} not found. {reason}</p></GamePageState>
}
