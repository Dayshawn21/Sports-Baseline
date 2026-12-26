import { LOCAL_TZ, localDayKey } from '~/utils/format'

function zoneOffsetMs(ms: number, timeZone: string): number {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', {
    timeZone, hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric', second: 'numeric',
  }).formatToParts(ms).map(part => [part.type, Number(part.value)]))
  const wall = Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute, parts.second)
  return wall - (ms - (ms % 1000))
}

/** The UTC instant a local day starts, checking the offset again in case daylight saving changes near midnight. */
function localMidnightUtc(date: string, timeZone: string): number {
  const utcMidnight = Date.parse(`${date}T00:00:00Z`)
  const firstGuess = utcMidnight - zoneOffsetMs(utcMidnight, timeZone)
  return utcMidnight - zoneOffsetMs(firstGuess, timeZone)
}

/**
 * The stored `match_date` values that can hold a local day's matches.
 *
 * `match_date` is the UTC date, so a local day spans two of them: west of UTC
 * the evening lands on the next UTC date, east of UTC the early morning on the
 * previous one. Fetching only the chosen date dropped every US match from
 * about 7pm on.
 */
export function utcDatesForLocalDay(date: string, timeZone: string = LOCAL_TZ): string[] {
  const first = new Date(localMidnightUtc(date, timeZone)).toISOString().slice(0, 10)
  const last = new Date(localMidnightUtc(shiftDate(date, 1), timeZone) - 1).toISOString().slice(0, 10)
  return first === last ? [first] : [first, last]
}

/** The UTC dates a slate shows when no date is chosen: today's and the next, which cover the coming 24 hours anywhere. */
export function defaultSlateDates(now: Date): [string, string] {
  const today = now.toISOString().slice(0, 10)
  return [today, shiftDate(today, 1)]
}

function shiftDate(date: string, days: number): string {
  const shifted = new Date(`${date}T00:00:00Z`)
  shifted.setUTCDate(shifted.getUTCDate() + days)
  return shifted.toISOString().slice(0, 10)
}

/**
 * The local day the slate opens on with no date picked: today while any of
 * today's matches is still to start, then tomorrow. Tennis runs overnight, so a
 * US evening's remaining play is mostly on tomorrow's date.
 */
export function defaultTennisDay(startTimes: readonly (string | null)[], now: number): string {
  const today = localDayKey(now)
  const startsLaterToday = startTimes.some((value) => {
    const start = Date.parse(value ?? '')
    return Number.isFinite(start) && start > now && localDayKey(start) === today
  })
  return startsLaterToday ? today : shiftDate(today, 1)
}

/** The arrows' targets: the slate always shows one day, so they step one day. */
export function tennisDateNeighbors(date: string): { previous: string, next: string } {
  return { previous: shiftDate(date, -1), next: shiftDate(date, 1) }
}
