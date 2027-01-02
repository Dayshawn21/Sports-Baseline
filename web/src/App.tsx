import { lazy, Suspense, useCallback, useEffect, useState, type ComponentType, type CSSProperties, type MouseEvent } from 'react'
import { ConfigProvider, Layout, Drawer, Button } from 'antd'
import { MenuOutlined } from '@ant-design/icons'
import { HashRouter, Link, Navigate, Routes, Route, useNavigate, useLocation } from 'react-router-dom'
import { sportRoutes } from '~/routes/sportPages'
import { useIsMobile } from '~/hooks/useIsMobile'
import { appAntdTheme } from '~/theme/antdTheme'
import { usePrefersReducedMotion } from '~/hooks/usePrefersReducedMotion'
import { useAdminView } from '~/hooks/useAdmin'
import { useLastSport, useLastSportView } from '~/hooks/useLastSportView'
import { usePreloadWhenIdle } from '~/hooks/usePreloadWhenIdle'
import { useShellShortcuts } from '~/hooks/useShellShortcuts'
import { useSwipeToDismiss } from '~/hooks/useSwipeToDismiss'
import { useViewTransitionLocation } from '~/hooks/useViewTransitionLocation'
import { shellNav, sportViewForPath } from '~/utils/sportNav'
import { DocumentTitleProvider } from '~/components/shared/DocumentTitleProvider'
import { SlateCommandProvider, useSlateCommand } from '~/components/shared/SlateCommandProvider'
import SlateCommandField from '~/components/shared/SlateCommandField'
import MobileSportSwitcher from '~/components/shared/MobileSportSwitcher'
import AppSidebar from '~/components/layout/AppSidebar'
import BottomTabBar from '~/components/layout/BottomTabBar'
import { BrandMark } from '~/components/layout/shellIcons'
import PanelErrorBoundary, { PanelErrorDrawer, PanelErrorMessage } from '~/components/shared/PanelErrorBoundary'
import RouteErrorBoundary from '~/components/shared/RouteErrorBoundary'
import LoadingState from '~/components/shared/LoadingState'
import TableSkeleton from '~/components/shared/TableSkeleton'
import { routeLoadingShape } from '~/utils/routeLoading'
import NotFoundPage from '~/pages/NotFoundPage'

const loadHomePage = () => import('~/pages/HomePage')
const HomePage = lazy(loadHomePage)
let LoadedHomePage: ComponentType | null = null

/**
 * `main.tsx` awaits this before the first render on the home route, so `/` renders the page itself instead of
 * suspending on `lazy`. A suspended first render commits `RouteFallback`, and React then holds the page back
 * until 300 ms after that commit: about 820 ms in production with code and data ready by 700 ms (2026-11-23).
 */
export async function preloadHomePage(): Promise<void> {
  LoadedHomePage = (await loadHomePage()).default
}
const ParlaysPage = lazy(() => import('~/pages/ParlaysPage'))
const WatchlistPage = lazy(() => import('~/pages/WatchlistPage'))
const HowItWorksPage = lazy(() => import('~/pages/HowItWorksPage'))
const ToolsPage = lazy(() => import('~/pages/ToolsPage'))
const AdminPage = lazy(() => import('~/pages/AdminPage'))

// antd's Menu and Modal are most of the shell's weight and neither shows on first paint.
const loadPhoneMenu = () => import('~/components/shared/PhoneMenu')
const loadShortcutsPanel = () => import('~/components/shared/ShortcutsPanel')
const PhoneMenu = lazy(loadPhoneMenu)
const ShortcutsPanel = lazy(loadShortcutsPanel)

const { Header } = Layout

const SPORT_ROUTES = sportRoutes()

const HEADER_STYLE: CSSProperties = {
  position: 'sticky',
  top: 0,
  zIndex: 30,
  display: 'flex',
  alignItems: 'center',
  gap: 10,
  height: 'var(--nav-height)',
  lineHeight: 'var(--nav-height)',
  padding: '0 16px',
  backdropFilter: 'blur(12px)',
  borderBottom: '1px solid var(--border-subtle)',
}

/** At 900px and below the sidebar gives way to a top bar and a bottom tab bar (shell.css uses the same width). */
const PHONE_SHELL_MAX_WIDTH = 900

