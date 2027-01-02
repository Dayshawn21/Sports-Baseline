export interface RouteErrorState {
  failed: boolean
  /** The navigation the page failed on; null until the failure is first seen. */
  failedKey: string | null
}

export const NO_ROUTE_ERROR: RouteErrorState = { failed: false, failedKey: null }

/** A page can fail in the same render that changes the URL, so only a navigation after the failure clears it. */
export function nextRouteErrorState(state: RouteErrorState, locationKey: string): RouteErrorState {
  if (!state.failed || state.failedKey === locationKey) return state
  if (state.failedKey === null) return { failed: true, failedKey: locationKey }
  return NO_ROUTE_ERROR
}

interface RouteLocation {
  key: string
  pathname: string
  search: string
}

/** Every address typed into the URL bar gets React Router's key "default", so the key alone misses those changes. */
export function routeErrorKey({ key, pathname, search }: RouteLocation): string {
  return `${key}:${pathname}${search}`
}
