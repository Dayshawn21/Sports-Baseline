import { Component, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import PageHead from '~/components/shared/PageHead'
import { NO_ROUTE_ERROR, nextRouteErrorState, routeErrorKey, type RouteErrorState } from '~/utils/routeError'

interface BoundaryProps {
  children: ReactNode
  locationKey: string
}

// Resets only a failed route. Keying the tree by location would also discard
// healthy page state whenever a filter updates the URL.
class Boundary extends Component<BoundaryProps, RouteErrorState> {
  state = NO_ROUTE_ERROR

  static getDerivedStateFromError(): Partial<RouteErrorState> {
    return { failed: true }
  }

  static getDerivedStateFromProps(props: BoundaryProps, state: RouteErrorState) {
    return nextRouteErrorState(state, props.locationKey)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="page-shell">
        <div className="page-container is-wide" role="alert">
          <PageHead
            title="This page could not load"
            meta="Reload to get the latest version of Lineform, or choose another page."
            actions={<>
              <button type="button" className="lf-page-head__link" onClick={() => window.location.reload()}>Reload page</button>
              <Link className="lf-page-head__link" to="/">Back to home</Link>
            </>}
          />
        </div>
      </div>
    )
  }
}

export default function RouteErrorBoundary({ children }: { children: ReactNode }) {
  return <Boundary locationKey={routeErrorKey(useLocation())}>{children}</Boundary>
}
