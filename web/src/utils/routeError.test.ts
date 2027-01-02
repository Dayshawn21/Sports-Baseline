import { describe, expect, it } from 'vitest'
import { NO_ROUTE_ERROR, nextRouteErrorState, routeErrorKey } from '~/utils/routeError'

describe('nextRouteErrorState', () => {
  it('leaves a healthy page alone when the URL changes', () => {
    expect(nextRouteErrorState(NO_ROUTE_ERROR, 'b')).toBe(NO_ROUTE_ERROR)
  })

  it('ties a new failure to the navigation it happened on, without clearing it', () => {
    expect(nextRouteErrorState({ failed: true, failedKey: null }, 'b')).toEqual({ failed: true, failedKey: 'b' })
  })

  it('keeps the error while the location stays the same', () => {
    const state = { failed: true, failedKey: 'b' }
    expect(nextRouteErrorState(state, 'b')).toBe(state)
  })

  it('clears the error on the next navigation', () => {
    expect(nextRouteErrorState({ failed: true, failedKey: 'b' }, 'c')).toEqual(NO_ROUTE_ERROR)
  })
})

describe('routeErrorKey', () => {
  const typed = { key: 'default', pathname: '/tools', search: '' }

  it('tells apart addresses typed into the URL bar, which all get the key "default"', () => {
    expect(routeErrorKey({ ...typed, pathname: '/nfl' })).not.toBe(routeErrorKey(typed))
    expect(routeErrorKey({ ...typed, search: '?market=aces' })).not.toBe(routeErrorKey(typed))
  })

  it('changes when a link to the same address is followed again', () => {
    expect(routeErrorKey({ ...typed, key: 'k1' })).not.toBe(routeErrorKey({ ...typed, key: 'k2' }))
  })
})
