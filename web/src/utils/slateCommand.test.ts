import { describe, expect, it } from 'vitest'
import type { SlateCommandRowInput, SlateCommandScope } from '~/types/slateCommand'
import {
  firstSlateCommandPath,
  initialSlateCommandState,
  matchingSlateCommandRows,
  matchingSlateCommandTargets,
  normalizeSlateCommand,
  slateCommandPlaceholder,
  slateCommandReducer,
} from '~/utils/slateCommand'
import {
  commandGameContext,
  nbaSlateCommandRows,
  nhlSlateCommandRows,
  soccerSlateCommandRows,
  nflSlateCommandRows,
  slateCommandRow,
  tennisSlateCommandRows,
} from '~/utils/slateCommandRows'

function row(input: Partial<SlateCommandRowInput> = {}) {
  return slateCommandRow({
    key: 'hou-jax',
    path: '/nfl/game/7',
    searchTerms: ['HOU at JAX', 'Houston Texans', 'Jacksonville Jaguars'],
    targets: [
      { key: 'game-7', kind: 'game', label: 'HOU at JAX', context: 'NFL game', path: '/nfl/game/7' },
      { key: 'team-hou', kind: 'team', label: 'HOU', context: 'Houston Texans', path: '/nfl/game/7' },
      { key: 'player-22', kind: 'player', label: 'Nico Collins', context: 'HOU at JAX', path: '/nfl/player/22' },
    ],
    ...input,
  })
}

describe('slateCommandPlaceholder', () => {
  it('names each sport event: a tennis match, a team sport game', () => {
    expect(slateCommandPlaceholder('/tennis', true)).toBe('Jump to a match or player...')
    expect(slateCommandPlaceholder('/nfl', true)).toBe('Jump to a game or player...')
    expect(slateCommandPlaceholder('/nba', true)).toBe('Jump to a game or player...')
    expect(slateCommandPlaceholder('/nhl', true)).toBe('Search teams or games...')
    expect(slateCommandPlaceholder('/soccer', true)).toBe('Search teams or matches...')
  })

  it('offers another event off the slate, and says when search is loading', () => {
    expect(slateCommandPlaceholder('/nfl/game/12', true)).toBe('Jump to another game or player...')
    expect(slateCommandPlaceholder('/tennis/match/9', true)).toBe('Jump to another match or player...')
    expect(slateCommandPlaceholder('/nfl', false)).toBe('Slate search loading...')
  })
})

describe('normalizeSlateCommand', () => {
  it('trims, collapses whitespace, and ignores case', () => {
    expect(normalizeSlateCommand('  Nico   COLLINS\n')).toBe('nico collins')
  })
})

describe('nhlSlateCommandRows', () => {
  const games = [
    { gameId: 7, awayTeam: 'MTL', homeTeam: 'CHI', awayTeamName: 'Montréal Canadiens', homeTeamName: 'Chicago Blackhawks' },
    { gameId: 8, awayTeam: 'CHI', homeTeam: 'TBL', awayTeamName: 'Chicago Blackhawks', homeTeamName: 'Tampa Bay Lightning' },
  ]

  it('matches team codes/full names without changing the loaded order or inventing player links', () => {
    const rows = nhlSlateCommandRows(games)
    expect(matchingSlateCommandRows(rows, ' chicago ')).toEqual(rows)
    expect(matchingSlateCommandRows(rows, 'MTL blackhawks').map(row => row.path)).toEqual(['/nhl/game/7'])
    expect(firstSlateCommandPath(rows, 'lightning')).toBe('/nhl/game/8')
    expect(rows.map(row => row.targets.map(target => target.kind))).toEqual([['game', 'team', 'team'], ['game', 'team', 'team']])
    expect(rows.every(row => row.targets.every(target => target.path === row.path && target.parentPath === row.path))).toBe(true)
    expect(matchingSlateCommandRows(rows, 'Player A')).toEqual([])
    expect(nhlSlateCommandRows([])).toEqual([])
  })

  it('omits invalid ids and gives repeated teams unique targets within their game', () => {
    const rows = nhlSlateCommandRows([...games, ...[0, -1, 1.5, NaN, Number.MAX_SAFE_INTEGER + 1].map(gameId => ({ ...games[0], gameId }))])
    expect(rows.map(row => row.key)).toEqual(['nhl-7', 'nhl-8'])
    const targets = matchingSlateCommandTargets(rows, 'CHI')
    expect(new Set(targets.map(target => target.path))).toEqual(new Set(['/nhl/game/7', '/nhl/game/8']))
  })

  it('matches NHL team names with and without accents, including direct team targets', () => {
    const rows = nhlSlateCommandRows(games)
    for (const query of ['montreal', 'MONTRÉAL', 'montre\u0301al']) {
      expect(matchingSlateCommandRows(rows, query).map(row => row.path)).toEqual(['/nhl/game/7'])
      expect(matchingSlateCommandTargets(rows, query).some(target => target.kind === 'team' && target.label === 'MTL')).toBe(true)
    }
  })
})

