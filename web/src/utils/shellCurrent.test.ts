import { describe, expect, it } from 'vitest'
import { navCurrent, sectionShortcut } from '~/utils/shellCurrent'
import { shellNav } from '~/utils/sportNav'

describe('navCurrent', () => {
  it('names the page itself, a page under the item, and nothing for an inactive item', () => {
    expect(navCurrent({ path: '/nfl', active: true }, '/nfl')).toBe('page')
    expect(navCurrent({ path: '/nfl', active: true }, '/nfl/game/52')).toBe('true')
    expect(navCurrent({ path: '/nfl', active: false }, '/nfl')).toBeUndefined()
  })
})

describe('sectionShortcut', () => {
  it('advertises S, P and M on a sport page and nothing for Today or Watchlist', () => {
    const nav = shellNav('/nba/props', false)
    expect(['today', 'slate', 'props', 'model', 'watchlist'].map(key => sectionShortcut(key as 'today', nav))).toEqual([undefined, 'S', 'P', 'M', undefined])
  })

  it('advertises no view shortcut off the sport pages, where the keys do nothing', () => {
    expect(sectionShortcut('props', shellNav('/', false))).toBeUndefined()
  })
})
