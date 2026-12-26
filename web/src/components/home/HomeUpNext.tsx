import { memo } from 'react'
import { Link } from 'react-router-dom'
import { TZ_LABEL } from '~/utils/format'
import type { UpNextGame } from '~/utils/homeToday'
import './home.css'

/** The next games across sports; each row opens its game or match page. */
export const HomeUpNext = memo(function HomeUpNext({ games, loading }: { games: UpNextGame[], loading: boolean }) {
  return <section className="home-panel home-upnext" aria-labelledby="home-upnext-title">
    <div className="home-panel__head">
      <h2 id="home-upnext-title">Up next</h2>
      <span>times in {TZ_LABEL}</span>
    </div>
    {games.length === 0
      ? <p className="home-upnext__empty">{loading ? 'Loading games' : 'No games left today.'}</p>
      : <ol className="home-upnext__list">
        {games.map(game => <li key={`${game.sport}-${game.key}`}>
          <Link to={game.path} className="home-upnext__row">
            <span className="home-upnext__sport">{game.sport}</span>
            <span className="home-upnext__title">{game.title}</span>
            <span className="home-upnext__when">{game.when}</span>
          </Link>
        </li>)}
      </ol>}
  </section>
})

