import { describe, expect, it } from 'vitest'
import { playerTabSearch, readPlayerTab } from '~/utils/tennisPlayerView'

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
