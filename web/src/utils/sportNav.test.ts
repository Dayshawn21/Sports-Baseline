import { describe, expect, it } from 'vitest'
import { SPORTS, documentTitle, phoneMenuItems, phoneTabSections, shellNav, sportViewForPath, sportViews, visibleNavItems } from '~/utils/sportNav'

describe('sportViewForPath', () => {
  it('maps each sport route to its view', () => {
    expect(sportViewForPath('/tennis')).toBe('slate')
    expect(sportViewForPath('/tennis/props')).toBe('props')
    expect(sportViewForPath('/tennis/model')).toBe('model')
    expect(sportViewForPath('/nfl')).toBe('slate')
    expect(sportViewForPath('/nfl/props')).toBe('props')
    expect(sportViewForPath('/nfl/model')).toBe('model')
    expect(sportViewForPath('/nba')).toBe('slate')
    expect(sportViewForPath('/nba/props')).toBe('props')
    expect(sportViewForPath('/nba/model')).toBe('model')
  })

  it('returns null off the sport routes, home included', () => {
    expect(sportViewForPath('/')).toBeNull()
    expect(sportViewForPath('/admin')).toBeNull()
  })
})

describe('sportViews', () => {
  it('gives both sports slate, props and model views', () => {
    expect(sportViews('tennis')).toEqual([
      { view: 'slate', path: '/tennis' },
      { view: 'props', path: '/tennis/props' },
      { view: 'model', path: '/tennis/model' },
    ])
    expect(sportViews('nfl')).toEqual([
      { view: 'slate', path: '/nfl' },
      { view: 'props', path: '/nfl/props' },
      { view: 'model', path: '/nfl/model' },
    ])
  })
})

describe('SPORTS registry', () => {
  it('never gives two views the same path', () => {
    const paths = SPORTS.flatMap(sport => sportViews(sport.code).map(entry => entry.path))
    expect(new Set(paths).size).toBe(paths.length)
  })

  it('keeps every view under its sport prefix, so none claims the home path', () => {
    for (const sport of SPORTS) {
      for (const { path } of sportViews(sport.code)) {
        expect(`${path}/`.startsWith(sport.prefix)).toBe(true)
      }
    }
  })
})

describe('NBA', () => {
  it('has slate, props and model views', () => {
    expect(sportViews('nba')).toEqual([
      { view: 'slate', path: '/nba' }, { view: 'props', path: '/nba/props' }, { view: 'model', path: '/nba/model' },
    ])
  })

  it('names the Props view in the document title', () => {
    expect(documentTitle('/nba/props')).toBe('NBA props · Lineform')
  })
})

describe('NHL', () => {
  it('exposes Slate and Props and recognizes game details under its prefix', () => {
    expect(sportViews('nhl')).toEqual([
      { view: 'slate', path: '/nhl' }, { view: 'props', path: '/nhl/props' }, { view: 'model', path: '/nhl/model' },
    ])
    expect(sportViewForPath('/nhl')).toBe('slate')
    expect(sportViewForPath('/nhl/game/57029')).toBeNull()
    expect(sportViewForPath('/nhl/props')).toBe('props')
    expect(sportViewForPath('/nhl/model')).toBe('model')
  })

  it('keeps NHL selected on slate and game pages and lists Slate, Props and Model', () => {
    const slate = shellNav('/nhl', false)
    expect(slate.sports.filter(sport => sport.active).map(sport => sport.code)).toEqual(['nhl'])
    expect(slate.views).toEqual([
      { view: 'slate', label: 'Slate', path: '/nhl', active: true },
      { view: 'props', label: 'Props', path: '/nhl/props', active: false },
      { view: 'model', label: 'Model', path: '/nhl/model', active: false },
    ])
    const game = shellNav('/nhl/game/57029', false)
    expect(game.sports.filter(sport => sport.active).map(sport => sport.code)).toEqual(['nhl'])
    expect(game.views.map(entry => entry.view)).toEqual(['slate', 'props', 'model'])
    expect(shellNav('/nhl/model', false).views.find(entry => entry.active)?.view).toBe('model')
    expect(documentTitle('/nhl/model')).toBe('NHL model · Lineform')
    expect(documentTitle('/watchlist')).toBe('Watchlist · Lineform')
    expect(shellNav('/nhl/props', false).views.find(entry => entry.active)?.view).toBe('props')
    expect(documentTitle('/nhl')).toBe('NHL slate · Lineform')
    expect(documentTitle('/nhl/game/57029')).toBe('NHL game · Lineform')
    expect(documentTitle('/nhl/props')).toBe('NHL props · Lineform')
  })
})

