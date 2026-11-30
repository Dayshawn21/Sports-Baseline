import { theme, type ThemeConfig } from 'antd'

// Mirrors the :root tokens in index.css (antdTheme.test.ts checks this). Ant Design derives hover, active and
// border shades from these seeds, so they must be literal colors, not var().
// colorPrimary is the near-white text color on purpose: green is reserved for validated picks, and Ant Design
// paints buttons, focus rings and selections with the primary. A selected control is a white pill with navy text.
export const THEME_COLORS = {
  bgApp: '#0a0d13',
  bgCard: '#131823',
  bgRaised: '#1b2130',
  bgSunk: '#0f131c',
  border: 'rgba(255, 255, 255, 0.08)',
  divider: 'rgba(255, 255, 255, 0.06)',
  text: '#eef1f6',
  textSecondary: '#9aa3b2',
  textMuted: '#7d8696',
} as const

export const THEME_FONTS = {
  body: "'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
  mono: "'JetBrains Mono', 'Fira Mono', monospace",
} as const

const c = THEME_COLORS

export const APP_ANTD_THEME: ThemeConfig = {
  algorithm: theme.darkAlgorithm,
  token: {
    colorBgBase: c.bgApp,
    colorBgLayout: c.bgApp,
    colorBgContainer: c.bgCard,
    colorBgElevated: c.bgRaised,
    colorBorder: c.border,
    colorBorderSecondary: c.divider,
    colorSplit: c.divider,
    colorPrimary: c.text,
    colorText: c.text,
    colorTextSecondary: c.textSecondary,
    colorTextTertiary: c.textMuted,
    colorTextPlaceholder: c.textMuted,
    // Ant's dark default link is an off-palette blue; links stay in the gray text ramp.
    colorLink: c.textSecondary,
    colorLinkHover: c.text,
    colorLinkActive: c.text,
    fontFamily: THEME_FONTS.body,
    fontFamilyCode: THEME_FONTS.mono,
    // Ant Design's small text (fontSizeSM) defaults to 12px; nothing in the app goes below 11px.
    fontSizeSM: 12,
    borderRadius: 12,
    borderRadiusLG: 20,
    borderRadiusSM: 8,
  },
  components: {
    Button: {
      primaryColor: c.bgApp,
    },
    Card: {
      colorBgContainer: c.bgCard,
    },
    Layout: {
      headerBg: 'rgba(10, 13, 19, 0.85)',
      headerHeight: 56,
      bodyBg: c.bgApp,
    },
    Menu: {
      darkItemBg: 'transparent',
      darkPopupBg: c.bgRaised,
      darkItemColor: c.textSecondary,
      darkItemHoverColor: c.text,
      darkItemHoverBg: 'transparent',
      darkItemSelectedBg: 'transparent',
      darkItemSelectedColor: c.text,
    },
    Segmented: {
      trackBg: c.bgSunk,
      itemColor: c.textSecondary,
      itemHoverColor: c.text,
      itemSelectedBg: c.text,
      itemSelectedColor: c.bgApp,
    },
    Radio: {
      buttonSolidCheckedBg: c.text,
      buttonSolidCheckedColor: c.bgApp,
      buttonSolidCheckedHoverBg: c.text,
      buttonSolidCheckedActiveBg: c.text,
    },
  },
}

/** The app theme with Ant Design's own transitions off when the visitor asks for reduced motion. */
export function appAntdTheme(reducedMotion: boolean): ThemeConfig {
  return reducedMotion ? { ...APP_ANTD_THEME, token: { ...APP_ANTD_THEME.token, motion: false } } : APP_ANTD_THEME
}
