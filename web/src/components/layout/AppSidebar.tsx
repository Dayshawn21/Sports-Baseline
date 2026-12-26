import { Link } from 'react-router-dom'
import AskLauncher from '~/components/ask/AskLauncher'
import SlateCommandField from '~/components/shared/SlateCommandField'
import { BrandMark } from '~/components/layout/shellIcons'
import { navCurrent, sectionShortcut } from '~/utils/shellCurrent'
import type { ShellNav } from '~/utils/sportNav'
import './shell.css'

/** The desktop navigation: sections, sports, the other pages, slate search and Ask. */
export default function AppSidebar({ nav, pathname }: { nav: ShellNav, pathname: string }) {
  const activeSport = nav.sports.find(sport => sport.active)
  return (
    <aside className="app-sidebar">
      <Link to={nav.home.path} className="app-brand" aria-label="Lineform home" aria-current={nav.home.active ? 'page' : undefined}>
        <BrandMark />
        Lineform
      </Link>
      <div className="app-sidebar__nav">
        <nav className="app-sidebar__group" aria-label="Sections">
          {nav.sections.map(section => {
            const shortcut = sectionShortcut(section.key, nav)
            return (
              <Link
                key={section.key}
                to={section.path}
                className={`app-sidebar__item${section.active ? ' is-active' : ''}`}
                aria-current={navCurrent(section, pathname)}
                aria-keyshortcuts={shortcut}
                title={shortcut ? `${section.label} (${shortcut})` : undefined}
              >
                {section.label}
                {section.sport && <span className="app-sidebar__scope">{section.sport}</span>}
              </Link>
            )
          })}
        </nav>
        <nav className="app-sidebar__group" aria-label="Sports">
          <span className="app-sidebar__label" aria-hidden="true">Sports</span>
          {nav.sports.map((sport, index) => (
            <Link
              key={sport.code}
              to={sport.path}
              className={`app-sidebar__item${sport.active ? ' is-active' : ''}`}
              aria-current={navCurrent(sport, pathname)}
              aria-keyshortcuts={String(index + 1)}
              title={`${sport.label} (${index + 1})`}
            >
              {sport.label}
              {sport.scope && <span className="app-sidebar__scope">{sport.scope}</span>}
            </Link>
          ))}
        </nav>
        <nav className="app-sidebar__group" aria-label="More">
          <span className="app-sidebar__label" aria-hidden="true">More</span>
          {nav.links.map(link => (
            <Link
              key={link.key}
              to={link.key}
              className={`app-sidebar__item${link.active ? ' is-active' : ''}`}
              aria-current={link.active ? 'page' : undefined}
            >
              {link.label}
            </Link>
          ))}
        </nav>
      </div>
      <div className="app-sidebar__foot">
        <SlateCommandField />
        <AskLauncher variant="sidebar" sport={activeSport?.code ?? null} />
      </div>
    </aside>
  )
}