describe('visibleNavItems', () => {
  const items = [{ key: '/nfl' }, { key: '/how-it-works' }, { key: '/admin' }]

  it('hides Admin from visitors', () => {
    expect(visibleNavItems(items, false).map(item => item.key)).toEqual(['/nfl', '/how-it-works'])
  })

  it('shows Admin to the signed-in owner', () => {
    expect(visibleNavItems(items, true)).toEqual(items)
  })
})

describe('shellNav', () => {
  const active = <T extends { active: boolean }>(items: T[]) => items.filter(item => item.active)

  it('marks the sport and view of each sport route', () => {
    const nfl = shellNav('/nfl/props', false)
    expect(nfl.sports.map(sport => [sport.label, sport.path, sport.active])).toEqual([
      ['Tennis', '/tennis/props', false], ['NFL', '/nfl/props', true], ['NBA', '/nba/props', false], ['NHL', '/nhl/props', false],
      ['Soccer', '/soccer', false],
    ])
    expect(nfl.views).toEqual([
      { view: 'slate', label: 'Slate', path: '/nfl', active: false },
      { view: 'props', label: 'Props', path: '/nfl/props', active: true },
      { view: 'model', label: 'Model', path: '/nfl/model', active: false },
    ])
    expect(active(shellNav('/tennis', false).sports).map(sport => sport.code)).toEqual(['tennis'])
    expect(active(shellNav('/tennis', false).views).map(view => view.view)).toEqual(['slate'])
  })

  it('keeps the view when switching sport, the active sport included', () => {
    const paths = (nav: ReturnType<typeof shellNav>) => Object.fromEntries(nav.sports.map(sport => [sport.code, sport.path]))
    expect(paths(shellNav('/nba/model', false))).toEqual({ tennis: '/tennis/model', nfl: '/nfl/model', nba: '/nba/model', nhl: '/nhl/model', soccer: '/soccer' })
    expect(paths(shellNav('/nfl', false))).toEqual({ tennis: '/tennis', nfl: '/nfl', nba: '/nba', nhl: '/nhl', soccer: '/soccer' })
  })

  it('carries the last view from Home and detail pages, defaulting to the slate', () => {
    const nbaPath = (pathname: string, lastView: Parameters<typeof shellNav>[2]) =>
      shellNav(pathname, false, lastView).sports.find(sport => sport.code === 'nba')?.path
    expect(nbaPath('/', 'props')).toBe('/nba/props')
    expect(nbaPath('/nfl/game/52', 'props')).toBe('/nba/props')
    expect(nbaPath('/nba/game/7', 'props')).toBe('/nba/props')
    expect(nbaPath('/', null)).toBe('/nba')
    expect(nbaPath('/nfl/props', 'model')).toBe('/nba/props')
  })

  it('highlights Home alone on the home path and never on another page', () => {
    const home = shellNav('/', false)
    expect(home.home).toEqual({ label: 'Home', path: '/', active: true })
    expect(active(home.sports)).toEqual([])
    expect(home.views).toEqual([])
    for (const path of ['/tennis', '/nfl/game/52', '/how-it-works']) expect(shellNav(path, false).home.active).toBe(false)
  })

  it('lists only the views a sport has', () => {
    expect(shellNav('/nba/model', false).views.map(view => view.label)).toEqual(['Slate', 'Props', 'Model'])
    expect(shellNav('/nba/props', false).views.filter(view => view.active).map(view => view.view)).toEqual(['props'])
  })

  it('keeps the sport but no view on a detail page', () => {
    const game = shellNav('/nfl/game/52', false)
    expect(active(game.sports).map(sport => sport.code)).toEqual(['nfl'])
    expect(game.views).toHaveLength(3)
    expect(active(game.views)).toEqual([])
    expect(active(shellNav('/tennis/match/82864', false).sports).map(sport => sport.code)).toEqual(['tennis'])
  })

  it('shows no views off the sport pages', () => {
    for (const path of ['/tools', '/how-it-works', '/admin', '/parlays']) {
      const nav = shellNav(path, true)
      expect(nav.views).toEqual([])
      expect(active(nav.sports)).toEqual([])
    }
    expect(active(shellNav('/how-it-works', false).links).map(link => link.key)).toEqual(['/how-it-works'])
    expect(active(shellNav('/tools', false).links).map(link => link.key)).toEqual(['/tools'])
  })

  it('hides Admin from visitors and shows it to the owner', () => {
    expect(shellNav('/', false).links.map(link => link.label)).toEqual(['Tools', 'How it works'])
    expect(shellNav('/', true).links.map(link => link.label)).toEqual(['Tools', 'How it works', 'Admin'])
  })
})

