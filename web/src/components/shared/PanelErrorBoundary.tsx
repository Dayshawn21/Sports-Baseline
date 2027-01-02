import { Component, type ReactNode } from 'react'
import { Drawer } from 'antd'

interface BoundaryProps {
  children: ReactNode
  fallback: ReactNode
}

/** The shell's lazy panels sit outside the route boundary, so without this one a failed chunk blanks the whole app. */
export default class PanelErrorBoundary extends Component<BoundaryProps, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children
  }
}

export function PanelErrorMessage() {
  return (
    <div role="alert" className="p-6">
      <p className="m-0 mb-3">This could not load. Reload to get the latest version of Lineform.</p>
      <button type="button" className="lf-page-head__link" onClick={() => window.location.reload()}>Reload page</button>
    </div>
  )
}

interface PanelErrorDrawerProps {
  title: string
  open: boolean
  onClose: () => void
  onClosed?: () => void
}

/** Stands in for a panel that brings its own drawer or modal, so opening it still shows something that closes. */
export function PanelErrorDrawer({ title, open, onClose, onClosed }: PanelErrorDrawerProps) {
  return (
    <Drawer
      title={title}
      placement="right"
      open={open}
      onClose={onClose}
      afterOpenChange={isOpen => { if (!isOpen) onClosed?.() }}
      styles={{
        header: { background: 'var(--bg-app)', color: 'var(--text-primary)', borderBottom: '1px solid var(--border-subtle)' },
        body: { background: 'var(--bg-app)', padding: 0 },
      }}
    >
      <PanelErrorMessage />
    </Drawer>
  )
}