describe('slateCommandRow', () => {
  it('de-duplicates targets by stable key without changing first-seen order', () => {
    const duplicate = { key: 'player-22', kind: 'player' as const, label: 'Nico Collins', context: 'duplicate', path: '/nfl/player/22' }
    const built = row({ targets: [...row().targets, duplicate] })
    expect(built.targets.map(target => target.key)).toEqual(['game-7', 'team-hou', 'player-22'])
    expect(built.targets[2].context).toBe('HOU at JAX')
    expect(built.targets.every(target => target.parentPath === '/nfl/game/7')).toBe(true)
  })
})

describe('tennisSlateCommandRows', () => {
  const tennisRows = tennisSlateCommandRows([
    {
      key: 'm-41',
      tournament: 'Indian Wells',
      tour: 'CHALLENGER',
      tourLabel: 'WTA 125',
      players: ['Coco Gauff', 'Iga Swiatek'],
      match: {
        matchId: 41,
        prediction: { p1Id: 7, p2Id: 8 },
        props: [
          { playerId: 7, playerName: 'Coco Gauff' },
          { playerId: 7, playerName: 'C. Gauff' },
          { playerId: null, playerName: 'Unlinked Player' },
        ],
      },
    },
    {
      key: 'unlinked',
      tournament: null,
      tour: null,
      tourLabel: null,
      players: ['Unknown', null],
      match: { matchId: null, prediction: null, props: [{ playerId: -2, playerName: 'Unknown' }] },
    },
  ])

  it('builds a match-first target list and de-duplicates valid player destinations', () => {
    expect(tennisRows).toHaveLength(1)
    expect(tennisRows[0].targets.map(target => [target.kind, target.path])).toEqual([
      ['match', '/tennis/match/41'],
      ['player', '/tennis/player/7'],
      ['player', '/tennis/player/8'],
    ])
  })

  it('opens the match for its matchup, tournament and tour, and the player first for a player alias', () => {
    for (const query of ['Gauff Swiatek', 'Indian Wells', 'challenger', 'WTA 125']) {
      expect(firstSlateCommandPath(tennisRows, query)).toBe('/tennis/match/41')
    }
    expect(matchingSlateCommandTargets(tennisRows, 'C. Gauff').map(target => target.path)).toEqual([
      '/tennis/player/7',
      '/tennis/match/41',
    ])
    expect(firstSlateCommandPath(tennisRows, 'C. Gauff')).toBe('/tennis/player/7')
  })

  it('omits rows and player targets whose IDs cannot form valid routes', () => {
    expect(tennisRows.some(item => item.key === 'unlinked')).toBe(false)
    expect(tennisRows[0].targets.some(target => target.label === 'Unlinked Player')).toBe(false)
  })
})

