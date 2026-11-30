import { useCallback, useSyncExternalStore } from 'react'
import {
  WATCHLIST_STORAGE_KEY, addEntry, entryKey, parseStored, pruneExpired, removeEntry, sortEntries,
  type AddStatus, type WatchDraft, type WatchEntry,
} from '~/utils/watchlist'

const EMPTY: WatchEntry[] = []
const listeners = new Set<() => void>()
let cache: WatchEntry[] | null = null
let store: Storage | null | undefined

/** Private modes and blocked storage throw on write; then saving is off rather than silently lost. */
function storage(): Storage | null {
  if (store !== undefined) return store
  try {
    const candidate = window.localStorage
    candidate.setItem(`${WATCHLIST_STORAGE_KEY}.probe`, '1')
    candidate.removeItem(`${WATCHLIST_STORAGE_KEY}.probe`)
    store = candidate
  } catch {
    store = null
  }
  return store
}

function persist(list: WatchEntry[]) {
  cache = list
  try {
    storage()?.setItem(WATCHLIST_STORAGE_KEY, JSON.stringify(list))
  } catch {
    // A full or revoked store keeps this tab's list in memory; the next load reads what was last saved.
  }
  listeners.forEach(listener => listener())
}

function snapshot(): WatchEntry[] {
  if (cache !== null) return cache
  const target = storage()
  if (!target) return EMPTY
  const stored = parseStored(target.getItem(WATCHLIST_STORAGE_KEY))
  const kept = sortEntries(pruneExpired(stored, Date.now()))
  cache = kept
  if (kept.length !== stored.length) persist(kept)
  return kept
}

function onStorage(event: StorageEvent) {
  if (event.key !== WATCHLIST_STORAGE_KEY && event.key !== null) return
  cache = null
  listeners.forEach(listener => listener())
}

function subscribe(listener: () => void) {
  if (listeners.size === 0) window.addEventListener('storage', onStorage)
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
    if (listeners.size === 0) window.removeEventListener('storage', onStorage)
  }
}

export interface Watchlist {
  entries: WatchEntry[]
  /** False when this browser blocks storage; every `+` hides. */
  available: boolean
  keys: Set<string>
  add: (line: WatchDraft) => AddStatus
  remove: (key: string) => void
  clear: () => void
}

const keysOf = new WeakMap<WatchEntry[], Set<string>>()

function keySet(list: WatchEntry[]): Set<string> {
  let keys = keysOf.get(list)
  if (!keys) {
    keys = new Set(list.map(entryKey))
    keysOf.set(list, keys)
  }
  return keys
}

/** The saved lines in this browser, shared by every component and kept in step across tabs. */
export function useWatchlist(): Watchlist {
  const entries = useSyncExternalStore(subscribe, snapshot, () => EMPTY)
  const add = useCallback((line: WatchDraft) => {
    const result = addEntry(snapshot(), line, Date.now())
    if (result.status === 'added') persist(sortEntries(result.list))
    return result.status
  }, [])
  const remove = useCallback((key: string) => persist(removeEntry(snapshot(), key)), [])
  const clear = useCallback(() => persist([]), [])
  return { entries, available: storage() !== null, keys: keySet(entries), add, remove, clear }
}