describe('shellNav sections', () => {
  const sections = (pathname: string, lastView: Parameters<typeof shellNav>[2] = null, lastSport: Parameters<typeof shellNav>[3] = null) =>
    shellNav(pathname, false, lastView, lastSport).sections

  it('lists Today, Props, Games, Watchlist and Model record for the active sport, in the design order', () => {
    expect(sections('/nba/props')).toEqual([
      { key: 'today', label: 'Today', shortLabel: 'Today', path: '/', active: false, sport: null },
      { key: 'props', label: 'Props', shortLabel: 'Props', path: '/nba/props', active: true, sport: 'NBA' },
      { key: 'slate', label: 'Games', shortLabel: 'Games', path: '/nba', active: false, sport: 'NBA' },
      { key: 'watchlist', label: 'Watchlist', shortLabel: 'Watchlist', path: '/watchlist', active: false, sport: null },
      { key: 'model', label: 'Model record', shortLabel: 'Model', path: '/nba/model', active: false, sport: 'NBA' },
    ])
  })

  it('says what a sport without Props and Model covers', () => {
    expect(shellNav('/', false).sports.filter(sport => sport.scope).map(sport => [sport.code, sport.scope])).toEqual([['soccer', 'Matches only']])
  })

  it('marks Watchlist alone on its page', () => {
    expect(sections('/watchlist').filter(section => section.active).map(section => section.key)).toEqual(['watchlist'])
  })

  it('gives the phone tab bar every section but Model record, which moves to More', () => {
    expect(phoneTabSections(sections('/nba/props')).map(section => section.key)).toEqual(['today', 'props', 'slate', 'watchlist'])
  })

  it('calls the tennis slate Matches', () => {
    expect(sections('/tennis').find(section => section.key === 'slate')).toMatchObject({ label: 'Matches', shortLabel: 'Matches', path: '/tennis', active: true })
  })

  it('marks Today alone on Home and points the views at the last sport used, else the first sport', () => {
    const home = sections('/', 'props', 'nhl')
    expect(home.filter(section => section.active).map(section => section.key)).toEqual(['today'])
    expect(home.map(section => section.path)).toEqual(['/', '/nhl/props', '/nhl', '/watchlist', '/nhl/model'])
    expect(sections('/').map(section => section.path)).toEqual(['/', '/tennis/props', '/tennis', '/watchlist', '/tennis/model'])
  })

  it('follows the page sport over the last sport', () => {
    expect(sections('/nfl/model', null, 'nba').map(section => section.path)).toEqual(['/', '/nfl/props', '/nfl', '/watchlist', '/nfl/model'])
  })

  it('marks Games on a game or match page and Props on a player page', () => {
    const activeKey = (pathname: string) => sections(pathname).filter(section => section.active).map(section => section.key)
    expect(activeKey('/nfl/game/52')).toEqual(['slate'])
    expect(activeKey('/tennis/match/82864')).toEqual(['slate'])
    expect(activeKey('/nba/player/12')).toEqual(['props'])
    expect(activeKey('/nfl/unknown/1')).toEqual([])
  })

  it('marks no section off the sport pages and Home', () => {
    for (const path of ['/tools', '/how-it-works', '/admin', '/parlays']) {
      expect(sections(path).filter(section => section.active)).toEqual([])
    }
  })
})