describe('nflSlateCommandRows', () => {
  const rows = nflSlateCommandRows([
    {
      gameId: 71,
      awayTeam: 'HOU',
      homeTeam: 'JAX',
      lines: [
        { playerId: 22, playerName: 'Nico Collins' },
        { playerId: 22, playerName: 'N. Collins' },
        { playerId: 0, playerName: 'Invalid Player' },
      ],
    },
    { gameId: -1, awayTeam: 'BAD', homeTeam: 'ID', lines: [] },
  ])

  it('builds game, team, and de-duplicated valid player targets', () => {
    expect(rows).toHaveLength(1)
    expect(rows[0].targets.map(target => [target.kind, target.path])).toEqual([
      ['game', '/nfl/game/71'],
      ['team', '/nfl/game/71'],
      ['team', '/nfl/game/71'],
      ['player', '/nfl/player/22'],
    ])
  })

  it('lists a direct team or player hit before its game, and Enter opens that top hit', () => {
    expect(matchingSlateCommandTargets(rows, 'JAX').map(target => target.kind)).toEqual(['team', 'game'])
    expect(matchingSlateCommandTargets(rows, 'N. Collins').map(target => target.kind)).toEqual(['player', 'game'])
    expect(firstSlateCommandPath(rows, 'Nico')).toBe('/nfl/player/22')
  })

  it('finds a team by nickname or city as well as its code', () => {
    for (const query of ['jaguars', 'Jacksonville', 'houston texans']) {
      expect(firstSlateCommandPath(rows, query)).toBe('/nfl/game/71')
    }
    expect(matchingSlateCommandTargets(rows, 'texans').find(target => target.kind === 'team')?.context).toBe('Houston Texans')
  })

  it('ranks the team with an exact code ahead of a player whose name contains it', () => {
    const slate = nflSlateCommandRows([
      { gameId: 90, awayTeam: 'CLE', homeTeam: 'NO', lines: [{ playerId: 5, playerName: 'KC Concepcion' }] },
      { gameId: 91, awayTeam: 'NYJ', homeTeam: 'KC', lines: [] },
    ])
    expect(matchingSlateCommandRows(slate, 'KC').map(row => row.path)).toEqual(['/nfl/game/90', '/nfl/game/91'])
    expect(firstSlateCommandPath(slate, 'KC')).toBe('/nfl/game/91')
    expect(matchingSlateCommandTargets(slate, 'KC')[0].path).toBe('/nfl/game/91')
    expect(firstSlateCommandPath(slate, 'concepcion')).toBe('/nfl/player/5')
  })

  it('ranks every Allen above the games, lists each game once, and leaves out games with no Allen', () => {
    const slate = nflSlateCommandRows([
      { gameId: 1, awayTeam: 'BUF', homeTeam: 'MIA', lines: [{ playerId: 10, playerName: 'Josh Allen' }, { playerId: 11, playerName: 'Ray Davis' }], commandContext: 'Final · BUF 30 @ MIA 20' },
      { gameId: 2, awayTeam: 'DAL', homeTeam: 'NYG', lines: [] },
      { gameId: 3, awayTeam: 'CHI', homeTeam: 'DET', lines: [{ playerId: 12, playerName: 'Keenan Allen' }, { playerId: 13, playerName: 'Allen Robinson' }] },
    ])
    expect(matchingSlateCommandTargets(slate, 'allen').map(target => [target.kind, target.label])).toEqual([
      ['player', 'Josh Allen'], ['player', 'Keenan Allen'], ['player', 'Allen Robinson'], ['game', 'BUF @ MIA'], ['game', 'CHI @ DET'],
    ])
    expect(firstSlateCommandPath(slate, 'allen')).toBe('/nfl/player/10')
    expect(matchingSlateCommandTargets(slate, 'allen').filter(target => target.kind === 'game').map(target => target.context))
      .toEqual(['Final · BUF 30 @ MIA 20', 'NFL game'])
  })
})

describe('commandGameContext', () => {
  it('adds the score to a final and leaves a start time alone', () => {
    const final = { away: { code: 'TB', score: 24 }, home: { code: 'CHI', score: 27 } }
    expect(commandGameContext('Final', final)).toBe('Final · TB 24 @ CHI 27')
    expect(commandGameContext('Mon 7:15 PM CT')).toBe('Mon 7:15 PM CT')
    expect(commandGameContext('Final', { ...final, home: { code: 'CHI', score: null } })).toBe('Final')
  })
})

describe('nbaSlateCommandRows', () => {
  const games = [{
    gameId: 81,
    awayTeam: 'OKC',
    homeTeam: 'MIN',
    awayTeamName: 'Oklahoma City Thunder',
    homeTeamName: 'Minnesota Timberwolves',
  }]
  const gaps = [
    { gameId: 81, playerId: 31, playerName: 'Shai Gilgeous-Alexander' },
    { gameId: 81, playerId: 31, playerName: 'Shai Gilgeous Alexander' },
    { gameId: 81, playerId: -1, playerName: 'Invalid Player' },
    { gameId: 999, playerId: 32, playerName: 'Other Game' },
  ]

  it('matches team codes, full names, and de-duplicated digest players to the game route', () => {
    const rows = nbaSlateCommandRows(games, gaps)
    for (const query of ['OKC', 'Oklahoma City', 'Timberwolves', 'Gilgeous Alexander']) {
      expect(firstSlateCommandPath(rows, query)).toBe('/nba/game/81')
    }
    expect(rows[0].targets.filter(target => target.kind === 'player').map(target => target.path)).toEqual(['/nba/game/81'])
    expect(matchingSlateCommandTargets(rows, 'Shai').map(target => target.kind)).toEqual(['player', 'game'])
  })

  it('keeps game and team search available without digest data', () => {
    const rows = nbaSlateCommandRows(games, [])
    expect(matchingSlateCommandTargets(rows, 'Minnesota').map(target => target.kind)).toEqual(['team', 'game'])
    expect(matchingSlateCommandTargets(rows, 'Shai')).toEqual([])
  })
})

