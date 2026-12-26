import { afterEach, describe, expect, it, vi } from 'vitest'
import type { NflSlateGame } from '~/types/nfl'
import type { NhlValidatedProps } from '~/types/nhl'

/** Loads a module as a visitor in `zone` would, whatever zone the machine running the tests is in. */
async function inZone<T>(zone: string, load: () => Promise<T>): Promise<T> {
  const resolvedOptions = Intl.DateTimeFormat.prototype.resolvedOptions
  vi.resetModules()
  vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockImplementation(function (this: Intl.DateTimeFormat) {
    return { ...resolvedOptions.call(this), timeZone: zone }
  })
  return load()
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
  vi.resetModules()
})

function game(gameId: number, startUtc: string): NflSlateGame {
  return { gameId, startUtc, awayTeam: 'BUF', homeTeam: 'KC', lines: [] } as unknown as NflSlateGame
}

function nhlPick(startUtc: string): NhlValidatedProps {
  return { date: '2026-07-15', picks: [{ providerPropId: 'a', market: 'shots_on_goal', line: 0.5, startUtc }] } as unknown as NhlValidatedProps
}

// 2026 week 5: Sunday 1 PM and 4:25 PM ET, SNF 8:20 PM ET, MNF 8:15 PM ET.
const WEEK = [
  game(1, '2026-10-04T17:00:00Z'), game(2, '2026-10-04T20:25:00Z'),
  game(3, '2026-10-05T00:20:00Z'), game(4, '2026-10-06T00:15:00Z'),
]

describe('NFL prime time', () => {
  it.each([
    ['America/New_York', ['Sunday · 1:00 PM ET', 'Sunday · 4:25 PM ET']],
    ['America/Los_Angeles', ['Sunday · 10:00 AM PT', 'Sunday · 1:25 PM PT']],
    ['Europe/London', ['Sunday · 6:00 PM GMT+1', 'Sunday · 9:25 PM GMT+1']],
    ['Asia/Kolkata', ['Sunday · 10:30 PM GMT+5:30', 'Monday · 1:55 AM GMT+5:30']],
  ])('holds SNF and MNF alone for a visitor in %s', async (zone, day) => {
    const { kickoffWindows } = await inZone(zone, () => import('~/utils/nflSlate'))
    const windows = kickoffWindows(WEEK)
    expect(windows.map(window => window.title)).toEqual([...day, 'Prime time'])
    expect(windows[2].games.map(item => item.gameId)).toEqual([3, 4])
    expect(windows[2].subtitle).toBe('SNF and MNF · 2 games')
  })
})

describe('zone labels across daylight saving', () => {
  // Berlin is GMT+2 in July, but the page is open in December, when it is GMT+1.
  const JULY = '2026-07-15T18:00:00Z'
  const NOW = Date.parse('2026-12-26T12:00:00Z')

  async function berlin<T>(load: () => Promise<T>): Promise<T> {
    vi.useFakeTimers({ now: NOW, toFake: ['Date'] })
    return inZone('Europe/Berlin', load)
  }

  it.each<[string, () => Promise<string | undefined>]>([
    ['fmtLocalTime', async () => (await import('~/utils/format')).fmtLocalTime(JULY)],
    ['fmtLocalStart', async () => (await import('~/utils/format')).fmtLocalStart(JULY, NOW)],
    ['dayClockLocal', async () => (await import('~/utils/slatePeriod')).dayClockLocal(Date.parse(JULY))],
    ['gameStartLabel', async () => (await import('~/utils/gameState')).gameStartLabel(JULY)],
    ['gameStartParts', async () => (await import('~/utils/gameState')).gameStartParts(JULY)?.clock],
    ['nhlTimeLabel', async () => (await import('~/utils/nhlGame')).nhlTimeLabel(JULY, true)],
    ['nbaInjuryTime', async () => (await import('~/utils/nbaInjuries')).nbaInjuryTime(JULY)],
    ['tennis startLabel', async () => (await import('~/utils/tennisPropCards')).startLabel(JULY)],
    ['researchTimestamp', async () => (await import('~/utils/tennisResearch')).researchTimestamp(JULY)],
    ['nhlValidatedPicks', async () => (await import('~/utils/homeToday')).nhlValidatedPicks(nhlPick(JULY), Date.parse(JULY) - 3_600_000).cards[0].when],
    ['kickoffWindows', async () => (await import('~/utils/nflSlate')).kickoffWindows([game(1, JULY)])[0].title],
  ])('%s labels a July time with the July offset', async (_name, read) => {
    expect(await berlin(read)).toMatch(/8:00 PM GMT\+2$/)
  })

  it('keeps the page-wide label on today\'s offset', async () => {
    const { TZ_LABEL } = await berlin(() => import('~/utils/format'))
    expect(TZ_LABEL).toBe('GMT+1')
  })
})
