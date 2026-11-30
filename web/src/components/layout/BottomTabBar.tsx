import { Link } from 'react-router-dom'
import AskLauncher from '~/components/ask/AskLauncher'
import { SECTION_ICONS } from '~/components/layout/shellIcons'
import { navCurrent } from '~/utils/shellCurrent'
import { phoneTabSections, type ShellNav } from '~/utils/sportNav'
import './shell.css'

/** The phone navigation under 900px: the sections in thumb reach (Model record lives in More), then Ask. */
export default function BottomTabBar({ nav, pathname }: { nav: ShellNav, pathname: string }) {
  return (
    <nav className="app-tabbar" aria-label="Sections">
      {phoneTabSections(nav.sections).map(section => (
        <Link
          key={section.key}
          to={section.path}
          className={`app-tabbar__item${section.active ? ' is-active' : ''}`}
          aria-current={navCurrent(section, pathname)}
          aria-label={section.label === section.shortLabel ? undefined : section.label}
        >
          {SECTION_ICONS[section.key]}
          <span>{section.shortLabel}</span>
        </Link>
      ))}
      <AskLauncher variant="tab" sport={nav.sports.find(sport => sport.active)?.code ?? null} />
    </nav>
  )
}