function Nav() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const isMobile = useIsMobile(PHONE_SHELL_MAX_WIDTH)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [menuPanel, setMenuPanel] = useState<HTMLDivElement | null>(null)
  const closeMenu = useCallback(() => setDrawerOpen(false), [])
  useSwipeToDismiss(menuPanel, { direction: 'right', open: drawerOpen, onDismiss: closeMenu })
  const [mobileCommandOpen, setMobileCommandOpen] = useState(false)
  const adminVisible = useAdminView()
  const lastView = useLastSportView(pathname)
  const lastSport = useLastSport(pathname)
  const nav = shellNav(pathname, adminVisible, lastView, lastSport)
  const [shortcutsOpen, setShortcutsOpen] = useState(false)
  // Mounted from the first open on, so the close animation still plays.
  const [shortcutsMounted, setShortcutsMounted] = useState(false)
  const openShortcuts = useCallback(() => {
    setShortcutsMounted(true)
    setShortcutsOpen(true)
  }, [])
  useShellShortcuts(nav, shortcutsOpen, openShortcuts)
  usePreloadWhenIdle(loadPhoneMenu, loadShortcutsPanel)
  const closeShortcuts = () => setShortcutsOpen(false)
  const shortcutsPanel = shortcutsMounted && (
    <PanelErrorBoundary fallback={<PanelErrorDrawer title="Keyboard shortcuts" open={shortcutsOpen} onClose={closeShortcuts} />}>
      <Suspense fallback={null}>
        <ShortcutsPanel open={shortcutsOpen} onClose={closeShortcuts} />
      </Suspense>
    </PanelErrorBoundary>
  )
  const { scope: commandScope } = useSlateCommand()
  // Same rule as the field: a slate, or a game page that registered its week's games.
  const mobileCommandActive = mobileCommandOpen && (sportViewForPath(pathname) === 'slate' || commandScope !== null)

  useEffect(() => {
    setDrawerOpen(false)
    setMobileCommandOpen(false)
  }, [pathname])

  if (!isMobile) {
    return (
      <>
        <AppSidebar nav={nav} pathname={pathname} />
        {shortcutsPanel}
      </>
    )
  }

  return (
    <>
      <Header style={HEADER_STYLE}>
        {mobileCommandActive ? (
          <SlateCommandField mobile mobileExpanded onMobileExpandedChange={setMobileCommandOpen} />
        ) : (
          <>
            <Link to={nav.home.path} className="app-brand" aria-label="Lineform home" aria-current={nav.home.active ? 'page' : undefined}>
              <BrandMark />
              Lineform
            </Link>
            <MobileSportSwitcher sports={nav.sports} />
            <SlateCommandField mobile onMobileExpandedChange={setMobileCommandOpen} />
            <Button
              type="text"
              className="shell-menu-button"
              icon={<MenuOutlined style={{ color: 'var(--text-primary)', fontSize: 20 }} />}
              onClick={() => setDrawerOpen(true)}
              aria-label="More pages"
              aria-haspopup="dialog"
              aria-expanded={drawerOpen}
            />
          </>
        )}
      </Header>
      <BottomTabBar nav={nav} pathname={pathname} />

      <Drawer
        title="More"
        placement="right"
        onClose={closeMenu}
        open={drawerOpen}
        panelRef={setMenuPanel}
        styles={{
          header: { background: 'var(--bg-app)', color: 'var(--text-primary)', borderBottom: '1px solid var(--border-subtle)' },
          body: { background: 'var(--bg-app)', padding: 0 },
        }}
      >
        <PanelErrorBoundary fallback={<PanelErrorMessage />}>
          <Suspense fallback={null}>
            <PhoneMenu
              pathname={pathname}
              adminVisible={adminVisible}
              modelPath={nav.sections.find(section => section.key === 'model')?.path ?? null}
              onNavigate={path => {
                navigate(path)
                setDrawerOpen(false)
              }}
            />
          </Suspense>
        </PanelErrorBoundary>
      </Drawer>
      {shortcutsPanel}
    </>
  )
}

/** The hash router owns `#`, so the skip link moves focus itself instead of following `#main`. */
function skipToMain(event: MouseEvent<HTMLAnchorElement>) {
  event.preventDefault()
  document.getElementById('main')?.focus()
}

// Each page's code loads on first visit; slates and boards show their table skeleton meanwhile, not the spinner.
function RouteFallback() {
  const shape = routeLoadingShape(useLocation().pathname)
  if (shape === 'spinner') return <LoadingState />
  return <div className="page-shell nfl-slate"><div className="page-container is-wide">
    {shape === 'slate'
      ? <TableSkeleton label="Loading slate..." columns={8} />
      : <TableSkeleton label="Loading prop board..." columns={8} rowHeight={74} stackedRowHeight={175} variant="board" />}
  </div></div>
}

function AppRoutes() {
  const location = useViewTransitionLocation()
  return (
    <Routes location={location}>
      <Route path="/" element={LoadedHomePage ? <LoadedHomePage /> : <HomePage />} />
      {SPORT_ROUTES.map(({ path, element }) => <Route key={path} path={path} element={element} />)}
      <Route path="/nfl/prospects" element={<Navigate to="/nfl" replace />} />
      <Route path="/props" element={<Navigate to="/" replace />} />
      <Route path="/live-odds" element={<Navigate to="/" replace />} />
      <Route path="/bets" element={<Navigate to="/" replace />} />
      <Route path="/parlays" element={<ParlaysPage />} />
      <Route path="/watchlist" element={<WatchlistPage />} />
      <Route path="/tools" element={<ToolsPage />} />
      <Route path="/how-it-works" element={<HowItWorksPage />} />
      <Route path="/admin" element={<AdminPage />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}

export default function App() {
  const reducedMotion = usePrefersReducedMotion()
  return (
    <ConfigProvider theme={appAntdTheme(reducedMotion)}>
      <HashRouter>
        <DocumentTitleProvider>
          <SlateCommandProvider>
            <div className="app-shell">
              <a className="app-skip-link" href="#main" onClick={skipToMain}>Skip to content</a>
              <Nav />
              <main id="main" className="app-main" tabIndex={-1}>
                <RouteErrorBoundary>
                  <Suspense fallback={<RouteFallback />}>
                    <AppRoutes />
                  </Suspense>
                </RouteErrorBoundary>
              </main>
            </div>
          </SlateCommandProvider>
        </DocumentTitleProvider>
      </HashRouter>
    </ConfigProvider>
  )
}
