import { describe, expect, it } from 'vitest'
import { playerPropsState, playerTabSearch, readPlayerTab } from '~/utils/tennisPlayerView'

const tab = (query: string) => readPlayerTab(new URLSearchParams(query))

describe('player page tab', () => {
  it('opens Props from a prop line', () => {
    expect(tab('market=aces&match=12&prop=9')).toBe('props')
    expect(tab('market=aces')).toBe('props')
    expect(tab('form=10')).toBe('props')
  })

  it('opens Form & stats from a plain player link', () => {
    expect(tab('')).toBe('form')
    expect(tab('tab=other')).toBe('form')
  })

  it('opens Model record for a saved projection history filter', () => {
    expect(tab('hstat=aces&market=aces')).toBe('record')
  })

  it('lets an explicit tab win over the other params', () => {
    expect(tab('tab=form&market=aces&prop=9')).toBe('form')
    expect(tab('tab=record&prop=9')).toBe('record')
    expect(tab('tab=props&hstat=aces')).toBe('props')
  })

  it('names the chosen tab and keeps the prop selection', () => {
    const previous = new URLSearchParams('market=aces&prop=9')
    expect(playerTabSearch(previous, 'record').toString()).toBe('market=aces&prop=9&tab=record')
    expect(previous.has('tab')).toBe(false)
  })
})

describe('playerPropsState', () => {
  const loaded = { isLoading: false, isError: false, data: {} }
  const failed = { isLoading: false, isError: true, data: undefined }
  const pending = { isLoading: true, isError: false, data: undefined }

  it('says no props are listed only when every source loaded', () => {
    expect(playerPropsState(0, [loaded, loaded], [loaded, loaded])).toBe('empty')
    expect(playerPropsState(0, [failed, loaded], [loaded, loaded])).toBe('incomplete')
    expect(playerPropsState(0, [loaded, loaded], [failed, loaded])).toBe('incomplete')
  })

  it('does not read an old empty answer as current when its refresh failed', () => {
    const staleEmpty = { isLoading: false, isError: true, data: { props: [] } }
    expect(playerPropsState(0, [staleEmpty, loaded], [loaded, loaded])).toBe('incomplete')
    expect(playerPropsState(0, [loaded, loaded], [staleEmpty, loaded])).toBe('incomplete')
    expect(playerPropsState(2, [staleEmpty, staleEmpty], [loaded, loaded])).toBe('ready')
  })

  it('shows the props that did load, unless no book loaded', () => {
    expect(playerPropsState(2, [failed, loaded], [loaded, loaded])).toBe('ready')
    expect(playerPropsState(1, [failed, failed], [loaded, loaded])).toBe('incomplete')
  })

  it('waits for every source', () => {
    expect(playerPropsState(0, [loaded, pending], [loaded, loaded])).toBe('loading')
    expect(playerPropsState(2, [loaded, loaded], [pending, loaded])).toBe('loading')
  })
})
