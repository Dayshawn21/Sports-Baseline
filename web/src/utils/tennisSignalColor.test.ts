import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const SHEETS = [
  '../components/tennis/tennis-slate.css',
  '../components/tennis/tennis-prop-table.css',
  '../pages/tennis-match.css',
  '../pages/tennis-prop-board.css',
]

/** Selectors of every rule in the sheet that uses the green signal color. */
function greenSelectors(path: string): string[] {
  const css = readFileSync(new URL(path, import.meta.url), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
  return [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)]
    .filter(([, , body]) => body.includes('--positive'))
    .flatMap(([, selectors]) => selectors.split(',').map(selector => selector.trim()))
}

describe('tennis green', () => {
  it('marks only an adopted line and its margin, never a model estimate', () => {
    expect(SHEETS.flatMap(greenSelectors).sort()).toEqual([
      '.prop-row__cell small.tennis-margin.is-validated',
      '.tennis-pick.is-validated',
      '.tennis-prop-evidence__margin',
      '.tennis-prop-evidence__pick.is-validated',
    ])
  })
})