describe('documentTitle', () => {
  it('names each sport view', () => {
    expect(documentTitle('/')).toBe('Lineform')
    expect(documentTitle('/tennis')).toBe('Tennis slate · Lineform')
    expect(documentTitle('/tennis/props')).toBe('Tennis props · Lineform')
    expect(documentTitle('/nfl')).toBe('NFL slate · Lineform')
    expect(documentTitle('/nfl/model')).toBe('NFL model · Lineform')
    expect(documentTitle('/nba/model')).toBe('NBA model · Lineform')
  })

  it('names detail pages by kind', () => {
    expect(documentTitle('/nfl/game/52')).toBe('NFL game · Lineform')
    expect(documentTitle('/nba/game/21320')).toBe('NBA game · Lineform')
    expect(documentTitle('/tennis/match/82864')).toBe('Tennis match · Lineform')
    expect(documentTitle('/tennis/player/7')).toBe('Tennis player · Lineform')
  })

  it('gives an unknown path under a sport no page title', () => {
    expect(documentTitle('/nfl/board')).toBe('Lineform')
    expect(documentTitle('/tennis/game/5')).toBe('Lineform')
    expect(documentTitle('/nba/')).toBe('Lineform')
  })

  it('names the other pages and falls back to the app name', () => {
    expect(documentTitle('/tools')).toBe('Tools · Lineform')
    expect(documentTitle('/how-it-works')).toBe('How it works · Lineform')
    expect(documentTitle('/admin')).toBe('Admin · Lineform')
    expect(documentTitle('/parlays')).toBe('Lineform')
    expect(documentTitle('/nope')).toBe('Lineform')
  })
})

describe('phoneMenuItems', () => {
  it('holds only the closing links, leaving Today and the views to the tab bar and sports to the picker', () => {
    expect(phoneMenuItems(false)).toEqual([
      { key: '/tools', label: 'Tools' },
      { key: '/how-it-works', label: 'How it works' },
    ])
  })

  it('adds Admin for the owner', () => {
    expect(phoneMenuItems(true).map(item => item.label)).toEqual(['Tools', 'How it works', 'Admin'])
  })

  it("leads with the sport's Model record, which the tab bar gives to Watchlist", () => {
    expect(phoneMenuItems(false, '/nba/model')[0]).toEqual({ key: '/nba/model', label: 'Model record' })
  })
})

describe('Soccer', () => {
  it('has a slate and match pages only, with Games as its one sport section', () => {
    const nav = shellNav('/soccer/match/184298', false)
    expect(nav.sports.filter(sport => sport.active).map(sport => sport.code)).toEqual(['soccer'])
    expect(nav.views.map(view => view.view)).toEqual(['slate'])
    expect(nav.sections.map(section => [section.key, section.active])).toEqual([
      ['today', false], ['slate', true], ['watchlist', false],
    ])
    expect(documentTitle('/soccer')).toBe('Soccer slate · Lineform')
    expect(documentTitle('/soccer/match/184298')).toBe('Soccer match · Lineform')
    expect(documentTitle('/soccer/game/1')).toBe('Lineform')
  })
})
