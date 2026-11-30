import { useEffect, useState } from 'react'
import { sportForPath, sportViewForPath, type Sport, type SportView } from '~/utils/sportNav'

/** The last sport view visited this session, so sport tabs on Home or a game page keep it. */
export function useLastSportView(pathname: string): SportView | null {
  const [lastView, setLastView] = useState<SportView | null>(() => sportViewForPath(pathname))
  useEffect(() => {
    const view = sportViewForPath(pathname)
    if (view) setLastView(view)
  }, [pathname])
  return lastView
}

/** The last sport visited this session, so Props, Games and Model record on Home go back to it. */
export function useLastSport(pathname: string): Sport | null {
  const [lastSport, setLastSport] = useState<Sport | null>(() => sportForPath(pathname))
  useEffect(() => {
    const sport = sportForPath(pathname)
    if (sport) setLastSport(sport)
  }, [pathname])
  return lastSport
}