describe('command matching', () => {
  const rows = [
    row(),
    row({
      key: 'buf-lv',
      path: '/nfl/game/8',
      searchTerms: ['BUF at LV'],
      targets: [{ key: 'game-8', kind: 'game', label: 'BUF at LV', context: 'NFL game', path: '/nfl/game/8' }],
    }),
  ]

  it('requires every query token while preserving registered row order', () => {
    expect(matchingSlateCommandRows(rows, 'jax hou').map(item => item.key)).toEqual(['hou-jax'])
    expect(matchingSlateCommandRows(rows, 'at').map(item => item.key)).toEqual(['hou-jax', 'buf-lv'])
  })

  it('lets a player match its parent game and returns the direct player target', () => {
    expect(matchingSlateCommandRows(rows, 'nico').map(item => item.key)).toEqual(['hou-jax'])
    expect(matchingSlateCommandTargets(rows, 'nico').map(target => target.path)).toEqual(['/nfl/player/22', '/nfl/game/7'])
    expect(firstSlateCommandPath(rows, 'nico')).toBe('/nfl/player/22')
  })

  it('treats an empty query as no filter and no open results', () => {
    expect(matchingSlateCommandRows(rows, '  ')).toEqual(rows)
    expect(matchingSlateCommandTargets(rows, '')).toEqual([])
    expect(firstSlateCommandPath(rows, 'missing')).toBeNull()
  })
})

describe('slateCommandReducer', () => {
  const scope = (periodKey: string): SlateCommandScope => ({ periodKey, rows: [row()] })

  it('keeps a query when the same period refreshes its registered rows', () => {
    let state = slateCommandReducer(initialSlateCommandState('/nfl'), { type: 'register', routeKey: '/nfl', scope: scope('2026-6') })
    state = slateCommandReducer(state, { type: 'query', query: 'JAX' })
    state = slateCommandReducer(state, { type: 'register', routeKey: '/nfl', scope: scope('2026-6') })
    expect(state.query).toBe('JAX')
  })

  it('returns the same state for an unchanged scope registration', () => {
    const registered = scope('2026-6')
    const state = { routeKey: '/nfl', query: '', scope: registered }
    expect(slateCommandReducer(state, { type: 'register', routeKey: '/nfl', scope: registered })).toBe(state)
    expect(slateCommandReducer(state, { type: 'register', routeKey: '/nfl', scope: scope('2026-6') })).toBe(state)
  })

  it('clears stale query and targets when the route changes', () => {
    const active = { routeKey: '/nfl', query: 'JAX', scope: scope('2026-6') }
    expect(slateCommandReducer(active, { type: 'route', routeKey: '/nba' })).toEqual(initialSlateCommandState('/nba'))
  })

  it('clears a stale query when the registered period changes or disappears', () => {
    const active = { routeKey: '/nfl', query: 'JAX', scope: scope('2026-6') }
    expect(slateCommandReducer(active, { type: 'register', routeKey: '/nfl', scope: scope('2026-7') }).query).toBe('')
    expect(slateCommandReducer(active, { type: 'register', routeKey: '/nfl', scope: null })).toMatchObject({ query: '', scope: null })
  })
})

describe('soccerSlateCommandRows', () => {
  const games = [
    { gameId: 21, homeTeamName: 'Atlético Madrid', awayTeamName: 'Sevilla' },
    { gameId: 22, homeTeamName: 'Real Madrid', awayTeamName: 'Girona' },
  ]

  it('finds matches by team name, accents or not, and opens the match page', () => {
    const rows = soccerSlateCommandRows(games)
    expect(matchingSlateCommandRows(rows, 'madrid').map(row => row.path)).toEqual(['/soccer/match/21', '/soccer/match/22'])
    expect(firstSlateCommandPath(rows, 'atletico')).toBe('/soccer/match/21')
    expect(rows[0].targets.map(target => target.label)).toEqual(['Atlético Madrid v Sevilla', 'Atlético Madrid', 'Sevilla'])
    expect(soccerSlateCommandRows([{ ...games[0], gameId: 0 }])).toEqual([])
  })
})
