import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const SHEETS = [
  '../components/tennis/tennis-slate.css',
  '../components/tennis/tennis-prop-table.css',
  '../pages/tennis-match.css',
  '../pages/tennis-prop-board.css',
]

/** Selectors of every rule in the tennis sheets that uses the signal color or its soft variant. */
function selectorsUsing(color: string): string[] {
  return SHEETS.flatMap(path => sheetSelectors(path, color)).sort()
}

function sheetSelectors(path: string, color: string): string[] {
  const css = readFileSync(new URL(path, import.meta.url), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
  return [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)]
    .filter(([, , body]) => body.includes(color))
    .flatMap(([, selectors]) => selectors.split(',').map(selector => selector.trim()))
}

describe('tennis signal colors', () => {
  it('green marks only an adopted line and its margin, never a model estimate', () => {
    expect(selectorsUsing('--positive')).toEqual([
      '.prop-row__cell small.tennis-margin.is-validated',
      '.tennis-pick.is-validated',
      '.tennis-prop-evidence__margin',
      '.tennis-prop-evidence__pick.is-validated',
    ])
  })

  it('red and amber never color a pick, EV or tier; amber stays on two warning notices', () => {
    expect(selectorsUsing('--negative')).toEqual([])
    expect(selectorsUsing('--caution')).toEqual(['.tennis-match-explain.is-warning strong', '.tennis-prop-notice'])
  })
})
