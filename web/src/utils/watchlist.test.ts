import { describe, expect, it } from 'vitest'
import {
  WATCHLIST_CAP, addEntry, boardLines, currentLines, rungBoardLines, entryKey, lineStatus, parseStored, pruneExpired, removeEntry, rowDrafts, sortEntries, startStatus,
  type WatchDraft, type WatchEntry,
} from '~/utils/watchlist'

const NOW = Date.UTC(2026, 10, 30, 17, 0)
const HOUR = 3_600_000

function draft(overrides: Partial<WatchDraft> = {}): WatchDraft {
  return {
    sport: 'nba', market: 'assists', marketLabel: 'Assists', playerId: '12', playerName: 'Josh Giddey', line: 9,
    payout: 'standard', eventId: '21021', matchup: 'CHI @ MIL', startMs: NOW + 3 * HOUR, path: '/nba/player/12', ...overrides,
  }
}

const entry = (overrides: Partial<WatchDraft> = {}, addedMs = NOW): WatchEntry => ({ ...draft(overrides), addedMs })

describe('entryKey', () => {
  it('names one exact line: sport, market, player, payout, line and tennis source', () => {
    expect(entryKey(draft())).toBe('nba|assists|12|standard|9')
    expect(entryKey(draft({ sport: 'tennis', source: 'prizepicks', payout: 'demon', line: 20.5 }))).toBe('tennis|assists|12|demon|20.5|prizepicks')
  })
})

describe('addEntry', () => {
  it('adds a line with the time it was added', () => {
    const result = addEntry([], draft(), NOW)
    expect(result.status).toBe('added')
    expect(result.list).toEqual([entry()])
  })

  it('keeps one entry when the same line is added twice', () => {
    const result = addEntry([entry()], draft(), NOW + HOUR)
    expect(result.status).toBe('exists')
    expect(result.list).toHaveLength(1)
    expect(result.list[0].addedMs).toBe(NOW)
  })

  it("keeps a player's other lines in the same market as separate entries", () => {
    const result = addEntry([entry()], draft({ payout: 'goblin', line: 6.5 }), NOW)
    expect(result.list).toHaveLength(2)
  })

  it('refuses at the cap instead of dropping the oldest', () => {
    const full = Array.from({ length: WATCHLIST_CAP }, (_, index) => entry({ playerId: String(index) }))
    const result = addEntry(full, draft({ playerId: 'new' }), NOW)
    expect(result.status).toBe('full')
    expect(result.list).toBe(full)
  })
})

describe('removeEntry', () => {
  it('removes by key and leaves the rest', () => {
    const other = entry({ playerId: '13' })
    expect(removeEntry([entry(), other], entryKey(draft()))).toEqual([other])
  })
})

describe('pruneExpired', () => {
  it('drops entries three days after their start and keeps undated ones', () => {
    const old = entry({ playerId: 'old', startMs: NOW - 73 * HOUR })
    const recent = entry({ playerId: 'recent', startMs: NOW - 71 * HOUR })
    const undated = entry({ playerId: 'undated', startMs: null })
    expect(pruneExpired([old, recent, undated], NOW).map(item => item.playerId)).toEqual(['recent', 'undated'])
  })
})

describe('sortEntries', () => {
  it('orders by start time, undated last, then by name', () => {
    const rows = sortEntries([
      entry({ playerId: 'c', playerName: 'C', startMs: null }),
      entry({ playerId: 'b', playerName: 'B', startMs: NOW + HOUR }),
      entry({ playerId: 'a', playerName: 'A', startMs: NOW + HOUR }),
      entry({ playerId: 'd', playerName: 'D', startMs: NOW }),
    ])
    expect(rows.map(item => item.playerId)).toEqual(['d', 'a', 'b', 'c'])
  })
})

describe('parseStored', () => {
  it('reads a stored list and skips malformed entries', () => {
    const raw = JSON.stringify([entry(), { sport: 'nba' }, 4, { ...entry(), payout: 'boosted' }, { ...entry({ sport: 'cricket' as WatchDraft['sport'] }) }])
    expect(parseStored(raw)).toEqual([entry()])
  })

  it('drops the validated flag that older saves carried, so a saved line never reads as a pick', () => {
    const raw = JSON.stringify([{ ...entry(), validated: true }])
    expect(parseStored(raw)).toEqual([entry()])
  })

  it('treats missing or broken JSON as an empty list', () => {
    expect(parseStored(null)).toEqual([])
    expect(parseStored('{not json')).toEqual([])
    expect(parseStored('{"a":1}')).toEqual([])
  })
})

