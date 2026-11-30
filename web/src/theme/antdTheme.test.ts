import { readdirSync, readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { APP_ANTD_THEME, THEME_COLORS, THEME_FONTS, appAntdTheme } from '~/theme/antdTheme'

// Read from disk: Vitest turns CSS imports, ?raw included, into empty strings.
const SRC = new URL('../', import.meta.url)
const readSrc = (path: string) => readFileSync(new URL(path, SRC), 'utf8')
const indexCss = readSrc('index.css')
const fontsCss = readSrc('fonts.css')

function rootToken(name: string): string {
  const root = indexCss.slice(indexCss.indexOf(':root {'), indexCss.indexOf('}', indexCss.indexOf(':root {')))
  const match = root.match(new RegExp(`--${name}:\\s*([^;]+);`))
  if (!match) throw new Error(`--${name} is not defined in :root`)
  return match[1].trim()
}

const norm = (value: string) => value.toLowerCase().replace(/\s+/g, '')

describe('appAntdTheme', () => {
  it('keeps the base theme when motion is allowed', () => {
    expect(appAntdTheme(false)).toBe(APP_ANTD_THEME)
  })

  it('turns Ant Design motion off for reduced motion and keeps the other tokens', () => {
    const reduced = appAntdTheme(true)
    expect(reduced.token?.motion).toBe(false)
    expect(reduced.token?.colorPrimary).toBe(APP_ANTD_THEME.token?.colorPrimary)
    expect(reduced.components).toBe(APP_ANTD_THEME.components)
    expect(APP_ANTD_THEME.token?.motion).toBeUndefined()
  })
})

describe('theme tokens', () => {
  it('mirrors the index.css :root colors in the Ant Design seeds', () => {
    const pairs: [string, string][] = [
      ['bg-app', THEME_COLORS.bgApp],
      ['bg-card', THEME_COLORS.bgCard],
      ['bg-raised', THEME_COLORS.bgRaised],
      ['bg-sunk', THEME_COLORS.bgSunk],
      ['border-card', THEME_COLORS.border],
      ['border-subtle', THEME_COLORS.divider],
      ['text-primary', THEME_COLORS.text],
      ['text-secondary', THEME_COLORS.textSecondary],
      ['text-muted', THEME_COLORS.textMuted],
    ]
    for (const [token, seed] of pairs) expect(norm(rootToken(token)), token).toBe(norm(seed))
    expect(APP_ANTD_THEME.token?.colorBgContainer).toBe(THEME_COLORS.bgCard)
    expect(APP_ANTD_THEME.token?.colorText).toBe(THEME_COLORS.text)
  })

  it('uses the Lineform navy palette', () => {
    expect(rootToken('bg-app')).toBe('#0a0d13')
    expect(rootToken('bg-card')).toBe('#131823')
    expect(rootToken('text-primary')).toBe('#eef1f6')
    expect(rootToken('radius')).toBe('20px')
  })

  it('keeps green for validated picks and amber for injury status, off the Ant Design primary', () => {
    expect(rootToken('positive')).toBe('#2bd67b')
    expect(rootToken('caution')).toBe('#ffb547')
    const primary = norm(String(APP_ANTD_THEME.token?.colorPrimary))
    expect(primary).not.toBe(norm(rootToken('positive')))
    expect(primary).not.toBe(norm(rootToken('caution')))
    expect(primary).toBe(norm(THEME_COLORS.text))
  })

  it('paints a selected segment as a white pill with navy text', () => {
    expect(APP_ANTD_THEME.components?.Segmented?.itemSelectedBg).toBe(THEME_COLORS.text)
    expect(APP_ANTD_THEME.components?.Segmented?.itemSelectedColor).toBe(THEME_COLORS.bgApp)
  })
})

describe('fonts', () => {
  it('sets Space Grotesk for headings and figures, Inter for body text', () => {
    expect(rootToken('font-display')).toMatch(/^'Space Grotesk'/)
    expect(rootToken('font-num')).toMatch(/^'Space Grotesk'/)
    expect(rootToken('font-body')).toMatch(/^'Inter'/)
    expect(norm(rootToken('font-body'))).toBe(norm(THEME_FONTS.body))
  })

  it('self-hosts every face the tokens name', () => {
    for (const family of ['Space Grotesk', 'Inter', 'JetBrains Mono']) {
      expect(fontsCss).toContain(`font-family: '${family}';`)
    }
    expect(fontsCss).not.toMatch(/fonts\.(googleapis|gstatic)\.com/)
    expect(fontsCss).not.toMatch(/Barlow Condensed|DM Sans/)
  })
})

describe('text size floor', () => {
  const files = readdirSync(SRC, { recursive: true, encoding: 'utf8' })
    .map(file => file.replaceAll('\\', '/'))
    .filter(file => /\.(css|tsx)$/.test(file) && !file.endsWith('.test.tsx'))
  const sources = Object.fromEntries(files.map(file => [file, readSrc(file)]))

  it('reads the app sources', () => {
    expect(Object.keys(sources).length).toBeGreaterThan(50)
  })

  it('sets no font size below 11px', () => {
    const tooSmall = /font-size:\s*(?:[0-9]|10)(?:\.\d+)?px|fontSize:\s*(?:[0-9]|10)\b|font:\s*(?:\d{3}\s+)?(?:[0-9]|10)(?:\.\d+)?px/g
    const hits = Object.entries(sources).flatMap(([file, text]) => (text.match(tooSmall) ?? []).map(hit => `${file}: ${hit}`))
    expect(hits).toEqual([])
  })
})
