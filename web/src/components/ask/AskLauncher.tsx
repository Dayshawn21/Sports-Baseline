import { lazy, Suspense, useRef, useState } from 'react'
import { ASK_ICON } from '~/components/layout/shellIcons'
import PanelErrorBoundary, { PanelErrorDrawer } from '~/components/shared/PanelErrorBoundary'
import { useAskStatus } from '~/hooks/useAskStatus'
import { preloadChunk } from '~/utils/preloadChunk'
import type { Sport } from '~/utils/sportNav'

// The drawer, its stream parser and session state stay out of the startup bundle until someone reaches for Ask.
const loadAskDrawer = () => import('~/components/ask/AskDrawer')
const AskDrawer = lazy(loadAskDrawer)

const VARIANT = {
  sidebar: { className: 'app-sidebar__ask', label: 'Ask Lineform', icon: null },
  tab: { className: 'app-tabbar__item', label: 'Ask', icon: ASK_ICON },
} as const

/** The Ask button (the sidebar's or the phone tab bar's) and its drawer; renders nothing while Ask Lineform is off. */
export default function AskLauncher({ sport, variant }: { sport: Sport | null, variant: keyof typeof VARIANT }) {
  const { data } = useAskStatus()
  const [open, setOpen] = useState(false)
  // Mounted from the first open on, so a closed drawer keeps its conversation as before.
  const [opened, setOpened] = useState(false)
  const triggerRef = useRef<HTMLButtonElement>(null)
  if (!data?.enabled) return null
  const close = () => setOpen(false)
  const restoreFocus = () => triggerRef.current?.focus()
  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className={VARIANT[variant].className}
        onPointerEnter={() => void preloadChunk(loadAskDrawer)}
        onFocus={() => void preloadChunk(loadAskDrawer)}
        onClick={() => {
          setOpened(true)
          setOpen(true)
        }}
        aria-haspopup="dialog"
        aria-expanded={open}
      >
        {VARIANT[variant].icon}
        <span>{VARIANT[variant].label}</span>
      </button>
      {opened && (
        <PanelErrorBoundary fallback={<PanelErrorDrawer title="Ask Lineform" open={open} onClose={close} onClosed={restoreFocus} />}>
          <Suspense fallback={null}>
            <AskDrawer open={open} sport={sport} onClose={close} onClosed={restoreFocus} />
          </Suspense>
        </PanelErrorBoundary>
      )}
    </>
  )
}
