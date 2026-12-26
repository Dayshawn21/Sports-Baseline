export type SportView = 'slate' | 'props' | 'model'

export const SPORT_VIEWS: SportView[] = ['slate', 'props', 'model']

/** Every sport has a slate; Props comes with a prop board and Model with a graded track record page. */
export type SportViewPaths = { slate: string, props?: string, model?: string }

interface SportDefinition {
  code: string
  label: string
  /** Detail pages (a match, a game, a player) sit under this prefix, so the nav highlights their sport. */
  prefix: string
  views: SportViewPaths
  /** The kinds of detail page under the prefix (`/nfl/game/:id`); any other path there is not a page. */
  details: readonly string[]
}

/** The sport registry: one entry per sport drives the sidebar, the phone tab bar and (with `SPORT_PAGES`) the routes. */
export const SPORTS = [
  { code: 'tennis', label: 'Tennis', prefix: '/tennis/', views: { slate: '/tennis', props: '/tennis/props', model: '/tennis/model' }, details: ['match', 'player'] },
  { code: 'nfl', label: 'NFL', prefix: '/nfl/', views: { slate: '/nfl', props: '/nfl/props', model: '/nfl/model' }, details: ['game', 'player'] },
  { code: 'nba', label: 'NBA', prefix: '/nba/', views: { slate: '/nba', props: '/nba/props', model: '/nba/model' }, details: ['game', 'player'] },
  { code: 'nhl', label: 'NHL', prefix: '/nhl/', views: { slate: '/nhl', props: '/nhl/props', model: '/nhl/model' }, details: ['game', 'player'] },
  { code: 'soccer', label: 'Soccer', prefix: '/soccer/', views: { slate: '/soccer' }, details: ['match'] },
] as const satisfies readonly SportDefinition[]

export type Sport = typeof SPORTS[number]['code']

function sportDefinition(sport: Sport): SportDefinition {
  return SPORTS.find(entry => entry.code === sport)!
}

export function sportViews(sport: Sport): { view: SportView, path: string }[] {
  return viewsOf(sportDefinition(sport))
}

function viewsOf(definition: SportDefinition): { view: SportView, path: string }[] {
  const views: SportViewPaths = definition.views
  return SPORT_VIEWS.flatMap(view => {
    const path = views[view]
    return path ? [{ view, path }] : []
  })
}

export const HOME_PATH = '/'
const ADMIN_PATH = '/admin'
export const WATCHLIST_PATH = '/watchlist'
const APP_NAME = 'Lineform'

const EXTRA_LINKS = [
  { key: '/tools', label: 'Tools' },
  { key: '/how-it-works', label: 'How it works' },
  { key: ADMIN_PATH, label: 'Admin' },
]

export const VIEW_LABELS: Record<SportView, string> = { slate: 'Slate', props: 'Props', model: 'Model' }

/** Visitors never see the Admin entry; the owner sees it once signed in, and always in dev. */
export function visibleNavItems<T extends { key: string }>(items: T[], adminVisible: boolean): T[] {
  return adminVisible ? items : items.filter(item => item.key !== ADMIN_PATH)
}

function sportViewEntry(pathname: string): { sport: SportDefinition, view: SportView } | null {
  for (const sport of SPORTS) {
    const match = sportViews(sport.code).find(entry => entry.path === pathname)
    if (match) return { sport, view: match.view }
  }
  return null
}

export function sportViewForPath(pathname: string): SportView | null {
  return sportViewEntry(pathname)?.view ?? null
}

/** The sport a path belongs to: one of its views or a detail page under its prefix; null elsewhere. */
function activeSport(pathname: string): SportDefinition | null {
  return sportViewEntry(pathname)?.sport ?? SPORTS.find(sport => pathname.startsWith(sport.prefix)) ?? null
}

/** The sport code a path belongs to, as `activeSport` reads it; null outside every sport. */
export function sportForPath(pathname: string): Sport | null {
  const code = activeSport(pathname)?.code
  return SPORTS.find(sport => sport.code === code)?.code ?? null
}

/** `scope` says what a sport covers when it has neither Props nor Model, so their absence does not read as a fault. */
export interface ShellSportTab { code: Sport, label: string, path: string, active: boolean, scope: string | null }
export interface ShellViewTab { view: SportView, label: string, path: string, active: boolean }
export interface ShellLink { key: string, label: string, active: boolean }
export interface ShellHomeTab { label: string, path: string, active: boolean }
export type ShellSectionKey = 'today' | SportView | 'watchlist'
/** A top-level destination in the sidebar and phone tab bar: Today, or one view of the current sport, which `sport` names. */
export interface ShellSection { key: ShellSectionKey, label: string, shortLabel: string, path: string, active: boolean, sport: string | null }
export interface ShellNav {
  home: ShellHomeTab
  sections: ShellSection[]
  sports: ShellSportTab[]
  views: ShellViewTab[]
  links: ShellLink[]
}

/**
 * Where a sport tab goes: the view being read (or the last one, off a view page) carries over, so
 * NFL Props to NBA is one click. The active sport follows the same rule, so its own tab never
 * throws the view away; the Slate tab (or `S`) is the way back to the slate.
 */