describe('lineStatus', () => {
  it('says nothing when the board is not loaded', () => {
    expect(lineStatus(entry(), undefined)).toBeNull()
  })

  it('reports a line still posted at the same number', () => {
    expect(lineStatus(entry(), [9])).toEqual({ kind: 'same', text: 'still 9.0' })
  })

  it('shows both numbers when the line moved and never re-points the entry', () => {
    const saved = entry()
    expect(lineStatus(saved, [9.5])).toEqual({ kind: 'moved', text: 'added 9.0, now 9.5' })
    expect(saved.line).toBe(9)
  })

  it('picks the nearest when a payout type has several lines', () => {
    expect(lineStatus(entry({ payout: 'goblin', line: 6.5 }), [7.5, 6.5])).toEqual({ kind: 'same', text: 'still 6.5' })
  })

  it('says no longer posted when the board has nothing for it', () => {
    expect(lineStatus(entry(), [])).toEqual({ kind: 'gone', text: 'No longer posted' })
  })
})

describe('startStatus', () => {
  it('reads Started once the start time passes', () => {
    expect(startStatus(entry(), NOW)).toBeNull()
    expect(startStatus(entry({ startMs: NOW - 1 }), NOW)).toBe('Started')
    expect(startStatus(entry({ startMs: null }), NOW)).toBeNull()
  })
})

describe('rowDrafts', () => {
  const base = { sport: 'nba' as const, market: 'assists', marketLabel: 'Assists', playerId: '12', playerName: 'Josh Giddey', eventId: '21021', matchup: 'CHI @ MIL', startMs: NOW, path: '/p' }

  it("builds the standard line and one draft per goblin or demon chip", () => {
    const drafts = rowDrafts(base, '9', [{ line: '6.5', type: 'goblin' }, { line: '11.5', type: 'demon' }])
    expect(drafts.standard).toMatchObject({ line: 9, payout: 'standard' })
    expect(drafts.alts.map(alt => alt && [alt.line, alt.payout])).toEqual([[6.5, 'goblin'], [11.5, 'demon']])
  })

  it('gives null when there is no standard line or a chip line is not a number', () => {
    const drafts = rowDrafts(base, null, [{ line: 'n/a', type: 'goblin' }])
    expect(drafts.standard).toBeNull()
    expect(drafts.alts).toEqual([null])
  })
})

describe('boardLines and currentLines', () => {
  const board = boardLines([
    { sport: 'nba', market: 'assists', playerId: '12', payout: 'standard', eventId: '21021', line: 9.5 },
    { sport: 'nba', market: 'assists', playerId: '12', payout: 'goblin', eventId: '21021', line: 6.5 },
    { sport: 'nba', market: 'assists', playerId: '12', payout: 'goblin', eventId: '21021', line: 7.5 },
  ])

  it('returns the posted lines for the same player, market and payout', () => {
    expect(currentLines(entry(), board)).toEqual([9.5])
    expect(currentLines(entry({ payout: 'goblin', line: 6.5 }), board)).toEqual([6.5, 7.5])
  })

  it('returns an empty list when the game is on the board but the line is not', () => {
    expect(currentLines(entry({ playerId: '99' }), board)).toEqual([])
  })

  it('claims nothing for a game the board does not cover', () => {
    expect(currentLines(entry({ eventId: '30000' }), board)).toBeUndefined()
    expect(currentLines(entry({ eventId: null }), board)).toBeUndefined()
    expect(currentLines(entry(), undefined)).toBeUndefined()
  })

  it('keeps tennis sources apart', () => {
    const tennis = boardLines([{ sport: 'tennis', market: 'Total Games', playerId: '1', payout: 'standard', source: 'prizepicks', eventId: '5', line: 20.5 }])
    expect(currentLines(entry({ sport: 'tennis', market: 'Total Games', playerId: '1', source: 'underdog', eventId: '5', line: 20.5 }), tennis)).toEqual([])
  })
})

describe('rungBoardLines', () => {
  it("reads every rung of an NBA or NHL board, skipping payout types the store does not know", () => {
    const board = rungBoardLines('nba', [{ market: 'assists', rows: [{ game: { gameId: 21021 }, row: { playerId: 12, rungs: [
      { line: 9.5, oddsType: 'standard' }, { line: 6.5, oddsType: 'goblin' }, { line: 4.5, oddsType: 'flex' }, { line: 9, oddsType: null },
    ] } }] }])
    expect(currentLines(entry(), board)).toEqual([9.5, 9])
    expect(currentLines(entry({ payout: 'goblin', line: 6.5 }), board)).toEqual([6.5])
  })
})
