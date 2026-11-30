import { useEffect, useState } from 'react'

const CLOCK_TICK_MS = 60 * 1000

/** Epoch ms, ticking each minute, for derivations that change as games start without new data. */
export function useNow(): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), CLOCK_TICK_MS)
    return () => window.clearInterval(timer)
  }, [])
  return now
}