function sportTabPath(sport: SportDefinition, view: SportView | null): string {
  return (view && sport.views[view]) ?? sport.views.slate
}

function sportScope(sport: SportDefinition): string | null {
  return sport.views.props || sport.views.model ? null : 'Matches only'
}

const SECTION_ORDER: SportView[] = ['props', 'slate', 'model']

/** A game or match page sits under Games; a player page is reached from props, so it sits under Props. */
const DETAIL_SECTION: Record<string, SportView> = { game: 'slate', match: 'slate', player: 'props' }

function sectionLabels(view: SportView, sport: SportDefinition): { label: string, shortLabel: string } {
  if (view === 'slate') {
    const label = sport.code === 'tennis' ? 'Matches' : 'Games'
    return { label, shortLabel: label }
  }
  if (view === 'model') return { label: 'Model record', shortLabel: 'Model' }
  return { label: VIEW_LABELS[view], shortLabel: VIEW_LABELS[view] }
}

/** The section a sport page belongs to: its view, or the section its detail kind sits under. */
function currentSection(pathname: string, sport: SportDefinition | null): SportView | null {
  const view = sportViewForPath(pathname)
  if (view || !sport) return view
  const detail = pathname.slice(sport.prefix.length).split('/')[0]
  return sport.details.includes(detail) ? DETAIL_SECTION[detail] ?? null : null
}

/** Today plus the views of the page's sport, or of the last sport used (the first sport before any). */
function shellSections(pathname: string, lastSport: Sport | null): ShellSection[] {
  const pageSport = activeSport(pathname)
  const sport = pageSport ?? (lastSport ? sportDefinition(lastSport) : SPORTS[0])
  const current = pageSport ? currentSection(pathname, pageSport) : null
  const views: SportViewPaths = sport.views
  const today: ShellSection = { key: 'today', label: 'Today', shortLabel: 'Today', path: HOME_PATH, active: pathname === HOME_PATH, sport: null }
  const watchlist: ShellSection = { key: 'watchlist', label: 'Watchlist', shortLabel: 'Watchlist', path: WATCHLIST_PATH, active: pathname === WATCHLIST_PATH, sport: null }
  const sportSections: ShellSection[] = SECTION_ORDER.flatMap(view => {
    const path = views[view]
    return path ? [{ key: view, ...sectionLabels(view, sport), path, active: view === current, sport: sport.label }] : []
  })
  // Watchlist sits after Games, as in the design; Model record closes the list.
  const modelAt = sportSections.findIndex(section => section.key === 'model')
  const at = modelAt === -1 ? sportSections.length : modelAt
  return [today, ...sportSections.slice(0, at), watchlist, ...sportSections.slice(at)]
}

/** The phone tab bar has room for four sections beside Ask, so Model record moves into the More menu. */
export function phoneTabSections(sections: ShellSection[]): ShellSection[] {
  return sections.filter(section => section.key !== 'model')
}

/** Everything the shell shows for a path: sections, sport tabs, the active sport's views, and the other links. */
export function shellNav(
  pathname: string,
  adminVisible: boolean,
  lastView: SportView | null = null,
  lastSport: Sport | null = null,
): ShellNav {
  const sport = activeSport(pathname)
  const view = sportViewForPath(pathname)
  const carriedView = view ?? lastView
  return {
    home: { label: 'Home', path: HOME_PATH, active: pathname === HOME_PATH },
    sections: shellSections(pathname, lastSport),
    sports: SPORTS.map(entry => {
      const active = entry.code === sport?.code
      return { code: entry.code, label: entry.label, path: sportTabPath(entry, carriedView), active, scope: sportScope(entry) }
    }),
    views: sport
      ? viewsOf(sport).map(entry => ({ ...entry, label: VIEW_LABELS[entry.view], active: entry.view === view }))
      : [],
    links: visibleNavItems(EXTRA_LINKS, adminVisible).map(link => ({ ...link, active: link.key === pathname })),
  }
}

/** The phone More menu holds what the tab bar and sport picker do not: the sport's Model record, then the closing links. */
export function phoneMenuItems(adminVisible: boolean, modelPath: string | null = null): { key: string, label: string }[] {
  const links = visibleNavItems(EXTRA_LINKS, adminVisible)
  return modelPath ? [{ key: modelPath, label: 'Model record' }, ...links] : links
}

/** The browser tab title: the sport and view or detail kind (`NFL game`), then the app name. */
export function documentTitle(pathname: string): string {
  const sport = activeSport(pathname)
  const view = sportViewForPath(pathname)
  const extra = pathname === WATCHLIST_PATH ? { label: 'Watchlist' } : EXTRA_LINKS.find(link => link.key === pathname)
  const detail = sport && !view ? pathname.slice(sport.prefix.length).split('/')[0] : ''
  const page = extra?.label
    ?? (sport && view ? `${sport.label} ${view}` : null)
    ?? (sport && sport.details.includes(detail) ? `${sport.label} ${detail}` : null)
  return page ? `${page} · ${APP_NAME}` : APP_NAME
}
