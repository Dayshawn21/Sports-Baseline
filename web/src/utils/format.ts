/** Surface → display string with capitalization */
export function fmtSurface(surface: string | null | undefined): string {
  if (!surface) return '—'
  return surface.charAt(0).toUpperCase() + surface.slice(1).toLowerCase()
}

/** `zone`, or Central when the browser cannot format it: some report "Etc/Unknown", which throws. */
export function usableZone(zone: string | undefined): string {
  if (!zone) return 'America/Chicago'
  try {
    new Intl.DateTimeFormat('en-US', { timeZone: zone })
    return zone
  } catch {
    return 'America/Chicago'
  }
}

/** The visitor's own time zone, from their device: every time on the site reads in it. */
export const LOCAL_TZ = usableZone(Intl.DateTimeFormat().resolvedOptions().timeZone)

const ZONE_NAME_FORMATS = new Map<string, Intl.DateTimeFormat>()

function zoneName(timeZone: string, style: 'short' | 'shortGeneric', at: number): string {
  const key = `${timeZone} ${style}`
  // Boards label hundreds of times, and building a formatter is the slow part.
  const format = ZONE_NAME_FORMATS.get(key) ?? new Intl.DateTimeFormat('en-US', { timeZone, timeZoneName: style })
  ZONE_NAME_FORMATS.set(key, format)
  const parts = format.formatToParts(at)
  return parts.find(part => part.type === 'timeZoneName')?.value ?? ''
}

/**
 * A short zone name for time labels: "CT", "ET" or "PT" where one exists, else the UTC offset
 * ("GMT+1"). The generic name stays right across daylight saving; outside the US it is often a
 * long phrase ("Germany Time"), so the offset at `at` stands in.
 */
export function zoneLabel(timeZone: string, at: number = Date.now()): string {
  const generic = zoneName(timeZone, 'shortGeneric', at)
  return /^[A-Z]{1,4}$/.test(generic) ? generic : zoneName(timeZone, 'short', at)
}

/** The zone as of now, for headers and legends. Beside a time use `tzLabelAt`: an offset changes with daylight saving. */
export const TZ_LABEL = zoneLabel(LOCAL_TZ)

/** The zone label to print beside a time, as of that time. */
export function tzLabelAt(ts: number): string {
  return zoneLabel(LOCAL_TZ, ts)
}

const TOUR_COLORS: Record<string, string> = {
  ATP: 'var(--atp-blue)',
  WTA: 'var(--wta-pink)',
  CHALLENGER: 'var(--challenger-teal)',
}

/** A tour's theme color, for tags and labels; an unknown tour reads as secondary text. */
export function tourColor(tour: string): string {
  return TOUR_COLORS[tour.toUpperCase()] ?? 'var(--text-secondary)'
}

/** Shorten a long tournament name for display */
export function fmtTournament(name: string | null | undefined, maxLen = 30): string {
  if (!name) return '—'
  return name.length > maxLen ? name.slice(0, maxLen - 1) + '…' : name
}

/** Format an ISO datetime string in the local zone, e.g. "3:30 PM CT" */
export function fmtLocalTime(iso: string | null | undefined): string {
  if (!iso) return ''
  const ts = Date.parse(iso)
  if (Number.isNaN(ts)) return ''
  return new Intl.DateTimeFormat('en-US', {
    timeZone: LOCAL_TZ,
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
  }).format(new Date(ts)) + ` ${tzLabelAt(ts)}`
}

/** Format an ISO datetime string as a short date in the local zone, e.g. "Sat Apr 12" */
export function fmtLocalDate(iso: string | null | undefined): string {
  if (!iso) return ''
  const ts = Date.parse(iso)
  if (Number.isNaN(ts)) return ''
  return new Intl.DateTimeFormat('en-US', {
    timeZone: LOCAL_TZ,
    weekday: 'short',
    month: 'short',
    day: 'numeric',
  }).format(new Date(ts))
}

const LOCAL_DAY_KEY_FMT = new Intl.DateTimeFormat('en-CA', {
  timeZone: LOCAL_TZ,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

/** YYYY-MM-DD for the local calendar day a timestamp falls on. */
export function localDayKey(ts: number): string {
  return LOCAL_DAY_KEY_FMT.format(new Date(ts))
}

/**
 * Local time, prefixed with the day when it is not today, e.g.
 * "Tomorrow · 10:00 AM CT" or "Thu Aug 27 · 10:00 AM CT".
 *
 * Boards can show a date other than today (the picker defaults to whichever
 * day has cards), and a bare clock time reads as "later today" — so the day
 * is only omitted when it genuinely is today. Comparison is on the local
 * calendar day, not a 24h offset, so 11pm today vs 1am tomorrow still differ.
 */
export function fmtLocalStart(iso: string | null | undefined, now: number = Date.now()): string {
  if (!iso) return ''
  const ts = Date.parse(iso)
  if (Number.isNaN(ts)) return ''

  const time = fmtLocalTime(iso)
  const day = localDayKey(ts)
  if (day === localDayKey(now)) return time

  const tomorrow = localDayKey(now + 24 * 60 * 60 * 1000)
  const label = day === tomorrow ? 'Tomorrow' : fmtLocalDate(iso)
  return `${label} · ${time}`
}

/**
 * A signed number such as `+1.5`, `-0.42` or `+3.0%`. It rounds before signing, so a value that rounds to
 * zero (including -0) shows unsigned: `-0.0` reads as a loss and `+0.0` as a gain.
 */
export function fmtSigned(value: number, decimals = 1, suffix = ''): string {
  if (!Number.isFinite(value)) return `${value}${suffix}`
  const text = Math.abs(value).toFixed(decimals)
  if (Number(text) === 0) return `${text}${suffix}`
  return `${value > 0 ? '+' : '-'}${text}${suffix}`
}

const SHORT_DATE = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' })

/** "Sep 25" from a plain YYYY-MM-DD date (or a timestamp's date part), read in UTC so it never shifts a day. */
export function shortDate(isoDate: string): string {
  const ts = Date.parse(`${isoDate.slice(0, 10)}T00:00:00Z`)
  return Number.isNaN(ts) ? isoDate : SHORT_DATE.format(new Date(ts))
}

const DATE_WITH_YEAR = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })

/** "Sep 29, 2025" from a plain YYYY-MM-DD date, for windows that reach into last year. */
export function dateWithYear(isoDate: string): string {
  const ts = Date.parse(`${isoDate.slice(0, 10)}T00:00:00Z`)
  return Number.isNaN(ts) ? isoDate : DATE_WITH_YEAR.format(new Date(ts))
}
